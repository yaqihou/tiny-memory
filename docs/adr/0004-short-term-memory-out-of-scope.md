---
name: "ADR 0004 — Short-term memory lives in the context window"
description: "Research-backed scope boundary: TinyMem only manages durable cross-session memory. Working/short-term memory is the host agent's context window, which modern LLMs are increasingly capable of holding in full."
id: 20260409-0004-short-term-memory-out-of-scope
version: 1
status: stable
tags: [adr, scope, research-position, short-term-memory, context-window]
context_dependencies:
  - dev-refs/03-design-analysis.md
  - dev-refs/04-anchor-chain-innovation.md
last_updated: 2026-04-09T00:00:00Z
---

# ADR 0004: Short-term Memory Is Outside TinyMem's Scope

- **Status**: Accepted
- **Date**: 2026-04-09

## Context

`03-design-analysis.md` §7 raised concerns about short-term memory (session buffers, working scratchpad, crash recovery of in-progress conversations). The classic tripartite memory model (Atkinson & Shiffrin 1968; carried into AI agents by CoALA and others) prescribes:

- **Short-term / working memory** — current turn, scratchpad, immediate context
- **Episodic memory** — timestamped event logs
- **Semantic memory** — durable facts and learned patterns

`dev-refs/04-anchor-chain-innovation.md` is silent on short-term memory; it focuses exclusively on episodic and semantic. This ADR makes that silence intentional and defends the choice.

## Decision

**TinyMem manages only durable cross-session memory. Working/short-term memory is the host agent's responsibility and should live in the agent's context window.**

Rationale — this is a **deliberate bet on modern long-context LLMs**:

1. When the tripartite model was formulated, context windows were ~2k–4k tokens. Short-term memory had to be externalized because it couldn't fit. Today's production models support 128k → 1M → 10M-token contexts, and the trend is monotonic.
2. External short-term buffers introduce a read-write path the agent has to reason about ("should I read from the buffer?"), which adds failure modes that in-context memory doesn't have.
3. Durable memory is the genuinely hard problem. It requires *compression, consolidation, retrieval* — exactly what TinyMem's anchor+chain mechanism is built for. Short-term memory requires none of that; it just needs to fit in the prompt.
4. Keeping TinyMem scoped means the anchor and chain mechanisms stay focused on the retrieval/consolidation problem they're designed to solve, instead of being stretched to also handle ephemeral session data.

**Concretely:**

- TinyMem provides no session buffer, no scratchpad API, no "restore session state" operation.
- The only promotion path into TinyMem is an explicit `record_memory()` call made by the agent when it decides something is worth keeping across sessions.
- Crash recovery of in-progress conversations is the agent framework's problem (LangGraph, OpenAI Agents SDK, OpenCode, etc. all provide this in various forms).

## Consequences

- **Simpler scope.** TinyMem's public API contains nothing related to session lifecycle.
- **No confusion about what TinyMem is for.** It is a durable memory subsystem, not a general-purpose agent state store.
- **Dependency on context-window growth.** If the trend toward larger context windows reverses (unlikely but possible), this bet may need re-evaluation.

## Re-evaluation trigger

Reconsider this ADR if **any** of the following becomes true:

1. Frontier model context windows stop growing or actively shrink for cost reasons, forcing agents to re-externalize short-term memory.
2. Use cases emerge where working scratchpad data is valuable across sessions but not valuable enough to warrant full `record_memory()` semantics (i.e., a genuine "session continuity" need that isn't durable memory).
3. Host agent frameworks *without* built-in session management become the dominant deployment target, leaving crash recovery as an unmet need.

None of these look likely as of 2026-04, but we should revisit annually.

## Related

- ADR 0002 — LLM is always in the loop
- TRD §1 and §7 (phased roadmap, Phase 1 MVP scope)
- 03-design-analysis §7 (Short-term memory excluded from the database)
