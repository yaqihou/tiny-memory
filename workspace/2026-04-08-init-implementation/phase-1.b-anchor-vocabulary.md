---
name: "Phase 1.b — Anchor vocabulary & scoring"
description: "Pure-math module: canonical vocabulary loader, synonym map, SimilarityProvider protocol with StructuralSimilarity implementation, and rule-based anchor auto-populate. Zero dependency on storage or chains."
id: 20260408-0001-phase-1b-anchor-vocabulary
version: 2
status: iterating
tags: [workspace, phase-1, phase-1.b, anchor, vocabulary, scoring]
context_dependencies:
  - docs/adr/0002-llm-always-in-the-loop.md
  - src/tinymem/data/canonical_vocabulary.json
  - src/tinymem/data/synonyms.json
last_updated: 2026-04-09T00:00:00Z
---

# Phase 1.b — Anchor Vocabulary & Scoring

**Goal**: Pure data + math module for anchor vocabulary, normalization, and similarity scoring. **Zero dependency on storage or chains.** This makes it testable in isolation with fixture anchors.

**Parallelizable with**: 1.a (storage), 1.c (chain), 1.d (CLI/skill).

**Branch**: `phase-1.b-anchor`

## Deliverables

1. **`src/tinymem/anchor/vocabulary.py`** — canonical vocabulary loader.
   - Ship a default `tinymem/data/canonical_vocabulary.json` containing the dimension enums from TRD §3.8:
     - `sentiment`: `[neutral, frustration, breakthrough, confusion, satisfaction, urgency, curiosity, frustration→relief]`
     - `activity`: `[debugging, implementing, designing, reviewing, deploying, researching, refactoring, documenting, testing, brainstorming]`
     - `outcome`: `[resolved, abandoned, partial, ongoing, blocked, deferred]` (all optional — G7)
     - `domain`: `[backend, frontend, devops, data, security, design, architecture, documentation]`
   - `Vocabulary.load(path)` returns a frozen object with `.sentiment_terms`, `.activity_terms`, etc.
   - Extension protocol: compound terms like `"frustration→relief"` are allowed iff the root `"frustration"` is canonical. Novel terms are recorded in `vocabulary.stats` for the sleep cycle to eventually promote.

2. **`src/tinymem/anchor/synonyms.py`** — lightweight synonym map.
   - Ship a default `tinymem/data/synonyms.json` with pairs like `{"auth": "authentication", "db": "database", "login": "authentication", ...}`.
   - `SynonymMap.expand(term)` returns `{term, synonym_of_term, …}`.
   - `SynonymMap.normalize(term)` returns the canonical form (lowercased, singular, mapped).

3. **`src/tinymem/anchor/scoring.py`** — the core math, no I/O.
   - `SimilarityProvider` protocol (D5):
     ```python
     class SimilarityProvider(Protocol):
         def score(self, query: Anchor, candidate: Anchor) -> float: ...
     ```
   - `StructuralSimilarity` implementation per TRD §3.9.3 Approach 1:
     - Topic: Jaccard with synonym expansion (weight 3.0)
     - Domain: exact / hierarchy (weight 2.0)
     - Activity: exact / category (weight 1.5)
     - Sentiment: exact / same-valence (weight 1.5)
     - Outcome: exact (weight 1.0) — neutral when missing (G7)
     - Context cues: key-match + value-overlap (weight 1.0)
   - Returns a normalized score in `[0.0, 1.0]`.
   - **Must be pure:** same inputs → same output; no globals; takes `Vocabulary` and `SynonymMap` as constructor args.

4. **`src/tinymem/anchor/auto_populate.py`** — rule-based default population (G2 resolution order).
   - `auto_populate(partial: Anchor | None, *, scope, tags, tool_calls) -> Anchor`
   - **Resolution order** (per ADR 0002 — LLM is always upstream, so the library itself never calls an LLM at write time):
     1. **Caller-provided** — if the agent passes a complete anchor (the common case, because the agent *is* the LLM and has already reasoned about the context), normalize against the canonical vocabulary and synonym map, then return as-is.
     2. **Rule-based defaults** — if the agent chose to omit the anchor for efficiency on a routine write, fill missing dimensions from structural signals: `scope` → `domain`, `tags` → `topic`, tool-call context → `activity`. Mark the entry `_meta["needs_enrichment"] = True` so the sleep cycle (Phase 3.b) enriches it later via LLM reasoning.
   - **The library does not call an LLM.** "LLM-inferred anchors at write time" is the agent's own workflow, executed *before* it calls `record_memory()`. An optional anchor-authoring Agent Skill (Phase 1.d / 3.b) guides the agent through that reasoning; from the library's point of view it's still just case 1 above.

5. **Tests** under `tests/unit/test_anchor_scoring.py` and `test_anchor_auto_populate.py`:
   - Golden-ratio tests: known anchor pairs → known scores.
   - Synonym expansion correctness.
   - Auto-populate fills defaults exactly and doesn't overwrite caller-provided values.
   - Scoring with missing `outcome` returns the same score as with `outcome: None` (not penalized).

## Open decisions owned by this phase

- Resolve G2 (auto-populate fall-back tree) with a pseudocode comment at the top of `auto_populate.py`.
- Resolve G7 (missing outcome is neutral) in the scoring implementation.
- Resolve D5 (define `SimilarityProvider` now) — do it here.

## Non-goals

- No embedding similarity — that's the Phase 2 `EmbeddingSimilarity` implementation.
- No LLM-driven anchor inference — Phase 3.b.
- No storage — scoring functions take plain `Anchor` dataclasses.

## Exit criteria

- `pytest tests/unit/test_anchor_scoring.py tests/unit/test_anchor_auto_populate.py` green
- Every function in the public API has a docstring with an example
- The four TRD scenarios (§5 A–D) can be hand-simulated using this module alone (no storage, no chains) by writing a tiny walkthrough script in `tests/fixtures/`
