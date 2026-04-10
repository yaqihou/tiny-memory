---
name: "Phase 4 — Evaluation harness & benchmarks"
description: "Synthetic corpus generator, labeled query set, comparison harness (TinyMem vs vector vs BM25), ablation runner, TOON token-savings measurement. Defends the five novelty claims."
id: 20260409-0001-phase-4-evaluation
version: 1
status: draft
tags: [workspace, phase-4, evaluation, benchmarks, research]
context_dependencies:
  - research/README.md
  - workspace/2026-04-09-phase3-planning/00-phase1-2-summary.md
  - workspace/2026-04-08-init-implementation/phase-4-evaluation.md
last_updated: 2026-04-09T12:00:00Z
---

# Phase 4 — Evaluation Harness & Benchmarks

**Goal**: Deliver the experimental apparatus to defend TinyMem's novelty claims. All benchmarks must be reproducible from a clean clone.

**Prerequisites**: Phase 3.a and 3.b both merged (auto-linking and consolidation must be working).

**Branch**: `phase-4-eval`

---

## 1. Novelty Claims to Validate

| # | Claim | Metric | Target |
|:--|:------|:-------|:-------|
| 1 | Anchor retrieval achieves comparable quality to embeddings | Recall@K vs vector baseline | >= 80% of embedding Recall@K |
| 2 | Explicit associative chains add value | Recall lift with chains enabled | >= 15% improvement |
| 3 | Token savings via TOON serialization | Token count reduction | >= 30% |
| 4 | Sub-200ms retrieval at 1K entries | Wall-clock latency | < 200ms |
| 5 | Zero external services required | Dependency count | No vector DB, no embedding model |

---

## 2. Scope

### In Scope
- Synthetic corpus generator (500-1000 entries)
- Labeled query set (50+ queries)
- Comparison harness (TinyMem anchor+chain vs vector vs BM25)
- Ablation runner (anchor-only, chain-only, anchor+chain, tags-only)
- TOON token savings measurement
- Report generation

### Out of Scope
- Tier 2 multi-session coding assistant benchmark (requires manual evaluation)
- Production multi-user evaluation (Phase 5+)
- Human evaluator rating studies

---

## 3. Deliverables

### 3.1 Synthetic Corpus Generator

**Create**: `research/benchmarks/harness/build_corpus.py`

Generates 500-1000 memory entries across 3-5 synthetic projects. Seeds deliberate patterns:

- **Cross-pollination**: Similar bugs across different projects (tests claim 2)
- **Long chains**: 5-6 hop sequences (tests chain traversal)
- **Temporal ambiguities**: Same topic at different times (tests temporal anchor)
- **Emotional recall**: High-sentiment entries (tests sentiment dimension)
- **Sparse anchors**: Entries needing enrichment (tests consolidation)

Output: `research/benchmarks/corpora/synthetic-v1/{entries.json, links.json, metadata.json}`

Each entry is a valid `MemoryEntry` dict. The generator is seeded for reproducibility.

### 3.2 Labeled Query Set

**Create**: `research/benchmarks/queries/queries.json`

```json
[
  {
    "id": "q001",
    "type": "direct_lookup",
    "query_anchor": {"topic": ["cors"], "domain": "backend"},
    "relevant_ids": ["entry-uuid-1", "entry-uuid-5"],
    "description": "Find CORS-related backend entries"
  },
  ...
]
```

50+ queries categorized:
- `direct_lookup` (15): Single topic/domain match
- `cross_scope` (10): Multi-project relevance
- `temporal` (10): Time-based queries
- `emotional` (5): Sentiment-driven retrieval
- `chain_mediated` (10): Only reachable via chain traversal

Seed set from TRD section 5 Scenarios A-D. Extended with LLM-as-judge labeling.

### 3.3 Comparison Harness

**Create**: `research/benchmarks/harness/run_benchmark.py`

```bash
python research/benchmarks/harness/run_benchmark.py \
  --seed 42 \
  --corpus synthetic-v1 \
  --out runs/2026-04-XX-baseline
```

Runs corpus + queries through four systems:

| System | What |
|:-------|:-----|
| TinyMem (anchor+chain) | Full pipeline with ablation flags both True |
| TinyMem (anchor-only) | `enable_chain=False` |
| TinyMem (tags-only) | `enable_anchor=False, enable_chain=False` |
| Vector baseline | ChromaDB + `all-MiniLM-L6-v2` on content summaries |
| BM25 baseline | `rank-bm25` on summaries + tags |

Metrics: Recall@K (K=1,5,10,20), Precision@K, MRR, wall-clock latency per query.

Output: `runs/<tag>/results.csv` + `manifest.json` (git commit, library versions, seed, config).

### 3.4 Ablation Runner

**Create**: `research/benchmarks/harness/run_ablation.py`

Sweeps TinyMem configurations to validate individual components:

| Config | Tests |
|:-------|:------|
| tags-only | Pure structural baseline |
| anchor-only | Isolates anchor scoring contribution |
| anchor+chain | Full system |
| chain-only | Isolates chain traversal contribution |

Validates: chain traversal adds >= 15% Recall (claim 2).

### 3.5 TOON Token Savings

**Create**: `research/benchmarks/harness/measure_toon.py`

Compares serialization formats on real retrieval payloads:

1. Serialize top-10 results as flat JSON
2. Serialize same results in TOON format (or compact variant)
3. Count tokens with `tiktoken` for GPT-4 tokenizer
4. Report savings percentage

Validates: >= 30% token savings (claim 3).

**Note**: TOON serialization module (`src/tinymem/serialization/`) must be implemented as part of this deliverable or as a prerequisite. If TOON is not ready, measure JSON compact vs JSON pretty as a baseline.

### 3.6 Report Template

**Create**: `research/benchmarks/runs/_template/REPORT.md`

Auto-generated markdown report per run:

```markdown
# Benchmark Report: <tag>

## Corpus Statistics
- Entries: N
- Links: N
- Scopes: [list]
- Anchor coverage: X%

## Results
| System | Recall@5 | Recall@10 | MRR | Latency (ms) |
|--------|----------|-----------|-----|-------------|

## Novelty Claims
| Claim | Result | Evidence |
|-------|--------|----------|
| 1. Anchor >= 80% of embedding | PASS/FAIL | ... |
| 2. Chain adds >= 15% Recall | PASS/FAIL | ... |
| 3. TOON >= 30% token savings | PASS/FAIL | ... |

## Discussion
...
```

---

## 4. Optional Dependencies

Phase 4 introduces comparison baselines that require additional packages. These should be optional (`pyproject.toml [bench]` extra):

```toml
[project.optional-dependencies]
bench = [
    "chromadb>=0.4",
    "sentence-transformers>=2.5",
    "rank-bm25>=0.2",
    "tiktoken>=0.5",
]
```

---

## 5. Exit Criteria

| Criterion | Target |
|:----------|:-------|
| Reproducible | Single command runs full benchmark from scratch |
| All 5 claims tested | Each claim has explicit PASS/FAIL |
| Ablation validates chain | >= 15% Recall improvement with chains |
| Report auto-generated | Markdown report in run directory |
| Manifest tracks provenance | Git commit, library versions, seed recorded |

---

## 6. Recommended Developer

**@dev-gamma-gabe** — Edge-case hunting for reproducibility, metric computation, and boundary testing. Medium-high complexity.

---

## 7. Risks

| Risk | Mitigation |
|:-----|:-----------|
| Synthetic corpus not representative | Seed from TRD scenarios; add real-world patterns |
| LLM-as-judge labels unreliable | Human spot-check on 10% sample |
| Vector baseline too strong | Use same lightweight model (MiniLM) for fair comparison |
| TOON not implemented | Fall back to JSON compact measurement |
