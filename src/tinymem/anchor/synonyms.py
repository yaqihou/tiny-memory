"""Synonym map for anchor term normalization.

This module provides lightweight synonym management for expanding and normalizing
anchor terms. Synonyms are bidirectional: if "auth" is a synonym for "authentication",
then "authentication" is also a synonym for "auth".
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    pass


@dataclass
class SynonymMap:
    """Synonym map for anchor term normalization and expansion.

    This class manages synonym mappings between canonical terms and their aliases.
    All operations are case-insensitive.

    Attributes:
        _forward: Mapping from alias to canonical form.
        _reverse: Mapping from canonical to all aliases (including itself).
        version: Synonym map version for compatibility tracking.

    Example:
        >>> syn_map = SynonymMap.load()
        >>> syn_map.expand("auth")
        {'auth', 'authentication', 'login', 'signin', 'authn'}
        >>> syn_map.normalize("auth")
        'authentication'
    """

    _forward: dict[str, str] = field(default_factory=dict)
    _reverse: dict[str, set[str]] = field(default_factory=dict)
    version: int = 1

    @classmethod
    def load(cls, path: Path | None = None) -> SynonymMap:
        """Load synonym mappings from JSON file.

        Args:
            path: Path to JSON file. If None, loads from bundled default.

        Returns:
            SynonymMap instance with loaded mappings.

        Raises:
            FileNotFoundError: If specified path doesn't exist.
            ValueError: If JSON structure is invalid.

        Example:
            >>> syn_map = SynonymMap.load()
            >>> isinstance(syn_map, SynonymMap)
            True
        """
        from importlib import resources

        import json

        if path is None:
            # Load from bundled data
            with resources.files("tinymem.data").joinpath("synonyms.json").open("r") as f:
                data = json.load(f)
        else:
            with path.open("r") as f:
                data = json.load(f)

        # Validate structure
        if not isinstance(data, dict):
            raise ValueError("Synonym JSON must be a dict")

        if "synonyms" not in data:
            raise ValueError("Synonym JSON must contain 'synonyms' key")

        synonyms = data["synonyms"]
        if not isinstance(synonyms, dict):
            raise ValueError("'synonyms' must be a dict")

        syn_map = cls(version=data.get("_meta", {}).get("version", 1))

        # Build forward and reverse mappings (case-insensitive)
        for alias, canonical in synonyms.items():
            alias_lower = alias.lower()
            canonical_lower = canonical.lower()

            # Forward mapping
            syn_map._forward[alias_lower] = canonical_lower

            # Reverse mapping (canonical -> all synonyms + itself)
            if canonical_lower not in syn_map._reverse:
                syn_map._reverse[canonical_lower] = {canonical_lower}
            syn_map._reverse[canonical_lower].add(alias_lower)

        return syn_map

    def expand(self, term: str) -> set[str]:
        """Return expanded set of synonymous terms.

        Returns the original term, all synonyms, and the canonical form.
        Results are lowercased.

        Args:
            term: The term to expand.

        Returns:
            Set containing the term and all its synonyms.

        Example:
            >>> syn_map = SynonymMap.load()
            >>> syn_map.expand("auth")
            {'auth', 'authentication', 'login', 'signin', 'authn'}
            >>> syn_map.expand("authentication")
            {'auth', 'authentication', 'login', 'signin', 'authn'}
        """
        term_lower = term.lower()

        # Check if term is a synonym or a canonical form
        if term_lower in self._forward:
            canonical = self._forward[term_lower]
            return self._reverse.get(canonical, {term_lower})

        if term_lower in self._reverse:
            return self._reverse[term_lower]

        # No synonyms found, return just the term
        return {term_lower}

    def normalize(self, term: str) -> str:
        """Return canonical form of a term.

        Normalizes a term by lowercasing it and mapping through the synonym table.
        If the term has no synonym mapping, returns the lowercased term itself.

        Args:
            term: The term to normalize.

        Returns:
            Canonical (lowercased) form of the term.

        Example:
            >>> syn_map = SynonymMap.load()
            >>> syn_map.normalize("auth")
            'authentication'
            >>> syn_map.normalize("AUTH")
            'authentication'
            >>> syn_map.normalize("unknown")
            'unknown'
        """
        term_lower = term.lower()

        # Check if it's a synonym
        if term_lower in self._forward:
            return self._forward[term_lower]

        # Already canonical or unknown
        return term_lower

    def add_synonym(self, alias: str, canonical: str) -> None:
        """Add a new synonym mapping dynamically.

        This allows runtime extension of the synonym map, which can be persisted
        during the sleep cycle.

        Args:
            alias: The alias term to add.
            canonical: The canonical term it maps to.

        Example:
            >>> syn_map = SynonymMap.load()
            >>> syn_map.add_synonym("bugfix", "resolved")
            >>> syn_map.normalize("bugfix")
            'resolved'
        """
        alias_lower = alias.lower()
        canonical_lower = canonical.lower()

        # Forward mapping
        self._forward[alias_lower] = canonical_lower

        # Reverse mapping
        if canonical_lower not in self._reverse:
            self._reverse[canonical_lower] = {canonical_lower}
        self._reverse[canonical_lower].add(alias_lower)
