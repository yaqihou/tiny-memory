---
name: "Phase 2 — MemoryStore integration"
description: "Wire together Phase 1.a storage, 1.b anchor scoring, and 1.c chain traversal into a working MemoryStore that implements record/recall/search/consolidate. Integration point for all Phase 1 parallel tracks."
id: 20260408-0001-phase-2-memorystore-integration
version: 1
status: draft
tags: [workspace, phase-2, integration, memorystore]
context_dependencies:
  - workspace/2026-04-08-init-implementation/phase-1.a-storage-backend.md
  - workspace/2026-04-08-init-implementation/phase-1.b-anchor-vocabulary.md
  - workspace/2026-04-08-init-implementation/phase-1.c-chain-graph.md
last_updated: 2026-04-09T00:00:00Z
---

# Phase 2 — MemoryStore Integration

**Goal**: Wire together the Phase 1 modules (storage, anchor scoring, chain traversal) into a working `MemoryStore` that implements the public API the LLM will call.

**Parallelizable**: No. This is the integration point where the parallel tracks merge.

**Prerequisites**: Phase 1.a, 1.b, 1.c all merged. (1.d's CLI skeleton is useful but not blocking.)

**Branch**: `phase-2-memorystore`

## Deliverables

1. **`src/tinymem/store.py`** — `MemoryStore` class.
   - Holds: `StorageBackend`, `Vocabulary`, `SynonymMap`, `SimilarityProvider`, `AdjacencyIndex`, config.
   - Adjacency index is rebuilt on `__init__` from `backend.iter_links()` — documented as ~1-5 ms for 10K links (TRD §3.6).
   - Public methods:
     - `record_memory(scope, summary, content_full, *, tags=None, anchor=None, memory_class="episodic") -> str`
     - `recall_memory(query_anchor, *, max_hops=2, k=10) -> list[ScoredEntry]`
     - `search_memory(filter, *, k=20) -> list[MemoryEntry]`
     - `get_chain_neighborhood(entry_id, *, depth=2) -> Subgraph`
     - `consolidate(*, scope=None, max_entries=50) -> ConsolidationStats` *(stub in Phase 2, real implementation in Phase 3.b)*
     - `stats() -> StoreStats`

2. **Integrated retrieval pipeline** (TRD §2.3):
   - **Stage 1 (anchor filter)**: `backend.find_entries(...)` → candidate set.
   - **Stage 2 (spreading activation)**: seed = top-K by anchor score; traverse adjacency index.
   - **Stage 3 (context assembly)**: simple top-K by combined score for Phase 2; token budgeting deferred (D3) to a later phase.
   - Each stage is a method on `MemoryStore` and can be disabled via config for ablation studies.

3. **Write path** with the Phase 1.a dedup check and the Phase 1.b auto-populate fall-back:
   ```python
   def record_memory(self, scope, summary, content_full, *, tags=None, anchor=None, memory_class="episodic") -> str:
       anchor = auto_populate(anchor, scope=scope, tags=tags, tool_calls=None)
       entry = self._build_entry(...)
       entry_id = self.backend.insert_entry(entry)  # dedup happens inside backend
       self._bump_write_counter()
       return entry_id
   ```

4. **Access-count batching** (D2): `MemoryStore` collects the IDs of returned entries per `recall_memory()` call and flushes a single bump through `backend.bump_access()` at the end.

5. **`tests/integration/test_memorystore_end_to_end.py`** — run the four TRD §5 scenarios through the real `MemoryStore` and assert the top-ranked result.

6. **Ablation harness**: `MemoryStore(config={"enable_anchor": True, "enable_chain": False})` for the Phase 4 benchmarks.

## Open decisions owned by this phase

- D3 (token budget strategy): minimal version — sort by combined score and return top-K. Real token-aware budgeting is a follow-up.
- LLM-powered anchor inference at write time: *out of scope*. Phase 3.b owns LLM integration.

## Non-goals

- No auto-linking on write — Phase 3.a adds that.
- No real consolidation — Phase 3.b. `consolidate()` in Phase 2 is a no-op that returns empty stats.
- No server mode — Phase 5+.

## Exit criteria

- All TRD §5 scenarios pass end-to-end with a populated fixture store
- Ablation switches work: anchor-only vs anchor+chain vs tags-only produce distinguishable result orderings
- 1K-entry fixture store: `recall_memory()` completes in < 200 ms (TRD §4.2 target)
- `tinymem` CLI commands from Phase 1.d are now wired to real implementations (no more NotImplementedError)
