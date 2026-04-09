---
name: "ADR 0003 — Library-mode concurrency"
description: "Concurrency policy for TinyMem when running as an in-process library: exclusive writer via filelock, readers block during writes, consolidation holds the lock for the entire pass."
id: 20260409-0003-library-mode-concurrency
version: 1
status: stable
tags: [adr, concurrency, library-mode, filelock]
context_dependencies:
  - dev-refs/04-anchor-chain-innovation.md
  - docs/adr/0002-llm-always-in-the-loop.md
last_updated: 2026-04-09T00:00:00Z
---

# ADR 0003: Library-mode Concurrency Policy

- **Status**: Accepted
- **Date**: 2026-04-09

## Context

TinyMem's library mode (Phase 0–1) persists state in JSON files on disk: `memories.json`, `chains.json`, and a metadata sidecar. `03-design-analysis.md` §8.2 flagged concurrency as an open issue: TinyDB is not concurrent-safe, and the sleep cycle (consolidation) may hold state for several seconds.

Concurrent access can come from:
1. **Multiple agent tool-calls in the same process** (sequential in practice — Python is single-threaded per process unless explicitly parallelized).
2. **Multiple processes** sharing the same JSON file (e.g., the CLI running `tinymem consolidate` while an agent is recording).
3. **The sleep cycle running concurrently with normal reads/writes** — especially the lazy-threshold trigger path (TRD §6.6), which runs consolidation synchronously as part of a `record_memory()` call.

Given ADR 0002, the only callers are LLM agents (not deterministic scripts), so the concurrency problem is *not* high throughput — it's *correctness under occasional overlap*.

## Decision

Library mode uses a **single exclusive writer lock** around every state-mutating operation, implemented with the `filelock` package.

Concrete policy:

1. **One process, one lock file** per memory store (`{store_path}.lock`).
2. **Reads acquire a shared lock**; writes acquire an exclusive lock. (If `filelock` doesn't support shared locks out of the box, fall back to exclusive-only — contention is rare enough that a single mutex is acceptable for Phase 0–1.)
3. **The consolidation pass holds the exclusive lock for its entire duration.** This blocks other agent tool calls while the sleep cycle runs.
4. **Target consolidation latency**: ≤ 5 seconds wall-clock per pass.
5. **Hard timeout**: 10 seconds. If consolidation exceeds this, the pass aborts gracefully, entries marked `consolidating` revert to `raw`, and the lock is released.
6. **Lock timeout for callers**: a caller waiting to acquire the lock waits up to 15 seconds before raising `StoreContention`. This prevents indefinite hangs if a previous process crashed without releasing the lock.

## Consequences

- **Correctness first.** Overlapping writes and partial-state reads are impossible in library mode.
- **Known latency spike.** Agent calls that coincide with a consolidation pass will block for up to ~10s. This is documented as a known limitation of library mode and is the #1 motivator for the server-mode upgrade (§6.2 of TRD).
- **Server mode eliminates this.** The eventual DuckDB-backed server (Phase 2+) uses proper transactions with concurrent reads and a single-writer serialization in-process — no filelock needed. The server is *the* answer to "I want TinyMem without consolidation stalls."
- **Stale lock recovery.** `filelock` handles stale locks from crashed processes via timeout; we don't need additional stale-detection logic.

## Re-evaluation trigger

Reconsider this ADR if either:
- Real-world usage produces frequent `StoreContention` errors (indicating single-process library mode is no longer sufficient), **or**
- Consolidation can't reliably finish under 10s even after bounding `max_entries` and `max_links` — at that point, background consolidation requires server mode regardless.

## Related

- ADR 0002 — LLM is always in the loop (consolidation is required)
- TRD §3.6, §6.2, §6.6
