# TinyMem

> A lightweight, JSON-first memory subsystem for LLM agents.
> **Memory Anchors + Memory Chains** — structural semantic retrieval without vector embeddings.

TinyMem is an experimental agent memory plugin that stores everything in a single JSON file and retrieves memories through two mechanisms:

1. **Memory Anchors** — multi-dimensional contextual tags (`topic`, `domain`, `sentiment`, `activity`, `temporal`, `outcome`, `salience`, `context_cues`) used for weighted overlap scoring.
2. **Memory Chains** — an explicit directed graph of associations between memories, traversed via spreading activation.

Together, these approximate embedding-based semantic retrieval using only structural matching — **no vector database, no embedding model required** (embedding is an optional Phase 2 plugin).

## Status

**Pre-Phase-0.** TRD is finalized in [`dev-refs/04-anchor-chain-innovation.md`](dev-refs/04-anchor-chain-innovation.md); scaffolding and the Phase 0 implementation plan live in [`workspace/2026-04-08-init-implementation/`](workspace/2026-04-08-init-implementation/).

## Design Principles

- **Tiny.** Single JSON file. Pure Python. Zero external services in library mode.
- **Inspectable.** Anchors, chains, and consolidation decisions are all plain text — `jq`-friendly.
- **Explainable retrieval.** No opaque nearest-neighbor lookups — every score is a traceable sum of anchor dimensions and chain activations.
- **Upgrade path.** The same `MemoryStore` API will later wrap a DuckDB backend and HTTP server for cross-session sharing.

## Research Angle

This project is semi-academic. See [`research/`](research/) for papers, benchmarks, and our evaluation methodology. The novelty claims we intend to defend:

1. Structured multi-dimensional anchors as a **substitute** for vector embeddings.
2. Explicit associative chains enabling **provenance** and **cross-scope** recall without a graph database.
3. **≥30% token savings** via TOON serialization on retrieval payloads.

## Quickstart

*(Not yet installable — Phase 0 in progress.)*

```bash
pip install -e .[dev]
pytest
```

## License

MIT.
