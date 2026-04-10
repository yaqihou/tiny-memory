"""Automatic anchor population from structural signals.

This module provides rule-based default population for anchor dimensions based on
structural signals like scope, tags, and tool_calls. This follows ADR 0002:
the library never calls an LLM at write time, so defaults are rule-based.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from tinymem.anchor.synonyms import SynonymMap
from tinymem.anchor.vocabulary import Vocabulary

if TYPE_CHECKING:
    pass


@dataclass
class AutoPopulateResult:
    """Result of automatic anchor population.

    Attributes:
        anchor: The populated anchor dict.
        meta: Metadata about the population process.
    """

    anchor: dict
    meta: dict


def auto_populate(
    partial: dict | None,
    *,
    scope: list[str],
    tags: list[str] | None = None,
    tool_calls: list[str] | None = None,
    vocabulary: Vocabulary | None = None,
    synonym_map: SynonymMap | None = None,
) -> tuple[dict, dict]:
    """Apply rule-based anchor defaults for missing dimensions.

    This function fills in missing anchor dimensions based on structural signals
    and canonical vocabulary. Caller-provided values are always preserved and
    normalized against the vocabulary.

    Resolution order (per ADR 0002 — library never calls LLM at write time):
    1. Caller-provided values are kept as-is, normalized against vocabulary
    2. Missing dimensions filled from structural signals:
       - scope -> domain inference
       - tags -> topic inference
       - tool_calls -> activity inference
       - default sentiment -> "neutral"
       - default salience -> 5

    Args:
        partial: Partial anchor dict with caller-provided values (may be empty or None).
        scope: Required scope list for domain inference.
        tags: Optional tags for topic inference.
        tool_calls: Optional tool call names for activity inference.
        vocabulary: Vocabulary instance for normalization. If None, loads default.
        synonym_map: SynonymMap for term normalization. If None, loads default.

    Returns:
        Tuple of (anchor_dict, meta_dict) where meta_dict contains:
            - needs_enrichment: True if anchor is sparse and needs LLM enrichment
            - populated_fields: List of fields that were auto-populated
            - normalized_fields: List of fields that were normalized

    Raises:
        ValueError: If required scope is empty or invalid.

    Example:
        >>> from tinymem.anchor.auto_populate import auto_populate
        >>> partial = {"domain": "backend"}
        >>> scope = ["project/api", "auth"]
        >>> tags = ["bugfix", "auth"]
        >>> anchor, meta = auto_populate(partial, scope=scope, tags=tags)
        >>> anchor["domain"]
        'backend'
        >>> anchor["sentiment"]
        'neutral'
        >>> meta["needs_enrichment"]
        True
    """
    # Load defaults if not provided
    if vocabulary is None:
        from tinymem.anchor.vocabulary import Vocabulary

        vocabulary = Vocabulary.load()

    if synonym_map is None:
        from tinymem.anchor.synonyms import SynonymMap

        synonym_map = SynonymMap.load()

    # Initialize result from partial (caller values preserved)
    if partial is None:
        partial = {}

    anchor: dict = {k: v for k, v in partial.items() if v is not None}

    # Track what we did
    meta: dict = {
        "needs_enrichment": False,
        "populated_fields": [],
        "normalized_fields": [],
    }

    # Validate scope
    if not scope:
        raise ValueError("scope is required and cannot be empty")

    # ===== DOMAIN =====
    if "domain" not in anchor:
        inferred_domain = _infer_domain_from_scope(scope, vocabulary, synonym_map)
        if inferred_domain:
            anchor["domain"] = inferred_domain
            meta["populated_fields"].append("domain")
    else:
        # Normalize caller-provided domain
        anchor["domain"] = synonym_map.normalize(anchor["domain"])
        # Record novel domain if not canonical
        if anchor.get("domain") and vocabulary and not vocabulary.is_canonical("domain", anchor["domain"]):
            vocabulary.record_novel("domain", anchor["domain"])

    # ===== TOPIC =====
    if "topic" not in anchor:
        inferred_topics = _infer_topics_from_tags(tags, scope, vocabulary, synonym_map)
        if inferred_topics:
            anchor["topic"] = inferred_topics
            meta["populated_fields"].append("topic")
    elif isinstance(anchor["topic"], list):
        # Normalize each topic
        anchor["topic"] = [synonym_map.normalize(t) for t in anchor["topic"]]
        # Record novel topics (topic is NOT canonical - it's free-form)
        # Just record them as novel for potential future analysis
        if vocabulary:
            for t in anchor["topic"]:
                vocabulary.record_novel("topic", t)

    # ===== ACTIVITY =====
    if "activity" not in anchor:
        inferred_activity = _infer_activity_from_tool_calls(tool_calls, scope, vocabulary, synonym_map)
        if inferred_activity:
            anchor["activity"] = inferred_activity
            meta["populated_fields"].append("activity")
    else:
        # Normalize caller-provided activity
        anchor["activity"] = synonym_map.normalize(anchor["activity"])
        # Record novel activity if not canonical
        if anchor.get("activity") and vocabulary and not vocabulary.is_canonical("activity", anchor["activity"]):
            vocabulary.record_novel("activity", anchor["activity"])

    # ===== SENTIMENT =====
    if "sentiment" not in anchor:
        anchor["sentiment"] = "neutral"
        meta["populated_fields"].append("sentiment")
    else:
        # Normalize caller-provided sentiment
        anchor["sentiment"] = synonym_map.normalize(anchor["sentiment"])
        # Record novel sentiment if not canonical
        if anchor.get("sentiment") and vocabulary and not vocabulary.is_canonical("sentiment", anchor["sentiment"]):
            vocabulary.record_novel("sentiment", anchor["sentiment"])

    # ===== SALIENCE =====
    if "salience" not in anchor:
        anchor["salience"] = 5
        meta["populated_fields"].append("salience")
    # salience is an int, no normalization needed

    # ===== ACTORS =====
    if "actors" not in anchor and tags:
        # Extract potential actors from tags
        inferred_actors = _infer_actors_from_tags(tags)
        if inferred_actors:
            anchor["actors"] = inferred_actors
            meta["populated_fields"].append("actors")

    # ===== TEMPORAL =====
    if "temporal" not in anchor:
        anchor["temporal"] = {}  # Empty dict - will be filled by consolidation
        meta["populated_fields"].append("temporal")

    # ===== OUTCOME =====
    # Outcome is optional per G7 - don't auto-populate

    # ===== CONTEXT CUES =====
    if "context_cues" not in anchor:
        anchor["context_cues"] = []
        meta["populated_fields"].append("context_cues")

    # Determine if enrichment needed
    # Anchor is sparse if key dimensions are missing or defaulted
    sparse_indicators = [
        "topic" not in meta["populated_fields"] and "topic" not in anchor,
        "activity" not in meta["populated_fields"] and "activity" not in anchor,
        anchor.get("sentiment") == "neutral",
    ]

    meta["needs_enrichment"] = any(sparse_indicators)

    return anchor, meta


def _infer_domain_from_scope(
    scope: list[str],
    vocabulary: Vocabulary,
    synonym_map: SynonymMap,
) -> str | None:
    """Infer domain from scope strings.

    Args:
        scope: List of scope paths (e.g., ["project/api", "auth"]).
        vocabulary: Vocabulary for validation.
        synonym_map: SynonymMap for normalization.

    Returns:
        Inferred domain or None if inference fails.
    """
    # Domain keywords to look for in scope
    # Order matters: more specific domains should be checked first
    domain_keywords = {
        "security": ["security", "sec", "auth", "authz", "permissions", "encryption"],
        "backend": ["backend", "api", "server", "db", "database"],
        "frontend": ["frontend", "ui", "ux", "client", "web", "mobile"],
        "devops": ["devops", "ops", "deploy", "infra", "ci", "cd", "docker", "k8s", "kubernetes"],
        "data": ["data", "analytics", "etl", "pipeline", "ml"],
        "design": ["design", "ux", "ui", "prototype", "wireframe"],
        "documentation": ["docs", "documentation", "readme", "guide"],
        "research": ["research", "investigation", "experiment", "survey"],
    }

    # Flatten scope to searchable strings
    scope_text = " ".join(scope).lower()

    # Count matches per domain
    domain_scores: dict[str, int] = {}
    for domain, keywords in domain_keywords.items():
        score = sum(1 for kw in keywords if kw in scope_text)
        if score > 0:
            domain_scores[domain] = score

    # Return domain with highest score, or fallback to "general"
    if domain_scores:
        best_domain = max(domain_scores, key=domain_scores.get)  # type: ignore
        return best_domain

    return "general"


def _infer_topics_from_tags(
    tags: list[str] | None,
    scope: list[str],
    vocabulary: Vocabulary,
    synonym_map: SynonymMap,
) -> list[str] | None:
    """Infer topics from tags and scope.

    Args:
        tags: List of tags.
        scope: List of scope paths.
        vocabulary: Vocabulary for validation.
        synonym_map: SynonymMap for normalization.

    Returns:
        List of inferred topics or None if inference fails.
    """
    # Extract nouns and significant terms from tags
    topics: list[str] = []

    if tags:
        for tag in tags:
            # Skip common stopwords (check before normalization)
            stopwords = {"fix", "bug", "add", "update", "change", "new", "old", "test"}
            if tag.lower() in stopwords:
                continue

            # Normalize tag
            tag_norm = synonym_map.normalize(tag)

            # Skip if normalized form is a stopword too (handles cases like "bug" -> "bugfix")
            if tag_norm.lower() in stopwords or tag_norm.lower() == "bugfix":
                continue

            # Add as topic
            topics.append(tag_norm)

    # Also extract from scope if no topics found from tags
    if not topics:
        for scope_part in scope:
            # Split path and take the last component
            parts = scope_part.split("/")
            if parts:
                topic = synonym_map.normalize(parts[-1])
                # Skip common terms that aren't meaningful topics
                if topic and topic not in topics and topic not in {"project", "src", "lib", "test"}:
                    topics.append(topic)

    return topics if topics else None


def _infer_activity_from_tool_calls(
    tool_calls: list[str] | None,
    scope: list[str],
    vocabulary: Vocabulary,
    synonym_map: SynonymMap,
) -> str | None:
    """Infer activity from tool call names and scope.

    Args:
        tool_calls: List of tool call names.
        scope: List of scope paths.
        vocabulary: Vocabulary for validation.
        synonym_map: SynonymMap for normalization.

    Returns:
        Inferred activity or None if inference fails.
    """
    # Activity keywords mapping
    activity_keywords = {
        "debugging": ["debug", "trace", "breakpoint", "log", "error"],
        "testing": ["test", "spec", "assert", "mock", "fixture"],
        "implementing": ["implement", "create", "add", "write", "code"],
        "refactoring": ["refactor", "clean", "reorganize", "simplify"],
        "reviewing": ["review", "audit", "check", "verify"],
        "deploying": ["deploy", "release", "publish", "ship"],
        "researching": ["research", "investigate", "explore", "study"],
        "documenting": ["document", "write", "readme", "comment"],
    }

    # Check tool calls
    if tool_calls:
        tool_text = " ".join(tool_calls).lower()
        for activity, keywords in activity_keywords.items():
            if any(kw in tool_text for kw in keywords):
                return activity

    # Check scope as fallback
    scope_text = " ".join(scope).lower()
    for activity, keywords in activity_keywords.items():
        if any(kw in scope_text for kw in keywords):
            return activity

    return None


def _infer_actors_from_tags(tags: list[str] | None) -> list[str] | None:
    """Infer actors (people/roles) from tags.

    Args:
        tags: List of tags.

    Returns:
        List of inferred actor names or None if inference fails.
    """
    if not tags:
        return None

    # Common role indicators
    role_keywords = {
        "frontend": ["frontend", "fe"],
        "backend": ["backend", "be"],
        "devops": ["devops", "ops"],
        "pm": ["pm", "product", "manager"],
        "design": ["design", "designer"],
        "qa": ["qa", "quality", "tester"],
        "security": ["security", "sec"],
    }

    actors: list[str] = []

    for tag in tags:
        tag_lower = tag.lower()
        for role, keywords in role_keywords.items():
            if any(kw in tag_lower for kw in keywords):
                actors.append(role)
                break

    return actors if actors else None
