---
name: "Phase 3.b — Sleep cycle (LLM-driven consolidation)"
description: "Consolidation pass: structural dedup, LLM-powered anchor enrichment, chain discovery, raw→semantic promotion, vocabulary harmonization, decay. First place LLM calls enter TinyMem."
id: 20260408-0001-phase-3b-sleep-cycle
version: 2
status: iterating
tags: [workspace, phase-3, phase-3.b, consolidation, sleep-cycle, llm]
context_dependencies:
  - docs/adr/0002-llm-always-in-the-loop.md
  - workspace/2026-04-08-init-implementation/phase-2-memorystore-integration.md
last_updated: 2026-04-09T00:00:00Z
---

# Phase 3.b — Sleep Cycle (LLM-driven Consolidation)

**Goal**: Implement the consolidation pass: anchor enrichment, chain discovery, episodic→semantic promotion, vocabulary harmonization. This is the first place LLM calls enter TinyMem.

**Parallelizable with**: 3.a (auto-linking). These touch different code paths.

**Prerequisites**: Phase 2 merged.

**Branch**: `phase-3.b-sleep`

## Deliverables

1. **`src/tinymem/consolidation/cycle.py`** — the main consolidation orchestrator.
   - Input: `scope`, `max_entries`, `max_links`, `max_wall_time`.
   - **Prerequisite** (per ADR 0002): a configured `LLMClient`. If none is present, `consolidate()` raises `ConsolidationNotConfigured`. There is no structural-only fallback mode.
   - Steps per pass (all bounded; structural and LLM work are interleaved inside one pass, not separate modes):
     1. **Structural dedup** — merge entries with identical `content_hash` or same-scope-same-session identical `topic`+`summary`. Cheap bookkeeping, no LLM call, but part of the normal pass.
     2. **Anchor enrichment** — find entries with sparse anchors (`_meta.needs_enrichment == True`), call the LLM to fill missing dimensions.
     3. **Chain discovery** — LLM reviews entry batches (~20 at a time) and proposes new chain links (TRD §2.2 Strategy 2). Populates `note` field.
     4. **Raw → processed promotion** — episodic entries older than N days with high salience are synthesized by the LLM into semantic entries; original raws are archived.
     5. **Vocabulary harmonization** — novel anchor terms that appear ≥ 3 times are flagged in `vocabulary.stats`; promotion to canonical is user-approved, not automatic.
     6. **Decay** — chain strengths multiplied by 0.95; links with strength < 0.1 pruned. Structural, no LLM.
   - Transactional: mark entries as `consolidation_status="consolidating"` during processing; on failure revert to `"raw"`.

2. **`src/tinymem/consolidation/llm_client.py`** — pluggable LLM client protocol.
   - `LLMClient.complete(prompt, *, system=None) -> str`
   - Implementations:
     - `OpenAIClient` (uses `openai` package — optional dep)
     - `AnthropicClient` (uses `anthropic` package — optional dep)
     - `FakeClient` — returns fixture responses; **used exclusively for deterministic unit tests**, never in production.
   - Loaded via config. If no `LLMClient` is configured, calling `consolidate()` raises `ConsolidationNotConfigured` with an actionable error message (per ADR 0002).

3. **`src/tinymem/consolidation/prompts.py`** — carefully versioned prompts for:
   - Anchor enrichment
   - Chain discovery (directed/undirected/note decision)
   - Semantic synthesis (raw → processed)
   - Vocabulary harmonization

4. **Lazy trigger integration** (TRD §6.6):
   - `MemoryStore._bump_write_counter()` increments the persisted counter in `metadata`; when it crosses threshold (default 20), next `record_memory()` call synchronously runs `consolidate(max_entries=50)`.
   - Must not cause re-entrancy: consolidation's internal writes don't bump the counter.

5. **CLI**: `tinymem consolidate [--scope ...] [--max-entries N]` becomes functional.

6. **Tests**:
   - `tests/unit/test_consolidation_structural.py` — LLM-free dedup, decay, pruning
   - `tests/integration/test_consolidation_cycle_fake_llm.py` — full cycle with `FakeClient` returning fixture responses
   - Failure handling: LLM timeout → entries revert to `raw`, no partial state

## Open decisions owned by this phase

- D1 — consolidation requires an LLM (see ADR 0002); no structural-only mode
- Prompt versioning scheme — proposal: `prompts/v1/anchor_enrichment.txt`, bump version for any change that affects output format

## Exit criteria

- Running `consolidate` on a 100-entry fixture store with `FakeClient` produces deterministic results (golden output test)
- LLM failures do not corrupt state — integration test with a deliberately-failing `FakeClient` asserts entries revert from `consolidating` back to `raw`
- Calling `consolidate()` without a configured `LLMClient` raises `ConsolidationNotConfigured` with a clear error message (no silent degradation)
