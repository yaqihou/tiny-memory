---
name: "TinyMem Anchor-Authoring Agent Skill"
description: "Skill document that teaches an LLM agent how to reason about and populate memory anchors before calling `record_memory()`. Complements the main TinyMem Agent Skill; stub to be completed in Phase 1.d."
id: 20260409-0000-anchor-authoring-skill
version: 1
status: draft
tags: [skill, agent, anchor, vocabulary, phase-1.d]
context_dependencies:
  - docs/skill/SKILL.md
  - dev-refs/04-anchor-chain-innovation.md
  - src/tinymem/data/canonical_vocabulary.json
last_updated: 2026-04-09T00:00:00Z
---

# TinyMem Anchor-Authoring Skill (Draft)

> **Status**: Stub. Full version is a Phase 1.d deliverable, driven by the resolution of review item G2 (`workspace/2026-04-08-init-implementation/00-trd-review.md`).

This Skill is distinct from the main `SKILL.md` (which covers *when* to call TinyMem's tools). This one covers **how the agent should reason about anchor content** before calling `record_memory()`. It is the primary mechanism for getting high-quality anchors *into* TinyMem without the library itself having to make LLM calls at write time (see ADR 0002).

## Why a separate Skill?

Per ADR 0002 (LLM is always in the loop), anchor *richness* is a choice the agent makes. The agent can:

- Pass nothing → the library fills sparse defaults from `scope`/`tags` (cheap, good for routine writes).
- Pass a fully reasoned anchor → the library stores as-is (richer, good for salient memories).

Whether the agent chooses the rich path for any given `record_memory()` call is a judgment call. This Skill gives the agent the framework to make that judgment well.

## Placeholder sections (to expand in Phase 1.d)

### 1. When to reach for a rich anchor

- Salient events: bugfixes, breakthroughs, explicit user preferences, decision points
- Cross-scope moments: insights that might transfer to other projects
- Emotional peaks: frustration peaks, relief, confusion — these are high-recall cues
- Dismiss: routine observations, tool-call side effects, no-op status reports

### 2. Dimension-by-dimension authoring guide

For each anchor dimension, the Skill should provide:

- **What it captures.** One-sentence intent from the TRD.
- **Canonical vocabulary.** Menu of accepted values.
- **Creative-extension rules.** When compound terms (`frustration→relief`) are allowed; when to fall back to `context_cues`.
- **Anti-patterns.** Common ways agents get this dimension wrong.

Dimensions to cover: `topic`, `domain`, `sentiment`, `activity`, `actors`, `temporal`, `outcome`, `salience`, `context_cues`.

### 3. Salience calibration rubric

The agent's internal rubric for picking a `salience` value (1–10) consistently across sessions. Needs to reference Generative Agents' importance scale but generalized beyond coding.

Draft rubric (to refine in Phase 1.d):

| Salience | Meaning | Example |
|:---|:---|:---|
| 1–2 | Routine observation | "checked git status" |
| 3–4 | Minor finding | "linter flagged a style nit" |
| 5–6 | Meaningful but bounded | "documented a small design decision" |
| 7–8 | Important, cross-session value | "fixed a gnarly race condition" |
| 9–10 | Defining event, high cross-scope value | "decided to rewrite the data pipeline" |

### 4. Temporal dimension — conventions

How to populate `temporal.phase`, `temporal.sprint`, `temporal.session_id`, `temporal.relative`. Session id format, sprint naming, phase vocabulary (e.g., `"late-night"`, `"midday"`, `"post-deploy"`).

### 5. Worked examples

Three end-to-end examples showing the agent's reasoning:

1. A routine record (sparse anchor, relies on defaults).
2. A salient bugfix record (rich anchor, explains each dimension's value).
3. A cross-scope insight record (using `context_cues` to capture a signal that didn't fit predefined dimensions).

## Open design questions for this Skill

- Should salience be a forced field, or opt-in? Leaning forced (every memory should claim a salience band) because it is the single most predictive signal in multi-factor retrieval.
- How detailed should the `actors` dimension be? Referring to humans by role (`reviewer:alex`) vs. literal names. Privacy implications for shared stores.
- Do we include examples of *bad* anchors? Probably yes — anti-patterns are more instructive than patterns alone.
