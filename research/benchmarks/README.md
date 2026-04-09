# Benchmarks

Scripts, datasets, and run logs for TinyMem's evaluation. The full framework is in `dev-refs/04-anchor-chain-innovation.md` Section 4.5.

## Layout

```
benchmarks/
├── README.md           # You are here
├── corpora/            # Labeled memory corpora (synthetic + human-curated)
├── queries/            # Query sets with relevance labels
├── harness/            # Python scripts to run retrieval comparisons
└── runs/               # Dated output folders (gitignored by default)
```

## Reproducibility rules

1. Every benchmark script takes a seed argument and is deterministic given fixed inputs.
2. Every run writes a `manifest.json` recording: script version, git commit, TinyMem version, all hyperparameters.
3. Comparison systems (vector embedding baseline, BM25 baseline) are pinned to specific library versions listed in the manifest.
4. Results are written as CSV/JSON, never only to the terminal.

## Planned benchmark suites

- **suite-01-synthetic-retrieval** — Tier 1 intrinsic quality on a 500–1000 entry synthetic corpus.
- **suite-02-cross-pollination** — Cross-scope retrieval test.
- **suite-03-temporal-reasoning** — Temporal anchor dimension stress test.
- **suite-04-toon-tokens** — Token count comparison TOON vs. pretty JSON on real retrieval payloads.
- **suite-05-latency** — Wall-clock latency vs. embedding baseline at 1K/10K/50K entries.
