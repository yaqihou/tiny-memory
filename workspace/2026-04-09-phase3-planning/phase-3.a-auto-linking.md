---
name: "Phase 3.a — Real-time auto-linking & Hebbian reinforcement"
description: "Automatic chain-link creation at write time and co-retrieval reinforcement (Strategy 1 and Strategy 3 from TRD section 2.2). No LLM involvement."
id: 20260409-0001-phase-3a-auto-linking
version: 1
status: draft
tags: [workspace, phase-3, phase-3.a, chain, auto-linking, hebbian]
context_dependencies:
  - workspace/2026-04-09-phase3-planning/00-phase1-2-summary.md
  - src/tinymem/store.py
  - src/tinymem/chain/link_ops.py
last_updated: 2026-04-09T12:00:00Z
---

# Phase 3.a — Real-time Auto-linking & Hebbian Reinforcement

**Goal**: Automatically create chain links when memories are written or co-retrieved, without LLM involvement.

**Parallelizable with**: 3.b (sleep cycle). Different code paths — 3.a touches `record_memory()` and `recall_memory()` in `store.py`; 3.b creates a new `consolidation/` module.

**Prerequisites**: Phase 2 merged.

**Branch**: `phase-3.a-autolink`

---

## 1. Current State & Gaps

After Phase 2:

| Component | Status |
|:----------|:-------|
| `MemoryStore.record_memory()` | Inserts entries but does NOT create chain links |
| `MemoryStore.recall_memory()` | Returns results but does NOT do Hebbian reinforcement |
| `chain/link_ops.should_link()` | Exists but is NEVER called |
| `chain/link_ops.decay_strengths()` | Exists but is NEVER called |
| Adjacency index | Built on `__enter__` but NOT refreshed after writes |
| `TinyMemConfig` | Has `enable_anchor` and `enable_chain` but no auto-link flags |

---

## 2. Scope

### In Scope
- Auto-link creation during `record_memory()`
- Adjacency index invalidation/refresh after link creation
- Hebbian co-retrieval reinforcement during `recall_memory()`
- Configuration flags for ablation testing
- Integration tests

### Out of Scope
- LLM-driven chain discovery (Phase 3.b)
- Raw-to-semantic promotion (Phase 3.b)
- Link decay/pruning (Phase 3.b consolidation)
- Performance optimization of Stage 1 filter

---

## 3. Deliverables

### 3.1 Auto-link on Write

**Modify**: `src/tinymem/store.py` — extend `record_memory()`

After `entry_id = self._backend.insert_entry(entry)` (line ~209):

```python
# Auto-link: find candidate entries and create links
if self.config.enable_auto_link:
    self._auto_link_entry(entry_id, populated_anchor, scope, tags)
```

**New private method** `_auto_link_entry()`:

1. Find candidates: `self._backend.find_entries(EntryFilter(scope=scope, status="active"))`
2. Exclude the newly inserted entry itself
3. Limit candidates to top ~20 by recency (or all if store is small)
4. For each candidate, compute `self._scorer.score(entry.anchor, candidate.anchor)`
5. If score > `self.config.link_threshold` (default 0.5):
   - Create `ChainLink(source_id=entry_id, target_id=candidate.id, directed=True, strength=score, created_by="auto")`
   - Insert via `self._backend.insert_link(link)`
6. Same-session detection: if `abs(created_at_delta) < session_window_seconds` and no link exists yet:
   - Create undirected link with strength `same_session_strength` (default 0.4)
7. Cap total new links at `max_links_per_insert` (default 10)
8. Invalidate `self._adjacency_index = None` after all links inserted

### 3.2 Hebbian Co-retrieval Reinforcement

**Modify**: `src/tinymem/store.py` — extend `recall_memory()`

After `_stage3_assemble()` returns results:

```python
if self.config.enable_hebbian and len(results) >= 2:
    self._hebbian_reinforce(results[:self.config.hebbian_top_k])
```

**New private method** `_hebbian_reinforce()`:

1. For each pair in top-K results: `combinations(results, 2)`
2. Check existing link: `self._backend.find_links(source_id=a, target_id=b)` or `(source_id=b, target_id=a)`
3. If link exists: bump strength by `hebbian_bump_amount` (default 0.1), capped at 1.0; update via `backend.update_entry()`
4. If no link: create undirected link with `strength=hebbian_new_strength` (default 0.2), `created_by="co-retrieval"`
5. Invalidate adjacency index if new links were created

### 3.3 Configuration

**Modify**: `src/tinymem/store.py` — `TinyMemConfig` dataclass

```python
# Auto-linking (Phase 3.a)
enable_auto_link: bool = True
link_threshold: float = 0.5
max_links_per_insert: int = 10
session_window_seconds: int = 60
same_session_strength: float = 0.4

# Hebbian reinforcement (Phase 3.a)
enable_hebbian: bool = True
hebbian_top_k: int = 5
hebbian_bump_amount: float = 0.1
hebbian_new_strength: float = 0.2
```

### 3.4 Tests

**Create**: `tests/integration/test_auto_linking.py`

| Test | What it verifies |
|:-----|:-----------------|
| `test_auto_link_similar_entries` | Two similar memories get a chain link after insertion |
| `test_auto_link_dissimilar_no_link` | Dissimilar memories don't get spurious links |
| `test_auto_link_same_session` | Entries within session window get undirected link |
| `test_auto_link_cap_enforced` | Max links per insertion is respected |
| `test_auto_link_adjacency_refreshed` | After auto-link, adjacency index reflects new links |
| `test_hebbian_bumps_existing_link` | Co-retrieved pair with existing link gets strength bump |
| `test_hebbian_creates_new_link` | Co-retrieved pair without link gets new weak link |
| `test_hebbian_disabled_no_links` | `enable_hebbian=False` produces no new links |
| `test_auto_link_disabled_reproduces_phase2` | `enable_auto_link=False` gives identical Phase 2 behavior |
| `test_cors_chain_forms_automatically` | TRD Scenario A: CORS bug chain forms as entries are inserted |

---

## 4. Exit Criteria

| Criterion | Target |
|:----------|:-------|
| Auto-linked chain | TRD Scenario A chain forms automatically |
| Latency impact | Auto-linking adds < 20ms to `record_memory()` on 1K-entry store |
| Ablation | `enable_auto_link=False` reproduces Phase 2 behavior exactly |
| Hebbian | Top-K co-retrieved entries get strengthened or new links |
| All tests | 10 new integration tests + existing 158 still green |

---

## 5. Deviations from Original Plan

| Original (2026-04-08 plan) | Updated | Reason |
|:---------------------------|:--------|:-------|
| Session from explicit `temporal.session_id` field | Derived from `created_at` timestamps within window | `auto_populate()` leaves `temporal={}` empty; no session_id field |
| Various config names | `enable_` prefix for booleans | Consistent with existing `enable_anchor`/`enable_chain` |
| Hebbian on all pairs in result | Top-K only | Avoids O(n^2) pair creation on large result sets |

---

## 6. Recommended Developer

**@dev-alpha-rock** — Straightforward extension of existing `store.py` methods. Clear requirements, existing helper functions to integrate. Medium complexity.

---

## 7. Risks

| Risk | Mitigation |
|:-----|:-----------|
| Auto-linking creates too many links in dense stores | `max_links_per_insert` cap; only score top-20 candidates |
| Hebbian creates link explosion | `hebbian_top_k` limits pairing to top 5; `enable_hebbian` switch |
| Adjacency rebuild cost on every write | Lazy invalidation (set to None); rebuild on next access |
