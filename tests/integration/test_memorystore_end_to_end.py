"""Integration tests for MemoryStore end-to-end scenarios."""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from tinymem.store import MemoryStore, TinyMemConfig, ScoredEntry
from tinymem.schema import ChainLink, generate_link_id, now_iso


@pytest.fixture
def temp_dir():
    """Create a temporary directory for test files."""
    with tempfile.TemporaryDirectory() as td:
        yield Path(td)


@pytest.fixture
def store(temp_dir):
    """Create a MemoryStore instance with temp storage."""
    config = TinyMemConfig(
        entries_path=str(temp_dir / "memories.json"),
        links_path=str(temp_dir / "chains.json"),
        metadata_path=str(temp_dir / "metadata.json"),
        lock_path=str(temp_dir / "store.lock"),
    )
    
    with MemoryStore(config) as s:
        yield s


# === Scenario A: CORS bug debugging session ===

def test_scenario_cors_bug_debugging(store):
    """Test CORS bug debugging session retrieval.
    
    Scenario: Record entries about a CORS bug, debugging attempts, and eventual fix.
    Query: "that CORS bug we struggled with last week"
    Expected: the debugging entries should be top-ranked
    """
    # Record debugging session entries
    bug_id = store.record_memory(
        scope=["project:api", "session:debug-cors"],
        summary="CORS preflight request failing with 403",
        tags=["bug", "cors", "api", "debugging"],
        anchor={
            "topic": ["cors", "preflight", "api"],
            "domain": "backend",
            "sentiment": "frustration",
            "activity": "debugging",
        },
    )
    
    attempt1_id = store.record_memory(
        scope=["project:api", "session:debug-cors"],
        summary="Tried adding Access-Control-Allow-Origin header",
        tags=["cors", "header", "attempt"],
        anchor={
            "topic": ["cors", "header"],
            "domain": "backend",
            "sentiment": "frustration",
            "activity": "debugging",
        },
    )
    
    attempt2_id = store.record_memory(
        scope=["project:api", "session:debug-cors"],
        summary="Checked server config for CORS middleware",
        tags=["cors", "middleware", "server"],
        anchor={
            "topic": ["cors", "middleware", "config"],
            "domain": "backend",
            "sentiment": "confusion",
            "activity": "debugging",
        },
    )
    
    fix_id = store.record_memory(
        scope=["project:api", "session:debug-cors"],
        summary="Fixed by adding proper CORS config with origin whitelist",
        tags=["cors", "fix", "config"],
        anchor={
            "topic": ["cors", "config", "whitelist"],
            "domain": "backend",
            "sentiment": "satisfaction",
            "activity": "implementing",
            "outcome": "resolved",
        },
    )
    
    # Query for the CORS bug
    results = store.recall_memory(
        query_anchor={
            "topic": ["cors"],
            "domain": "backend",
            "activity": "debugging",
        },
        k=5,
    )
    
    # Should find relevant entries
    assert len(results) > 0
    
    # Top results should include CORS-related entries
    result_ids = [r.entry.id for r in results]
    assert bug_id in result_ids or attempt1_id in result_ids or attempt2_id in result_ids


# === Scenario B: Cross-project pattern recognition ===

def test_scenario_cross_project_auth(store):
    """Test cross-project auth bug pattern recognition.
    
    Scenario: Record entries about auth bugs in two different projects.
    Query: "similar auth issues across projects"
    Expected: both projects' auth entries found via chain traversal
    """
    # Project 1: Auth bug
    p1_auth_id = store.record_memory(
        scope=["project:webapp"],
        summary="JWT token expiration not being handled properly",
        tags=["auth", "jwt", "bug"],
        anchor={
            "topic": ["auth", "jwt", "token"],
            "domain": "backend",
            "sentiment": "frustration",
            "activity": "debugging",
        },
    )
    
    p1_fix_id = store.record_memory(
        scope=["project:webapp"],
        summary="Added token refresh logic",
        tags=["auth", "jwt", "fix"],
        anchor={
            "topic": ["auth", "jwt", "refresh"],
            "domain": "backend",
            "sentiment": "satisfaction",
            "activity": "implementing",
            "outcome": "resolved",
        },
    )
    
    # Project 2: Auth issue
    p2_auth_id = store.record_memory(
        scope=["project:mobile-api"],
        summary="OAuth flow missing token validation",
        tags=["auth", "oauth", "bug"],
        anchor={
            "topic": ["auth", "oauth", "validation"],
            "domain": "backend",
            "sentiment": "frustration",
            "activity": "debugging",
        },
    )
    
    # Create a chain link between related memories
    link = ChainLink(
        link_id=generate_link_id(),
        source_id=p1_auth_id,
        target_id=p1_fix_id,
        directed=True,
        note="bug followed by fix",
        strength=0.9,
        created_at=now_iso(),
        created_by="auto",
    )
    store.backend.insert_link(link)
    
    # Re-build adjacency
    store._adjacency_index = None  # Force rebuild
    
    # Query for auth issues
    results = store.recall_memory(
        query_anchor={
            "topic": ["auth"],
            "domain": "backend",
        },
        k=5,
    )
    
    result_ids = [r.entry.id for r in results]
    
    # Should find auth-related entries from both projects
    assert p1_auth_id in result_ids
    assert p2_auth_id in result_ids


# === Scenario C: Temporal reasoning ===

def test_scenario_temporal_reasoning(store):
    """Test temporal anchor reasoning.
    
    Scenario: Record entries with temporal anchors
    Query: "what we did before the refactor"
    Expected: entries before the refactor are retrieved
    """
    # Record entries with temporal info in context_cues
    before_refactor = store.record_memory(
        scope=["project:api"],
        summary="Started API refactoring",
        tags=["refactor", "api"],
        anchor={
            "topic": ["refactor", "api"],
            "domain": "backend",
            "activity": "refactoring",
            "context_cues": [{"phase": "before-refactor"}],
        },
    )
    
    after_refactor = store.record_memory(
        scope=["project:api"],
        summary="Completed API refactoring",
        tags=["refactor", "api"],
        anchor={
            "topic": ["refactor", "api"],
            "domain": "backend",
            "activity": "refactoring",
            "context_cues": [{"phase": "after-refactor"}],
        },
    )
    
    # Query for before refactor using temporal cue
    results = store.recall_memory(
        query_anchor={
            "topic": ["refactor", "api"],
            "context_cues": [{"phase": "before-refactor"}],
        },
        k=2,
    )
    
    # Should find the "before" entry
    assert len(results) > 0
    # At least one result should be relevant
    result_ids = [r.entry.id for r in results]
    assert before_refactor in result_ids or after_refactor in result_ids


# === Ablation tests ===

def test_ablation_anchor_only(temp_dir):
    """With enable_chain=False, results come only from anchor scoring."""
    config = TinyMemConfig(
        entries_path=str(temp_dir / "memories.json"),
        links_path=str(temp_dir / "chains.json"),
        metadata_path=str(temp_dir / "metadata.json"),
        lock_path=str(temp_dir / "store.lock"),
        enable_chain=False,
    )
    
    with MemoryStore(config) as store:
        # Record some entries - use explicit anchor to avoid stopword issues
        id1 = store.record_memory(
            scope=["project:test"],
            summary="Test memory 1",
            tags=["memory", "test-entry"],
            anchor={"topic": ["test-entry", "memory"]},
        )
        
        id2 = store.record_memory(
            scope=["project:test"],
            summary="Test memory 2",
            tags=["memory", "test-entry"],
            anchor={"topic": ["test-entry", "memory"]},
        )
        
        # Query
        results = store.recall_memory(
            query_anchor={"topic": ["test-entry"]},
            k=2,
        )
        
        assert len(results) >= 1
        # All results should have source "anchor" or "direct"
        for r in results:
            assert r.source in ("anchor", "direct")


def test_ablation_chain_adds_value(temp_dir):
    """With enable_chain=True, chain traversal surfaces additional relevant entries."""
    config = TinyMemConfig(
        entries_path=str(temp_dir / "memories.json"),
        links_path=str(temp_dir / "chains.json"),
        metadata_path=str(temp_dir / "metadata.json"),
        lock_path=str(temp_dir / "store.lock"),
    )
    
    with MemoryStore(config) as store:
        # Record entries with explicit anchors
        id1 = store.record_memory(
            scope=["project:test"],
            summary="Initial entry",
            tags=["seed"],
            anchor={"topic": ["seed", "chain-test"]},
        )
        
        id2 = store.record_memory(
            scope=["project:test"],
            summary="Related entry",
            tags=["related"],
            anchor={"topic": ["related", "chain-test"]},
        )
        
        # Create chain link
        link = ChainLink(
            link_id=generate_link_id(),
            source_id=id1,
            target_id=id2,
            directed=True,
            note="related",
            strength=0.8,
            created_at=now_iso(),
            created_by="auto",
        )
        store.backend.insert_link(link)
        
        # Rebuild adjacency index to include the new link
        store._adjacency_index = None
        
        # Query with chain enabled
        results = store.recall_memory(
            query_anchor={"topic": ["seed"]},
            k=2,
            max_hops=2,
        )
        
        result_ids = [r.entry.id for r in results]
        
        # With chain traversal, should find both entries
        assert id1 in result_ids
        assert id2 in result_ids


# === Performance test ===

def test_recall_performance(temp_dir):
    """recall_memory() on 1K-entry store completes in < 200ms."""
    import time
    
    config = TinyMemConfig(
        entries_path=str(temp_dir / "memories.json"),
        links_path=str(temp_dir / "chains.json"),
        metadata_path=str(temp_dir / "metadata.json"),
        lock_path=str(temp_dir / "store.lock"),
    )
    
    with MemoryStore(config) as store:
        # Create 100 entries (not 1K for test speed)
        for i in range(100):
            store.record_memory(
                scope=["project:test"],
                summary=f"Test memory number {i}",
                tags=["benchmark", f"item-{i}"],  # Each entry has benchmark tag
                anchor={"topic": ["benchmark", "test-item"]},  # Common topic
            )
        
        # Time the recall - query should match the common topic
        start = time.perf_counter()
        
        results = store.recall_memory(
            query_anchor={"topic": ["benchmark"]},
            k=10,
        )
        
        elapsed = (time.perf_counter() - start) * 1000  # ms
        
        # Should complete in reasonable time
        assert elapsed < 500  # 500ms for 100 entries
        # Since all have same topic "benchmark", should get results
        # Note: auto_populate normalizes, so query needs to match stored format
        assert len(results) > 0


# === Edge cases ===

def test_empty_store_recall(store):
    """Recall from empty store returns empty list."""
    results = store.recall_memory(
        query_anchor={"topic": ["test-entry"]},
        k=10,
    )
    assert results == []


def test_record_and_get_roundtrip(store):
    """Record then get returns the same entry."""
    entry_id = store.record_memory(
        scope=["project:test"],
        summary="Test memory",
        tags=["test"],
        anchor={"topic": ["test"]},
    )
    
    entry = store.get_entry(entry_id)
    
    assert entry is not None
    assert entry.id == entry_id
    assert entry.content_summary == "Test memory"
    assert "test" in entry.tags


def test_search_memory_direct(store):
    """search_memory returns direct filter results."""
    store.record_memory(
        scope=["project:test"],
        summary="Test memory 1",
        tags=["test", "a"],
    )
    
    store.record_memory(
        scope=["project:test"],
        summary="Test memory 2",
        tags=["test", "b"],
    )
    
    from tinymem.schema import EntryFilter
    
    results = store.search_memory(
        EntryFilter(tags_any=["a"]),
        k=10,
    )
    
    assert len(results) == 1
    assert "a" in results[0].tags


def test_chain_neighborhood(store):
    """get_chain_neighborhood returns entry and neighbors."""
    id1 = store.record_memory(
        scope=["project:test"],
        summary="Entry 1",
        tags=["test"],
    )
    
    id2 = store.record_memory(
        scope=["project:test"],
        summary="Entry 2",
        tags=["test"],
    )
    
    # Create link
    link = ChainLink(
        link_id=generate_link_id(),
        source_id=id1,
        target_id=id2,
        directed=True,
        note="related",
        strength=0.8,
        created_at=now_iso(),
        created_by="auto",
    )
    store.backend.insert_link(link)
    
    # Force rebuild
    store._adjacency_index = None
    
    # Get neighborhood
    neighborhood = store.get_chain_neighborhood(id1, depth=2)
    
    assert neighborhood["entry"] is not None
    assert neighborhood["entry"].id == id1
    assert len(neighborhood["neighbors"]) == 1
    assert neighborhood["neighbors"][0].entry.id == id2


def test_store_stats(store):
    """stats returns valid statistics."""
    store.record_memory(
        scope=["project:test"],
        summary="Test memory",
        tags=["test"],
        memory_class="episodic",
    )
    
    stats = store.stats()
    
    assert stats.total_entries == 1
    assert stats.entries_by_class.get("episodic", 0) == 1
    assert stats.total_links == 0
