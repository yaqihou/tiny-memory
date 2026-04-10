"""Anchor vocabulary management for TinyMem.

This module provides canonical vocabulary loading and validation for anchor dimensions.
It tracks novel terms for potential promotion during the sleep cycle.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping


@dataclass(frozen=True)
class Vocabulary:
    """Canonical vocabulary for TinyMem anchor dimensions.

    This class manages the canonical terms for each anchor dimension and tracks
    novel (non-canonical) terms seen during operation. Novel terms are recorded
    for potential promotion to the canonical vocabulary during the sleep cycle.

    Attributes:
        sentiment_terms: Canonical sentiment terms.
        activity_terms: Canonical activity terms.
        outcome_terms: Canonical outcome terms.
        domain_terms: Canonical domain terms.
        version: Vocabulary version for compatibility tracking.
        _novel_terms: Non-canonical terms observed, organized by dimension.

    Example:
        >>> vocab = Vocabulary.load()
        >>> vocab.is_canonical("sentiment", "frustration")
        True
        >>> vocab.record_novel("sentiment", "mild_irritation")
    """

    sentiment_terms: frozenset[str]
    activity_terms: frozenset[str]
    outcome_terms: frozenset[str]
    domain_terms: frozenset[str]
    version: int = 1
    _novel_terms: dict = field(default_factory=dict, repr=False)

    @classmethod
    def load(cls, path: Path | None = None) -> Vocabulary:
        """Load vocabulary from JSON file.

        Args:
            path: Path to JSON file. If None, loads from bundled default.

        Returns:
            Vocabulary instance with loaded canonical terms.

        Raises:
            FileNotFoundError: If specified path doesn't exist.
            ValueError: If JSON structure is invalid.

        Example:
            >>> vocab = Vocabulary.load()
            >>> isinstance(vocab, Vocabulary)
            True
        """
        from importlib import resources

        import json

        if path is None:
            # Load from bundled data
            with resources.files("tinymem.data").joinpath("canonical_vocabulary.json").open("r") as f:
                data = json.load(f)
        else:
            with path.open("r") as f:
                data = json.load(f)

        # Validate structure
        if not isinstance(data, dict):
            raise ValueError("Vocabulary JSON must be a dict")

        required_keys = {"sentiment", "activity", "outcome", "domain"}
        if not required_keys.issubset(data.keys()):
            missing = required_keys - data.keys()
            raise ValueError(f"Vocabulary missing required keys: {missing}")

        return cls(
            sentiment_terms=frozenset(data["sentiment"]),
            activity_terms=frozenset(data["activity"]),
            outcome_terms=frozenset(data["outcome"]),
            domain_terms=frozenset(data["domain"]),
            version=data.get("_meta", {}).get("version", 1),
        )

    def _get_dimension_set(self, dimension: str) -> frozenset[str]:
        """Get the canonical terms for a given dimension."""
        dimension_map = {
            "sentiment": self.sentiment_terms,
            "activity": self.activity_terms,
            "outcome": self.outcome_terms,
            "domain": self.domain_terms,
        }

        if dimension not in dimension_map:
            raise ValueError(f"Unknown dimension: {dimension}")

        return dimension_map[dimension]

    def is_canonical(self, dimension: str, term: str) -> bool:
        """Check if a term is in the canonical vocabulary for a dimension.

        Compound terms like "frustration→relief" are allowed iff the root term
        (before the arrow) is canonical.

        Args:
            dimension: The dimension name (e.g., "sentiment").
            term: The term to check.

        Returns:
            True if term is canonical, False otherwise.

        Example:
            >>> vocab = Vocabulary.load()
            >>> vocab.is_canonical("sentiment", "frustration")
            True
            >>> vocab.is_canonical("sentiment", "frustration→relief")
            True
            >>> vocab.is_canonical("sentiment", "unknown")
            False
        """
        canonical_terms = self._get_dimension_set(dimension)

        # Handle compound terms (e.g., "frustration→relief")
        if "→" in term:
            root = term.split("→")[0]
            return root in canonical_terms

        return term in canonical_terms

    def record_novel(self, dimension: str, term: str) -> None:
        """Record a non-canonical term for potential future promotion.

        This method tracks novel terms encountered during operation. During the
        sleep cycle, these can be analyzed and potentially promoted to the
        canonical vocabulary.

        Args:
            dimension: The dimension name (e.g., "sentiment").
            term: The non-canonical term to record.

        Example:
            >>> vocab = Vocabulary.load()
            >>> vocab.record_novel("sentiment", "mild_irritation")
            >>> "mild_irritation" in vocab._novel_terms.get("sentiment", set())
            True
        """
        if dimension not in self._novel_terms:
            self._novel_terms[dimension] = set()

        self._novel_terms[dimension].add(term)

    def get_novel_terms(self, dimension: str | None = None) -> dict[str, set[str]]:
        """Get novel terms recorded for promotion analysis.

        Args:
            dimension: If specified, return novel terms for this dimension only.
                      If None, return all novel terms.

        Returns:
            Dictionary mapping dimension names to sets of novel terms.

        Example:
            >>> vocab = Vocabulary.load()
            >>> vocab.record_novel("sentiment", "mild_irritation")
            >>> vocab.record_novel("activity", "coding")
            >>> novel = vocab.get_novel_terms()
            >>> isinstance(novel["sentiment"], set)
            True
        """
        if dimension is None:
            return self._novel_terms.copy()

        return {dimension: self._novel_terms.get(dimension, set()).copy()}
