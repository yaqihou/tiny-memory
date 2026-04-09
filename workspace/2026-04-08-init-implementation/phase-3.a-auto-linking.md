---
name: "Phase 3.a — Real-time auto-linking & Hebbian reinforcement"
description: "Automatic chain-link creation at write time and co-retrieval reinforcement (Strategy 1 and Strategy 3 from TRD §2.2). No LLM involvement."
id: 20260408-0001-phase-3a-auto-linking
version: 1
status: draft
tags: [workspace, phase-3, phase-3.a, chain, auto-linking, hebbian]
context_dependencies:
  - workspace/2026-04-08-init-implementation/phase-2-memorystore-integration.md
last_updated: 2026-04-09T00:00:00Z
---

# Phase 3.a — Real-time Auto-linking & Hebbian Reinforcement

**Goal**: Automatically create chain links when memories are written or co-retrieved, without LLM involvement.

**Parallelizable with**: 3.b (sleep cycle / LLM consolidation). These phases touch different code paths.

**Prerequisites**: Phase 2 merged.

**Branch**: `phase-3.a-autolink`

## Deliverables

1. **Auto-link on write** (TRD §2.2 Strategy 1) — extend `record_memory()`:
   - After insertion, find up to 5 candidate entries in the same scope with overlapping tags.
   - Compute `anchor_similarity(new, candidate)` using the Phase 1.b `StructuralSimilarity`.
   - If score > `LINK_THRESHOLD` (configurable, default 0.5) → create a directed link.
   - If candidates share the same `temporal.session_id` → also create an undirected "same session" link with strength 0.4.
   - Cap at max 10 new links per insertion.

2. **Hebbian co-retrieval reinforcement** (TRD §2.2 Strategy 3):
   - On every `recall_memory()` result set of size ≥ 2, pair the top entries and:
     - If link exists → bump strength by 0.1 (capped at 1.0)
     - Else → create weak undirected link (strength 0.2, `created_by="co-retrieval"`)
   - Configurable on/off — must be disable-able for ablation studies and deterministic tests.

3. **Link metadata enrichment**: auto-generated links get `note=None`. The sleep cycle (Phase 3.b) fills these in later.

4. **Tests** under `tests/integration/test_auto_linking.py`:
   - Inserting two similar memories creates a link between them
   - Dissimilar memories do not create spurious links
   - Hebbian reinforcement increments strength correctly
   - Link cap is enforced
   - Co-retrieval can be disabled and then no new links are created

## Exit criteria

- The TRD §5 Scenario A "CORS bug" chain forms automatically as entries are inserted in order
- Auto-linking adds < 20 ms to `record_memory()` on a 1K-entry store
- Ablation flag `enable_auto_link=False` reproduces Phase 2 behavior exactly
