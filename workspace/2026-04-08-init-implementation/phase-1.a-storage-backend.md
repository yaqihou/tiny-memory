---
name: "Phase 1.a — Storage backend & schema"
description: "StorageBackend protocol, TinyDBBackend implementation, typed schema models (including ADR 0005 fields), content-hash dedup, batched access-count updates. No anchor scoring or chain traversal."
id: 20260408-0001-phase-1a-storage-backend
version: 1
status: draft
tags: [workspace, phase-1, phase-1.a, storage, schema, backend]
context_dependencies:
  - docs/adr/0005-schema-fields.md
  - docs/adr/0003-library-mode-concurrency.md
  - workspace/2026-04-08-init-implementation/00-trd-review.md
last_updated: 2026-04-09T00:00:00Z
---

# Phase 1.a — Storage Backend & Schema

**Goal**: Ship a self-contained storage layer with schema validation and `TinyDBBackend`, no anchor scoring or chain traversal yet. The backend should be unit-testable in isolation.

**Parallelizable with**: 1.b (anchor vocabulary), 1.c (chain graph), 1.d (CLI/skill). This phase owns the *data persistence* seam.

**Branch**: `phase-1.a-storage`

## Deliverables

1. **`src/tinymem/schema.py`** — typed dataclasses / TypedDicts for:
   - `MemoryEntry` (with all fields including the G1 additions: `updated_at`, `schema_version`, `status`, `source_entry_ids`, `content_hash`, `chain_refs`)
   - `Anchor` (predefined dimensions + `context_cues`)
   - `ChainLink` (source_id, target_id, directed, note, strength, created_at, created_by)
   - `StoreMetadata` (write_counter, last_consolidation_at, vocabulary_version)

2. **`src/tinymem/backends/protocol.py`** — `StorageBackend` abstract protocol. Methods (minimal set, not speculative):
   ```python
   class StorageBackend(Protocol):
       # Entries
       def insert_entry(self, entry: MemoryEntry) -> None
       def get_entry(self, entry_id: str) -> MemoryEntry | None
       def update_entry(self, entry_id: str, patch: dict) -> None
       def delete_entry(self, entry_id: str) -> None
       def find_entries(self, filter: EntryFilter) -> list[MemoryEntry]
       def iter_entries(self) -> Iterator[MemoryEntry]

       # Chain links
       def insert_link(self, link: ChainLink) -> None
       def find_links(self, *, source_id: str | None = None,
                      target_id: str | None = None) -> list[ChainLink]
       def delete_link(self, link_id: str) -> None
       def iter_links(self) -> Iterator[ChainLink]

       # Metadata
       def get_metadata(self) -> StoreMetadata
       def put_metadata(self, metadata: StoreMetadata) -> None

       # Lifecycle
       def __enter__(self) -> "StorageBackend"
       def __exit__(self, *a) -> None  # releases filelock
   ```

3. **`src/tinymem/backends/tinydb_backend.py`** — the only implementation for Phase 1.
   - Three TinyDB tables: `entries`, `links`, `metadata`.
   - File-level locking via `filelock`.
   - Lock acquired in `__enter__`, released in `__exit__`.
   - `EntryFilter` is a plain dataclass with fields (`scope`, `tags_any`, `memory_class`, `status`, etc.) — translated to `tinydb.Query()` internally. **No TinyDB objects leak across the protocol boundary.**

4. **Schema validation** (`src/tinymem/schema_validator.py`):
   - Validates on every `insert_entry` / `update_entry`.
   - Enforces: `scope: list[str]` (G6), `memory_class` in {`episodic`, `semantic`, `procedural`, `working`}, anchor.salience in 1–10, etc.
   - Raises `SchemaValidationError` with actionable messages.

5. **Content-hash deduplication** (D6):
   - On `insert_entry`, compute `content_hash = sha256(summary + canonical(content_full) + scope)`.
   - Scan the last N minutes of entries in the same scope for a match. If found, return the existing entry's id and skip insertion. N is configurable (default 5 min).

6. **Tests** under `tests/unit/test_storage_backend.py`:
   - Insert / get / update / delete round-trips
   - Filter queries (by scope, tags_any, memory_class, status)
   - Chain link CRUD and source/target lookups
   - Schema validation rejection cases (invalid scope type, bad memory_class, salience out of range)
   - Dedup: insert the same memory twice → returns the same id
   - Concurrency smoke test: two processes acquire the lock sequentially without corruption

## Open decisions owned by this phase

- Resolve G1 (schema fields) before writing `schema.py`. Produces `docs/adr/0004-schema-fields.md`.
- Resolve G3 (metadata table location) — commit to the dedicated-table proposal.
- Resolve D2 (batched access-count updates): implement as a `StorageBackend.bump_access(entry_id)` method that buffers in memory and flushes on `__exit__`.

## Non-goals

- No anchor scoring here — `find_entries` is a pure structural filter.
- No chain traversal — `find_links` is a pure lookup.
- No consolidation — just data persistence.
- No DuckDB backend — Phase 2.

## Exit criteria

- `pytest tests/unit/test_storage_backend.py` green
- 100% of the protocol surface has at least one test case
- A memory store can be populated from a fixture JSON, serialized back, and round-tripped without loss
