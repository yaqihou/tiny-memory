---
name: "2026-04-08 Initial implementation plan"
description: "Root index for the first implementation-planning effort: converts dev-refs/04 into phased work across Phase 0 (bootstrap) through Phase 4 (evaluation)."
id: 20260408-0001-init-implementation-plan
version: 2
status: iterating
tags: [workspace, planning, phase-plan, phase-0, phase-1]
context_dependencies:
  - dev-refs/04-anchor-chain-innovation.md
  - CLAUDE.md
last_updated: 2026-04-09T00:00:00Z
---

# 2026-04-08 — Initial Implementation Plan

This workspace converts `dev-refs/04-anchor-chain-innovation.md` (the TRD) into an actionable, phased implementation plan for TinyMem.

## Summary of the review

Before planning, I reviewed the TRD against `01-literature-survey.md` and `03-design-analysis.md`. The full review with confirmations, gaps, and open questions is in [`00-trd-review.md`](00-trd-review.md).

**TL;DR** — the TRD is internally coherent and well-researched. The main implementation-blocking gaps are:

1. Schema fields pulled in from `03-design-analysis.md` that were not carried into `04` (`updated_at`, `schema_version`, soft-delete `status`, `provenance`) need to be decided before Phase 1.
2. Anchor auto-population paths (rule-based vs LLM) need a clearer fall-back tree so record_memory works offline.
3. Write-counter persistence for the lazy consolidation trigger needs a schema home.
4. Short-term memory / session buffer (Section 7 of 03) is silent in 04 — needs an explicit "out of scope for Phase 1" ADR.

None of these are blocking for scaffolding, but **all must be resolved before Phase 2 integration** (see [`00-trd-review.md`](00-trd-review.md) §Open Questions).

## Phase naming

- **Same leading number = sequential.** Cannot start Phase 2 until Phase 1 is merged.
- **Different letter (.a, .b, …) = parallelizable.** Develop on separate git worktrees/branches, merge before the next number.

```
  Phase 0 ── (bootstrap, mostly done)
              │
              ▼
  ┌─ Phase 1.a ─┐
  ├─ Phase 1.b ─┤  (parallel — independent modules)
  ├─ Phase 1.c ─┤
  └─ Phase 1.d ─┘
              │  merge
              ▼
            Phase 2   (integration: wire 1.a + 1.b + 1.c through MemoryStore)
              │
              ▼
  ┌─ Phase 3.a ─┐
  └─ Phase 3.b ─┘  (parallel — auto-linking and sleep cycle)
              │
              ▼
            Phase 4   (evaluation harness + benchmarks)
```

## Files

| File | Phase | Description |
|:---|:---|:---|
| [`00-trd-review.md`](00-trd-review.md) | — | Review of the TRD: confirmations, gaps, discussion points |
| [`phase-0-bootstrap.md`](phase-0-bootstrap.md) | 0 | Project scaffolding (mostly complete) |
| [`phase-1.a-storage-backend.md`](phase-1.a-storage-backend.md) | 1.a | `StorageBackend` protocol + `TinyDBBackend` + schema models |
| [`phase-1.b-anchor-vocabulary.md`](phase-1.b-anchor-vocabulary.md) | 1.b | Canonical vocabulary, synonym map, anchor similarity scoring |
| [`phase-1.c-chain-graph.md`](phase-1.c-chain-graph.md) | 1.c | Chain data model, adjacency index, spreading activation |
| [`phase-1.d-cli-and-skill.md`](phase-1.d-cli-and-skill.md) | 1.d | CLI skeleton, Agent Skill document draft |
| [`phase-2-memorystore-integration.md`](phase-2-memorystore-integration.md) | 2 | `MemoryStore` wiring — turn the parallel modules into a working library |
| [`phase-3.a-auto-linking.md`](phase-3.a-auto-linking.md) | 3.a | Real-time auto-linking + Hebbian reinforcement |
| [`phase-3.b-sleep-cycle.md`](phase-3.b-sleep-cycle.md) | 3.b | LLM-driven consolidation: anchor enrichment, chain discovery |
| [`phase-4-evaluation.md`](phase-4-evaluation.md) | 4 | Benchmark harness, synthetic corpus, comparison against baselines |
