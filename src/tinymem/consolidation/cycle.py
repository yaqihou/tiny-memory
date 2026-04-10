"""Consolidation cycle orchestrator for TinyMem sleep cycle."""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, asdict
from typing import TYPE_CHECKING

from tinymem.chain.link_ops import decay_strengths, prune_weak_links
from tinymem.consolidation.llm_client import LLMClient
from tinymem.consolidation.prompts import get_prompt
from tinymem.schema import ChainLink, EntryFilter, generate_link_id, now_iso

if TYPE_CHECKING:
    from tinymem.store import MemoryStore


@dataclass
class ConsolidationResult:
    """Result of a consolidation cycle."""
    entries_processed: int = 0
    links_created: int = 0
    anchors_enriched: int = 0
    entries_promoted: int = 0
    links_pruned: int = 0
    novel_terms_reviewed: int = 0
    duration_seconds: float = 0.0


class ConsolidationCycle:
    """Orchestrates the full consolidation cycle.

    Steps:
    1. Structural dedup (no LLM)
    2. Anchor enrichment (LLM)
    3. Chain discovery (LLM)
    4. Raw-to-semantic promotion (LLM)
    5. Vocabulary harmonization (LLM)
    6. Decay and pruning (no LLM)
    """

    # Promotion thresholds
    PROMOTION_AGE_DAYS: int = 7
    PROMOTION_MIN_SALIENCE: int = 7
    PROMOTION_MIN_ACCESS_COUNT: int = 2

    def __init__(self, store: MemoryStore, llm_client: LLMClient) -> None:
        self.store = store
        self.llm = llm_client
        self.result = ConsolidationResult()

    def run(
        self,
        *,
        scope: str | None = None,
        max_entries: int = 50,
        max_links: int = 100,
    ) -> ConsolidationResult:
        """Run the full consolidation cycle."""
        start = time.monotonic()
        self.result = ConsolidationResult()

        try:
            self._step1_structural_dedup(scope, max_entries)
            self._step2_anchor_enrichment(scope, max_entries)
            self._step3_chain_discovery(scope, max_entries)
            self._step4_raw_to_semantic(scope, max_entries)
            self._step5_vocabulary_harmonization()
            self._step6_decay_and_pruning()
        except Exception:
            # On failure, revert any "consolidating" entries back to "raw"
            self._revert_consolidating()
            raise

        self.result.duration_seconds = time.monotonic() - start
        return self.result

    def _step1_structural_dedup(self, scope: str | None, max_entries: int) -> None:
        """Find and merge duplicate entries (no LLM)."""
        filter_kwargs: dict = {"status": "active"}
        if scope:
            filter_kwargs["scope"] = [scope]

        entries = list(self.store.backend.find_entries(EntryFilter(**filter_kwargs)))

        # Group by content_hash
        hash_groups: dict[str, list] = {}
        for entry in entries[:max_entries]:
            if entry.content_hash:
                hash_groups.setdefault(entry.content_hash, []).append(entry)

        # Merge duplicates: keep highest-salience, archive others
        for content_hash, group in hash_groups.items():
            if len(group) < 2:
                continue

            # Sort by salience descending
            group.sort(key=lambda e: e.anchor.get("salience", 0), reverse=True)
            keeper = group[0]

            for dup in group[1:]:
                # Archive the duplicate
                self.store.backend.update_entry(dup.id, {"status": "archived"})
                self.result.entries_processed += 1

    def _step2_anchor_enrichment(self, scope: str | None, max_entries: int) -> None:
        """Enrich sparse anchors using LLM."""
        # Find entries needing enrichment
        filter_kwargs: dict = {"status": "active"}
        if scope:
            filter_kwargs["scope"] = [scope]

        all_entries = list(self.store.backend.find_entries(EntryFilter(**filter_kwargs)))

        # Filter to entries with sparse anchors (missing topic, activity, or domain)
        sparse_entries = []
        for entry in all_entries[:max_entries]:
            anchor = entry.anchor
            is_sparse = (
                not anchor.get("topic") or
                not anchor.get("domain") or
                not anchor.get("activity")
            )
            if is_sparse:
                sparse_entries.append(entry)

        if not sparse_entries:
            return

        # Process in batches of 20
        batch_size = 20
        for i in range(0, len(sparse_entries), batch_size):
            batch = sparse_entries[i:i + batch_size]
            self._enrich_batch(batch)

    def _enrich_batch(self, entries: list) -> None:
        """Enrich a batch of entries via LLM."""
        prompt_template = get_prompt("anchor_enrichment")

        # Build entries JSON for prompt
        entries_json = json.dumps([
            {
                "id": e.id,
                "content_summary": e.content_summary,
                "tags": e.tags,
                "scope": e.scope,
                "anchor": e.anchor,
            }
            for e in entries
        ], indent=2)

        prompt = prompt_template.format(entries=entries_json)

        try:
            response = self.llm.complete(prompt, system="You are a memory consolidation engine. Respond only with valid JSON.")
            parsed = self._parse_json_response(response)

            if parsed and "enriched_anchors" in parsed:
                for update in parsed["enriched_anchors"]:
                    entry_id = update.get("entry_id")
                    anchor_updates = update.get("anchor_updates", {})

                    if entry_id == "all":
                        # Apply to all entries in batch
                        for e in entries:
                            self._apply_anchor_update(e, anchor_updates)
                    elif entry_id:
                        # Apply to specific entry
                        entry = self.store.backend.get_entry(entry_id)
                        if entry:
                            self._apply_anchor_update(entry, anchor_updates)
        except (json.JSONDecodeError, Exception):
            # Log but don't fail the whole cycle
            pass

    def _apply_anchor_update(self, entry, anchor_updates: dict) -> None:
        """Apply anchor updates to an entry."""
        current_anchor = dict(entry.anchor)
        updated = False

        for dim, value in anchor_updates.items():
            if dim == "context_cues":
                # Ensure TRD format: [{"key": "k", "value": "v"}]
                if isinstance(value, list):
                    normalized = []
                    for cue in value:
                        if isinstance(cue, dict):
                            if "key" in cue and "value" in cue:
                                normalized.append(cue)
                            else:
                                # Convert legacy format
                                for k, v in cue.items():
                                    normalized.append({"key": k, "value": v})
                        else:
                            continue
                    current_anchor["context_cues"] = normalized
                    updated = True
            elif value and not current_anchor.get(dim):
                current_anchor[dim] = value
                updated = True

        if updated:
            self.store.backend.update_entry(entry.id, {"anchor": current_anchor})
            self.result.anchors_enriched += 1
            self.result.entries_processed += 1

    def _step3_chain_discovery(self, scope: str | None, max_entries: int) -> None:
        """Discover new chain links via LLM."""
        filter_kwargs: dict = {"status": "active"}
        if scope:
            filter_kwargs["scope"] = [scope]

        all_entries = list(self.store.backend.find_entries(EntryFilter(**filter_kwargs)))

        # Focus on entries with few or no links
        adjacency = self.store.adjacency_index
        unlinked = []
        for entry in all_entries[:max_entries]:
            neighbors = list(adjacency.neighbors(entry.id))
            if len(neighbors) <= 1:
                unlinked.append(entry)

        if not unlinked:
            return

        # Process in batches of 20
        batch_size = 20
        for i in range(0, len(unlinked), batch_size):
            batch = unlinked[i:i + batch_size]
            self._discover_links_batch(batch)

    def _discover_links_batch(self, entries: list) -> None:
        """Discover links within a batch via LLM."""
        prompt_template = get_prompt("chain_discovery")

        entries_json = json.dumps([
            {"id": e.id, "summary": e.content_summary, "tags": e.tags, "scope": e.scope}
            for e in entries
        ], indent=2)

        # Get existing links within this batch
        entry_ids = {e.id for e in entries}
        existing_links = []
        for link in self.store.backend.iter_links():
            if link.source_id in entry_ids and link.target_id in entry_ids:
                existing_links.append({
                    "source": link.source_id,
                    "target": link.target_id,
                    "strength": link.strength,
                })

        existing_json = json.dumps(existing_links, indent=2)
        prompt = prompt_template.format(entries=entries_json, existing_links=existing_json)

        try:
            response = self.llm.complete(prompt, system="You are a memory graph builder. Respond only with valid JSON.")
            parsed = self._parse_json_response(response)

            if parsed and "proposed_links" in parsed:
                for link_proposal in parsed["proposed_links"]:
                    source_id = link_proposal.get("source_id")
                    target_id = link_proposal.get("target_id")
                    strength = link_proposal.get("strength", 0.5)

                    if not source_id or not target_id:
                        continue

                    # Verify both entries exist
                    if not self.store.backend.get_entry(source_id) or not self.store.backend.get_entry(target_id):
                        continue

                    # Check if link already exists
                    existing = self.store.backend.find_links(source_id=source_id, target_id=target_id)
                    existing += self.store.backend.find_links(source_id=target_id, target_id=source_id)
                    if existing:
                        continue

                    link = ChainLink(
                        link_id=generate_link_id(),
                        source_id=source_id,
                        target_id=target_id,
                        directed=link_proposal.get("directed", False),
                        note=link_proposal.get("note"),
                        strength=max(0.1, min(0.9, strength)),
                        created_at=now_iso(),
                        created_by="consolidation",
                    )
                    self.store.backend.insert_link(link)
                    self.result.links_created += 1
        except (json.JSONDecodeError, Exception):
            pass

    def _step4_raw_to_semantic(self, scope: str | None, max_entries: int) -> None:
        """Promote episodic entries to semantic via LLM."""
        from datetime import datetime, timezone, timedelta

        filter_kwargs: dict = {"status": "active", "memory_class": "episodic"}
        if scope:
            filter_kwargs["scope"] = [scope]

        entries = list(self.store.backend.find_entries(EntryFilter(**filter_kwargs)))

        # Filter by age, salience, and access count
        cutoff = datetime.now(timezone.utc) - timedelta(days=self.PROMOTION_AGE_DAYS)
        candidates = []
        for entry in entries[:max_entries]:
            try:
                created = datetime.fromisoformat(entry.created_at.replace("Z", "+00:00"))
                if created > cutoff:
                    continue
            except (ValueError, TypeError):
                continue

            salience = entry.anchor.get("salience", 0)
            if salience < self.PROMOTION_MIN_SALIENCE:
                continue

            if entry.access_count < self.PROMOTION_MIN_ACCESS_COUNT:
                continue

            candidates.append(entry)

        if not candidates:
            return

        # Process in batches of 20
        batch_size = 20
        for i in range(0, len(candidates), batch_size):
            batch = candidates[i:i + batch_size]
            self._synthesize_batch(batch)

    def _synthesize_batch(self, entries: list) -> None:
        """Synthesize episodic entries into semantic entries via LLM."""
        prompt_template = get_prompt("semantic_synthesis")

        entries_json = json.dumps([
            {
                "id": e.id,
                "summary": e.content_summary,
                "tags": e.tags,
                "scope": e.scope,
                "anchor": e.anchor,
                "access_count": e.access_count,
            }
            for e in entries
        ], indent=2)

        prompt = prompt_template.format(entries=entries_json)

        try:
            response = self.llm.complete(prompt, system="You are a memory synthesizer. Respond only with valid JSON.")
            parsed = self._parse_json_response(response)

            if parsed and "synthesized" in parsed:
                for synth in parsed["synthesized"]:
                    source_ids = synth.get("source_ids", [])
                    if not source_ids:
                        continue

                    # Create semantic entry
                    from tinymem.schema import MemoryEntry, ChainRefs, generate_entry_id
                    now = now_iso()

                    semantic_entry = MemoryEntry(
                        id=generate_entry_id(),
                        scope=list(set(
                            s for sid in source_ids
                            for e in entries if e.id == sid
                            for s in e.scope
                        )),
                        memory_class="semantic",
                        consolidation_status="processed",
                        content_summary=synth.get("summary", ""),
                        content_full={"source_summaries": [
                            e.content_summary for e in entries if e.id in source_ids
                        ]},
                        tags=list(set(
                            t for sid in source_ids
                            for e in entries if e.id == sid
                            for t in e.tags
                        )),
                        anchor=synth.get("anchor", {}),
                        chain_refs=ChainRefs(inbound=[], outbound=[]),
                        created_at=now,
                        updated_at=now,
                        last_accessed_at=now,
                        source_entry_ids=source_ids,
                    )

                    # Override salience if provided
                    if "salience" in synth:
                        semantic_entry.anchor["salience"] = synth["salience"]

                    # Insert the semantic entry
                    new_id = self.store.backend.insert_entry(semantic_entry)

                    # Archive source entries and link to semantic
                    for source_id in source_ids:
                        self.store.backend.update_entry(source_id, {"status": "archived"})
                        link = ChainLink(
                            link_id=generate_link_id(),
                            source_id=source_id,
                            target_id=new_id,
                            directed=True,
                            note="promoted to semantic",
                            strength=0.8,
                            created_at=now,
                            created_by="consolidation",
                        )
                        self.store.backend.insert_link(link)
                        self.result.links_created += 1

                    self.result.entries_promoted += 1
                    self.result.entries_processed += len(source_ids)
        except (json.JSONDecodeError, Exception):
            pass

    def _step5_vocabulary_harmonization(self) -> None:
        """Review and harmonize novel vocabulary terms via LLM."""
        novel = self.store.vocabulary.get_novel_terms()
        if not novel:
            return

        # Count term occurrences from entries
        # Vocabulary.get_novel_terms() returns dict[str, set[str]]
        # We need to convert to dict[str, dict[str, int]] with counts
        term_counts: dict[str, dict[str, int]] = {}
        all_entries = list(self.store.backend.find_entries(EntryFilter(status="active")))

        for dim, term_set in novel.items():
            term_counts[dim] = {}
            for term in term_set:
                # Count occurrences across all entries
                count = 0
                for entry in all_entries:
                    # Check if term appears in anchor
                    if dim == "topic" and isinstance(entry.anchor.get("topic"), list):
                        if term in entry.anchor["topic"]:
                            count += 1
                    elif dim in entry.anchor and entry.anchor[dim] == term:
                        count += 1
                term_counts[dim][term] = count

        # Filter to terms appearing 3+ times
        frequent_novel = {}
        for dim, terms in term_counts.items():
            frequent = {t: c for t, c in terms.items() if c >= 3}
            if frequent:
                frequent_novel[dim] = frequent

        if not frequent_novel:
            self.result.novel_terms_reviewed = sum(
                len(terms) for terms in novel.values()
            )
            return

        prompt_template = get_prompt("vocabulary_harmonization")
        novel_json = json.dumps(frequent_novel, indent=2)
        prompt = prompt_template.format(novel_terms=novel_json)

        try:
            response = self.llm.complete(prompt, system="You are a vocabulary harmonizer. Respond only with valid JSON.")
            parsed = self._parse_json_response(response)

            if parsed and "promotions" in parsed:
                # Record promotions but don't auto-apply — store for user review
                # (The consolidation result includes this info)
                for promo in parsed["promotions"]:
                    self.result.novel_terms_reviewed += 1
                    # TODO: Store promotions in metadata for user approval
        except (json.JSONDecodeError, Exception):
            pass

    def _step6_decay_and_pruning(self) -> None:
        """Apply strength decay and prune weak links (no LLM)."""
        all_links = list(self.store.backend.iter_links())

        # Apply decay
        decayed = decay_strengths(all_links, factor=0.95)

        # Prune links below threshold
        surviving = prune_weak_links(decayed, min_strength=0.1)
        surviving_ids = set()
        for link in surviving:
            link_id = link.link_id if hasattr(link, 'link_id') else link['link_id']
            surviving_ids.add(link_id)

        # Delete pruned links
        pruned_count = 0
        for original in all_links:
            original_id = original.link_id if hasattr(original, 'link_id') else original['link_id']
            if original_id not in surviving_ids:
                self.store.backend.delete_link(original_id)
                pruned_count += 1

        self.result.links_pruned = pruned_count

        # Update strengths for surviving links
        for link in surviving:
            link_id = link.link_id if hasattr(link, 'link_id') else link['link_id']
            new_strength = link.strength if hasattr(link, 'strength') else link['strength']
            self.store.backend.update_link(link_id, {"strength": new_strength})

    def _revert_consolidating(self) -> None:
        """Revert any entries stuck in 'consolidating' status back to 'raw'."""
        consolidating = self.store.backend.find_entries(
            EntryFilter(status="consolidating")
        )
        for entry in consolidating:
            self.store.backend.update_entry(entry.id, {
                "consolidation_status": "raw",
                "status": "active",
            })

    def _parse_json_response(self, response: str) -> dict | None:
        """Parse JSON from LLM response, handling markdown code fences."""
        # Try direct parse
        try:
            return json.loads(response)
        except json.JSONDecodeError:
            pass

        # Try extracting from markdown code fences
        import re
        json_match = re.search(r'```(?:json)?\s*\n?(.*?)\n?```', response, re.DOTALL)
        if json_match:
            try:
                return json.loads(json_match.group(1))
            except json.JSONDecodeError:
                pass

        return None
