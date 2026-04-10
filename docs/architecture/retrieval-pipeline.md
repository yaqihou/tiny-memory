---
name: "Retrieval Pipeline Walkthrough"
description: "Detailed three-stage retrieval pipeline walkthrough with a concrete worked example (CORS bug scenario from TRD)."
id: 20260409-0001-retrieval-pipeline
version: 1
status: stable
tags: [architecture, retrieval, pipeline, walkthrough]
context_dependencies:
  - dev-refs/04-anchor-chain-innovation.md
  - docs/skill/SKILL.md
  - src/tinymem/data/canonical_vocabulary.json
last_updated: 2026-04-09T00:00:00Z
---

# Retrieval Pipeline Walkthrough

This document provides a detailed walkthrough of TinyMem's three-stage retrieval pipeline, using a concrete worked example based on TRD §5 Scenario A (the CORS bug scenario).

## Overview

TinyMem's retrieval operates in three sequential stages:

```
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│ Stage 1: Anchor │ →  │ Stage 2: Chain  │ →  │ Stage 3: Context│
│   Filtering     │    │  Traversal      │    │   Assembly     │
└─────────────────┘    └─────────────────┘    └─────────────────┘
```

Each stage progressively refines the result set, combining structural filtering (Stage 1), associative expansion (Stage 2), and final ranking (Stage 3).

---

## The Worked Example: "That CORS Bug We Fixed"

### Scenario Setup

The agent has been working on a web app project for 3 months. Two months ago, there was a CORS issue that took 2 days to resolve. Today, a new API endpoint returns 403 errors.

**Memories currently in the store:**

| ID | Summary | Key Anchor Fields | Chain Links |
|:---|:---|:---|:---|
| M1 | CORS misconfiguration blocked frontend requests | `topic: [cors, http-headers]`, `sentiment: frustration→relief`, `activity: debugging`, `salience: 8` | → M2, → M3 |
| M2 | Root cause: missing `Access-Control-Allow-Origin` in nginx config | `topic: [nginx, cors-headers]`, `activity: debugging`, `outcome: resolved` | → M1 |
| M3 | Created CORS checklist in project docs | `topic: [cors, checklist]`, `activity: documenting`, `outcome: resolved` | → M1 |
| M4 | New API endpoint `/api/v2/users` returns 403 (just recorded) | `topic: [api, http-error, 403]`, `sentiment: confusion`, `activity: debugging`, `salience: 6` | (new, no links) |

**Query**: The agent is debugging M4 and needs to recall relevant past experiences. The user says, "Remember that CORS bug we fixed last week?"

---

## Stage 1: Anchor-Based Filtering

The query is first expressed as a **query anchor** — a partial anchor with the dimensions the agent wants to match.

### Constructing the Query Anchor

From the natural language query "that CORS bug we fixed last week", the agent constructs:

```python
query_anchor = {
    "topic": ["cors", "bugfix"],      # From "CORS bug"
    "activity": "debugging",          # Implied by "fixing a bug"
    "sentiment": "frustration→relief", # Implied by "bug" + "fixed"
    "domain": "backend",              # Implied by "CORS"
}
```

### Structural Filtering

Stage 1 narrows candidates by applying **exact matches** on specified dimensions:

```
┌─────────────────────────────────────────────────────────────────┐
│ Stage 1: Anchor-Based Filtering                                │
├─────────────────────────────────────────────────────────────────┤
│ Query: topic∈[cors,bugfix], activity=debugging, sentiment=... │
├─────────────────────────────────────────────────────────────────┤
│ M1: topic=[cors,http-headers] ✓, activity=debugging ✓, ...   │ → SCORE: 0.65
│ M2: topic=[nginx,cors-headers] ✓, activity=debugging ✓, ...   │ → SCORE: 0.35
│ M3: topic=[cors,checklist] ✓, activity=documenting ✗          │ → (filtered out)
│ M4: topic=[api,http-error,403] ✗, activity=debugging ✓        │ → SCORE: 0.20
└─────────────────────────────────────────────────────────────────┘
```

**Multi-dimensional scoring** (simplified):

```
M1 score = 0.3*topic_match + 0.2*activity_match + 0.2*sentiment_match + 0.1*salience
         = 0.3*1.0 + 0.2*1.0 + 0.2*1.0 + 0.1*0.8
         = 0.65
```

The seed set after Stage 1: **[M1, M2, M4]** (ranked by score)

### What Tags-Only Would Miss

A pure tag-based search for `tags: [api, 403, auth]` would:
- Return M4 (the new memory)
- Optionally return M1 (shares `api` tag)
- **Miss M2 and M3 entirely** — they don't share any tags with the query

The anchor's multi-dimensional structure catches the semantic relationship that tags miss: M2 and M3 are related to M1 through the chain links, not through shared tags.

---

## Stage 2: Chain Traversal (Spreading Activation)

Stage 2 expands beyond the seed set by following **chain links** between memories. This is the key innovation — it enables **associative retrieval** where memories are found through their relationships, not just their content.

### Traversal from Seed Set

```
Stage 2: Chain Traversal (max_hops=2)

Seed Set (from Stage 1): [M1(0.65), M2(0.35), M4(0.20)]

HOPS FROM SEED:

  M1 (score: 0.65)
  ├── → M2 (chain strength: 0.8)
  │      Activation: 0.65 × 0.8 = 0.52  ← GOLD HIT
  └── → M3 (chain strength: 0.7)
         Activation: 0.65 × 0.7 = 0.46  ← USEFUL

  M2 (score: 0.35)
  └── → M1 (chain strength: 0.8)
         Already visited (skip)

  M4 (score: 0.20)
  └── (no chains yet)
```

### Activation Decay Computation

The spreading activation model:

```
final_activation(seed_score) = seed_score × chain_strength × decay^hops
```

Where:
- `chain_strength`: Explicit link weight (0-1), determined at creation time
- `decay`: Exponential decay factor (default 0.9 per hop)

### What Chain Traversal Adds

| Memory | How Found | Why It Matters |
|:---|:---|:---|
| **M2** (root cause: nginx config) | Traversed via M1→M2 | Contains the actual fix — missing `Access-Control-Allow-Origin` header |
| **M3** (CORS checklist) | Traversed via M1→M3 | Provides diagnostic procedure for future CORS issues |

Without chain traversal, M2 and M3 would never have been surfaced. They're related to the CORS bug through explicit links, not through tag/content similarity.

---

## Stage 3: Context Assembly

The final stage combines results from both stages, deduplicates, re-ranks, and prepares the output.

### Combined Ranking

```
Stage 3: Context Assembly

┌──────────────────────────────────────────────────────────────────┐
│ Combined Results (after deduplication)                          │
├──────────────────────────────────────────────────────────────────┤
│ 1. M1 (seed score: 0.65)     — Direct anchor match             │
│    Source: Stage 1                                                   │
│                                                                         │
│ 2. M2 (activation: 0.52)   — Chain traversal via M1            │
│    Source: Stage 2                                                   │
│    Why: "missing Access-Control-Allow-Origin in nginx"          │
│                                                                         │
│ 3. M3 (activation: 0.46)   — Chain traversal via M1            │
│    Source: Stage 2                                                   │
│    Why: "CORS checklist in project docs"                          │
│                                                                         │
│ 4. M4 (seed score: 0.20)    — Weak anchor match (the new issue) │
│    Source: Stage 1                                                   │
└──────────────────────────────────────────────────────────────────┘
```

### Final Result Set

```python
results = [
    {
        "memory_id": "M1",
        "summary": "CORS misconfiguration blocked frontend requests",
        "score": 0.65,
        "source": "anchor_match",
    },
    {
        "memory_id": "M2",
        "summary": "Root cause: missing Access-Control-Allow-Origin in nginx config",
        "score": 0.52,
        "source": "chain_traversal",
        "traversal_path": "M1 → M2",
    },
    {
        "memory_id": "M3",
        "summary": "Created CORS checklist in project docs",
        "score": 0.46,
        "source": "chain_traversal",
        "traversal_path": "M1 → M3",
    },
    {
        "memory_id": "M4",
        "summary": "New API endpoint /api/v2/users returns 403",
        "score": 0.20,
        "source": "weak_anchor_match",
    },
]
```

### How the Agent Uses This

The agent now has the full context:

1. **M1** — Reminds it of the original CORS issue
2. **M2** — Contains the root cause (nginx config missing header)
3. **M3** — Points to a checklist for diagnosing future CORS issues

The agent can now say to the user: "I recall a similar issue! The CORS problem we fixed two months ago was due to a missing nginx config. There's also a checklist in the docs. Let me check if this 403 is related..."

---

## ASCII Diagram: Full Pipeline

```
Query: "that CORS bug we fixed last week"
         │
         ▼
┌─────────────────────────────────────────────────────────────────┐
│ STAGE 1: Anchor-Based Filtering                                │
│                                                                  │
│   query_anchor: {topic:[cors,bugfix], activity:debugging,      │
│                   sentiment:frustration→relief, domain:backend}│
│                                                                  │
│   ┌─────────────────────────────────────────────────────────┐  │
│   │ M1: ✓ topic, ✓ activity, ✓ sentiment  → score: 0.65   │  │
│   │ M2: ✓ topic (cors-headers), ✓ activity → score: 0.35   │  │
│   │ M3: ✓ topic, ✗ activity               → filtered        │  │
│   │ M4: ✗ topic, ✓ activity               → score: 0.20   │  │
│   └─────────────────────────────────────────────────────────┘  │
│                                                                  │
│   Seed Set: [M1, M2, M4]                                        │
└─────────────────────────────────────────────────────────────────┘
         │
         ▼
┌─────────────────────────────────────────────────────────────────┐
│ STAGE 2: Chain Traversal (Spreading Activation)               │
│                                                                  │
│   M1 (seed: 0.65) ──→ M2 (strength: 0.8) ──→ activation: 0.52 │
│         │                                                        │
│         └──→ M3 (strength: 0.7) ──→ activation: 0.46          │
│                                                                  │
│   M2 (seed: 0.35) ──→ M1 (already visited)                      │
│                                                                  │
│   M4 (seed: 0.20) ──→ (no chains)                              │
│                                                                  │
│   Expanded Set: [M1, M2, M3, M4]                               │
└─────────────────────────────────────────────────────────────────┘
         │
         ▼
┌─────────────────────────────────────────────────────────────────┐
│ STAGE 3: Context Assembly                                       │
│                                                                  │
│   Combine + Dedupe + Re-rank:                                   │
│                                                                  │
│   1. M1 (0.65) — anchor match                                   │
│   2. M2 (0.52) — chain: M1→M2                                   │
│   3. M3 (0.46) — chain: M1→M3                                   │
│   4. M4 (0.20) — weak anchor match                              │
│                                                                  │
│   Return top-k (default k=10): [M1, M2, M3, M4]                │
└─────────────────────────────────────────────────────────────────┘
```

---

## Key Takeaways

1. **Anchor filtering** catches explicit semantic matches on dimensions (topic, activity, domain, etc.)

2. **Chain traversal** extends the search beyond what's possible with tags alone — it follows explicit relationships that tags can't capture

3. **Spreading activation** weights results by both anchor score and chain path strength, so direct matches rank higher than remote associations

4. **The combination** outperforms both pure anchor-filtering and pure tags-only retrieval, as demonstrated in Scenario A

---

## See Also

- [TRD §5 Scenario A](./dev-refs/04-anchor-chain-innovation.md#scenario-a-recurring-bug-pattern) — Original scenario specification
- [Agent Skill](./docs/skill/SKILL.md) — How to invoke retrieval from an LLM agent
- [Canonical Vocabulary](./src/tinymem/data/canonical_vocabulary.json) — Valid anchor values