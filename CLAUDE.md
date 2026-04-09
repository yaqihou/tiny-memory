# TinyMem — Development Guide (CLAUDE.md)

TinyMem is a lightweight, JSON-first memory subsystem for LLM agents. Its distinguishing innovation is the **Memory Anchor + Memory Chain** mechanism: structured multi-dimensional contextual tagging combined with an explicit associative graph, designed to approximate embedding-based semantic retrieval *without* any vector model.

This is a **semi-academic project**: we are building a usable plugin AND producing research-quality comparison/evaluation against existing memory systems (Generative Agents, MemGPT, CoALA).

## Ground Truth Documents

The authoritative design references live in `dev-refs/`:

| File | Purpose |
|:---|:---|
| `dev-refs/01-literature-survey.md` | Landscape of existing memory architectures |
| `dev-refs/02-technical-requirements.md` | (currently empty — folded into 04) |
| `dev-refs/03-design-analysis.md` | PRO/CON analysis per design dimension |
| `dev-refs/04-anchor-chain-innovation.md` | **Primary TRD** — anchor/chain mechanism, architecture, roadmap |

**Read these before making architectural decisions.** The TRD is detailed; treat it as the source of truth. If a conflict arises between TRD and analysis, flag it rather than silently resolving.

## Core Concepts (one-line primer)

- **Memory Anchor** — structured descriptor with dimensions `topic`, `domain`, `sentiment`, `activity`, `actors`, `temporal`, `outcome`, `salience`, `context_cues`. Used for multi-factor retrieval scoring.
- **Memory Chain** — explicit directed/undirected links between memories stored in a separate chain table. Enables spreading-activation retrieval.
- **Consolidation (sleep cycle)** — LLM-driven pass that enriches sparse anchors, discovers new chains, and promotes raw episodic entries to processed semantic entries.
- **Library mode vs Server mode** — Phase 0–1 is a pure in-process library (single JSON file, filelock). Server mode (Phase 2+) wraps the same `MemoryStore` with an HTTP API and a DuckDB backend for shared cross-session access.

## Foundational Design Principle — LLM Is Always in the Loop

TinyMem is **not** a general-purpose JSON memory store. It exists exclusively to serve an LLM agent, and an LLM is assumed to be upstream of every call into the library. Consequences (full treatment in ADR 0002):

- The library itself **never** makes an LLM call at write time. If the agent wants a richly populated anchor, it constructs the anchor in its own reasoning and passes it to `record_memory()`. A dedicated *anchor-authoring Agent Skill* can guide that reasoning.
- Consolidation **requires** a configured LLM client. There is no structural-only fallback. `consolidate()` raises if no client is configured.
- No defensive "what if the LLM is unavailable?" code paths. Tests use a `FakeClient` fixture; production always has a real one.
- Non-LLM scripts (backup, migration, export) do not talk to the agent-facing API. Admin tools get a separate read-only surface.

## Architecture Discipline

These rules keep the library-to-server migration mechanical, not architectural:

1. **All data access goes through `StorageBackend` protocol.** No direct TinyDB calls in business logic.
2. **No module-level global state.** Adjacency index, vocabulary, synonym map live on the `MemoryStore` instance.
3. **Serializable I/O only.** Public methods accept/return plain dicts, dataclasses, or primitives. No TinyDB `Document` leaking across the boundary.
4. **Idempotency at boundaries.** `record_memory()` with a client-provided ID is safe to retry; chain link creation checks for duplicates.

## Project Layout

```
tiny-memory/
├── CLAUDE.md                  # You are here
├── README.md                  # User-facing intro (to be written)
├── pyproject.toml             # Package metadata
├── src/tinymem/               # Python package
│   ├── __init__.py
│   ├── store.py               # MemoryStore business logic
│   ├── backends/
│   │   ├── protocol.py        # StorageBackend ABC
│   │   └── tinydb_backend.py
│   ├── anchor/                # Anchor scoring, vocabulary, synonyms
│   ├── chain/                 # Chain traversal, spreading activation
│   ├── consolidation/         # Sleep-cycle logic
│   ├── serialization/         # TOON + JSON serializers
│   └── cli.py
├── tests/                     # pytest unit + integration tests
├── docs/                      # Architecture docs, ADRs, Agent Skill
│   ├── architecture/
│   ├── adr/                   # Architecture Decision Records
│   └── skill/SKILL.md         # Agent Skill document for LLM integration
├── research/                  # Papers, references, benchmark notes
│   ├── papers/                # PDFs of cited work
│   ├── notes/                 # Our reading notes
│   └── benchmarks/            # Evaluation datasets & results
├── workspace/                 # Dated implementation plans & scratch
│   └── 2026-04-08-init-implementation/
└── dev-refs/                  # Immutable TRD & analysis (don't edit)
```

## Conventions

- **Python**: 3.11+. Type hints everywhere. `ruff` for lint, `black` for format, `mypy --strict` for core modules.
- **Testing**: `pytest`. Core retrieval logic should have deterministic fixture-based tests — no LLM calls in unit tests. Integration tests with an LLM are gated behind an env var.
- **Commits**: Conventional Commits style (`feat:`, `fix:`, `docs:`, `refactor:`, `test:`, `research:`).
- **ADRs**: Any non-trivial deviation from the TRD or any new architectural decision gets an ADR in `docs/adr/NNNN-title.md`.
- **Workspace plans**: Each time-boxed planning effort lives in `workspace/YYYY-MM-DD-<topic>/`. Phase files use the `<stage>.<parallel>` naming convention (e.g., `phase-1.a-storage.md`, `phase-1.b-anchor-vocabulary.md`). Same leading digit = sequential; different letter suffix = parallelizable via git worktree.

## Current Status

- **Date**: 2026-04-08
- **Phase**: Pre-Phase-0. TRD reviewed, scaffolding being set up.
- **Next**: Execute Phase 1.a and 1.b in parallel (see `workspace/2026-04-08-init-implementation/`).

## Research Angle

Because this is semi-academic, keep these in mind:

- **Reproducibility.** All benchmark runs should be scripted and their inputs/outputs versioned under `research/benchmarks/`.
- **Citations.** When implementing an idea from a paper, cite it in a code comment with the arXiv ID, and add the paper to `research/papers/`.
- **Ablation-friendly.** Structure retrieval so that anchor-only, chain-only, and anchor+chain variants can be toggled independently — this is how we'll run the ablation study in Section 4.5 of the TRD.
- **Novelty claims to defend.** (1) Anchor-as-embedding-substitute; (2) Explicit associative chains without vector DB; (3) Token savings via TOON serialization. Each has a corresponding benchmark.

## Safety & Reversibility

- Memory files are precious — treat the JSON store as user data. Never bulk-overwrite without a backup copy.
- Prefer soft-delete (`status: "archived"`) over physical deletion until the decay policy is proven.
- Concurrency: always use `filelock` when writing in library mode. Holding the lock during consolidation (~2-5s) is acceptable for Phase 0 but must be documented as a known limitation.
