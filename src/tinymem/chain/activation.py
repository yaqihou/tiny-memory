from __future__ import annotations

from collections import deque
from typing import Protocol

from tinymem.chain.adjacency import AdjacencyIndex


class SupportsStrength(Protocol):
    """Protocol for objects that have a strength attribute."""
    strength: float


def spread(
    adjacency: AdjacencyIndex,
    seed_ids: list[str],
    *,
    max_hops: int = 2,
    activation_decay: float = 0.5,
    min_activation: float = 0.3,
) -> dict[str, float]:
    """
    Spreading activation traversal (TRD §2.2).
    
    BFS with activation decay. Starting from seed_ids with activation=1.0:
    - At each hop, activation propagates: propagated = activation * link_strength * activation_decay
    - Nodes with propagated < min_activation are pruned
    - Handles cycles: keep only the highest activation per node seen so far
    - Deterministic given a sorted input seed list
    
    Returns {memory_id: activation_level} sorted by activation descending.
    The seed IDs themselves are included with their final activation levels.
    """
    # Sort seed_ids for deterministic output
    sorted_seeds = sorted(seed_ids)
    
    # Handle empty seeds
    if not sorted_seeds:
        return {}
    
    # Initialize: activated maps memory_id to its activation level
    activated: dict[str, float] = {}
    
    # Track which (node, hop) pairs we've processed
    processed: set[tuple[str, int]] = set()
    
    # Frontier: list of (memory_id, current_activation, hop)
    # Start with seeds at activation=1.0, hop level 0
    frontier: list[tuple[str, float, int]] = []
    for seed_id in sorted_seeds:
        frontier.append((seed_id, 1.0, 0))
    
    # Process frontier with BFS
    while frontier:
        memory_id, activation, hop = frontier.pop(0)
        
        # Check if we've already processed this node at this hop level
        if (memory_id, hop) in processed:
            # Even if processed, update activated if we have a higher activation
            if memory_id not in activated or activation > activated[memory_id]:
                activated[memory_id] = activation
            continue
        processed.add((memory_id, hop))
        
        # Record activation - always keep the highest we've seen for this node
        if memory_id not in activated or activation > activated[memory_id]:
            activated[memory_id] = activation
        
        # Only propagate if we haven't exceeded max_hops
        if hop < max_hops:
            # Get neighbors and propagate activation
            neighbors = adjacency.neighbors(memory_id)
            for neighbor in neighbors:
                # Calculate propagated activation
                propagated = activation * neighbor.strength * activation_decay
                
                # Only add to next frontier if above threshold
                if propagated >= min_activation:
                    frontier.append((neighbor.neighbor_id, propagated, hop + 1))
    
    # Sort by activation descending for deterministic output
    sorted_result = dict(sorted(activated.items(), key=lambda x: (-x[1], x[0])))
    
    return sorted_result