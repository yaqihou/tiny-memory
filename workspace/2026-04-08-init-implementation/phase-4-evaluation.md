---
name: "Phase 4 — Evaluation harness & benchmarks"
description: "Synthetic corpus generator, labeled query set, comparison harness (TinyMem vs vector vs BM25), ablation runner, TOON token-savings measurement. Defends the five novelty claims."
id: 20260408-0001-phase-4-evaluation
version: 1
status: draft
tags: [workspace, phase-4, evaluation, benchmarks, research]
context_dependencies:
  - research/README.md
  - dev-refs/04-anchor-chain-innovation.md
last_updated: 2026-04-09T00:00:00Z
---

# Phase 4 — Evaluation Harness & Benchmarks

**Goal**: Deliver the experimental apparatus to defend TinyMem's novelty claims (see `research/README.md`).

**Prerequisites**: Phase 3.a and 3.b merged (auto-linking and consolidation both need to be working to exercise the system fully). Phases 3.a/3.b should merge first, then Phase 4 begins.

**Branch**: `phase-4-eval`

## Deliverables

1. **Synthetic corpus generator** (`research/benchmarks/harness/build_corpus.py`):
   - Produces 500–1000 labeled memory entries across 3–5 synthetic "projects"
   - Deliberately seeds cross-pollination opportunities, long chains, temporal ambiguities, and emotional recall scenarios
   - Versioned under `research/benchmarks/corpora/synthetic-v1/`

2. **Query set with relevance labels** (`research/benchmarks/queries/`):
   - 50+ queries categorized by type: direct lookup, cross-scope, temporal, emotional, chain-mediated
   - Each query lists `relevant_ids` for gold relevance. Seed from TRD §5 scenarios (D4).
   - Some queries labeled by LLM-as-judge; labels reviewed spot-checked by a human.

3. **Comparison harness** (`research/benchmarks/harness/run_benchmark.py`):
   - Runs the same corpus + queries through three systems:
     - **TinyMem** (anchor + chain)
     - **Vector embedding baseline** — ChromaDB + `sentence-transformers/all-MiniLM-L6-v2`
     - **BM25 baseline** — `rank-bm25` over summaries+content
   - Measures Recall@K, Precision@K, MRR, wall-clock latency
   - Outputs CSV under `research/benchmarks/runs/<YYYY-MM-DD>-<tag>/`
   - Writes `manifest.json` with git commit, library versions, seeds

4. **Ablation runner** (`research/benchmarks/harness/run_ablation.py`):
   - For TinyMem only, sweeps: tags-only / anchor-only / anchor+chain
   - Validates novelty claim (3): "chain traversal adds ≥ 15% Recall"
   - Validates novelty claim (2): "anchor retrieval achieves ≥ 80% of embedding quality"

5. **TOON token savings measurement** (`research/benchmarks/harness/measure_toon.py`):
   - Serializes real retrieval payloads in flat JSON vs. TOON
   - Counts tokens with `tiktoken` for GPT-4 tokenizer
   - Validates novelty claim (4): "≥ 30% token savings"

6. **Report template** (`research/benchmarks/runs/_template/REPORT.md`):
   - Each run produces a populated report from this template
   - Sections: corpus stats, results table, chart dirs, discussion

## Non-goals

- No Tier 2 (multi-session coding assistant) benchmark yet — that requires significant manual evaluation and is deferred.
- No production multi-user evaluation — Phase 5.

## Exit criteria

- A single command reproduces a full benchmark run from scratch:
  `python research/benchmarks/harness/run_benchmark.py --seed 42 --out runs/2026-XX-XX-baseline`
- Results include all five novelty claims from `research/README.md` with either a ✅ pass or a documented failure explanation
- A short markdown report is auto-generated and committed alongside the run directory

## Publication hook

If results are positive, this phase's output is the first candidate for a short research write-up (workshop paper / blog post). The manifest + scripts must be reproducible from a clean clone.
