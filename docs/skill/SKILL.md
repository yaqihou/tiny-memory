---
name: "TinyMem Agent Skill"
description: "Instructs LLM agents on when and how to use TinyMem's tool-calling API — record, recall, search, consolidate. Full version is a Phase 1.d deliverable."
id: 20260408-0001-tinymem-agent-skill
version: 1
status: draft
tags: [skill, agent, llm, tool-use, phase-1.d]
context_dependencies:
  - dev-refs/04-anchor-chain-innovation.md
  - docs/skill/ANCHOR_AUTHORING.md
last_updated: 2026-04-09T00:00:00Z
---

# TinyMem Agent Skill (Draft)

> **Status**: Draft stub. Full version is a Phase 1 deliverable (see `workspace/2026-04-08-init-implementation/phase-1.c-agent-skill.md`).

This document will instruct an LLM on how to use TinyMem's tool-calling API — when to record, when to recall, how to populate anchors, and how to interpret chain-traversed results.

## Placeholder sections

- When to call `record_memory` vs. when to let short-term context handle it
- Canonical anchor vocabulary reference
- Creative extension protocol for novel anchor terms
- `recall_memory` parameter cheat sheet
- Presenting chain-traversed results to the user ("this was surfaced via a related memory about…")
- When to trigger `consolidate` explicitly
