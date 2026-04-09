---
name: "TinyMem architecture overview"
description: "Navigational index into the authoritative architecture description in dev-refs/04-anchor-chain-innovation.md, with a pointer table mapping concerns to source modules."
id: 20260408-0001-architecture-overview
version: 1
status: stable
tags: [architecture, navigation, index]
context_dependencies:
  - dev-refs/04-anchor-chain-innovation.md
last_updated: 2026-04-09T00:00:00Z
---

# Architecture Overview (stub)

The authoritative architecture description lives in **`dev-refs/04-anchor-chain-innovation.md`**, Sections 2, 6, and 7. This file is a navigational index only — do not duplicate content.

## Quick links into the TRD

- **Section 2** — Enriched mechanism design (anchor schema, chain structure)
- **Section 6.1** — Layered architecture (Agent → MemoryStore → StorageBackend)
- **Section 6.2** — Library mode vs. server mode
- **Section 6.3** — Pluggable storage backend
- **Section 6.4** — Design discipline for server readiness
- **Section 7** — Phased roadmap

## Where things live in code (target layout)

| Concern | Module |
|:---|:---|
| Business logic (scoring, traversal, consolidation orchestration) | `src/tinymem/store.py` |
| `StorageBackend` protocol | `src/tinymem/backends/protocol.py` |
| TinyDB implementation | `src/tinymem/backends/tinydb_backend.py` |
| Anchor schema, vocabulary, synonyms | `src/tinymem/anchor/` |
| Chain traversal, adjacency index, spreading activation | `src/tinymem/chain/` |
| Sleep-cycle consolidation | `src/tinymem/consolidation/` |
| TOON/JSON serializers | `src/tinymem/serialization/` |
| CLI entry point | `src/tinymem/cli.py` |
