from __future__ import annotations

from typing import Callable


def should_link(
    anchor_a: dict,
    anchor_b: dict,
    *,
    threshold: float = 0.5,
    similarity_fn: Callable[[dict, dict], float] | None = None,
) -> tuple[bool, float]:
    """
    Determine if two memories should be auto-linked.
    Returns (should_create_link, similarity_score).
    For Phase 3.a auto-linker to consume.
    
    Default similarity_fn compares topic overlap and actor overlap.
    """
    if similarity_fn is not None:
        score = similarity_fn(anchor_a, anchor_b)
    else:
        score = _default_similarity(anchor_a, anchor_b)
    
    should_link = score >= threshold
    return (should_link, score)


def _default_similarity(anchor_a: dict, anchor_b: dict) -> float:
    """Default similarity based on topic and actor overlap."""
    topics_a = set(anchor_a.get("topic", []))
    topics_b = set(anchor_b.get("topic", []))
    
    actors_a = set(anchor_a.get("actors", []))
    actors_b = set(anchor_b.get("actors", []))
    
    # Jaccard similarity for topics
    topic_score = 0.0
    if topics_a or topics_b:
        topic_score = len(topics_a & topics_b) / len(topics_a | topics_b)
    
    # Jaccard similarity for actors
    actor_score = 0.0
    if actors_a or actors_b:
        actor_score = len(actors_a & actors_b) / len(actors_a | actors_b)
    
    # Combine scores: topic matters more
    return 0.7 * topic_score + 0.3 * actor_score


def prune_weak_links(
    links: list,
    *,
    min_strength: float = 0.1,
) -> list:
    """Return only links with strength >= min_strength."""
    result = []
    for link in links:
        # Handle both dataclass and dict formats
        strength = link.strength if hasattr(link, 'strength') else link['strength']
        if strength >= min_strength:
            result.append(link)
    return result


def decay_strengths(
    links: list,
    *,
    factor: float = 0.95,
) -> list:
    """
    Apply strength decay to all links.
    Returns new list with strengths multiplied by factor.
    Links that fall below 0.01 are set to 0.0 for later pruning.
    For Phase 3.b sleep cycle.
    """
    result = []
    for link in links:
        # Handle both dataclass and dict formats
        if hasattr(link, '__dataclass_fields__'):
            # It's a dataclass - create a new one with modified strength
            original_strength = link.strength
            new_strength = original_strength * factor
            if new_strength < 0.01:
                new_strength = 0.0
            # Create new dataclass with updated strength
            import dataclasses
            result.append(dataclasses.replace(link, strength=new_strength))
        else:
            # It's a dict - create a copy
            new_link = dict(link)
            original_strength = link['strength']
            new_strength = original_strength * factor
            if new_strength < 0.01:
                new_strength = 0.0
            new_link['strength'] = new_strength
            result.append(new_link)
    return result