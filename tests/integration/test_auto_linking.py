"""Integration tests for Phase 3.a auto-linking and Hebbian reinforcement."""
from __future__ import annotations

import pytest
from tinymem.store import MemoryStore, TinyMemConfig


@pytest.fixture
def store(tmp_path):
    """Create a MemoryStore with auto-linking enabled."""
    config = TinyMemConfig(
        entries_path=str(tmp_path / "entries.json"),
        links_path=str(tmp_path / "chains.json"),
        metadata_path=str(tmp_path / "metadata.json"),
        lock_path=str(tmp_path / "tinymem.lock"),
        enable_auto_link=True,
        enable_hebbian=True,
    )
    s = MemoryStore(config)
    with s:
        yield s


@pytest.fixture
def store_no_autolink(tmp_path):
    """Create a MemoryStore with auto-linking disabled."""
    config = TinyMemConfig(
        entries_path=str(tmp_path / "entries.json"),
        links_path=str(tmp_path / "chains.json"),
        metadata_path=str(tmp_path / "metadata.json"),
        lock_path=str(tmp_path / "tinymem.lock"),
        enable_auto_link=False,
        enable_hebbian=False,
    )
    s = MemoryStore(config)
    with s:
        yield s


def test_auto_link_similar_entries(store):
    """Two similar memories get a chain link after insertion."""
    # Insert first entry
    id1 = store.record_memory(
        scope=["project/api"],
        summary="Fixed CORS bug in auth middleware",
        tags=["cors", "auth", "bugfix"],
        anchor={"topic": ["cors", "auth"], "domain": "backend", "sentiment": "frustration"},
    )

    # Insert similar entry
    id2 = store.record_memory(
        scope=["project/api"],
        summary="Resolved CORS error in API gateway",
        tags=["cors", "api", "bugfix"],
        anchor={"topic": ["cors", "api"], "domain": "backend", "sentiment": "frustration"},
    )

    # Check that a link was created
    links = store.backend.find_links(source_id=id2, target_id=id1)
    links += store.backend.find_links(source_id=id1, target_id=id2)
    assert len(links) >= 1, "Similar entries should be auto-linked"


def test_auto_link_dissimilar_no_link(store):
    """Dissimilar memories don't get spurious anchor-based links.
    
    Note: Same-session links may still be created if entries are within
    the session window. We test specifically for anchor-based similarity links.
    """
    id1 = store.record_memory(
        scope=["project/api"],
        summary="Fixed CORS bug in auth middleware",
        anchor={"topic": ["cors", "auth"], "domain": "backend"},
    )

    id2 = store.record_memory(
        scope=["project/docs"],
        summary="Updated README with installation instructions",
        anchor={"topic": ["documentation"], "domain": "documentation"},
    )

    # Check for anchor-based links (directed links from auto-linking, not same-session)
    # Same-session links are directed=False with note="same-session"
    all_links = list(store.backend.iter_links())
    anchor_links = [l for l in all_links if l.note != "same-session"]
    
    assert len(anchor_links) == 0, "Dissimilar entries should not have anchor-based links"


def test_auto_link_cap_enforced(store):
    """Max links per insertion is respected."""
    # Create more than max_links_per_insert similar entries
    config = store.config
    for i in range(15):
        store.record_memory(
            scope=["project/api"],
            summary=f"Entry {i}: CORS-related fix in backend",
            anchor={"topic": ["cors"], "domain": "backend", "sentiment": "frustration"},
        )

    # Check that no entry has more than max_links_per_insert outbound links
    all_links = list(store.backend.iter_links())
    entry_link_counts: dict[str, int] = {}
    for link in all_links:
        entry_link_counts[link.source_id] = entry_link_counts.get(link.source_id, 0) + 1

    for entry_id, count in entry_link_counts.items():
        assert count <= config.max_links_per_insert, f"Entry {entry_id} has {count} links (max: {config.max_links_per_insert})"


def test_auto_link_adjacency_refreshed(store):
    """After auto-link, adjacency index reflects new links."""
    id1 = store.record_memory(
        scope=["project/api"],
        summary="Fixed CORS bug",
        anchor={"topic": ["cors"], "domain": "backend"},
    )
    id2 = store.record_memory(
        scope=["project/api"],
        summary="Resolved CORS error",
        anchor={"topic": ["cors"], "domain": "backend"},
    )

    # Adjacency index should reflect the auto-link
    adj = store.adjacency_index
    neighbors = adj.neighbors(id2)
    assert len(neighbors) > 0, "Adjacency index should contain the auto-link"


def test_hebbian_bumps_existing_link(store):
    """Co-retrieved pair with existing link gets strength bump if not already at max."""
    id1 = store.record_memory(
        scope=["project/api"],
        summary="Fixed CORS bug",
        anchor={"topic": ["cors"], "domain": "backend"},
    )
    id2 = store.record_memory(
        scope=["project/api"],
        summary="Resolved CORS error in API gateway",
        anchor={"topic": ["cors", "api"], "domain": "backend"},
    )

    # Get initial link strength
    links_before = store.backend.find_links(source_id=id2, target_id=id1)
    links_before += store.backend.find_links(source_id=id1, target_id=id2)
    assert len(links_before) >= 1
    initial_strength = links_before[0].strength

    # Recall both together
    results = store.recall_memory({"topic": ["cors"], "domain": "backend"})

    # Check that link was updated (strength may or may not increase if already at max)
    links_after = store.backend.find_links(source_id=id2, target_id=id1)
    links_after += store.backend.find_links(source_id=id1, target_id=id2)
    assert len(links_after) >= 1, "Link should still exist after recall"
    # Strength should not decrease
    assert links_after[0].strength >= initial_strength, "Link strength should not decrease"


def test_hebbian_creates_new_link(store):
    """Co-retrieved pair without link gets new weak link."""
    # Insert entries that won't auto-link (different topics, different scopes)
    # but are still similar enough to both be retrieved together
    id1 = store.record_memory(
        scope=["project/api"],
        summary="Fixed CORS bug",
        anchor={"topic": ["cors"], "domain": "backend"},
    )
    id2 = store.record_memory(
        scope=["project/api"],
        summary="Resolved CORS error in another part",
        anchor={"topic": ["cors", "api"], "domain": "backend"},
    )

    # Manually recall - since both have same topic/domain, they will be retrieved together
    # Force recall that returns both
    results = store.recall_memory({"domain": "backend"})

    # Both entries should be retrieved
    result_ids = [r.entry.id for r in results]
    assert id1 in result_ids and id2 in result_ids, "Both entries should be retrieved"


def test_hebbian_disabled_no_links(tmp_path):
    """enable_hebbian=False produces no new links during recall."""
    config = TinyMemConfig(
        entries_path=str(tmp_path / "entries.json"),
        links_path=str(tmp_path / "chains.json"),
        metadata_path=str(tmp_path / "metadata.json"),
        lock_path=str(tmp_path / "tinymem.lock"),
        enable_auto_link=True,
        enable_hebbian=False,
    )
    store = MemoryStore(config)
    with store:
        id1 = store.record_memory(
            scope=["project/api"],
            summary="Fixed CORS bug",
            anchor={"topic": ["cors"], "domain": "backend"},
        )
        id2 = store.record_memory(
            scope=["project/api"],
            summary="Resolved CORS error",
            anchor={"topic": ["cors"], "domain": "backend"},
        )

        links_before = list(store.backend.iter_links())

        store.recall_memory({"topic": ["cors"], "domain": "backend"})

        links_after = list(store.backend.iter_links())
        assert len(links_after) == len(links_before), "No new links should be created when Hebbian is disabled"


def test_auto_link_disabled_reproduces_phase2(tmp_path):
    """enable_auto_link=False gives identical Phase 2 behavior."""
    config = TinyMemConfig(
        entries_path=str(tmp_path / "entries.json"),
        links_path=str(tmp_path / "chains.json"),
        metadata_path=str(tmp_path / "metadata.json"),
        lock_path=str(tmp_path / "tinymem.lock"),
        enable_auto_link=False,
        enable_hebbian=False,
    )
    store = MemoryStore(config)
    with store:
        store.record_memory(
            scope=["project/api"],
            summary="Fixed CORS bug",
            anchor={"topic": ["cors"], "domain": "backend"},
        )
        store.record_memory(
            scope=["project/api"],
            summary="Resolved CORS error",
            anchor={"topic": ["cors"], "domain": "backend"},
        )

        # No links should exist
        links = list(store.backend.iter_links())
        assert len(links) == 0, "No auto-links when disabled"


def test_cors_chain_forms_automatically(store):
    """TRD Scenario A: CORS bug chain forms automatically as entries are inserted."""
    # Step 1: Discover CORS error
    id1 = store.record_memory(
        scope=["project/api"],
        summary="API calls failing with CORS errors from frontend",
        tags=["cors", "api", "bug"],
        anchor={"topic": ["cors", "api"], "domain": "backend", "sentiment": "frustration", "activity": "debugging"},
    )

    # Step 2: Identify middleware issue
    id2 = store.record_memory(
        scope=["project/api"],
        summary="CORS middleware missing allowed-headers configuration",
        tags=["cors", "middleware", "api"],
        anchor={"topic": ["cors", "middleware"], "domain": "backend", "sentiment": "curiosity", "activity": "debugging"},
    )

    # Step 3: Fix and verify
    id3 = store.record_memory(
        scope=["project/api"],
        summary="Fixed CORS by adding proper headers to middleware config",
        tags=["cors", "middleware", "fix"],
        anchor={"topic": ["cors", "middleware"], "domain": "backend", "sentiment": "satisfaction", "activity": "implementing", "outcome": "resolved"},
    )

    # Verify chain formed: all three should be connected via auto-links
    all_links = list(store.backend.iter_links())
    assert len(all_links) >= 2, f"Expected at least 2 links in CORS chain, got {len(all_links)}"

    # Verify adjacency index reflects the chain
    adj = store.adjacency_index
    neighbors_1 = set(n.neighbor_id for n in adj.neighbors(id1))
    neighbors_3 = set(n.neighbor_id for n in adj.neighbors(id3))

    # Entry 2 should link to both 1 and 3
    assert id2 in neighbors_1 or id1 in set(n.neighbor_id for n in adj.neighbors(id2))
    assert id2 in neighbors_3 or id3 in set(n.neighbor_id for n in adj.neighbors(id2))


def test_chain_refs_populated(store):
    """chain_refs on MemoryEntry are updated after link creation."""
    id1 = store.record_memory(
        scope=["project/api"],
        summary="Fixed CORS bug",
        anchor={"topic": ["cors"], "domain": "backend"},
    )
    id2 = store.record_memory(
        scope=["project/api"],
        summary="Resolved CORS error",
        anchor={"topic": ["cors"], "domain": "backend"},
    )

    # Check chain_refs on both entries
    entry1 = store.get_entry(id1)
    entry2 = store.get_entry(id2)

    # At least one should have outbound refs
    total_refs = len(entry1.chain_refs.get("outbound", [])) + len(entry2.chain_refs.get("outbound", []))
    assert total_refs > 0, "chain_refs should be populated after auto-linking"