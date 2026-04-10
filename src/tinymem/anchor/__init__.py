"""Anchor vocabulary, synonym management, and similarity scoring.

This package provides:
- Vocabulary: Canonical vocabulary loader and validation
- SynonymMap: Synonym expansion and normalization
- StructuralSimilarity: Multi-dimensional anchor similarity scoring
- auto_populate: Rule-based anchor population from structural signals
"""

from __future__ import annotations

from tinymem.anchor.auto_populate import auto_populate
from tinymem.anchor.scoring import SimilarityProvider, StructuralSimilarity
from tinymem.anchor.synonyms import SynonymMap
from tinymem.anchor.vocabulary import Vocabulary

__all__ = [
    "Vocabulary",
    "SynonymMap",
    "StructuralSimilarity",
    "SimilarityProvider",
    "auto_populate",
]
