---
name: "TRD review — 04-anchor-chain-innovation.md"
description: "Review of the TinyMem TRD cross-referenced against dev-refs/01 and 03. Lists confirmations, implementation-blocking gaps (G1–G7), and discussion points (D1–D6)."
id: 20260408-0001-trd-review
version: 2
status: iterating
tags: [workspace, review, trd, gaps]
context_dependencies:
  - dev-refs/01-literature-survey.md
  - dev-refs/03-design-analysis.md
  - dev-refs/04-anchor-chain-innovation.md
  - docs/adr/0002-llm-always-in-the-loop.md
last_updated: 2026-04-09T00:00:00Z
---

# TRD Review — `04-anchor-chain-innovation.md`

*Reviewed 2026-04-08. Cross-referenced against `01-literature-survey.md` and `03-design-analysis.md`.*

The TRD is detailed, internally consistent, and research-grounded. The anchor + chain mechanism is well-motivated, the novelty claims are credible, and the phased roadmap is realistic. This document lists the items that still need clarification *before* implementation starts in earnest.

---

## 1. Confirmations (agreed, no action needed)

- **Hybrid anchor approach** (predefined dimensions + free-form `context_cues`) balances queryability and flexibility. ✅
- **Separate chain table** (not embedded arrays) is the right call for graph semantics and lifecycle independence. ✅
- **Directed / undirected + free-form `note`** is superior to a fixed link-type enum. ✅
- **Library-first, server-later** strategy with `StorageBackend` protocol is sound and keeps migration mechanical. ✅
- **TinyDB for Phase 0–1, DuckDB for Phase 2+** is a reasonable progression. SQLite was also an option (03-design §1.3) but DuckDB's columnar engine and native JSON types make it the better Phase 2 target.
- **Phase 0 MVP scope** (Section 7 of TRD): schema with anchors, multi-dimensional scoring, canonical vocabulary, `StorageBackend` protocol. ✅
- **Weighted multi-dimensional overlap as the Phase-0 semantic similarity** (§3.9.3 Approach 1) — correct default; embedding plugin is rightly deferred to Phase 2.
- **Canonical vocabulary with normalization** (§3.2) is confirmed as a core design pillar.

---

## 2. Gaps — must resolve before Phase 1

These are implementation-blocking. Each should be captured in an ADR before coding starts.

### G1. Schema fields missing from 04 that 03 flagged

`03-design-analysis.md` §3.2 / §8.3 raised several schema issues that `04` does not address:

| Field | 03 recommendation | 04 status |
|:---|:---|:---|
| `updated_at` | Add it, needed for "when was this fact last revised?" | Not present |
| `schema_version` (or `_schema_v`) | Add for forward-compatible migration | Not present |
| `status` (active/archived) | Soft-delete for decay policy | Not present |
| `provenance` / `source_ids` | Link consolidated entries back to raw sources | Not present (implied by chain table but never formalized) |
| `ttl` / `expires_at` | For inherently ephemeral memories | Not mentioned |

**Action**: Decide each field's inclusion before Phase 1.a. Proposal:
- `updated_at`, `schema_version`, `status` → **include from day one** (trivial cost, high future value).
- `ttl` → defer (Phase 3); document decision.
- `provenance` → **include** as `source_entry_ids: List[str]` on consolidated entries (populated by the sleep cycle).

### G2. Anchor auto-population fall-back tree

§2.1 describes three creation mechanisms (agent-inferred, rule-based defaults, consolidation-enriched) but doesn't specify the **decision order** when `record_memory()` is called without an explicit anchor.

**Framing correction** (see ADR 0002): TinyMem assumes an LLM is always upstream — the agent *is* an LLM. The question is **not** "is an LLM available?" but "does the agent pass its own reasoned anchor, or let the library apply cheap structural defaults?" Either way, the LLM's reasoning is already in the loop — it just happens either (a) *before* the `record_memory()` call (the agent constructs the anchor itself, possibly guided by a dedicated anchor-authoring Agent Skill), or (b) *after*, during the sleep cycle.

**Action**: Define a simple, documented anchor-resolution order in Phase 1.b:
1. **Caller-provided** — if the agent passes `anchor` in the tool call, normalize it against the canonical vocabulary/synonym map and store as-is. This is the common case and the preferred path. The agent can also be guided by an optional **anchor-authoring Agent Skill** that shares domain knowledge about anchor dimensions, vocabulary, and best practices.
2. **Rule-based defaults** — if the agent omits the anchor (choosing speed over richness for a routine write), the library fills in sparse defaults from structural signals: `scope` → `domain`, `tags` → `topic`, tool-call context → `activity`. The entry is flagged `_meta.needs_enrichment=True`.
3. **Sleep-cycle enrichment** — the sleep cycle later enriches `needs_enrichment=True` entries using LLM reasoning (Phase 3.b).

The library itself never calls an LLM at write time. "LLM-assisted anchor inference" is the agent's own decision, made *before* it calls `record_memory()`.

### G3. Write-counter persistence

§6.6 says the lazy-trigger counter is "persisted in the memory store metadata" but doesn't say *where*. Options:
1. A singleton `_meta` document inside the TinyDB memories table.
2. A separate `tinymem.metadata.json` sidecar file.
3. A dedicated TinyDB table (`metadata` table).

**Proposal**: Option 3 (dedicated table). Cleanest separation, no risk of the counter row being returned by a memory query.

### G4. Library-mode concurrency semantics

§3.6 and §6.2 mention `filelock` for write safety, but during the ~2–5 second consolidation pass *the lock is held*. This blocks concurrent tool calls. For Phase 0 this is acceptable, but needs to be **documented as a known limitation** in both the README and `CLAUDE.md`.

**Action**: ADR stating the Phase 0 locking policy ("exclusive writer, readers block during write, consolidation holds the lock for its entire pass — target ≤ 5s, max 10s").

### G5. Short-term memory boundary (research position)

`03-design-analysis.md` §7 raises the question of session buffers and crash recovery. `04` is silent on this — it assumes short-term memory is handled by the host agent framework.

**Framing**: This is better understood as a **research position**, not just a scope boundary. As context windows continue to grow (128K → 1M → 10M tokens), working/short-term memory can increasingly live in the context itself, eliminating the need for a dedicated short-term buffer in TinyMem. The tripartite model (short-term / episodic / semantic) was conceived when context windows were small; with modern long-context models, the "short-term" tier collapses into "the current context window." TinyMem deliberately bets on this trend and focuses exclusively on *durable, cross-session* memory.

**Action**: ADR 0004 captures this as a deliberate design + research position: *"TinyMem does not manage short-term context. Working/session memory lives in the agent's context window, which modern LLMs are increasingly capable of holding in full. The only promotion path into TinyMem is an explicit `record_memory()` call."* The ADR should include a brief discussion of the assumption (context windows will keep growing) and a re-evaluation trigger (what would cause us to change our mind — e.g., if future agents need cross-session continuity for working scratch data that wouldn't fit or would be wasteful to keep in the prompt).

### G6. `scope` type consistency

`03` §3.2 flagged that `scope: String | Array` is ambiguous. The `04` examples use the array form (`["project:tiny-memory"]`) but never mandate it.

**Action**: Mandate **`scope: List[str]`** always. Single-scope entries use a one-element list. Enforce in schema validation.

### G7. `outcome` dimension isn't universal

`04` §2.1 anchor table says `outcome` generalizes to "research question answered, decision made, negotiation completed." But for *passive observations* ("user mentioned their name is Alex"), `outcome` doesn't really apply.

**Action**: Make `outcome` truly optional with no default. Schema validator accepts missing `outcome`. Scoring function treats missing `outcome` as a neutral (zero contribution, don't penalize).

---

## 3. Discussion points — open questions

These are not blocking but deserve explicit resolution.

### D1. LLM dependency for consolidation (resolved: LLM is required)

**Resolution**: Per ADR 0002, the LLM is *always* in the loop. Consolidation is therefore implemented as an LLM-powered pass with no defensive fallback. Structural operations (content-hash dedup, chain strength decay, weak-link pruning) still happen — they're just part of the pass, not a separate "headless mode."

Concretely:
- The consolidation pass combines (a) cheap structural bookkeeping that doesn't need reasoning (decay, pruning, dedup by content hash) and (b) LLM-powered enrichment (anchor filling, chain discovery with `note`, raw → semantic synthesis). Both run every pass; neither is optional.
- Tests use a `FakeClient` returning fixture responses. That is the only "LLM-free" execution of consolidation, and it exists solely for deterministic unit testing.
- If the library is invoked without a configured `LLMClient`, calling `consolidate()` raises `ConsolidationNotConfigured` with an actionable error message. It does not silently fall back to a structural-only mode.

### D2. `access_count` update cost

Updating `last_accessed_at` / `access_count` on every read requires a write. Under `filelock`, this serializes reads. Options:
- Batch updates in memory, flush on close / every N reads.
- Only update on explicit "promoted" reads (the entry was actually used by the LLM, not just scanned).
- Skip tracking entirely in Phase 0; add in Phase 2 with the DuckDB backend.

**Proposal**: Batch in-memory; flush at end of `recall_memory()` call. Phase 1.a to own this.

**Tiny-mode context**: In library mode we assume a simple deployment — a single agent process, one `recall_memory()` at a time. File-level locking during a batched flush is acceptable (microseconds, not seconds). Concurrent multi-agent access is explicitly a *server mode* problem; that's the killer feature of Section 6.2 and it's when TinyMem graduates from "tiny" to "system-wide persistent memory service." In the server, the adjacency index and access counters stay in RAM and never touch a filelock.

**Server mode / non-LLM clients**: One implication of ADR 0002 (LLM always in the loop) is that the server explicitly does *not* serve deterministic scripts. Its contract is "HTTP endpoint for LLM-driven agents." Admin/maintenance scripts (backup, export, migration) talk to a separate read-only admin API, never through the agent-facing endpoints. This keeps the behavioral assumptions uniform: every query that mutates state or burns retrieval budget is ultimately sourced from an LLM's reasoning.

### D3. Token budget strategy in Stage 3 (Context Assembly)

§2.3 describes Stage 3 as "Token budget check (serialize to TOON, measure)" but no algorithm is given. Concrete questions:
- What is the default budget? (Recommend: configurable, e.g., 2000 tokens for memory injection.)
- If the top-K by score doesn't fit, do we drop the lowest-ranked, summarize, or truncate `content_full`?
- Do different `memory_class` values get budget quotas (e.g., 60% semantic, 30% episodic, 10% procedural)?

**Proposal**: Phase 2 feature. Start with "fill by score order until budget exhausted; never truncate individual entries (drop instead)."

### D4. Test-set creation for Recall@K / Precision@K

§4.1 says "create 20–50 test scenarios manually" but manual labeling of queries × memories is labor-intensive. Options:
- Bootstrap from scenarios A–D in the TRD (§5) — those are already labeled.
- Use an LLM as an evaluator ("LLM-as-judge" pattern) to scale labeling.
- Adapt existing benchmarks like MTEB's retrieval tasks.

**Proposal**: Phase 4 will use (a) the TRD scenarios as a hand-labeled seed set, plus (b) LLM-as-judge for scaling. Both are documented in the benchmark manifest.

### D5. Embedding plugin interface

§3.9.2 sketches an anchor-level embedding plugin for Phase 2. Should the interface be defined now (even as a no-op) so Phase 1 code doesn't hard-code the structural-only path?

**Proposal**: Yes. Define `SimilarityProvider` protocol in Phase 1.b with one implementation (`StructuralSimilarity`). Phase 2 adds `EmbeddingSimilarity` without touching call sites.

### D6. Idempotency / deduplication key

§6.4 mentions "idempotent operations where possible" and client-provided IDs, but doesn't define a content-hash dedup key. Two agents recording "the CI passed" in the same session would create duplicates.

**Proposal**: Phase 1.a — compute `content_hash = sha256(normalized(summary + content_full + scope))`. On `record_memory()`, if `content_hash` already exists in the same scope within the last N minutes, return the existing ID instead of creating a duplicate. This is cheap and catches the common case.

---

## 4. Items we're deferring

Things that appear in the TRD but are explicitly not Phase 0–1 work:

- **Server mode / HTTP API / DuckDB backend** (§6.2) → Phase 2+
- **Optional anchor-level embedding** (§3.9.2) → Phase 2+
- **Schema migration tooling** — Phase 3+ once `schema_version` is in use.
- **Multi-tenant / auth** — Phase 3+ when the server exists.
- **`ttl` / expiration** — Phase 3
- **`status: archived` decay GC** — Phase 3

---

## 5. Action items extracted from this review

Each of these gets captured as either an ADR, a task in Phase 1, or a deferred note:

| # | Item | Destination |
|:---|:---|:---|
| — | **LLM is always in the loop** (foundational principle) | ADR 0002 ✅ (written) |
| G1 | Add `updated_at`, `schema_version`, `status`, `source_entry_ids` | ADR 0005 + Phase 1.a schema |
| G2 | Anchor auto-population: agent-provided → rule-based defaults → sleep-cycle enrichment | Phase 1.b |
| G3 | Write-counter in dedicated `metadata` table | Phase 1.a |
| G4 | Document library-mode locking limitation | ADR 0003 + README |
| G5 | Short-term memory lives in the context window (research position) | ADR 0004 |
| G6 | Mandate `scope: List[str]` | Phase 1.a schema validator |
| G7 | Make `outcome` truly optional (generalize beyond coding) | Phase 1.b scoring |
| D1 | Consolidation requires LLM — no structural-only fallback | Phase 3.b (reflects ADR 0002) |
| D2 | Batched access-count updates; server-mode upgrade path documented | Phase 1.a |
| D3 | Token-budget strategy | Phase 2 |
| D4 | Benchmark labeling plan | Phase 4 |
| D5 | `SimilarityProvider` protocol defined now | Phase 1.b |
| D6 | Content-hash dedup on `record_memory` | Phase 1.a |
