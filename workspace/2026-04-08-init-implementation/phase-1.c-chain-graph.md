---
name: "Phase 1.c — Chain graph & spreading activation"
description: "Pure graph module: AdjacencyIndex, spreading-activation traversal, and link helper functions. Operates on plain ChainLink dataclasses, no storage dependency."
id: 20260408-0001-phase-1c-chain-graph
version: 1
status: draft
tags: [workspace, phase-1, phase-1.c, chain, graph, spreading-activation]
context_dependencies:
  - dev-refs/04-anchor-chain-innovation.md
last_updated: 2026-04-09T00:00:00Z
---

# Phase 1.c — Chain Graph & Spreading Activation

**Goal**: Pure graph module for chain links and spreading activation. Operates over plain `ChainLink` dataclasses, no storage dependency.

**Parallelizable with**: 1.a (storage), 1.b (anchor), 1.d (CLI/skill).

**Branch**: `phase-1.c-chain`

## Deliverables

1. **`src/tinymem/chain/adjacency.py`** — `AdjacencyIndex` class.
   - Built from an iterable of `ChainLink` objects.
   - In-memory dict: `{memory_id: [(neighbor_id, link_id, strength, directed), ...]}`.
   - Separate lookup for inbound edges on directed links.
   - Undirected links appear in both directions.
   - O(1) neighbor lookup, O(N) build.
   - Stable with duplicate-link inputs (last write wins or raises — choose one, document).

2. **`src/tinymem/chain/activation.py`** — spreading activation traversal.
   - `spread(adjacency, seed_ids, *, max_hops=2, activation_decay=0.5, min_activation=0.3) -> dict[str, float]`
   - Implements TRD §2.2 algorithm faithfully (BFS with activation decay).
   - Deterministic given a sorted input seed list.
   - Handles cycles by keeping only the highest activation per node seen so far.
   - Returns `{memory_id: activation_level}` sorted by activation descending.

3. **`src/tinymem/chain/link_ops.py`** — pure helpers:
   - `should_link(a: Anchor, b: Anchor, *, threshold: float) -> tuple[bool, float]` — for Phase 3.a auto-linker to consume.
   - `prune_weak_links(links, *, min_strength) -> list[ChainLink]`
   - `decay_strengths(links, *, factor=0.95) -> list[ChainLink]` — for Phase 3.b sleep cycle.
   - All pure functions.

4. **Tests** under `tests/unit/test_chain_adjacency.py` and `test_chain_activation.py`:
   - Build adjacency from a fixture link set, verify neighbor queries.
   - Directed vs undirected traversal.
   - Cycle handling (A→B→C→A).
   - Activation decay: starting with 1.0, after 2 hops at decay=0.5 and strength=0.8, expect 0.2.
   - `min_activation` prunes distant nodes correctly.
   - Scenario D from TRD §5 (long chain `M30→M31→M32→M33→M34`) — verify M33 is pruned at default params.

## Non-goals

- No storage integration — the adjacency index is built from whatever iterable the caller provides.
- No auto-linking logic — Phase 3.a.
- No consolidation-time chain discovery — Phase 3.b.

## Exit criteria

- `pytest tests/unit/test_chain_adjacency.py tests/unit/test_chain_activation.py` green
- All four TRD §5 scenarios' chain paths are reproduced in tests as fixtures
- Activation algorithm is documented with a mermaid/ascii diagram showing a traversal step
