---
name: "Phase 1.d — CLI skeleton & Agent Skill draft"
description: "Parallel interface work: stub CLI commands with full --help, complete Agent Skill document, retrieval-pipeline walkthrough. No runtime code required."
id: 20260408-0001-phase-1d-cli-and-skill
version: 1
status: draft
tags: [workspace, phase-1, phase-1.d, cli, skill, docs]
context_dependencies:
  - docs/skill/SKILL.md
  - docs/skill/ANCHOR_AUTHORING.md
last_updated: 2026-04-09T00:00:00Z
---

# Phase 1.d — CLI Skeleton & Agent Skill Draft

**Goal**: Keep the *interface* surfaces moving forward in parallel with the core library work. These don't require any runtime code to be complete — they are design-first deliverables.

**Parallelizable with**: 1.a, 1.b, 1.c.

**Branch**: `phase-1.d-interfaces`

## Deliverables

1. **`src/tinymem/cli.py`** — skeleton Typer (or argparse) CLI with stubbed commands:
   ```
   tinymem init [path]                    # create an empty store
   tinymem record <scope> <summary> ...   # record a memory
   tinymem search --topic ... --sentiment ...   # query by anchor
   tinymem show <id>                      # pretty-print an entry + its chain neighborhood
   tinymem consolidate                    # run the sleep cycle
   tinymem stats                          # store metrics: entry count, anchor coverage, chain density
   ```
   - Every command stubs to `raise NotImplementedError("wired in Phase 2")` but has full `--help` text.
   - Parses arguments cleanly so end-to-end tests can assert the CLI surface.

2. **`docs/skill/SKILL.md`** — full Agent Skill document (replaces the current stub). Sections:
   - **When to record** — decision tree with examples
   - **How to populate anchors** — reference to canonical vocabulary + creative-extension protocol (§3.8 of TRD)
   - **How to recall** — parameter cheat sheet, choosing `max_hops`, interpreting chain-traversed results
   - **When to consolidate** — session end, fragmentation, LLM-initiated triggers
   - **Canonical vocabulary appendix** — full list of predefined dimension values
   - **Tool-call examples** for `record_memory`, `recall_memory`, `search_memory`, `consolidate`

3. **`docs/architecture/retrieval-pipeline.md`** — narrative walk-through of the three-stage pipeline (Anchor Filter → Chain Traversal → Context Assembly) with a concrete worked example from TRD §5 Scenario A.

4. **`tests/integration/test_cli_help.py`** — smoke test that every documented command prints help text without error.

## Non-goals

- No live CLI behavior — everything raises NotImplementedError.
- No Agent Skill validation loop — that's a Phase 3 activity once consolidation is live.

## Exit criteria

- `tinymem --help` and every subcommand's `--help` renders correctly
- The Agent Skill document is complete enough that a fresh LLM could use it to drive Phase 2's integrated `MemoryStore`
