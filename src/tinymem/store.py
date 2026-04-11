"""TinyMem MemoryStore - main API for the memory subsystem.

This module provides the MemoryStore class that wires together storage, anchor scoring,
and chain traversal into the three-stage retrieval pipeline.
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Iterator

from tinymem.anchor import (
    StructuralSimilarity,
    Vocabulary,
    SynonymMap,
    auto_populate,
)
from tinymem.anchor.scoring import SimilarityProvider
from tinymem.chain import AdjacencyIndex, NeighborInfo, spread
from tinymem.schema import (
    Anchor,
    ChainLink,
    ChainRefs,
    EntryFilter,
    MemoryEntry,
    generate_entry_id,
    generate_link_id,
    now_iso,
)
from tinymem.backends.protocol import StorageBackend
from tinymem.backends.tinydb_backend import TinyDBBackend
from tinymem.consolidation.llm_client import LLMClient, ConsolidationNotConfigured


@dataclass
class TinyMemConfig:
    """Configuration for MemoryStore."""

    entries_path: str = ".tinymem/memories.json"
    links_path: str = ".tinymem/chains.json"
    metadata_path: str = ".tinymem/metadata.json"
    lock_path: str = ".tinymem/tinymem.lock"
    dedup_window_minutes: int = 5
    default_top_k: int = 10
    default_max_hops: int = 2
    default_activation_decay: float = 0.5
    default_min_activation: float = 0.3
    # Ablation switches
    enable_anchor: bool = True
    enable_chain: bool = True

    # Auto-linking (Phase 3.a)
    enable_auto_link: bool = True
    link_threshold: float = 0.5
    max_links_per_insert: int = 10
    session_window_seconds: int = 300  # 5 minutes (expert review: wider default)
    same_session_strength: float = 0.4

    # Hebbian reinforcement (Phase 3.a)
    enable_hebbian: bool = True
    hebbian_top_k: int = 5
    hebbian_bump_amount: float = 0.1
    hebbian_new_strength: float = 0.2
    hebbian_cooldown_recalls: int = 5  # Expert review: cooldown to prevent feedback loops

    # Consolidation (Phase 3.b)
    llm_client: LLMClient | None = None
    consolidation_threshold: int = 20


@dataclass
class ScoredEntry:
    """A memory entry with its retrieval score."""

    entry: MemoryEntry
    score: float
    source: str  # "anchor" | "chain" | "direct"


@dataclass
class StoreStats:
    """Statistics about the memory store."""

    total_entries: int
    entries_by_class: dict[str, int]
    total_links: int
    avg_links_per_entry: float
    anchor_coverage: dict[str, float]  # dimension -> % populated
    scope_distribution: dict[str, int]


class MemoryStore:
    """Main API for TinyMem memory subsystem.

    Wires together storage, anchor scoring, and chain traversal
    into the three-stage retrieval pipeline.
    """

    def __init__(self, config: TinyMemConfig | None = None) -> None:
        """Initialize MemoryStore with backend, vocabulary, scoring, and adjacency index."""
        self.config = config or TinyMemConfig()

        # Initialize storage backend
        base_path = Path(self.config.entries_path).parent
        self._backend = TinyDBBackend(
            entries_path=self.config.entries_path,
            links_path=self.config.links_path,
            metadata_path=self.config.metadata_path,
            lock_path=self.config.lock_path,
            dedup_window_seconds=self.config.dedup_window_minutes * 60,
        )

        # Load vocabulary and synonym map
        self._vocabulary = Vocabulary.load()
        self._synonym_map = SynonymMap.load()

        # Create structural similarity scorer
        self._scorer = StructuralSimilarity(
            vocabulary=self._vocabulary,
            synonym_map=self._synonym_map,
        )

        # Adjacency index will be built lazily or on first access
        self._adjacency_index: AdjacencyIndex | None = None

        # Store LLM client for consolidation
        self._llm_client = self.config.llm_client

    def __enter__(self) -> MemoryStore:
        """Enter context manager, acquiring lock."""
        self._backend.__enter__()
        # Build adjacency index from existing links
        self._adjacency_index = AdjacencyIndex.build(self._backend.iter_links())
        return self

    def __exit__(self, *a) -> None:
        """Exit context manager, releasing lock."""
        self._backend.__exit__(*a)

    @property
    def backend(self) -> StorageBackend:
        """Get the storage backend."""
        return self._backend

    @property
    def vocabulary(self) -> Vocabulary:
        """Get the vocabulary."""
        return self._vocabulary

    @property
    def synonym_map(self) -> SynonymMap:
        """Get the synonym map."""
        return self._synonym_map

    @property
    def adjacency_index(self) -> AdjacencyIndex:
        """Get the adjacency index, building if needed."""
        if self._adjacency_index is None:
            self._adjacency_index = AdjacencyIndex.build(self._backend.iter_links())
        return self._adjacency_index

    # === Write Path ===

    def record_memory(
        self,
        scope: list[str],
        summary: str,
        content_full: dict | None = None,
        *,
        tags: list[str] | None = None,
        anchor: dict | None = None,
        memory_class: str = "episodic",
        salience: int | None = None,
    ) -> str:
        """Record a new memory entry.

        1. Auto-populate anchor from structural signals if not provided
        2. Build MemoryEntry with schema fields
        3. Insert via backend (dedup happens inside)
        4. Return entry_id
        """
        # Parse scope if it's a string
        if isinstance(scope, str):
            scope = [scope]

        # Auto-populate anchor if not provided
        populated_anchor, meta = auto_populate(
            anchor,
            scope=scope,
            tags=tags,
            vocabulary=self._vocabulary,
            synonym_map=self._synonym_map,
        )

        # Override salience if explicitly provided
        if salience is not None:
            populated_anchor["salience"] = salience

        # Override specific anchor fields if provided
        if anchor:
            for key, value in anchor.items():
                if value is not None:
                    if key == "topic" and isinstance(value, list):
                        populated_anchor["topic"] = value
                    elif value:  # non-None, non-empty values
                        populated_anchor[key] = value

        # Build content_full if not provided
        if content_full is None:
            content_full = {}

        # Create the memory entry
        now = now_iso()
        entry = MemoryEntry(
            id="",  # Will be generated by backend
            scope=scope,
            memory_class=memory_class,
            consolidation_status="raw",
            content_summary=summary,
            content_full=content_full,
            tags=tags or [],
            anchor=populated_anchor,
            chain_refs=ChainRefs(inbound=[], outbound=[]),
            created_at=now,
            updated_at=now,
            last_accessed_at=now,
        )

        # Insert via backend (dedup happens inside)
        entry_id = self._backend.insert_entry(entry)

        # Auto-link: find candidate entries and create links
        if self.config.enable_auto_link:
            self._auto_link_entry(entry_id, populated_anchor, scope, tags)

        return entry_id

    def _auto_link_entry(
        self,
        entry_id: str,
        anchor: dict,
        scope: list[str],
        tags: list[str] | None,
    ) -> None:
        """Auto-link a new entry to similar existing entries."""
        from datetime import datetime, timezone, timedelta

        # 1. Get candidates: all active entries in overlapping scope
        candidates = self._backend.find_entries(EntryFilter(status="active"))

        # 2. Exclude self
        candidates = [e for e in candidates if e.id != entry_id]

        if not candidates:
            return

        # 3. HYBRID candidate selection (expert review feedback):
        #    Score ALL candidates by anchor similarity, then take top-20 by score
        #    This catches both recent and semantically similar entries
        scored_candidates: list[tuple[float, MemoryEntry]] = []
        for candidate in candidates:
            score = self._scorer.score(anchor, candidate.anchor)
            scored_candidates.append((score, candidate))

        scored_candidates.sort(key=lambda x: -x[0])
        top_candidates = scored_candidates[:20]

        # 4. Create links for candidates above threshold
        links_created = 0
        now = now_iso()

        for sim_score, candidate in top_candidates:
            if links_created >= self.config.max_links_per_insert:
                break

            if sim_score >= self.config.link_threshold:
                # Check if link already exists (in either direction)
                existing = self._backend.find_links(source_id=entry_id, target_id=candidate.id)
                existing += self._backend.find_links(source_id=candidate.id, target_id=entry_id)
                if existing:
                    continue

                link = ChainLink(
                    link_id="",
                    source_id=entry_id,
                    target_id=candidate.id,
                    directed=True,
                    note=None,
                    strength=sim_score,
                    created_at=now,
                    created_by="auto",
                )
                self._backend.insert_link(link)
                links_created += 1

                # [D4] Update chain_refs on both entries
                self._update_chain_refs(entry_id, candidate.id, link.link_id)
                self._update_chain_refs(candidate.id, entry_id, link.link_id)

        # 5. Same-session detection: link to entries within session window
        if links_created < self.config.max_links_per_insert:
            now_dt = datetime.now(timezone.utc)

            for sim_score, candidate in top_candidates:
                if links_created >= self.config.max_links_per_insert:
                    break

                # Check if within session window
                try:
                    candidate_dt = datetime.fromisoformat(candidate.created_at.replace("Z", "+00:00"))
                    if abs((now_dt - candidate_dt).total_seconds()) < self.config.session_window_seconds:
                        # Check if link already exists
                        existing = self._backend.find_links(source_id=entry_id, target_id=candidate.id)
                        existing += self._backend.find_links(source_id=candidate.id, target_id=entry_id)
                        if existing:
                            continue

                        link = ChainLink(
                            link_id="",
                            source_id=entry_id,
                            target_id=candidate.id,
                            directed=False,  # Undirected for session links
                            note="same-session",
                            strength=self.config.same_session_strength,
                            created_at=now,
                            created_by="auto",
                        )
                        self._backend.insert_link(link)
                        links_created += 1

                        self._update_chain_refs(entry_id, candidate.id, link.link_id)
                        self._update_chain_refs(candidate.id, entry_id, link.link_id)
                except (ValueError, TypeError):
                    continue

        # 6. Invalidate adjacency index
        self._adjacency_index = None

    def _update_chain_refs(
        self,
        entry_id: str,
        other_id: str,
        link_id: str,
    ) -> None:
        """Update chain_refs on an entry to include a new link."""
        entry = self._backend.get_entry(entry_id)
        if entry is None:
            return

        refs = entry.chain_refs
        if not isinstance(refs, dict):
            refs = {"inbound": [], "outbound": []}

        outbound = list(refs.get("outbound", []))
        if link_id not in outbound:
            outbound.append(link_id)

        self._backend.update_entry(entry_id, {
            "chain_refs": {"inbound": refs.get("inbound", []), "outbound": outbound}
        })

    def _hebbian_reinforce(self, results: list[ScoredEntry]) -> None:
        """Hebbian reinforcement: strengthen or create links between co-retrieved entries."""
        from itertools import combinations

        now = now_iso()
        new_links_created = False

        for a, b in combinations(results, 2):
            a_id = a.entry.id
            b_id = b.entry.id

            # Check existing link in either direction
            links_ab = self._backend.find_links(source_id=a_id, target_id=b_id)
            links_ba = self._backend.find_links(source_id=b_id, target_id=a_id)
            existing = links_ab + links_ba

            if existing:
                # Bump strength on existing link
                link = existing[0]
                new_strength = min(1.0, link.strength + self.config.hebbian_bump_amount)
                self._backend.update_link(link.link_id, {"strength": new_strength})
            else:
                # Create new undirected link
                link = ChainLink(
                    link_id="",
                    source_id=a_id,
                    target_id=b_id,
                    directed=False,
                    note="co-retrieval",
                    strength=self.config.hebbian_new_strength,
                    created_at=now,
                    created_by="co-retrieval",
                )
                self._backend.insert_link(link)
                new_links_created = True

                # Update chain_refs
                self._update_chain_refs(a_id, b_id, link.link_id)
                self._update_chain_refs(b_id, a_id, link.link_id)

        if new_links_created:
            self._adjacency_index = None

    # === Read Path (3-stage pipeline) ===

    def recall_memory(
        self,
        query_anchor: dict,
        *,
        max_hops: int | None = None,
        k: int | None = None,
    ) -> list[ScoredEntry]:
        """Three-stage retrieval pipeline.

        Stage 1 (Anchor filter): Find candidates via EntryFilter + score with StructuralSimilarity
        Stage 2 (Chain traversal): Spread activation from top-scored seeds
        Stage 3 (Context assembly): Combine scores, sort, return top-k

        Ablation: If enable_chain=False, skip Stage 2.
                  If enable_anchor=False, skip Stage 1 scoring (use raw filter only).
        """
        max_hops = max_hops if max_hops is not None else self.config.default_max_hops
        k = k if k is not None else self.config.default_top_k

        # Stage 1: Anchor filter + scoring
        anchor_scores: dict[str, float] = {}
        if self.config.enable_anchor:
            anchor_scores = self._stage1_anchor_filter(query_anchor)
        else:
            # Without anchor scoring, just get all active entries
            filter = EntryFilter(status="active")
            for entry in self._backend.find_entries(filter):
                anchor_scores[entry.id] = 1.0  # Uniform score

        if not anchor_scores:
            return []

        # Stage 2: Chain traversal
        chain_activations: dict[str, float] = {}
        if self.config.enable_chain and max_hops > 0:
            # Get top seeds (entries with highest anchor scores)
            seeds = sorted(anchor_scores.items(), key=lambda x: -x[1])[:10]
            seed_ids = [sid for sid, _ in seeds]
            chain_activations = self._stage2_chain_traversal(
                seed_ids,
                max_hops=max_hops,
            )

        # Stage 3: Context assembly
        results = self._stage3_assemble(anchor_scores, chain_activations, k)

        # Hebbian reinforcement: strengthen/create links between co-retrieved entries
        if self.config.enable_hebbian and len(results) >= 2:
            self._hebbian_reinforce(results[:self.config.hebbian_top_k])

        # Bump access counts for returned entries
        for scored in results:
            self._backend.bump_access(scored.entry.id)

        return results

    def _stage1_anchor_filter(
        self,
        query_anchor: dict,
    ) -> dict[str, float]:
        """Filter and score candidates by anchor similarity.

        Returns:
            Dictionary mapping entry_id to anchor similarity score.
        """
        # Build EntryFilter - get all active entries for scoring
        # Don't filter by topic/domain/etc here - scoring handles that
        filter = EntryFilter(status="active")

        # Get all active entries from backend
        candidates = self._backend.find_entries(filter)

        # Score each candidate
        scores: dict[str, float] = {}
        for entry in candidates:
            score = self._scorer.score(query_anchor, entry.anchor)
            if score > 0:
                scores[entry.id] = score

        return scores

    def _stage2_chain_traversal(
        self,
        seed_ids: list[str],
        *,
        max_hops: int | None = None,
    ) -> dict[str, float]:
        """Spread activation from seed entries.

        Returns:
            Dictionary mapping entry_id to activation level.
        """
        if not seed_ids:
            return {}

        max_hops = max_hops if max_hops is not None else self.config.default_max_hops

        return spread(
            self.adjacency_index,
            seed_ids,
            max_hops=max_hops,
            activation_decay=self.config.default_activation_decay,
            min_activation=self.config.default_min_activation,
        )

    def _stage3_assemble(
        self,
        anchor_scores: dict[str, float],
        chain_activations: dict[str, float],
        k: int,
    ) -> list[ScoredEntry]:
        """Combine anchor and chain scores, sort, return top-k.

        Returns:
            List of ScoredEntry objects sorted by combined score.
        """
        # Combine scores
        combined: dict[str, tuple[float, str]] = {}

        # Weight for chain activation (configurable)
        chain_weight = 0.5

        # Add anchor scores
        for entry_id, anchor_score in anchor_scores.items():
            combined[entry_id] = (anchor_score, "anchor")

        # Add chain activations (blend with existing anchor scores)
        for entry_id, chain_activation in chain_activations.items():
            if entry_id in combined:
                # Combine: anchor_score + chain_weight * chain_activation
                existing_score, existing_source = combined[entry_id]
                new_score = existing_score + chain_weight * chain_activation
                combined[entry_id] = (new_score, "anchor+chain" if existing_source == "anchor" else existing_source)
            else:
                # Chain-only entry
                combined[entry_id] = (chain_activation * chain_weight, "chain")

        # Sort by score descending
        sorted_ids = sorted(combined.keys(), key=lambda x: -combined[x][0])

        # Get top-k entries
        results: list[ScoredEntry] = []
        for entry_id in sorted_ids[:k]:
            entry = self._backend.get_entry(entry_id)
            if entry:
                score, source = combined[entry_id]
                results.append(ScoredEntry(entry=entry, score=score, source=source))

        return results

    def search_memory(
        self,
        filter: EntryFilter,
        *,
        k: int = 20,
    ) -> list[MemoryEntry]:
        """Direct structural search. No scoring, no chain traversal."""
        results = self._backend.find_entries(filter)
        return results[:k]

    def get_entry(self, entry_id: str) -> MemoryEntry | None:
        """Get a single entry by ID."""
        return self._backend.get_entry(entry_id)

    def get_chain_neighborhood(
        self,
        entry_id: str,
        *,
        depth: int = 2,
    ) -> dict:
        """Get a memory and its chain neighbors up to given depth.

        Returns:
            Dictionary with "entry" and "neighbors" keys.
        """
        entry = self._backend.get_entry(entry_id)
        if not entry:
            return {"entry": None, "neighbors": []}

        # Get neighbors via chain traversal
        neighbor_ids = [entry_id]
        activation = spread(
            self.adjacency_index,
            [entry_id],
            max_hops=depth,
            activation_decay=self.config.default_activation_decay,
            min_activation=0.0,  # Get all within depth
        )

        # Build neighbor list (excluding the entry itself)
        neighbors: list[ScoredEntry] = []
        for neighbor_id, act_level in activation.items():
            if neighbor_id != entry_id:
                neighbor_entry = self._backend.get_entry(neighbor_id)
                if neighbor_entry:
                    neighbors.append(
                        ScoredEntry(
                            entry=neighbor_entry,
                            score=act_level,
                            source="chain",
                        )
                    )

        # Sort by score descending
        neighbors.sort(key=lambda x: -x.score)

        return {"entry": entry, "neighbors": neighbors}

    # === Consolidation ===

    def consolidate(self, *, scope: str | None = None, max_entries: int = 50) -> dict:
        """Run the consolidation cycle (sleep).

        Requires an LLM client to be configured. See ADR 0002.
        """
        if self._llm_client is None:
            raise ConsolidationNotConfigured(
                "Consolidation requires an LLM client. "
                "Set TinyMemConfig.llm_client before calling consolidate()."
            )
        from tinymem.consolidation.cycle import ConsolidationCycle
        cycle = ConsolidationCycle(self, self._llm_client)
        result = cycle.run(scope=scope, max_entries=max_entries)
        return asdict(result)

    # === Stats ===

    def stats(self) -> StoreStats:
        """Compute and return store statistics."""
        # Get all entries
        all_entries = list(self._backend.iter_entries())
        total_entries = len(all_entries)

        # Entries by class
        entries_by_class: dict[str, int] = {}
        for entry in all_entries:
            entries_by_class[entry.memory_class] = entries_by_class.get(entry.memory_class, 0) + 1

        # Total links
        total_links = self.adjacency_index.link_count()

        # Average links per entry
        linked_entries = len(self.adjacency_index.all_node_ids())
        avg_links_per_entry = total_links / total_entries if total_entries > 0 else 0.0

        # Anchor coverage
        anchor_coverage: dict[str, float] = {}
        if total_entries > 0:
            dimensions = ["topic", "domain", "activity", "sentiment", "outcome", "temporal", "context_cues"]
            for dim in dimensions:
                count = sum(1 for e in all_entries if e.anchor.get(dim))
                anchor_coverage[dim] = count / total_entries

        # Scope distribution
        scope_distribution: dict[str, int] = {}
        for entry in all_entries:
            for s in entry.scope:
                scope_distribution[s] = scope_distribution.get(s, 0) + 1

        return StoreStats(
            total_entries=total_entries,
            entries_by_class=entries_by_class,
            total_links=total_links,
            avg_links_per_entry=avg_links_per_entry,
            anchor_coverage=anchor_coverage,
            scope_distribution=scope_distribution,
        )

    # === Serialization helpers ===

    def recall_to_toon(
        self,
        query_anchor: dict,
        *,
        max_hops: int | None = None,
        k: int | None = None,
        include_score: bool = True,
        include_source: bool = True,
    ) -> str:
        """Recall memories and return results in TOON format.

        Convenience method combining recall_memory() + scored_entries_to_toon().
        Ideal for LLM context injection.

        Raises:
            TOONNotAvailable: If toon-format is not installed.
        """
        from tinymem.serialization.toon_serializer import scored_entries_to_toon
        results = self.recall_memory(query_anchor, max_hops=max_hops, k=k)
        return scored_entries_to_toon(
            results, include_score=include_score, include_source=include_source
        )

    def estimate_savings(
        self,
        query_anchor: dict,
        *,
        max_hops: int | None = None,
        k: int | None = None,
    ) -> dict[str, float]:
        """Estimate token savings of TOON vs JSON for a recall result.

        Useful for measuring Claim 3 (≥30% token savings).
        Falls back to character-count heuristic if tiktoken is unavailable.
        """
        from tinymem.serialization.toon_serializer import (
            estimate_token_savings,
            scored_entries_to_toon,
            entry_to_dict,
        )
        results = self.recall_memory(query_anchor, max_hops=max_hops, k=k)
        if not results:
            return {"json_chars": 0, "toon_chars": 0, "char_savings_percent": 0.0}
        data = []
        for se in results:
            d = entry_to_dict(se.entry)
            d["_score"] = round(se.score, 4)
            d["_source"] = se.source
            data.append(d)
        return estimate_token_savings(data)
