---
name: "Phase 0 — Bootstrap"
description: "Project skeleton: CLAUDE.md, README, pyproject, folder tree, ADRs 0001–0005, seed vocabulary data, and phase plans. No runtime code yet."
id: 20260408-0001-phase-0-bootstrap
version: 2
status: iterating
tags: [workspace, phase-0, bootstrap]
context_dependencies:
  - workspace/2026-04-08-init-implementation/00-trd-review.md
  - CLAUDE.md
last_updated: 2026-04-09T00:00:00Z
---

# Phase 0 — Bootstrap

**Goal**: Stand up the project skeleton so Phase 1 branches can diverge cleanly.

**Parallelizable**: No — single-threaded prep work.

**Status**: Mostly complete as of 2026-04-08 (executed alongside this plan).

## Scope

- [x] Create `CLAUDE.md` with development guide
- [x] Create `README.md` with project overview
- [x] Create `pyproject.toml` with metadata, deps, tooling config
- [x] Create `.gitignore`
- [x] Create source tree: `src/tinymem/{backends,anchor,chain,consolidation,serialization}/__init__.py`
- [x] Create `tests/{unit,integration,fixtures}/` layout
- [x] Create `docs/{architecture,adr,skill}/` with stubs
- [x] Create `research/{papers,notes,benchmarks}/` with README + INDEX
- [x] Create `workspace/2026-04-08-init-implementation/` with phase files
- [x] ADR 0001: record architectural decisions
- [x] ADR 0002: LLM is always in the loop (foundational principle)
- [x] ADR 0003: library-mode concurrency semantics (G4)
- [x] ADR 0004: short-term memory lives in the context window (G5, research position)
- [x] ADR 0005: schema fields pulled forward from 03-design-analysis (G1)
- [x] Seed data files for Phase 1.b: `src/tinymem/data/canonical_vocabulary.json`, `src/tinymem/data/synonyms.json`
- [x] Example configuration: `examples/tinymem.toml`
- [x] Anchor-authoring Agent Skill stub: `docs/skill/ANCHOR_AUTHORING.md`
- [x] Apply scribe-assistant frontmatter to ADRs, workspace plans, and skill docs
- [ ] `git init` and initial commit *(user will do this)*

## Exit criteria

- Contributors can `pip install -e .[dev]` and run `pytest` (even if 0 tests pass — the harness must import).
- ADRs 0001–0005 are committed.
- The `workspace/2026-04-08-init-implementation/00-trd-review.md` gaps G1–G7 have a written resolution.

## Deliverables produced (bootstrap round 2, 2026-04-09)

- `docs/adr/0003-library-mode-concurrency.md`
- `docs/adr/0004-short-term-memory-out-of-scope.md`
- `docs/adr/0005-schema-fields.md`
- `src/tinymem/data/{canonical_vocabulary.json,synonyms.json,__init__.py}`
- `examples/tinymem.toml`
- `docs/skill/ANCHOR_AUTHORING.md`
- Scribe-assistant YAML frontmatter applied to all ADRs, workspace plans, architecture overview, and the two skill docs

## Deliverables produced

- `CLAUDE.md`, `README.md`, `pyproject.toml`, `.gitignore`
- Empty Python package tree under `src/tinymem/`
- `docs/adr/0001-record-architectural-decisions.md`
- Empty `SKILL.md` stub
- Research folder scaffolding with paper index
- This phase plan set
