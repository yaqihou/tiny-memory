---
name: "ADR 0002 — LLM is always in the loop"
description: "Foundational design principle: TinyMem exists exclusively to serve LLM agents. No defensive code paths for the LLM being unavailable; consolidation requires a configured client."
id: 20260408-0002-llm-always-in-the-loop
version: 1
status: stable
tags: [adr, foundational-principle, llm, agent-design]
context_dependencies:
  - dev-refs/04-anchor-chain-innovation.md
last_updated: 2026-04-09T00:00:00Z
---

# ADR 0002: LLM Is Always in the Loop

- **Status**: Accepted
- **Date**: 2026-04-08

## Context

Early drafts of the implementation plan treated "the LLM might be unavailable" as a real failure mode, leading to defensive design: structural-only consolidation fallbacks, rule-first anchor inference, conditional code paths gated on "is an LLM configured?". This defensive framing was imported from general-purpose library design and does not match TinyMem's actual deployment context.

TinyMem is not a general-purpose document store. It exists to serve **an LLM agent** — an agent that is, by definition, always present and always the one calling into the library. There is no realistic TinyMem use case where a deterministic script (no LLM at all) needs to read or write memories; such a script would not benefit from anchors or chains in the first place.

## Decision

**TinyMem is designed exclusively for LLM-driven agent use. An LLM is assumed to be always available upstream of every call.**

Concrete consequences:

1. **No "LLM unavailable" fallback paths** in the library. Tests use a `FakeClient` that returns fixture responses, but production code never needs a structural-only mode.
2. **Consolidation requires an LLM.** The sleep cycle's anchor enrichment, chain discovery, and vocabulary harmonization all rely on LLM reasoning. If a user somehow invokes TinyMem without a configured LLM client, consolidation raises rather than silently degrading.
3. **Anchor inference at write time is the agent's job, not the library's.** The library does not call the LLM during `record_memory()`. Instead:
   - If the agent passes a complete `anchor`, the library normalizes and stores it.
   - If the agent omits the anchor, the library fills in sparse defaults from structural signals (`scope`, `tags`, tool-call context) and marks the entry for sleep-cycle enrichment later.
   - The agent — which is always an LLM — is responsible for deciding whether to pre-populate rich anchors based on its current reasoning, or defer to rule-based defaults for efficiency. This is a *performance* choice the agent makes, not an availability concern.
4. **The Agent Skill is the primary user-facing interface.** The LLM learns how to use TinyMem through the Skill document in `docs/skill/SKILL.md`. Future extension: a dedicated "anchor-authoring Skill" that shares domain knowledge about anchor dimensions, vocabulary, and best practices with the reasoning LLM.
5. **Server mode does not change this.** The HTTP server still serves LLM agents. It does not expose a "script-friendly API" — every caller is expected to be, or to be driven by, an LLM. Non-LLM scripts interacting with the server (e.g., backup tools, migration scripts) are allowed but use a separate read-only admin interface.

## Consequences

- **Simpler code paths.** No conditional "if llm else rule-based" branches in consolidation.
- **Less ambiguous behavior.** Every retrieval run assumes the same prerequisites.
- **Clearer scope.** TinyMem does not try to be a universal JSON store — it is an *agent memory subsystem*, full stop.
- **Testing strategy.** Unit tests use a `FakeClient` returning canned responses; integration tests gated behind a real LLM env var (`TINYMEM_INTEGRATION_LLM=1`).
- **Library imports no LLM SDK.** The `LLMClient` protocol lives in `src/tinymem/consolidation/llm_client.py`; concrete adapters (`OpenAIClient`, `AnthropicClient`) are optional extras installed by the user.

## Related

- ADR 0003 — Library-mode concurrency (to be written)
- ADR 0004 — Short-term memory is outside TinyMem's scope (to be written)
- ADR 0005 — Schema fields from 03-design-analysis not in 04-TRD (to be written)
