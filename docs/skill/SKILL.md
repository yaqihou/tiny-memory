---
name: "TinyMem Agent Skill"
description: "Instructs LLM agents on when and how to use TinyMem's tool-calling API — record, recall, search, consolidate. This document enables an LLM to effectively use TinyMem as a memory subsystem."
id: 20260408-0001-tinymem-agent-skill
version: 2
status: stable
tags: [skill, agent, llm, tool-use, phase-1.d]
context_dependencies:
  - dev-refs/04-anchor-chain-innovation.md
  - docs/skill/ANCHOR_AUTHORING.md
  - src/tinymem/data/canonical_vocabulary.json
last_updated: 2026-04-09T00:00:00Z
---

# TinyMem Agent Skill

This document instructs an LLM agent on how to use TinyMem's tool-calling API — when to record memories, how to populate anchors for optimal retrieval, how to recall and search, and when to trigger consolidation. It assumes the agent has access to the TinyMem library (or its HTTP API in Phase 2+).

## Overview

TinyMem is a lightweight, JSON-first memory subsystem designed for LLM agents. Its distinguishing innovation is the **Memory Anchor + Memory Chain** mechanism: structured multi-dimensional contextual tagging (anchors) combined with an explicit associative graph (chains). This approximates embedding-based semantic retrieval without requiring any vector model.

**When to use TinyMem:**
- You need to remember something across sessions
- You want to retrieve past context without re-reading entire conversation logs
- You're working on a multi-step task and need to recall earlier decisions
- You want to leverage implicit associations between memories (chain traversal)

**When NOT to use TinyMem:**
- The information is only relevant within the current turn
- It's trivial metadata that short-term context handles fine
- You're just logging for debugging (use standard logs instead)

---

## When to Record

Record a memory when the information has value beyond the current context. Use this decision tree:

### Record a Memory When:

1. **After a significant decision is made**
   - Architecture choices, library selections, design trade-offs
   - "We decided to use PostgreSQL instead of MongoDB for the user store because..."
   - Rationale matters — include it in content or summary

2. **When a bug is resolved (especially frustrating ones)**
   - Root cause analysis, workarounds discovered
   - "The CORS preflight was failing because the Access-Control-Allow-Headers header was missing..."
   - Include the fix in content; anchor with high salience (8+)

3. **After learning something non-obvious**
   - Insights about the codebase, tool behavior, API quirks
   - "The test framework auto-retries failed assertions three times..."
   - This helps future debugging

4. **When the user explicitly asks you to remember something**
   - "Remember that we prefer async/await over callbacks"
   - Treat this as high-salience, semantic-class memory

5. **At natural session boundaries**
   - End of a working session: summarize what was accomplished
   - Before switching to a different project/context
   - "Completed: API authentication layer, started: frontend integration"

6. **When you discover a cross-project pattern**
   - Something learned in one project applies to another
   - Use `context_cues` to capture the transfer signal

### Don't Record For:

- Routine tool calls (ls, git status, etc.)
- Trivial observations with no future value
- Status updates that add no information
- Internal reasoning steps unless they have external value

---

## How to Populate Anchors

The anchor is the structured metadata that enables multi-dimensional retrieval. TinyMem uses anchors instead of vector embeddings — they're explicit, debuggable, and controllable.

### Required Dimensions

These dimensions **must** be populated for every memory:

| Dimension | Description | Canonical Values |
|:---|:---|:---|
| `topic` | Primary conceptual tags (list) | Any strings, see vocabulary below |
| `domain` | Technical domain | backend, frontend, devops, data, security, design, architecture, documentation, research, product, general |
| `activity` | What you were doing | debugging, implementing, designing, reviewing, deploying, researching, refactoring, documenting, testing, brainstorming, negotiating, teaching, learning |
| `sentiment` | Emotional state during this memory | neutral, frustration, breakthrough, confusion, satisfaction, urgency, curiosity, frustration→relief |
| `salience` | Importance 1-10 | 1-2: routine, 3-4: minor, 5-6: meaningful, 7-8: important, 9-10: defining |

### Optional Dimensions

| Dimension | Description | When to Use |
|:---|:---|:---|
| `outcome` | Resolution state | When the memory has a clear outcome (resolved, abandoned, partial, ongoing, blocked, deferred) |
| `actors` | People involved | When humans are relevant to the memory (use roles: "reviewer:alex", not full names in shared stores) |
| `temporal` | Time context | Session IDs, sprint names, relative timing ("late-night", "post-deploy") |
| `context_cues` | Anything that doesn't fit elsewhere | Cross-scope signals, subtle patterns, anything that might aid later retrieval |

### Canonical Vocabulary

**topic** (from vocabulary, plus creative extensions):
- Use canonical terms from vocabulary for consistency
- Extend with compounds when needed: "cors-preflight", "auth-token-refresh"
- Store in topic list; use context_cues for multi-word signals

**sentiment**: neutral, frustration, breakthrough, confusion, satisfaction, urgency, curiosity, frustration→relief

**activity**: debugging, implementing, designing, reviewing, deploying, researching, refactoring, documenting, testing, brainstorming, negotiating, teaching, learning

**domain**: backend, frontend, devops, data, security, design, architecture, documentation, research, product, general

**outcome**: resolved, abandoned, partial, ongoing, blocked, deferred

### Salience Calibration Rubric

Use this rubric to assign salience consistently:

| Salience | Meaning | Example |
|:---|:---|:---|
| 1-2 | Routine observation, no future value | "checked git status", "listed directory contents" |
| 3-4 | Minor finding, tool behavior | "linter flagged a style nit", "pytest auto-discovers tests" |
| 5-6 | Meaningful but bounded | "documented a small design decision", "added error handling for case X" |
| 7-8 | Important, cross-session value | "fixed a gnarly race condition", "decided on authentication strategy" |
| 9-10 | Defining event, high cross-scope value | "decided to rewrite the data pipeline", "chose new framework for entire project" |

### Anchor Examples

**Example 1: Bugfix (high salience)**
```json
{
  "topic": ["cors", "preflight", "api-gateway"],
  "domain": "backend",
  "activity": "debugging",
  "sentiment": "frustration→relief",
  "salience": 8,
  "outcome": "resolved",
  "context_cues": "Browser sends OPTIONS before POST; Access-Control-Allow-Headers must include custom headers"
}
```

**Example 2: Design decision (medium-high salience)**
```json
{
  "topic": ["authentication", "jwt", "security"],
  "domain": "architecture",
  "activity": "designing",
  "sentiment": "satisfaction",
  "salience": 7,
  "outcome": "resolved",
  "actors": ["architect:carol"],
  "context_cues": "Token refresh at 80% lifetime; rotate refresh token on each use"
}
```

**Example 3: Cross-project insight (high salience)**
```json
{
  "topic": ["testing", "mocking", "integration-tests"],
  "domain": "backend",
  "activity": "learning",
  "sentiment": "breakthrough",
  "salience": 9,
  "outcome": "ongoing",
  "context_cues": "Pattern: Use testcontainers for any DB; dramatically reduces flaky tests"
}
```

---

## How to Recall

TinyMem provides three retrieval operations:

### 1. recall_memory(query_anchor, max_hops=2, k=10)

Primary retrieval method. Takes a partial anchor and returns ranked memories.

**Parameters:**
- `query_anchor`: Partial anchor dict with dimensions to match
- `max_hops`: Chain traversal depth (see below)
- `k`: Maximum results to return

**Choosing max_hops:**

| max_hops | Behavior | When to Use |
|:---|:---|:---|
| 0 | Anchor-only filtering | Exact matches, known topic/domain |
| 1 | Direct chain neighbors | When you found a seed memory and want related context |
| 2 | Associative reach (recommended) | Exploratory search, "what else is related" |

**Example call:**
```python
results = recall_memory(
    query_anchor={
        "topic": ["cors", "preflight"],
        "domain": "backend",
    },
    max_hops=2,
    k=5
)
```

### 2. search_memory(filter, max_hops=2, k=10)

Alternative interface using flat filter dict instead of anchor.

**Equivalent to:**
```python
recall_memory(query_anchor=filter, max_hops=max_hops, k=k)
```

**Example call:**
```python
results = search_memory(
    filter={
        "sentiment": "frustration→relief",
        "domain": "backend",
        "scope": "project:api",
    },
    max_hops=1,
    k=10
)
```

### 3. show_memory(id, depth=2)

Retrieve a single memory with its chain neighborhood.

**Example call:**
```python
memory = show_memory(id="abc123", depth=2)
# Returns: { "memory": {...}, "neighbors": [...] }
```

---

## When to Consolidate

Consolidation is the "sleep cycle" that:
1. Promotes episodic memories to semantic (generalized) entries
2. Discovers new chain links between related memories
3. Enriches sparse anchors with inferred dimensions
4. Applies retention policies (archives low-salience old memories)

### Triggers

1. **Session end** — Before ending a working session
   - Run consolidation to ensure recent memories are indexed
   - Promotes any memories that have matured to semantic value

2. **Fragmentation detected** — When many memories have similar topics but no chains
   - Check stats: if chain_density is low relative to entry_count
   - Consolidation will discover implicit associations

3. **Lazy threshold (auto)** — Future feature
   - When raw episodic count exceeds threshold, auto-trigger consolidation

### Manual Trigger

```python
# Preview without modifying
consolidate(scope="project:api", dry_run=True)

# Actual consolidation
consolidate(scope="project:api", max_entries=50)
```

---

## Tool-Call Examples

### Recording a Memory

```python
# High-salience bugfix
record_memory(
    scope="project:api",
    summary="Fixed CORS preflight handling for custom headers",
    content={
        "root_cause": "Missing Access-Control-Allow-Headers in response",
        "fix": "Added middleware to echo requested headers",
        "files": ["middleware/cors.go", "api/handler.go"]
    },
    tags=["bugfix", "cors", "middleware"],
    memory_class="episodic",
    anchor={
        "topic": ["cors", "preflight", "middleware"],
        "domain": "backend",
        "activity": "debugging",
        "sentiment": "frustration→relief",
        "salience": 8,
        "outcome": "resolved",
        "context_cues": "Browser always sends OPTIONS before POST with custom headers"
    }
)
```

```python
# Design decision
record_memory(
    scope="project:api",
    summary="Decided to use JWT with refresh tokens for auth",
    content={...},
    tags=["auth", "design", "jwt"],
    memory_class="semantic",
    anchor={
        "topic": ["jwt", "authentication", "security"],
        "domain": "architecture",
        "activity": "designing",
        "sentiment": "satisfaction",
        "salience": 7,
        "outcome": "resolved"
    }
)
```

### Recalling Memories

```python
# Find CORS-related memories with chain expansion
results = recall_memory(
    query_anchor={
        "topic": ["cors"],
        "domain": "backend"
    },
    max_hops=2,
    k=5
)
```

```python
# Find debugging sessions in a specific project
results = recall_memory(
    query_anchor={
        "activity": "debugging",
        "scope": "project:api"
    },
    max_hops=1,
    k=10
)
```

### Searching

```python
# Filter-based search
results = search_memory(
    filter={
        "sentiment": "frustration→relief",
        "domain": "backend",
        "tags": ["bugfix"]
    },
    max_hops=2,
    k=10
)
```

### Consolidating

```python
# Preview consolidation
consolidate(scope="project:api", dry_run=True)

# Run consolidation
consolidate(scope="project:api", max_entries=50)
```

---

## Canonical Vocabulary Reference

Complete vocabulary from `canonical_vocabulary.json`:

### sentiment
- neutral
- frustration
- breakthrough
- confusion
- satisfaction
- urgency
- curiosity
- frustration→relief

### activity
- debugging
- implementing
- designing
- reviewing
- deploying
- researching
- refactoring
- documenting
- testing
- brainstorming
- negotiating
- teaching
- learning

### outcome
- resolved
- abandoned
- partial
- ongoing
- blocked
- deferred

### domain
- backend
- frontend
- devops
- data
- security
- design
- architecture
- documentation
- research
- product
- general

---

## Best Practices

1. **Be consistent with anchor dimensions** — Use canonical vocabulary terms; extend only when necessary

2. **Calibrate salience honestly** — Most memories are 5-6; truly important ones are 7+. Conservative salience improves retrieval relevance.

3. **Use chains to discover, not just retrieve** — Set max_hops > 0 for exploratory searches

4. **Run consolidation at session boundaries** — Prevents fragmentation

5. **Prefer semantic class for cross-project knowledge** — Use episodic for specific events, semantic for transferable insights

6. **Include context_cues for soft signals** — Anything that might help retrieval that doesn't fit other dimensions

---

## See Also

- [Anchor Authoring Skill](./ANCHOR_AUTHORING.md) — Deep dive on reasoning about anchor content
- [Architecture Overview](../architecture/overview.md) — Technical architecture
- [TRD (Anchor Chain Innovation)](../../dev-refs/04-anchor-chain-innovation.md) — Full design specification