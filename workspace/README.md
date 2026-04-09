---
name: "Workspace index"
description: "Index of dated planning efforts and the phase-naming convention used inside each workspace folder."
id: 20260408-0001-workspace-index
version: 1
status: stable
tags: [workspace, index, process]
context_dependencies: []
last_updated: 2026-04-09T00:00:00Z
---

# Workspace

Dated planning artifacts and scratch work. Each subfolder is a time-boxed planning effort and uses the format `YYYY-MM-DD-<topic>/`.

## Phase naming convention

Inside each workspace folder, phase files follow `phase-<stage>.<parallel>-<topic>.md`:

- **Same leading number** = sequential dependency. Phase 2 cannot start until Phase 1 is done.
- **Different letter suffix (.a, .b, .c)** = independent work that can run in parallel via git worktrees.

Example: `phase-1.a-storage-backend.md` and `phase-1.b-anchor-vocabulary.md` can be developed in parallel branches and merged before Phase 2 begins.

## Current efforts

- [`2026-04-08-init-implementation/`](2026-04-08-init-implementation/) — Initial Phase 0/1 implementation plan derived from the TRD.
