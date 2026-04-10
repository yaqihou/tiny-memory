"""TinyMem MemoryStore - main API for the memory subsystem.

This module provides the MemoryStore class that wires together storage, anchor scoring,
and chain traversal into the three-stage retrieval pipeline.
"""

from __future__ import annotations

from dataclasses import dataclass, field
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

        return entry_id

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

    # === Consolidation stub ===

    def consolidate(self, *, scope: str | None = None, max_entries: int = 50) -> dict:
        """Stub for Phase 3.b. Returns empty stats."""
        return {"entries_processed": 0, "links_created": 0, "anchors_enriched": 0}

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
