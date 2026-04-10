---
name: "Phase 3+ Planning — Updated Implementation Plans"
description: "Root index for the updated, grounded implementation plans for Phase 3 and beyond. Based on the actual codebase after Phase 1+2."
id: 20260409-0001-phase3-planning
version: 1
status: draft
tags: [workspace, planning, phase-3, phase-4]
context_dependencies:
  - workspace/2026-04-09-phase3-planning/00-phase1-2-summary.md
  - workspace/2026-04-08-init-implementation/README.md
last_updated: 2026-04-09T12:00:00Z
---

# Phase 3+ Planning — Updated Implementation Plans

This workspace contains updated, grounded plans for the remaining TinyMem phases. These are based on the **actual codebase** after Phase 1+2, not on the original TRD abstractions.

## Why New Plans?

The original plans in `workspace/2026-04-08-init-implementation/` were written before any code existed. Now that Phase 1+2 are complete, we can:
- Reference actual class/method names and line numbers
- Account for deviations from the original design
- Identify specific code gaps that need filling
- Assign developers based on actual task complexity

## Files

| File | Phase | Description |
|:-----|:------|:------------|
| [00-phase1-2-summary.md](./00-phase1-2-summary.md) | — | Factual record of Phase 1+2 deliverables, decisions, and technical debt |
| [phase-3.a-auto-linking.md](./phase-3.a-auto-linking.md) | 3.a | Auto-linking on write + Hebbian reinforcement (no LLM) |
| [phase-3.b-sleep-cycle.md](./phase-3.b-sleep-cycle.md) | 3.b | LLM-driven consolidation cycle |
| [phase-4-evaluation.md](./phase-4-evaluation.md) | 4 | Evaluation harness & benchmarks |

## Dependency Graph

```
  Phase 1+2 (done)
       │
       ▼
  ┌─ Phase 3.a ─┐  (parallel — different code paths)
  └─ Phase 3.b ─┘
       │  merge
       ▼
     Phase 4     (evaluation harness)
```

## Key Changes from Original Plans

| Area | Original Plan | Updated Plan | Reason |
|:-----|:-------------|:------------|:-------|
| Session detection | Explicit `session_id` field | Derived from `created_at` timestamps | No session_id field in current schema |
| Config naming | Various names | `enable_` prefix for booleans | Consistent with existing `enable_anchor`/`enable_chain` |
| Prompt storage | Separate text files | Dict in `prompts.py` | Single file, versioned by dict key |
| Transactions | Complex per-step | Simple `consolidation_status` marking | Sufficient for Phase 0-1 scale |

## Current Codebase State

After Phase 2, the key integration points are:

- `src/tinymem/store.py` — MemoryStore with stub `consolidate()`, no auto-linking, no Hebbian
- `src/tinymem/chain/link_ops.py` — `should_link()`, `decay_strengths()`, `prune_weak_links()` exist but are **never called**
- `src/tinymem/anchor/scoring.py` — `StructuralSimilarity` ready to use for auto-link threshold
- `src/tinymem/consolidation/__init__.py` — Empty directory, ready for Phase 3.b
