# TinyMem — Design Analysis & Recommendations

*A multi-perspective review of the TinyMem (YAH Memory Subsystem) architecture, complementing the Technical Requirements Document.*

---

## 0. Methodology

Each design dimension below is evaluated from three stances:

| Stance | Meaning |
|:---|:---|
| **PRO** | Arguments in favor; strengths, opportunities |
| **CON** | Arguments against; risks, limitations |
| **NEUTRAL / OTHER** | Trade-offs that are context-dependent, alternative framings, or open questions that neither clearly favor nor disfavor the choice |

---

## 1. Storage Backend — TinyDB (Single-File JSON Document Store)

### 1.1 PRO
- **Zero infrastructure.** TinyDB is pure Python, has no server process, and stores everything in a single `.json` file. This is the lightest possible deployment story — `pip install tinydb` and go. For a personal or single-agent use case this is ideal.
- **Human-inspectable persistence.** The memory file is plain JSON; you can `cat`, `jq`, or open it in any editor. This dramatically lowers the debugging barrier compared to SQLite blobs or binary formats.
- **Portability.** The entire brain is one file that can be copied, synced (Dropbox, git), backed up, or diffed trivially.
- **Schema flexibility.** As a document store, TinyDB doesn't punish schema changes — new fields can coexist with old entries without migrations.

### 1.2 CON
- **Performance ceiling.** TinyDB loads the *entire* JSON file into memory on open and rewrites it on every write (unless using a caching middleware). At ~1 000–10 000 entries this is fine; at 100 000+ entries, reads and writes become noticeably slow. There is no built-in indexing beyond linear scan.
- **No concurrency safety.** TinyDB does not handle concurrent writers. If two agent processes (or the main agent + the sleep cycle consolidator) write simultaneously, data corruption is possible. A file-lock or single-writer discipline must be enforced externally.
- **No built-in full-text or vector search.** The TRD acknowledges the absence of vector databases, but even basic full-text search (BM25, trigram) is missing. Tag-based and scope-based structural queries are the only retrieval mode, which limits recall for fuzzier needs.
- **Vendor lock (soft).** While TinyDB *is* JSON underneath, the `Query()` API is TinyDB-specific. If you later migrate to SQLite, Postgres+JSONB, or a hosted doc store, the query layer must be rewritten.

### 1.3 NEUTRAL / OTHER
- **SQLite as an alternative of similar weight.** `sqlite3` ships with Python's standard library (zero pip installs). It offers real indexes, WAL-mode concurrent reads, and FTS5 full-text search out of the box. The trade-off is that data is not human-readable on disk, but you gain significant query power. *Consider providing a pluggable backend interface that supports both TinyDB and SQLite, letting the user choose.*
- **Performance can be mitigated.** TinyDB's `CachingMiddleware` and custom storage backends (e.g., writing to an append-only JSONL file) can stretch the useful range. If the target is "personal agent with < 50 000 memories," TinyDB is probably sufficient for years.
- **Single-file vs. sharded.** With logical `scope` partitioning, one could shard into one TinyDB file per scope (e.g., `global.json`, `project_obsidian.json`). This improves scan performance and enables per-project portability at the cost of cross-scope querying complexity.

---

## 2. Single-Brain Architecture (One DB, Logical Scopes)

### 2.1 PRO
- **Cohesive agent identity.** A single store means the agent always has access to *everything* about itself. Cross-pollination queries ("have I seen this pattern in *any* project?") are trivial — no joins across databases.
- **Simpler operations.** Backup, migration, and corruption recovery involve exactly one file/resource.
- **Deterministic scope filtering.** Because scopes are just field values, filtering is a standard `Query()` predicate. No routing logic, no multi-database connection management.

### 2.2 CON
- **Blast radius.** A single corrupted file loses all memory across all scopes. Without backups, this is catastrophic.
- **Privacy boundaries are soft.** If the system is ever extended to multi-user or multi-tenant scenarios, logical scopes are enforced only by code discipline, not by physical isolation. An errant query could leak memories across user contexts.
- **Scaling ceiling.** As the number of scopes and total entries grows, every query scans the full dataset (TinyDB has no indexes). This is an O(N) cost for every retrieval.

### 2.3 NEUTRAL / OTHER
- **Hybrid approach.** You could keep a single-brain *index* (IDs, scopes, tags, summaries) while storing `content_full` payloads in separate per-scope files or a content-addressable store. This gives cross-scope discoverability without loading heavyweight payloads into memory.
- **Scope hierarchy.** The current design allows `"global"` and `"project:X"` as scopes. Consider formalizing a hierarchy: `global > domain:{name} > project:{name} > session:{id}`. This enables queries like "everything at or above the current project scope," which supports context inheritance and layered override patterns (similar to CSS specificity or OpenAI's state precedence rules).

---

## 3. Data Schema

### 3.1 PRO
- **Clean separation of concerns.** The `memory_class` + `consolidation_status` pair cleanly models the lifecycle from raw observation → curated knowledge, matching the research-backed episodic→semantic consolidation pattern.
- **Dual-content design (`content_summary` + `content_full`).** Enables a two-pass retrieval strategy: scan summaries cheaply, then hydrate full content only when needed. This is especially valuable for token-efficient context assembly.
- **Built-in usage tracking.** `last_accessed_at` and `access_count` provide the raw signal needed for forgetting/decay policies without additional infrastructure.

### 3.2 CON
- **No enforcement mechanism.** TinyDB does not validate schemas. The TRD says "will enforce" but that enforcement must be implemented in application code. Without it, a single malformed `record_memory()` call can insert garbage that breaks downstream queries.
- **Missing `updated_at`.** The schema has `created_at` and `last_accessed_at` but no `updated_at`. When the sleep cycle promotes a raw entry to processed or updates a semantic fact, the modification time is not tracked. This makes it impossible to answer "when was this fact last revised?"
- **`scope` type ambiguity.** Defined as `String / Array`. Having a field that can be either a scalar or array complicates every query: `Memory.scope == 'global'` won't match `["global", "project:foo"]`. Pick one type — array is more general — and standardize.
- **No `source` or `provenance` field.** When a semantic memory is synthesized from episodic entries, there's no link back to the source entries. This makes auditability and debugging of consolidation difficult.
- **No `confidence` or `salience` score.** Research on memory consolidation (and practical systems like OpenAI's state design) often include a relevance or confidence weight. Without this, all memories are treated as equally important during retrieval.

### 3.3 NEUTRAL / OTHER
- **Schema versioning.** Consider adding a `schema_version` field (integer, starting at 1) to every entry. This is trivially cheap and enables forward-compatible migrations when the schema inevitably evolves.
- **`content_full` as String vs Object.** The dual type creates serialization ambiguity — is a string a JSON-encoded payload or literal text? Recommend always storing `content_full` as an object (dict) and using a `content_type` discriminator if text blobs are needed.
- **`tags` vocabulary control.** The TRD doesn't specify whether tags are free-form or drawn from a controlled vocabulary. Free-form is more flexible but leads to drift (`"auth"` vs `"authentication"` vs `"login"`). Consider a lightweight normalization step or recommending a tagging convention in documentation.
- **Consider adding `ttl` (time-to-live).** Some memories are inherently ephemeral (e.g., "current branch is `feature/foo`"). A `ttl` or `expires_at` field allows automatic cleanup without burdening the sleep cycle with expiration logic.

---

## 4. Memory Lifecycle — Hybrid Consolidation (Fast Append + Sleep Cycle)

### 4.1 PRO
- **Decoupled fast path.** The Phase 1 fast-append guarantees near-zero latency on the hot path (active agent loop). This is critical — memory writes should never block tool execution.
- **LLM-powered synthesis.** Delegating deduplication and insight extraction to the LLM during the sleep cycle leverages the model's strongest capability (summarization, abstraction) at a time when latency doesn't matter.
- **Familiar metaphor.** The "sleep consolidation" metaphor maps directly to cognitive science's memory consolidation during sleep, making the system intuitive to explain and reason about.

### 4.2 CON
- **Sleep cycle reliability.** If the sleep cycle fails mid-batch (LLM API error, crash, timeout), partially processed entries may be left in an inconsistent state. Need a transaction or batch-commit model: mark entries as `"consolidating"` during processing, then flip to `"processed"` only on success; on failure, revert to `"raw"`.
- **LLM cost and dependency.** Every consolidation pass requires LLM API calls. For agents with high write volume, this can become expensive. Also, if the LLM service is unavailable, raw memories accumulate without bound.
- **Semantic drift during synthesis.** The LLM may misinterpret or hallucinate during consolidation, producing semantic memories that are subtly wrong. There's no human-in-the-loop review mechanism.
- **Undefined scheduling.** The TRD says "triggered by idle thresholds or a cron schedule" but doesn't specify defaults or the trigger mechanism. This is a critical implementation detail — getting it wrong leads to either constant consolidation overhead or a growing backlog of unprocessed memories.

### 4.3 NEUTRAL / OTHER
- **Incremental vs. batch consolidation.** The current design implies batch processing of all `"raw"` entries. An alternative is incremental consolidation: as each new raw entry arrives, check if it can be merged into an existing semantic cluster immediately (cheap structural match), deferring LLM-heavy synthesis only for ambiguous cases. This reduces the sleep-cycle backlog and catches obvious duplicates earlier.
- **Consolidation as optional.** For the initial MVP, consider making the sleep cycle entirely optional. Many single-session or short-lived agents may never accumulate enough raw memories to benefit from consolidation. The raw episodic entries, filtered by recency and tags, may be sufficient for months of use.
- **User review checkpoint.** Consider a `consolidation_status: "pending_review"` state that queues synthesized memories for user approval before they become authoritative semantic memories. This adds friction but prevents hallucinated consolidation from polluting the knowledge base.
- **Rolling consolidation window.** Rather than processing *all* raw entries, process only entries older than N hours/days. Very recent entries may still be evolving (e.g., a multi-step debugging session) and consolidating too early loses context.

---

## 5. Query Interface — TinyDB `Query()` (Replacing jq)

### 5.1 PRO
- **Pure Python, no external dependencies.** The move from `jq` (a system binary) to TinyDB's `Query()` removes a non-Python dependency, simplifying installation and cross-platform support.
- **Type-safe and composable.** TinyDB queries are Python expressions, which means IDE autocomplete, type checking, and easy composition with boolean operators.
- **Lower LLM complexity.** The agent never needs to generate `jq` filter strings — a known source of brittleness per the research survey. Queries are defined in application code, not generated by the model.

### 5.2 CON
- **Limited expressiveness.** TinyDB `Query()` supports equality, comparisons, `test()` (regex), `any()`/`all()` on arrays, and boolean combinators. It lacks aggregation (`GROUP BY`, `COUNT`, `SUM`), sorting within queries, projection (selecting specific fields), and joins. Complex analytics must be done in post-processing Python code.
- **No streaming.** Every `db.search()` call returns *all* matching documents in a list. For large result sets, there's no cursor, pagination, or streaming API. This can cause memory spikes.
- **Loss of the jq debugging story.** The research survey emphasized jq's strength as a standalone debugging and introspection tool — operations teams can `jq '.[] | select(.scope=="global")' brain.json` directly. With TinyDB as the query interface, ad-hoc inspection requires Python or falling back to raw jq on the file anyway.

### 5.3 NEUTRAL / OTHER
- **Layered query strategy.** Consider a design where TinyDB `Query()` is the internal engine but a thin query-builder abstraction sits above it, translating a declarative filter DSL (scope + tags + recency + memory_class) into the appropriate TinyDB calls. This abstraction could later be retargeted to SQLite or another backend without changing caller code.
- **jq as a *secondary* interface.** Since the underlying file is JSON, you could still offer jq-based shell commands (a CLI mode for `tiny-memory query --jq '.[]'`) for power users and debugging, without requiring jq for normal agent operation. Best of both worlds.
- **Semantic search gap.** Neither TinyDB `Query()` nor `jq` can do semantic similarity search. If this is ever needed (even lightweight, like BM25), it must be layered on top. Python libraries like `rank-bm25` or `whoosh` could provide this without a full vector DB.

---

## 6. TOON Serialization for Context Injection

### 6.1 PRO
- **Significant token savings.** 30–60% reduction vs pretty-printed JSON is well-documented. For an agent injecting 20–50 memory entries per turn, this is the difference between fitting in context and not.
- **Clean architectural boundary.** TOON is applied only at the serialization edge (storage format remains JSON). This is the recommended best practice and avoids coupling the storage layer to a prompt format.
- **Future-proof.** Because TOON is a lossless, reversible encoding of JSON, you can swap it for any future token-efficient format without touching the storage or query layers.

### 6.2 CON
- **Ecosystem maturity.** TOON libraries exist but are not battle-tested at scale. Bugs in the TOON encoder could silently corrupt the data the LLM sees, causing subtle behavioral regressions that are hard to diagnose.
- **Model familiarity.** LLMs are trained overwhelmingly on JSON (and YAML, Markdown). TOON is a niche format. While benchmarks show comparable or better accuracy, there's a risk of edge cases where certain models misparse TOON, especially for deeply nested or mixed-type structures.
- **Debugging opacity.** When inspecting prompt logs, TOON is harder for humans to read than JSON. Debugging "what did the model see?" requires mentally decoding TOON or round-tripping it back to JSON.
- **Dependency on a third-party library.** Adding `toon` as a dependency introduces a supply-chain risk and a maintenance surface that you don't control.

### 6.3 NEUTRAL / OTHER
- **TOON as opt-in.** The safest approach is to make TOON the *default* but allow a `serialization_format: "json" | "toon" | "yaml"` config switch. During development and debugging, you use JSON; in production, TOON. This costs almost nothing to implement.
- **Measure actual savings in your schema.** TOON's token savings are highest for flat, uniform objects (tabular data). Agent memory entries with varying `content_full` depths may see savings closer to the lower end (20–25%). Benchmark with real TinyMem data before committing.
- **Markdown as an alternative.** For very simple memory structures, Markdown with headers and bullet points can be more token-efficient than JSON *and* more native to LLM training data. For example, a memory entry could be serialized as:

  ```
  ## [episodic] 2026-03-15 — project:obsidian_plugin
  Implemented file watcher using chokidar; inotify had platform issues.
  Tags: file-watching, node, cross-platform
  ```

  This is maximally token-efficient and perfectly legible to any model. The downside is that it sacrifices structural round-trippability.
- **Hybrid serialization.** Different `memory_class` entries may benefit from different serialization. Semantic memories (short, structured facts) serialize well as TOON. Episodic memories (verbose logs) might be better summarized into natural language rather than serialized structurally at all.

---

## 7. Short-Term Memory — Excluded from the Database

### 7.1 PRO
- **Correct architectural boundary.** Short-term memory (recent turns, scratchpad, working variables) is inherently volatile and tied to a specific execution context. Persisting it to disk adds latency and complexity for data that will be discarded in minutes.
- **Separation of concerns.** The database contains only durable, queryable knowledge. This keeps the store clean and prevents transient noise from polluting long-term queries.
- **Framework flexibility.** Most agent frameworks (LangChain, OpenAI SDK) already manage short-term context via conversation buffers. TinyMem doesn't need to duplicate this.

### 7.2 CON
- **Session-continuity gap.** If the agent process crashes or the user switches devices mid-session, all short-term memory is lost. There's no mechanism to "resume where I left off" across process restarts.
- **Ill-defined promotion boundary.** The TRD doesn't specify *when* or *how* short-term observations get promoted to episodic database entries. Who decides? The agent itself (via `record_memory()`)? An automatic trigger after N turns? This is a critical design gap.
- **Summary context for consolidation.** The sleep cycle needs context to understand raw entries. If the short-term buffer that surrounded a raw entry is gone, consolidation may produce worse summaries due to missing conversational context.

### 7.3 NEUTRAL / OTHER
- **Optional session persistence.** Consider a lightweight `session_buffer` table in TinyDB (or a separate temp file) that saves the last N turns per session. On clean shutdown, this is flushed; on crash recovery, the agent can reload its last session state. This adds minimal complexity and solves the crash-recovery problem.
- **Explicit `record_memory()` as the promotion gate.** The simplest model is: nothing enters the database unless the agent (or the orchestrator) explicitly calls `record_memory()`. This makes promotion a conscious, auditable act. The downside is that important observations may be missed if the agent doesn't recognize their significance in real-time.
- **Auto-recording heuristic.** A middle ground: automatically record an episodic entry at certain lifecycle boundaries (end of tool call, end of user turn, end of task). This captures a baseline of events without requiring the agent to decide what's worth remembering.

---

## 8. Missing Dimensions — Recommended Additions

### 8.1 Forgetting / Decay Policy

**Current state:** The schema tracks `access_count` and `last_accessed_at` but the TRD defines no policy for using them.

| Stance | Analysis |
|:---|:---|
| **PRO** | A decay mechanism prevents unbounded memory growth — the defining challenge of long-term agent memory. Even a simple policy (archive entries not accessed in 90 days, or whose `access_count` < 2 after 30 days) would suffice for v1. |
| **CON** | Aggressive decay risks deleting memories that are rare but critical (e.g., a one-time security incident). Tuning thresholds requires empirical data you don't have yet. |
| **NEUTRAL** | Start with soft-delete (a `status: "archived"` flag) rather than physical deletion. Archived entries are excluded from default queries but remain recoverable. Add a `tiny-memory gc` CLI command for explicit purging. |

### 8.2 Concurrency and Locking

**Current state:** Not addressed in the TRD.

| Stance | Analysis |
|:---|:---|
| **PRO** | For a single-agent personal tool, concurrency may simply not be a problem — one Python process, sequential execution. Solving it prematurely adds complexity. |
| **CON** | The sleep cycle is explicitly described as asynchronous/background. If it runs in a separate process or thread while the agent is active, you *will* have concurrent access. TinyDB is not concurrent-safe. |
| **NEUTRAL** | Simple solution: use `filelock` (a Python library) to wrap all TinyDB read/write operations. Alternatively, use an in-process async queue: the main loop and sleep cycle run in the same event loop but never touch the DB simultaneously. Document the chosen strategy explicitly. |

### 8.3 Schema Migration and Versioning

**Current state:** Not addressed.

| Stance | Analysis |
|:---|:---|
| **PRO** | As a document store, TinyDB tolerates missing fields gracefully — new queries just don't match old entries that lack the new field. This buys time before formal migration is needed. |
| **CON** | Without versioning, it's impossible to distinguish between "this entry was created before we added `confidence`" and "this entry intentionally has no `confidence`." Over months of active use, schema drift will make old entries unreliable. |
| **NEUTRAL** | Add a `_schema_v: int` field to every entry (defaults to 1). On load, run a lightweight migration function that adds missing fields with safe defaults for entries with older schema versions. This is a few lines of code and eliminates an entire class of future bugs. |

### 8.4 Semantic / Fuzzy Retrieval

**Current state:** The design explicitly excludes vector databases, relying on scope + tags + text matching.

| Stance | Analysis |
|:---|:---|
| **PRO** | For a lightweight system, structural queries on scopes and tags cover 80%+ of recall needs. The `content_summary` field enables fast keyword scanning. Avoiding embeddings keeps the dependency tree tiny. |
| **CON** | There will be queries the agent *cannot* answer efficiently: "have I encountered something like this error before?" where the relevant memory uses different terminology. Without any fuzzy matching, these queries return nothing. |
| **NEUTRAL** | Consider a lightweight middle ground that avoids full vector DBs:<br/>• **BM25 index** via `rank-bm25` (pure Python, ~50 lines to integrate) over `content_summary` + `tags`.<br/>• **TF-IDF + cosine** via `scikit-learn` for a minimal "semantic-ish" search.<br/>• **Embedding-optional plugin**: allow users to `pip install tiny-memory[semantic]` to enable a small local embedding model (e.g., `sentence-transformers/all-MiniLM-L6-v2`) as an opt-in enhancement.<br/><br/>This preserves the "batteries-not-required" philosophy while offering a path to semantic search for users who want it. |

### 8.5 Observability and Debugging

**Current state:** Not addressed beyond human-inspectable JSON files.

| Stance | Analysis |
|:---|:---|
| **PRO** | JSON-on-disk is already the strongest observability primitive: `cat`, `jq`, `grep`, `wc -l` all work. For a personal tool, this may be enough. |
| **CON** | In active development, you'll want to answer questions like: "Which memories were injected in this turn?", "Why did the agent not recall fact X?", "How many tokens did TOON save?" Without logging at the retrieval layer, these require manual correlation. |
| **NEUTRAL** | Add structured logging (Python `logging` module with JSON formatter) at key points: `record_memory()`, every `db.search()`, every `serialize_for_context()` call. Log the query, number of results, and token count of the serialized output. This is lightweight, opt-in, and invaluable for debugging. Consider a `tiny-memory stats` CLI command that reports: total entries by scope/class/status, average content_summary length, access frequency distribution, and estimated DB size. |

### 8.6 Security and Privacy

**Current state:** Not addressed.

| Stance | Analysis |
|:---|:---|
| **PRO** | For a single-user, local file, the OS filesystem permissions are the security boundary. This is simple and appropriate for the target use case. |
| **CON** | The memory file may contain sensitive data (API keys in tool outputs, personal information in transcripts, proprietary code snippets). If the file is synced via Dropbox/git or accessed by other tools, this data is exposed. |
| **NEUTRAL** | Document the threat model explicitly: "TinyMem assumes a single-user, local environment. The memory file should be treated as sensitive data." Consider: <br/>• A `sensitive: bool` tag on entries that should never be serialized into LLM context (e.g., entries containing credentials).<br/>• Optional at-rest encryption via `cryptography.fernet` with a user-provided key.<br/>• A `tiny-memory redact` command that strips sensitive entries before sharing or syncing. |

### 8.7 CLI and Developer Experience

**Current state:** Not addressed (only Python API defined).

| Stance | Analysis |
|:---|:---|
| **PRO** | A CLI transforms TinyMem from a library into a tool. Commands like `tiny-memory search --scope global --tags debugging`, `tiny-memory stats`, `tiny-memory consolidate --dry-run`, `tiny-memory export --format toon` make the system useful outside of agent code. |
| **CON** | A CLI is a separate surface area to maintain, test, and document. For a v1, it may be premature. |
| **NEUTRAL** | Use `click` or `typer` (a single dependency) to create a minimal CLI with 4–5 commands: `record`, `search`, `stats`, `consolidate`, `export`. This doubles as a testing and debugging tool during development and becomes a product feature for power users. |

### 8.8 Multi-Agent and Shared Memory

**Current state:** The design assumes a single agent ("Doros"). Not addressed for multi-agent scenarios.

| Stance | Analysis |
|:---|:---|
| **PRO** | Scoping to single-agent keeps the design simple and avoids a large class of distributed systems problems (consistency, conflict resolution, access control). |
| **CON** | Multi-agent architectures are increasingly common. If multiple agents share a brain (e.g., a planning agent and an execution agent), the current design has no mechanism for: (a) attributing memories to specific agents, (b) resolving conflicting updates, or (c) controlling which agent sees which memories. |
| **NEUTRAL** | A forward-compatible minimal addition: add an `agent_id` field to the schema. Default to a single value (`"default"`) for the single-agent case. This costs nothing but enables multi-agent partitioning later without schema migration. |

---

## 9. Architectural Alternatives Comparison

For completeness, here is how TinyMem's choices compare with alternative approaches at each layer:

| Layer | TinyMem Choice | Alternative A | Alternative B |
|:---|:---|:---|:---|
| **Storage** | TinyDB (JSON file) | SQLite + JSON columns | Append-only JSONL file |
| **Querying** | TinyDB `Query()` | SQL via `sqlite3` | jq over raw JSON |
| **Serialization** | TOON | Compact JSON (`json.dumps(separators=(',',':'))`) | Markdown templates |
| **Short-term** | In-memory (excluded) | Session-scoped DB table | Redis / in-process LRU |
| **Semantic search** | None (by design) | BM25 via `rank-bm25` | Local embeddings via `sentence-transformers` |
| **Consolidation** | LLM sleep cycle | Rule-based dedup (no LLM) | Continuous incremental merge |

**Recommendation:** TinyMem's choices are coherent and well-suited for the stated goal (lightweight, single-user, drop-in). The main risks are at the boundaries: concurrency, schema evolution, and the gap between structural and semantic retrieval. Addressing these three with minimal additions (filelock, schema versioning, optional BM25) would significantly harden the system without violating the "lightweight" principle.

---

## 10. Prioritized Implementation Roadmap Suggestion

Based on the analysis above, here is a suggested phasing:

### Phase 0 — Foundation (MVP)
1. TinyDB storage with the defined schema + `_schema_v` and `updated_at` fields
2. `record_memory()` and basic `search()` (scope + tags + memory_class)
3. `serialize_for_context()` with JSON output (TOON deferred)
4. File-lock wrapper for concurrency safety
5. Standardize `scope` as always-array and `content_full` as always-dict

### Phase 1 — Usability
6. TOON serialization (opt-in, configurable)
7. Minimal CLI: `record`, `search`, `stats`
8. Structured logging at read/write boundaries
9. Soft-delete / archival for decay

### Phase 2 — Intelligence
10. Sleep cycle consolidation (batch, with `"consolidating"` intermediate state)
11. BM25 lightweight search over summaries+tags (optional dependency)
12. `tiny-memory consolidate --dry-run` for inspecting proposed merges

### Phase 3 — Hardening
13. Schema migration runner
14. Optional encryption at rest
15. Multi-agent `agent_id` support
16. Pluggable backend interface (TinyDB ↔ SQLite)

---

## 11. Summary of Key Recommendations

| # | Recommendation | Rationale | Effort |
|:---|:---|:---|:---|
| 1 | Add `updated_at`, `_schema_v`, `agent_id` fields | Prevents future migration pain | Low |
| 2 | Standardize `scope` as always-array | Eliminates query ambiguity | Low |
| 3 | Add file-lock around TinyDB access | Prevents corruption from sleep cycle | Low |
| 4 | Make TOON opt-in with a config switch | De-risks debugging | Low |
| 5 | Add `"consolidating"` intermediate status | Prevents mid-batch data loss | Low |
| 6 | Define explicit promotion heuristic for STM→episodic | Closes the most critical design gap | Medium |
| 7 | Add lightweight BM25 search as optional | Bridges the semantic retrieval gap cheaply | Medium |
| 8 | Provide a CLI with 4–5 commands | Improves DX and debuggability | Medium |
| 9 | Add structured logging at retrieval layer | Essential for prompt debugging | Medium |
| 10 | Consider a pluggable backend interface early | Future-proofs against TinyDB limitations | Medium |

---

*This analysis is intended to complement, not replace, the TRD. The TRD defines **what** the system is; this document examines **whether** each choice is optimal and **what else** should be considered.*
