from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterator


@dataclass
class NeighborInfo:
    """Information about a neighboring memory in the chain graph."""
    neighbor_id: str
    link_id: str
    strength: float
    directed: bool


@dataclass
class AdjacencyIndex:
    """
    In-memory adjacency index for the chain graph.
    Built from an iterable of ChainLink objects.
    O(1) neighbor lookup, O(N) build.
    """
    _outbound: dict[str, list[NeighborInfo]] = field(default_factory=dict)
    _inbound: dict[str, list[NeighborInfo]] = field(default_factory=dict)
    _link_ids: set[str] = field(default_factory=set)

    @classmethod
    def build(cls, links: Iterator) -> AdjacencyIndex:
        """
        Build index from an iterable of ChainLink objects (or dicts).
        
        - Undirected links appear in BOTH directions.
        - Directed links: source→target in outbound, source→target in target's inbound.
        - Duplicate links: last-write-wins (document this behavior).
        """
        index = cls()
        
        # Convert to list to allow multiple iterations
        link_list = list(links)
        
        for link in link_list:
            # Handle both dataclass and dict formats
            if hasattr(link, '__dataclass_fields__'):
                # It's a ChainLink dataclass
                link_id = link.link_id
                source_id = link.source_id
                target_id = link.target_id
                directed = link.directed
                strength = link.strength
            else:
                # It's a dict
                link_id = link['link_id']
                source_id = link['source_id']
                target_id = link['target_id']
                directed = link['directed']
                strength = link['strength']
            
            # Track link ID for counting (last-write-wins: skip if already seen)
            # This ensures only one NeighborInfo per unique link_id
            if link_id in index._link_ids:
                continue
            index._link_ids.add(link_id)
            
            # Add to outbound: source → target
            if source_id not in index._outbound:
                index._outbound[source_id] = []
            index._outbound[source_id].append(NeighborInfo(
                neighbor_id=target_id,
                link_id=link_id,
                strength=strength,
                directed=directed
            ))
            
            # Add to inbound: target ← source
            if target_id not in index._inbound:
                index._inbound[target_id] = []
            index._inbound[target_id].append(NeighborInfo(
                neighbor_id=source_id,
                link_id=link_id,
                strength=strength,
                directed=directed
            ))
            
            # For undirected links, also add reverse to outbound
            if not directed:
                if target_id not in index._outbound:
                    index._outbound[target_id] = []
                index._outbound[target_id].append(NeighborInfo(
                    neighbor_id=source_id,
                    link_id=link_id,
                    strength=strength,
                    directed=directed
                ))
                # And reverse to inbound (already added above)
        
        return index

    def neighbors(self, memory_id: str) -> list[NeighborInfo]:
        """Get all neighbors (combines outbound + inbound, handling directionality)."""
        result: list[NeighborInfo] = []
        seen: set[str] = set()
        
        # Get outbound neighbors
        for neighbor in self._outbound.get(memory_id, []):
            key = (neighbor.neighbor_id, neighbor.link_id)
            if key not in seen:
                seen.add(key)
                result.append(neighbor)
        
        # Get inbound neighbors
        for neighbor in self._inbound.get(memory_id, []):
            key = (neighbor.neighbor_id, neighbor.link_id)
            if key not in seen:
                seen.add(key)
                result.append(neighbor)
        
        return result

    def outbound_neighbors(self, memory_id: str) -> list[NeighborInfo]:
        """Get outbound neighbors (follows link direction)."""
        return list(self._outbound.get(memory_id, []))

    def inbound_neighbors(self, memory_id: str) -> list[NeighborInfo]:
        """Get inbound neighbors (reverse link direction)."""
        return list(self._inbound.get(memory_id, []))

    def has_neighbors(self, memory_id: str) -> bool:
        """Quick check if a memory has any connections."""
        return (
            memory_id in self._outbound and len(self._outbound[memory_id]) > 0
        ) or (
            memory_id in self._inbound and len(self._inbound[memory_id]) > 0
        )

    def all_node_ids(self) -> set[str]:
        """Return all memory IDs that have at least one link."""
        nodes: set[str] = set()
        for node_id in self._outbound:
            if self._outbound[node_id]:
                nodes.add(node_id)
        for node_id in self._inbound:
            if self._inbound[node_id]:
                nodes.add(node_id)
        return nodes

    def link_count(self) -> int:
        """Total number of unique links."""
        return len(self._link_ids)