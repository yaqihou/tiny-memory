# Research

TinyMem is a semi-academic project. This folder is where we collect the scholarly context, reading notes, and benchmark artifacts that support our novelty claims and evaluation plan.

## Layout

| Folder | Purpose |
|:---|:---|
| `papers/` | PDFs (or links) to cited papers. Large PDFs are gitignored by default — see `papers/INDEX.md` for the authoritative list and where to find each paper. |
| `notes/` | Our own reading notes, one Markdown file per paper. Notes should summarize the paper, extract claims relevant to TinyMem, and flag any ideas worth adopting or benchmarking against. |
| `benchmarks/` | Evaluation datasets, scripts, and result logs. Reproducibility is a hard requirement here — every run should be fully scripted. |

## Naming conventions

- Paper notes: `notes/<firstauthor><year>-<shortslug>.md` (e.g., `notes/park2023-generative-agents.md`).
- Papers files (if committed): `papers/<firstauthor><year>-<shortslug>.pdf`.
- Benchmark runs: `benchmarks/runs/<YYYY-MM-DD>-<description>/`.

## Required reading for contributors

Before touching retrieval or consolidation code, read:

1. **Park et al., 2023** — Generative Agents ([arXiv:2304.03442](https://arxiv.org/abs/2304.03442)). Recency × importance × relevance scoring, reflection-based consolidation.
2. **Sumers et al., 2023** — CoALA: Cognitive Architectures for Language Agents ([arXiv:2309.02427](https://arxiv.org/abs/2309.02427)). The framework TinyMem implicitly implements.
3. **Packer et al., 2023** — MemGPT ([arXiv:2310.08560](https://arxiv.org/abs/2310.08560)). OS-inspired memory tiering.
4. **Collins & Loftus, 1975** — *A Spreading-Activation Theory of Semantic Processing*. The cognitive-science foundation for memory chains.

## Benchmarking plan

See `dev-refs/04-anchor-chain-innovation.md` Section 4.5 for the full benchmarking framework. Summary of tiers:

- **Tier 1 — Intrinsic retrieval quality** on a synthetic corpus of 500–1000 entries with labeled queries. Compare TinyMem anchor+chain vs. vector-embedding retrieval vs. BM25.
- **Tier 2 — Downstream task quality** via multi-session coding assistant simulation.
- **Tier 3 — System characteristics** (dependencies, cold start, explainability) — qualitative comparison.

## Novelty claims to defend

1. *"Anchor+chain retrieval achieves comparable Recall@K to embedding-based retrieval for contextual queries."*
2. *"TinyMem requires 0 external dependencies while achieving ≥80% of embedding-based retrieval quality."*
3. *"Chain traversal adds ≥15% Recall improvement over anchor-only retrieval."*
4. *"TOON serialization reduces token usage by ≥30% vs. flat JSON."*
5. *"Anchor-based retrieval is ≥5× faster than embedding-based retrieval on 10K entries."*
