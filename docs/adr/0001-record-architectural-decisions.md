---
name: "ADR 0001 — Record architectural decisions"
description: "Commit to keeping lightweight Architecture Decision Records in docs/adr/ using Michael Nygard's format."
id: 20260408-0001-record-architectural-decisions
version: 1
status: stable
tags: [adr, process, documentation]
context_dependencies: []
last_updated: 2026-04-09T00:00:00Z
---

# ADR 0001: Record Architectural Decisions

- **Status**: Accepted
- **Date**: 2026-04-08

## Context

TinyMem is a semi-academic project with a substantial design document (`dev-refs/04-anchor-chain-innovation.md`). As implementation proceeds we will inevitably deviate from, extend, or clarify parts of that TRD. Without a lightweight record of those decisions, rationale will be lost to git history.

## Decision

We will keep Architecture Decision Records (ADRs) in `docs/adr/` using the format from Michael Nygard's [*Documenting Architecture Decisions*](https://cognitect.com/blog/2011/11/15/documenting-architecture-decisions), numbered sequentially starting at 0001.

Each ADR is a short Markdown file with the sections: **Status**, **Context**, **Decision**, **Consequences**. When a decision is superseded, the old ADR is kept (status updated) and the new one references it.

## Consequences

- Reviewers and future contributors can trace *why* the code looks the way it does, beyond what the TRD prescribes.
- Lightweight enough to not be a drag on velocity — a typical ADR is < 30 lines.
- ADRs take precedence over the TRD when a decision explicitly supersedes a TRD clause.
