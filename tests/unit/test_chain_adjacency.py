from __future__ import annotations

import pytest
from tinymem.chain.adjacency import AdjacencyIndex, NeighborInfo


def make_link(source, target, directed=True, strength=0.8, link_id=None):
    """Helper to create a link dict."""
    if link_id is None:
        link_id = f"link-{source}-{target}"
    return {
        "link_id": link_id,
        "source_id": source,
        "target_id": target,
        "directed": directed,
        "strength": strength,
        "note": None,
        "created_at": "2026-04-09T00:00:00Z",
        "created_by": "test",
    }


class TestAdjacencyBuild:
    """Tests for building the adjacency index."""

    def test_build_from_empty_iterator(self):
        """Empty iterator creates empty index."""
        index = AdjacencyIndex.build(iter([]))
        assert index.link_count() == 0
        assert index.all_node_ids() == set()

    def test_build_simple_directed(self):
        """Single directed link: A → B."""
        links = [make_link("A", "B", directed=True)]
        index = AdjacencyIndex.build(iter(links))
        
        assert index.link_count() == 1
        assert index.all_node_ids() == {"A", "B"}
        
        # A's outbound is B
        outbound_a = index.outbound_neighbors("A")
        assert len(outbound_a) == 1
        assert outbound_a[0].neighbor_id == "B"
        
        # B's inbound is A
        inbound_b = index.inbound_neighbors("B")
        assert len(inbound_b) == 1
        assert inbound_b[0].neighbor_id == "A"

    def test_build_undirected_appears_both_directions(self):
        """Undirected link A—B appears in both directions."""
        links = [make_link("A", "B", directed=False)]
        index = AdjacencyIndex.build(iter(links))
        
        assert index.link_count() == 1
        assert index.all_node_ids() == {"A", "B"}
        
        # A's neighbors include B (both outbound and inbound)
        neighbors_a = index.neighbors("A")
        neighbor_ids = {n.neighbor_id for n in neighbors_a}
        assert neighbor_ids == {"B"}
        
        # B's neighbors include A
        neighbors_b = index.neighbors("B")
        neighbor_ids = {n.neighbor_id for n in neighbors_b}
        assert neighbor_ids == {"A"}


class TestNeighbors:
    """Tests for neighbor queries."""

    def test_neighbors_combines_inbound_and_outbound(self):
        """neighbors() combines both directions."""
        # A → B and C → A
        links = [
            make_link("A", "B", directed=True),
            make_link("C", "A", directed=True),
        ]
        index = AdjacencyIndex.build(iter(links))
        
        neighbors = index.neighbors("A")
        neighbor_ids = {n.neighbor_id for n in neighbors}
        
        # Should include B (outbound) and C (inbound)
        assert neighbor_ids == {"B", "C"}

    def test_outbound_only(self):
        """outbound_neighbors only returns forward direction."""
        links = [
            make_link("A", "B", directed=True),
            make_link("C", "A", directed=True),
        ]
        index = AdjacencyIndex.build(iter(links))
        
        outbound = index.outbound_neighbors("A")
        outbound_ids = {n.neighbor_id for n in outbound}
        
        # Only B, not C (C is inbound)
        assert outbound_ids == {"B"}

    def test_inbound_only(self):
        """inbound_neighbors only returns reverse direction."""
        links = [
            make_link("A", "B", directed=True),
            make_link("C", "A", directed=True),
        ]
        index = AdjacencyIndex.build(iter(links))
        
        inbound = index.inbound_neighbors("A")
        inbound_ids = {n.neighbor_id for n in inbound}
        
        # Only C, not B (B is outbound)
        assert inbound_ids == {"C"}


class TestHasNeighbors:
    """Tests for has_neighbors method."""

    def test_has_neighbors_true(self):
        """Connected node returns True."""
        links = [make_link("A", "B", directed=True)]
        index = AdjacencyIndex.build(iter(links))
        
        assert index.has_neighbors("A") is True
        assert index.has_neighbors("B") is True

    def test_has_neighbors_false_isolated(self):
        """Isolated node returns False."""
        index = AdjacencyIndex.build(iter([]))
        
        assert index.has_neighbors("A") is False

    def test_has_neighbors_missing_node(self):
        """Missing node returns False."""
        links = [make_link("A", "B", directed=True)]
        index = AdjacencyIndex.build(iter(links))
        
        assert index.has_neighbors("Z") is False


class TestAllNodeIds:
    """Tests for all_node_ids method."""

    def test_returns_connected_nodes_only(self):
        """Only nodes with links are returned."""
        links = [
            make_link("A", "B", directed=True),
            make_link("B", "C", directed=True),
        ]
        index = AdjacencyIndex.build(iter(links))
        
        assert index.all_node_ids() == {"A", "B", "C"}

    def test_empty_graph_returns_empty_set(self):
        """Empty index returns empty set."""
        index = AdjacencyIndex.build(iter([]))
        
        assert index.all_node_ids() == set()


class TestLinkCount:
    """Tests for link_count method."""

    def test_counts_unique_links(self):
        """link_count returns unique link count."""
        links = [
            make_link("A", "B", directed=True),
            make_link("B", "C", directed=True),
        ]
        index = AdjacencyIndex.build(iter(links))
        
        assert index.link_count() == 2

    def test_empty_returns_zero(self):
        """Empty graph returns 0."""
        index = AdjacencyIndex.build(iter([]))
        
        assert index.link_count() == 0


class TestDuplicateLinks:
    """Tests for duplicate link handling (last-write-wins)."""

    def test_duplicate_link_id_uses_first(self):
        """Duplicate link_id keeps first occurrence."""
        links = [
            make_link("A", "B", directed=True, strength=0.9, link_id="dup-link"),
            make_link("A", "B", directed=True, strength=0.1, link_id="dup-link"),
        ]
        index = AdjacencyIndex.build(iter(links))
        
        # Should only count as 1 link (last-write-wins behavior documented)
        assert index.link_count() == 1
        
        # Strength should be from first link (last-write-wins)
        neighbors = index.outbound_neighbors("A")
        assert len(neighbors) == 1
        assert neighbors[0].strength == 0.9


class TestNeighborInfo:
    """Tests for NeighborInfo dataclass."""

    def test_neighbor_info_fields(self):
        """NeighborInfo has expected fields."""
        info = NeighborInfo(
            neighbor_id="B",
            link_id="link-A-B",
            strength=0.8,
            directed=True
        )
        
        assert info.neighbor_id == "B"
        assert info.link_id == "link-A-B"
        assert info.strength == 0.8
        assert info.directed is True


class TestDirectedVsUndirected:
    """Tests for directed vs undirected link behavior."""

    def test_directed_not_in_reverse_outbound(self):
        """Directed link A→B does not appear in B's outbound."""
        links = [make_link("A", "B", directed=True)]
        index = AdjacencyIndex.build(iter(links))
        
        # B's outbound should be empty
        assert index.outbound_neighbors("B") == []

    def test_undirected_in_both_outbound(self):
        """Undirected link A—B appears in both A's and B's outbound."""
        links = [make_link("A", "B", directed=False)]
        index = AdjacencyIndex.build(iter(links))
        
        # Both should have each other in outbound
        assert index.outbound_neighbors("A")[0].neighbor_id == "B"
        assert index.outbound_neighbors("B")[0].neighbor_id == "A"


class TestEdgeCases:
    """Tests for edge cases and adversarial inputs."""

    def test_self_loop(self):
        """Self-loops A→A are handled."""
        links = [make_link("A", "A", directed=True)]
        index = AdjacencyIndex.build(iter(links))
        
        # A should have itself as neighbor
        neighbors = index.neighbors("A")
        neighbor_ids = {n.neighbor_id for n in neighbors}
        assert "A" in neighbor_ids

    def test_multiple_links_same_node(self):
        """Multiple links from same source are all tracked."""
        links = [
            make_link("A", "B", directed=True),
            make_link("A", "C", directed=True),
            make_link("A", "D", directed=True),
        ]
        index = AdjacencyIndex.build(iter(links))
        
        outbound = index.outbound_neighbors("A")
        neighbor_ids = {n.neighbor_id for n in outbound}
        assert neighbor_ids == {"B", "C", "D"}

    def test_strength_zero(self):
        """Links with strength=0 are still indexed."""
        links = [make_link("A", "B", directed=True, strength=0.0)]
        index = AdjacencyIndex.build(iter(links))
        
        neighbors = index.neighbors("A")
        assert len(neighbors) == 1
        assert neighbors[0].strength == 0.0

    def test_strength_out_of_range(self):
        """Strength values outside 0-1 are accepted (no validation)."""
        links = [
            make_link("A", "B", directed=True, strength=1.5),
            make_link("C", "D", directed=True, strength=-0.5),
        ]
        index = AdjacencyIndex.build(iter(links))
        
        assert index.link_count() == 2
        assert index.outbound_neighbors("A")[0].strength == 1.5
        assert index.outbound_neighbors("C")[0].strength == -0.5