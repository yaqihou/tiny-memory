"""Anchor similarity scoring for TinyMem.

This module provides multi-dimensional similarity scoring between anchor descriptors.
It implements the StructuralSimilarity approach from the TRD without using vector embeddings.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from tinymem.anchor.synonyms import SynonymMap
from tinymem.anchor.vocabulary import Vocabulary


class SimilarityProvider(Protocol):
    """Protocol for anchor similarity scoring providers.

    Implementations of this protocol compute similarity scores between anchor
    descriptors based on various approaches (structural, embedding-based, etc.).

    Example:
        >>> from tinymem.anchor.scoring import SimilarityProvider
        >>> # Any class with a score() method satisfies this protocol
    """

    def score(self, query: dict, candidate: dict) -> float:
        """Return similarity score in [0.0, 1.0].

        Args:
            query: Query anchor descriptor.
            candidate: Candidate anchor descriptor to score against.

        Returns:
            Similarity score between 0.0 (no match) and 1.0 (perfect match).
        """
        ...


@dataclass
class StructuralSimilarity:
    """Multi-dimensional structural similarity between anchors.

    This implementation scores anchor similarity based on weighted overlap across
    multiple dimensions: topic, domain, activity, sentiment, outcome, and context cues.

    Scoring rules:
        - Topic: Jaccard similarity with synonym expansion
        - Domain: exact match = 1.0, hierarchy match = 0.7, else 0
        - Activity: exact match = 1.0, same category = 0.5, else 0
        - Sentiment: exact match = 1.0, same valence = 0.5, else 0
        - Outcome: exact match = 1.0, MISSING IS NEUTRAL (no contribution, no penalty)
        - Context cues: key match + value overlap (Jaccard)

    Attributes:
        vocabulary: Canonical vocabulary for dimension validation.
        synonym_map: Synonym map for term expansion and normalization.
        weights: Weight multipliers for each dimension.

    Example:
        >>> vocab = Vocabulary.load()
        >>> syn_map = SynonymMap.load()
        >>> scorer = StructuralSimilarity(vocabulary=vocab, synonym_map=syn_map)
        >>> query = {"topic": ["auth"], "domain": "backend"}
        >>> candidate = {"topic": ["authentication"], "domain": "backend"}
        >>> score = scorer.score(query, candidate)
        >>> 0.0 <= score <= 1.0
        True
    """

    vocabulary: Vocabulary
    synonym_map: SynonymMap

    # Configurable weights (higher = more important)
    weights: dict[str, float] = field(default_factory=lambda: {
        "topic": 3.0,
        "domain": 2.0,
        "activity": 1.5,
        "sentiment": 1.5,
        "outcome": 1.0,  # neutral when missing (G7)
        "context_cues": 1.0,
    })

    # Domain hierarchy for partial matching
    _domain_hierarchy: dict[str, list[str]] = field(default_factory=lambda: {
        "backend": ["api"],
        "frontend": ["ui", "ux"],
        "devops": ["infra"],
        "data": ["database"],
    })

    # Activity categories for partial matching
    _activity_categories: dict[str, str] = field(default_factory=lambda: {
        "debugging": "problem-solving",
        "bugfix": "problem-solving",
        "testing": "quality",
        "reviewing": "quality",
        "implementing": "development",
        "refactoring": "development",
        "designing": "planning",
        "brainstorming": "planning",
    })

    # Sentiment valence groups for partial matching
    _sentiment_valence: dict[str, str] = field(default_factory=lambda: {
        "satisfaction": "positive",
        "breakthrough": "positive",
        "curiosity": "positive",
        "frustration": "negative",
        "frustration→relief": "positive",  # Relief is positive outcome
        "confusion": "negative",
        "urgency": "negative",
        "neutral": "neutral",
    })

    def _score_topic(self, query_topics: list[str] | None, candidate_topics: list[str] | None) -> float:
        """Score topic dimension using Jaccard similarity with synonym expansion.

        Args:
            query_topics: Topics from query anchor.
            candidate_topics: Topics from candidate anchor.

        Returns:
            Jaccard similarity score in [0.0, 1.0], or 0 if either is None/empty.
        """
        if not query_topics or not candidate_topics:
            return 0.0

        # Expand both query and candidate topics with synonyms
        query_expanded: set[str] = set()
        for topic in query_topics:
            query_expanded.update(self.synonym_map.expand(topic))

        candidate_expanded: set[str] = set()
        for topic in candidate_topics:
            candidate_expanded.update(self.synonym_map.expand(topic))

        # Jaccard similarity: |intersection| / |union|
        if not query_expanded or not candidate_expanded:
            return 0.0

        intersection = query_expanded & candidate_expanded
        union = query_expanded | candidate_expanded

        return len(intersection) / len(union) if union else 0.0

    def _score_domain(self, query_domain: str | None, candidate_domain: str | None) -> float:
        """Score domain dimension with hierarchy support.

        Args:
            query_domain: Domain from query anchor.
            candidate_domain: Domain from candidate anchor.

        Returns:
            Domain similarity: 1.0 for exact match, 0.7 for hierarchy match, 0 otherwise.
        """
        if not query_domain or not candidate_domain:
            return 0.0

        # Normalize both
        query_norm = self.synonym_map.normalize(query_domain)
        candidate_norm = self.synonym_map.normalize(candidate_domain)

        # Exact match
        if query_norm == candidate_norm:
            return 1.0

        # Check hierarchy
        for domain, related in self._domain_hierarchy.items():
            if query_norm == domain and candidate_norm in related:
                return 0.7
            if candidate_norm == domain and query_norm in related:
                return 0.7

        return 0.0

    def _score_activity(self, query_activity: str | None, candidate_activity: str | None) -> float:
        """Score activity dimension with category support.

        Args:
            query_activity: Activity from query anchor.
            candidate_activity: Activity from candidate anchor.

        Returns:
            Activity similarity: 1.0 for exact match, 0.5 for same category, 0 otherwise.
        """
        if not query_activity or not candidate_activity:
            return 0.0

        # Normalize both
        query_norm = self.synonym_map.normalize(query_activity)
        candidate_norm = self.synonym_map.normalize(candidate_activity)

        # Exact match
        if query_norm == candidate_norm:
            return 1.0

        # Check categories
        query_category = self._activity_categories.get(query_norm)
        candidate_category = self._activity_categories.get(candidate_norm)

        if query_category and candidate_category and query_category == candidate_category:
            return 0.5

        return 0.0

    def _score_sentiment(self, query_sentiment: str | None, candidate_sentiment: str | None) -> float:
        """Score sentiment dimension with valence grouping.

        Args:
            query_sentiment: Sentiment from query anchor.
            candidate_sentiment: Sentiment from candidate anchor.

        Returns:
            Sentiment similarity: 1.0 for exact match, 0.5 for same valence, 0 otherwise.
        """
        if not query_sentiment or not candidate_sentiment:
            return 0.0

        # Normalize both
        query_norm = self.synonym_map.normalize(query_sentiment)
        candidate_norm = self.synonym_map.normalize(candidate_sentiment)

        # Exact match
        if query_norm == candidate_norm:
            return 1.0

        # Check valence groups
        query_valence = self._sentiment_valence.get(query_norm)
        candidate_valence = self._sentiment_valence.get(candidate_norm)

        if query_valence and candidate_valence and query_valence == candidate_valence:
            return 0.5

        return 0.0

    def _score_outcome(self, query_outcome: str | None, candidate_outcome: str | None) -> float:
        """Score outcome dimension.

        CRITICAL (G7): Missing outcome is truly neutral - no contribution to score
        AND no contribution to max possible score.

        Args:
            query_outcome: Outcome from query anchor.
            candidate_outcome: Outcome from candidate anchor.

        Returns:
            Outcome similarity: 1.0 for exact match, 0.5 for related, 0 otherwise.
                    Returns None if either outcome is missing (neutral).
        """
        # G7: If either is missing, this dimension contributes NOTHING
        if query_outcome is None or candidate_outcome is None:
            return 0.0

        # Normalize both
        query_norm = self.synonym_map.normalize(query_outcome)
        candidate_norm = self.synonym_map.normalize(candidate_outcome)

        # Exact match
        if query_norm == candidate_norm:
            return 1.0

        # Related outcomes (e.g., "resolved" and "partial")
        related_outcomes = {
            "resolved": ["partial"],
            "partial": ["resolved", "ongoing"],
            "ongoing": ["partial"],
        }

        if query_norm in related_outcomes and candidate_norm in related_outcomes[query_norm]:
            return 0.5

        return 0.0

    def _score_context_cues(self, query_cues: list[dict] | None, candidate_cues: list[dict] | None) -> float:
        """Score context cues using key match and value overlap.

        Handles both formats:
        - TRD format: [{"key": "k", "value": "v"}]
        - Legacy format: [{"k": "v"}]

        For each shared key, computes Jaccard similarity between value sets.
        Overall score is average across all shared keys.

        Args:
            query_cues: Context cues from query anchor (list of dicts).
            candidate_cues: Context cues from candidate anchor (list of dicts).

        Returns:
            Context cues similarity: average Jaccard across shared keys in [0.0, 1.0].
        """
        if not query_cues or not candidate_cues:
            return 0.0

        def _normalize_cues(cues: list[dict]) -> dict[str, set[str]]:
            """Normalize cues to {key: set(values)} regardless of input format."""
            result: dict[str, set[str]] = {}
            for cue in cues:
                # TRD format: {"key": "k", "value": "v"} or {"key": "k", "value": ["v1", "v2"]}
                if "key" in cue and "value" in cue:
                    key = str(cue["key"])
                    val = cue["value"]
                    if isinstance(val, list):
                        result.setdefault(key, set()).update(str(v) for v in val)
                    else:
                        result.setdefault(key, set()).add(str(val))
                else:
                    # Legacy format: {"k": "v"} or {"k": ["v1", "v2"]}
                    for key, value in cue.items():
                        if isinstance(value, list):
                            result.setdefault(key, set()).update(str(v) for v in value)
                        else:
                            result.setdefault(key, set()).add(str(value))
            return result

        query_dict = _normalize_cues(query_cues)
        candidate_dict = _normalize_cues(candidate_cues)

        # Find shared keys
        shared_keys = set(query_dict.keys()) & set(candidate_dict.keys())

        if not shared_keys:
            return 0.0

        # Compute Jaccard for each shared key, then average
        scores = []
        for key in shared_keys:
            query_values = query_dict[key]
            candidate_values = candidate_dict[key]

            if not query_values or not candidate_values:
                continue

            intersection = query_values & candidate_values
            union = query_values | candidate_values

            jaccard = len(intersection) / len(union) if union else 0.0
            scores.append(jaccard)

        return sum(scores) / len(scores) if scores else 0.0

    def score(self, query: dict, candidate: dict) -> float:
        """Compute multi-dimensional similarity score between two anchors.

        This method computes a weighted similarity score across multiple dimensions.
        The score is normalized to [0.0, 1.0] based on the maximum possible score
        given the dimensions present in BOTH anchors.

        Args:
            query: Query anchor descriptor (dict with optional keys).
            candidate: Candidate anchor descriptor (dict with optional keys).

        Returns:
            Normalized similarity score in [0.0, 1.0].

        Example:
            >>> vocab = Vocabulary.load()
            >>> syn_map = SynonymMap.load()
            >>> scorer = StructuralSimilarity(vocabulary=vocab, synonym_map=syn_map)
            >>> query = {"topic": ["auth"], "domain": "backend", "sentiment": "frustration"}
            >>> candidate = {"topic": ["authentication"], "domain": "backend", "sentiment": "frustration"}
            >>> score = scorer.score(query, candidate)
            >>> 0.8 <= score <= 1.0  # High similarity due to topic synonym and exact matches
            True
        """
        # Extract dimension values (handle missing keys gracefully)
        query_topic = query.get("topic") or query.get("topics")
        candidate_topic = candidate.get("topic") or candidate.get("topics")

        query_domain = query.get("domain")
        candidate_domain = candidate.get("domain")

        query_activity = query.get("activity")
        candidate_activity = candidate.get("activity")

        query_sentiment = query.get("sentiment")
        candidate_sentiment = candidate.get("sentiment")

        query_outcome = query.get("outcome")
        candidate_outcome = candidate.get("outcome")

        query_context_cues = query.get("context_cues") or query.get("contextCues")
        candidate_context_cues = candidate.get("context_cues") or candidate.get("contextCues")

        # Compute dimension scores
        topic_score = self._score_topic(query_topic, candidate_topic)
        domain_score = self._score_domain(query_domain, candidate_domain)
        activity_score = self._score_activity(query_activity, candidate_activity)
        sentiment_score = self._score_sentiment(query_sentiment, candidate_sentiment)
        outcome_score = self._score_outcome(query_outcome, candidate_outcome)
        context_score = self._score_context_cues(query_context_cues, candidate_context_cues)

        # Compute weighted sum
        weighted_sum = (
            topic_score * self.weights["topic"]
            + domain_score * self.weights["domain"]
            + activity_score * self.weights["activity"]
            + sentiment_score * self.weights["sentiment"]
            + outcome_score * self.weights["outcome"]
            + context_score * self.weights["context_cues"]
        )

        # Compute max possible score (G7: exclude outcome if either is missing)
        max_possible = 0.0

        # Only include dimensions that have non-None values in BOTH anchors
        if query_topic and candidate_topic:
            max_possible += self.weights["topic"]
        if query_domain and candidate_domain:
            max_possible += self.weights["domain"]
        if query_activity and candidate_activity:
            max_possible += self.weights["activity"]
        if query_sentiment and candidate_sentiment:
            max_possible += self.weights["sentiment"]
        # G7: Outcome only contributes if BOTH are present
        if query_outcome is not None and candidate_outcome is not None:
            max_possible += self.weights["outcome"]
        if query_context_cues and candidate_context_cues:
            max_possible += self.weights["context_cues"]

        # Normalize
        return weighted_sum / max_possible if max_possible > 0 else 0.0
