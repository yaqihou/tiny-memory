---
name: "Phase 3.b — Sleep cycle (LLM-driven consolidation)"
description: "Consolidation pass: structural dedup, LLM-powered anchor enrichment, chain discovery, raw-to-semantic promotion, vocabulary harmonization, decay. First place LLM calls enter TinyMem."
id: 20260409-0001-phase-3b-sleep-cycle
version: 1
status: draft
tags: [workspace, phase-3, phase-3.b, consolidation, sleep-cycle, llm]
context_dependencies:
  - docs/adr/0002-llm-always-in-the-loop.md
  - workspace/2026-04-09-phase3-planning/00-phase1-2-summary.md
  - src/tinymem/store.py
  - src/tinymem/chain/link_ops.py
last_updated: 2026-04-09T12:00:00Z
---

# Phase 3.b — Sleep Cycle (LLM-driven Consolidation)

**Goal**: Implement the consolidation pass: anchor enrichment, chain discovery, episodic-to-semantic promotion, vocabulary harmonization, and link decay. This is the first place LLM calls enter TinyMem.

**Parallelizable with**: 3.a (auto-linking). Different code paths — 3.b creates a new `consolidation/` module and replaces the `consolidate()` stub in `store.py`.

**Prerequisites**: Phase 2 merged.

**Branch**: `phase-3.b-sleep`

---

## 1. Current State

The `MemoryStore.consolidate()` method in `src/tinymem/store.py` (line 421-423) is a stub:

```python
def consolidate(self, *, scope: str | None = None, max_entries: int = 50) -> dict:
    """Stub for Phase 3.b. Returns empty stats."""
    return {"entries_processed": 0, "links_created": 0, "anchors_enriched": 0}
```

ADR 0002 mandates:
- The library never calls an LLM at write time
- Consolidation **requires** a configured LLM client
- No structural-only fallback mode
- `consolidate()` raises if no client configured

Existing helpers ready to use:
- `decay_strengths()` and `prune_weak_links()` in `chain/link_ops.py`
- `StructuralSimilarity` for anchor comparison
- `should_link()` for chain discovery threshold

---

## 2. Scope

### In Scope
- `LLMClient` protocol + implementations (OpenAI, Anthropic, Fake)
- Consolidation cycle orchestrator
- Structural dedup (no LLM)
- Anchor enrichment via LLM
- Chain discovery via LLM
- Raw-to-semantic promotion via LLM
- Vocabulary harmonization
- Link decay and pruning (using existing helpers)
- Lazy trigger integration (write counter)
- CLI `consolidate` command

### Out of Scope
- Real-time auto-linking (Phase 3.a)
- Embedding similarity (Phase 4)
- TOON serialization (Phase 4)

---

## 3. Deliverables

### 3.1 LLM Client Protocol

**Create**: `src/tinymem/consolidation/llm_client.py`

```python
from __future__ import annotations
from typing import Protocol

class LLMClient(Protocol):
    """Protocol for LLM client implementations."""
    def complete(self, prompt: str, *, system: str | None = None) -> str: ...

class ConsolidationNotConfigured(Exception):
    """Raised when consolidate() is called without an LLM client."""
    pass

class FakeClient:
    """Returns fixture responses for deterministic unit tests."""
    def __init__(self, responses: dict[str, str] | None = None): ...
    def complete(self, prompt: str, *, system: str | None = None) -> str: ...

class OpenAIClient:
    """OpenAI implementation. Requires 'openai' package (optional dep)."""
    def __init__(self, model: str = "gpt-4o", api_key: str | None = None): ...
    def complete(self, prompt: str, *, system: str | None = None) -> str: ...

class AnthropicClient:
    """Anthropic implementation. Requires 'anthropic' package (optional dep)."""
    def __init__(self, model: str = "claude-haiku-4-5-20251001", api_key: str | None = None): ...
    def complete(self, prompt: str, *, system: str | None = None) -> str: ...
```

### 3.2 Prompt Templates

**Create**: `src/tinymem/consolidation/prompts.py`

Versioned prompt templates stored as a dict:

```python
PROMPTS = {
    "v1": {
        "anchor_enrichment": "...",
        "chain_discovery": "...",
        "semantic_synthesis": "...",
        "vocabulary_harmonization": "...",
    }
}

def get_prompt(name: str, version: str = "v1") -> str: ...
```

Prompt design principles:
- Each prompt accepts batched inputs (~20 entries at a time)
- Output format is structured (JSON or key-value) for reliable parsing
- Versioned by dict key — bump version when output format changes

### 3.3 Consolidation Cycle Orchestrator

**Create**: `src/tinymem/consolidation/cycle.py`

```python
@dataclass
class ConsolidationResult:
    entries_processed: int
    links_created: int
    anchors_enriched: int
    entries_promoted: int
    links_pruned: int
    duration_seconds: float

class ConsolidationCycle:
    def __init__(self, store: MemoryStore, llm_client: LLMClient): ...

    def run(self, *, scope: str | None = None, max_entries: int = 50,
            max_links: int = 100) -> ConsolidationResult:
        """Run the full consolidation cycle. All steps bounded."""
        # 1. Structural dedup (no LLM)
        #    - Find entries with identical content_hash
        #    - Merge: keep higher-salience entry, archive others
        #
        # 2. Anchor enrichment (LLM)
        #    - Find entries with _meta.needs_enrichment or sparse anchors
        #    - Batch ~20 entries, send to LLM with prompt
        #    - Parse response, update anchors via backend.update_entry()
        #
        # 3. Chain discovery (LLM)
        #    - Batch ~20 unlinked or sparsely-linked entries
        #    - LLM proposes new links with directed/undirected/note
        #    - Filter by should_link() threshold, insert via backend
        #
        # 4. Raw-to-semantic promotion (LLM)
        #    - Find episodic entries older than N days with high salience
        #    - LLM synthesizes into semantic entries
        #    - Original raws: status → "archived", source_entry_ids populated
        #
        # 5. Vocabulary harmonization (LLM)
        #    - Review novel terms in vocabulary.get_novel_terms()
        #    - Flag terms appearing >= 3 times for promotion
        #    - Do NOT auto-promote — record for user approval
        #
        # 6. Decay and pruning (no LLM)
        #    - Apply decay_strengths() to all links
        #    - prune_weak_links() with min_strength=0.1
        #    - Delete pruned links via backend
```

Transaction safety: mark entries as `consolidation_status="consolidating"` before LLM steps; revert to `"raw"` on failure.

### 3.4 MemoryStore Integration

**Modify**: `src/tinymem/store.py`

1. Add to `TinyMemConfig`:
   ```python
   llm_client: LLMClient | None = None
   consolidation_threshold: int = 20  # writes before auto-consolidate
   ```

2. Replace `consolidate()` stub:
   ```python
   def consolidate(self, *, scope=None, max_entries=50) -> dict:
       if self._llm_client is None:
           from tinymem.consolidation.llm_client import ConsolidationNotConfigured
           raise ConsolidationNotConfigured(
               "Consolidation requires an LLM client. "
               "Set TinyMemConfig.llm_client before calling consolidate()."
           )
       from tinymem.consolidation.cycle import ConsolidationCycle
       cycle = ConsolidationCycle(self, self._llm_client)
       result = cycle.run(scope=scope, max_entries=max_entries)
       return asdict(result)
   ```

3. Lazy trigger: in `record_memory()`, after successful insert:
   ```python
   meta = self._backend.get_metadata()
   if meta.write_counter >= self.config.consolidation_threshold:
       self.consolidate(max_entries=50)
   ```
   Must prevent re-entrancy: consolidation's internal writes should not bump counter.

### 3.5 CLI Command

**Modify**: `src/tinymem/cli.py` — the `consolidate` command is already wired but uses stub. It will now call real `store.consolidate()`. Add provider/model options:

```python
@app.command()
def consolidate(
    scope: str | None = typer.Option(None, "--scope", help="Limit to scope"),
    max_entries: int = typer.Option(50, "--max-entries", "-n"),
    provider: str = typer.Option("openai", "--provider", "-p", help="LLM provider"),
    model: str | None = typer.Option(None, "--model", "-m", help="Model name"),
) -> None:
    ...
```

### 3.6 Tests

**Create**: `tests/unit/test_consolidation_structural.py`
- Structural dedup identifies duplicate content_hash entries
- Decay multiplies strengths correctly
- Pruning removes links below threshold
- ConsolidationNotConfigured raised when no client

**Create**: `tests/integration/test_consolidation_cycle_fake.py`
- Full cycle runs with `FakeClient` returning fixture responses
- Deterministic golden output test
- Failure handling: LLM timeout → entries revert from "consolidating" to "raw"
- No partial state after failure

---

## 4. Exit Criteria

| Criterion | Target |
|:----------|:-------|
| `consolidate()` raises without client | `ConsolidationNotConfigured` with actionable message |
| FakeClient produces deterministic results | Golden output test passes |
| Failure handling | Entries revert from "consolidating" to "raw" on LLM failure |
| Lazy trigger | Auto-consolidate fires after threshold writes |
| CLI functional | `tinymem consolidate --scope x` works with configured LLM |
| All tests | New unit + integration tests pass; existing 158+ still green |

---

## 5. Deviations from Original Plan

| Original (2026-04-08 plan) | Updated | Reason |
|:---------------------------|:--------|:-------|
| Separate structural vs LLM modes | Interleaved in single pass | Simpler orchestration; all steps bounded |
| Prompt files in `prompts/v1/*.txt` | Dict in `prompts.py` | Single file, versioned by key, no file I/O |
| Complex transaction per step | Simple `consolidation_status` marking | Sufficient for Phase 0-1 scale |
| `FakeClient` as separate test util | Part of `llm_client.py` | Colocated with protocol definition |

---

## 6. Recommended Developer

**@dev-beta-nova** — Creative problem-solver for prompt design, LLM API quirks, and balancing multiple consolidation steps. High complexity.

---

## 7. Risks

| Risk | Mitigation |
|:-----|:-----------|
| LLM prompt format breaks on edge cases | Versioned prompts; parse with fallback; FakeClient for testing |
| Consolidation takes too long | `max_entries`, `max_links`, `max_wall_time` bounds |
| Lazy trigger causes re-entrancy | Internal consolidation writes don't bump counter |
| Optional deps (openai, anthropic) not installed | Import inside method; raise with actionable message |
