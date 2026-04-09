---
name: "ADR 0005 — Schema fields adopted from 03-design-analysis"
description: "Locks in the additional memory-entry fields (updated_at, schema_version, status, source_entry_ids, content_hash) that dev-refs/03 flagged but dev-refs/04 did not carry forward. Also formalizes scope as List[str] and outcome as optional."
id: 20260409-0005-schema-fields
version: 1
status: stable
tags: [adr, schema, data-model, phase-1.a]
context_dependencies:
  - dev-refs/03-design-analysis.md
  - dev-refs/04-anchor-chain-innovation.md
  - workspace/2026-04-08-init-implementation/00-trd-review.md
last_updated: 2026-04-09T00:00:00Z
---

# ADR 0005: Schema Fields Adopted from 03-design-analysis

- **Status**: Accepted
- **Date**: 2026-04-09

## Context

`dev-refs/03-design-analysis.md` §3 and §8.3 flagged several memory-entry fields that were not present in the original TRD draft, and `dev-refs/04-anchor-chain-innovation.md` did not explicitly carry them forward. The Phase 1.a schema implementation needs a firm decision on which fields exist on every entry before coding begins — adding fields later is cheap in a schemaless store but introduces drift and migration pain.

The review in `workspace/2026-04-08-init-implementation/00-trd-review.md` §G1, G6, G7 consolidated the candidates.

## Decision

The Phase 1.a `MemoryEntry` schema is the union of the TRD §2.1 example, plus the following additions and constraints.

### Fields added

| Field | Type | Default | Rationale |
|:---|:---|:---|:---|
| `updated_at` | ISO 8601 string | = `created_at` on insert | Needed to answer "when was this fact last revised?" — especially after sleep-cycle enrichment. |
| `schema_version` | int | `1` | Enables future forward-compatible migrations without re-scanning every entry's field presence. |
| `status` | enum: `active`, `archived`, `consolidating` | `active` | Soft-delete path for decay and recovery (03 §8.1). Also tracks in-flight consolidation for transactional safety. |
| `source_entry_ids` | `List[str]` | `[]` | On consolidated semantic entries, records which raw episodic entries were synthesized together. Enables provenance and audit. |
| `content_hash` | string (sha256, hex) | computed | Enables the content-hash deduplication path in `record_memory()` (review item D6). |

### Fields constrained

| Field | Constraint | Rationale |
|:---|:---|:---|
| `scope` | **Always `List[str]`**, never a bare string. Single-scope entries use a one-element list. | Removes type ambiguity flagged in 03 §3.2. Query code doesn't need to handle both shapes. |
| `anchor.outcome` | **Optional; no default.** If absent, the anchor scorer treats it as neutral (zero contribution, no penalty). | Generalizes beyond coding — passive observations and open-ended tasks don't always have an `outcome`. Matches review item G7. |

### Fields deferred

| Field | Deferred to | Reason |
|:---|:---|:---|
| `ttl` / `expires_at` | Phase 3 | No concrete use case yet. Adding it before we know how to use it invites wrong defaults. |

## Consequences

- Phase 1.a schema model is fully specified before any code is written.
- Schema validation in Phase 1.a enforces the `scope: List[str]` rule and rejects non-conforming input with a `SchemaValidationError`.
- Phase 1.b anchor scoring treats missing `outcome` as zero-weight, per G7.
- Phase 3.b consolidation populates `source_entry_ids` when synthesizing semantic memories from raw episodic batches.
- A future ADR will add `ttl`/`expires_at` when decay semantics are concrete.

## Related

- ADR 0002 — LLM is always in the loop
- ADR 0003 — Library-mode concurrency
- Phase 1.a — Storage backend & schema (`workspace/2026-04-08-init-implementation/phase-1.a-storage-backend.md`)
- Review doc — `workspace/2026-04-08-init-implementation/00-trd-review.md`
