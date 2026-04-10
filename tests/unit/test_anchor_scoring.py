"""Unit tests for anchor similarity scoring."""

from __future__ import annotations

import pytest

from tinymem.anchor import StructuralSimilarity, SynonymMap, Vocabulary


@pytest.fixture
def vocabulary():
    """Load default vocabulary for testing."""
    return Vocabulary.load()


@pytest.fixture
def synonym_map():
    """Load default synonym map for testing."""
    return SynonymMap.load()


@pytest.fixture
def scorer(vocabulary, synonym_map):
    """Create a StructuralSimilarity scorer for testing."""
    return StructuralSimilarity(vocabulary=vocabulary, synonym_map=synonym_map)


class TestTopicScoring:
    """Test topic dimension scoring with synonym expansion."""

    def test_exact_match(self, scorer):
        """Exact topic match should score 1.0."""
        query = {"topic": ["auth"]}
        candidate = {"topic": ["auth"]}
        score = scorer.score(query, candidate)
        assert score == pytest.approx(1.0, abs=0.01)

    def test_synonym_match(self, scorer):
        """Synonym expansion should match 'auth' with 'authentication'."""
        query = {"topic": ["auth"]}
        candidate = {"topic": ["authentication"]}
        score = scorer.score(query, candidate)
        assert score > 0.9  # High similarity due to synonym

    def test_multiple_synonyms(self, scorer):
        """Multiple synonym expansions should all match."""
        query = {"topic": ["auth", "login"]}
        candidate = {"topic": ["authentication", "signin"]}
        score = scorer.score(query, candidate)
        assert score > 0.9

    def test_partial_overlap(self, scorer):
        """Partial topic overlap should give intermediate score."""
        query = {"topic": ["auth", "database"]}
        candidate = {"topic": ["authentication", "frontend"]}
        score = scorer.score(query, candidate)
        # Only 'auth'/'authentication' match, 'database' doesn't match 'frontend'
        assert 0.3 < score < 0.7

    def test_no_overlap(self, scorer):
        """No topic overlap should score 0.0."""
        query = {"topic": ["auth"]}
        candidate = {"topic": ["frontend"]}
        score = scorer.score(query, candidate)
        assert score < 0.1

    def test_missing_topics(self, scorer):
        """Missing topics should not contribute to score."""
        query = {"domain": "backend"}
        candidate = {"domain": "backend"}
        score = scorer.score(query, candidate)
        # Should still be 1.0 since domain matches exactly
        assert score == pytest.approx(1.0, abs=0.01)


class TestDomainScoring:
    """Test domain dimension scoring with hierarchy."""

    def test_exact_match(self, scorer):
        """Exact domain match should score 1.0."""
        query = {"domain": "backend"}
        candidate = {"domain": "backend"}
        score = scorer.score(query, candidate)
        assert score == pytest.approx(1.0, abs=0.01)

    def test_hierarchy_match(self, scorer):
        """Hierarchy match (backend ~ api) should score 0.7."""
        query = {"domain": "backend"}
        candidate = {"domain": "api"}
        score = scorer.score(query, candidate)
        # 0.7 is the hierarchy score
        assert score > 0.6 and score < 0.8

    def test_no_match(self, scorer):
        """No domain match should score 0.0."""
        query = {"domain": "backend"}
        candidate = {"domain": "frontend"}
        score = scorer.score(query, candidate)
        assert score < 0.1

    def test_missing_domain(self, scorer):
        """Missing domain should not contribute to score."""
        query = {"topic": ["auth"]}
        candidate = {"topic": ["auth"]}
        score = scorer.score(query, candidate)
        assert score == pytest.approx(1.0, abs=0.01)


class TestActivityScoring:
    """Test activity dimension scoring with categories."""

    def test_exact_match(self, scorer):
        """Exact activity match should score 1.0."""
        query = {"activity": "debugging"}
        candidate = {"activity": "debugging"}
        score = scorer.score(query, candidate)
        assert score == pytest.approx(1.0, abs=0.01)

    def test_category_match(self, scorer):
        """Same category (debugging ~ bugfix) should score 0.5."""
        query = {"activity": "debugging"}
        candidate = {"activity": "bugfix"}
        score = scorer.score(query, candidate)
        # 0.5 is the category match score
        assert score > 0.4 and score < 0.6

    def test_no_match(self, scorer):
        """No activity match should score 0.0."""
        query = {"activity": "debugging"}
        candidate = {"activity": "testing"}
        score = scorer.score(query, candidate)
        assert score < 0.1


class TestSentimentScoring:
    """Test sentiment dimension scoring with valence groups."""

    def test_exact_match(self, scorer):
        """Exact sentiment match should score 1.0."""
        query = {"sentiment": "frustration"}
        candidate = {"sentiment": "frustration"}
        score = scorer.score(query, candidate)
        assert score == pytest.approx(1.0, abs=0.01)

    def test_same_valence(self, scorer):
        """Same valence (frustration ~ confusion, both negative) should score 0.5."""
        query = {"sentiment": "frustration"}
        candidate = {"sentiment": "confusion"}
        score = scorer.score(query, candidate)
        # 0.5 is the same valence score
        assert score > 0.4 and score < 0.6

    def test_different_valence(self, scorer):
        """Different valence should score 0.0."""
        query = {"sentiment": "frustration"}
        candidate = {"sentiment": "satisfaction"}
        score = scorer.score(query, candidate)
        assert score < 0.1


class TestOutcomeScoring:
    """Test outcome dimension scoring (G7: truly neutral when missing)."""

    def test_exact_match(self, scorer):
        """Exact outcome match should score 1.0."""
        query = {"outcome": "resolved"}
        candidate = {"outcome": "resolved"}
        score = scorer.score(query, candidate)
        assert score == pytest.approx(1.0, abs=0.01)

    def test_related_outcome(self, scorer):
        """Related outcomes (resolved ~ partial) should score 0.5."""
        query = {"outcome": "resolved"}
        candidate = {"outcome": "partial"}
        score = scorer.score(query, candidate)
        # 0.5 is the related outcome score
        assert score > 0.4 and score < 0.6

    def test_no_match(self, scorer):
        """No outcome match should score 0.0."""
        query = {"outcome": "resolved"}
        candidate = {"outcome": "abandoned"}
        score = scorer.score(query, candidate)
        assert score < 0.1

    def test_missing_outcome_neutral_g7(self, scorer):
        """G7: Missing outcome is truly neutral - no penalty, no contribution."""
        # Both missing - should still score 1.0 on other dimensions
        query = {"topic": ["auth"], "domain": "backend"}
        candidate = {"topic": ["auth"], "domain": "backend"}
        score = scorer.score(query, candidate)
        assert score == pytest.approx(1.0, abs=0.01)

        # One missing - should not penalize score
        query = {"topic": ["auth"], "domain": "backend", "outcome": "resolved"}
        candidate = {"topic": ["auth"], "domain": "backend"}
        score = scorer.score(query, candidate)
        # Should still be 1.0 because outcome is excluded from max_possible
        assert score == pytest.approx(1.0, abs=0.01)

    def test_outcome_only_when_both_present_g7(self, scorer):
        """G7: Outcome only contributes when both anchors have it."""
        # When both present, mismatch should lower score
        query = {"topic": ["auth"], "domain": "backend", "outcome": "resolved"}
        candidate = {"topic": ["auth"], "domain": "backend", "outcome": "abandoned"}
        score = scorer.score(query, candidate)
        # Score should be < 1.0 because outcomes don't match
        assert score < 0.9


class TestContextCuesScoring:
    """Test context cues dimension scoring."""

    def test_exact_match(self, scorer):
        """Exact context cues match should score high."""
        query = {"context_cues": [{"file": "auth.py"}, {"module": "auth"}]}
        candidate = {"context_cues": [{"file": "auth.py"}, {"module": "auth"}]}
        score = scorer.score(query, candidate)
        assert score > 0.9

    def test_partial_overlap(self, scorer):
        """Partial context cues overlap should give intermediate score."""
        query = {"context_cues": [{"file": "auth.py"}, {"module": "auth"}]}
        candidate = {"context_cues": [{"file": "auth.py"}, {"module": "user"}]}
        score = scorer.score(query, candidate)
        # 'auth.py' matches, 'auth' vs 'user' doesn't
        assert 0.3 < score < 0.7

    def test_no_shared_keys(self, scorer):
        """No shared context keys should score 0.0."""
        query = {"context_cues": [{"file": "auth.py"}]}
        candidate = {"context_cues": [{"module": "auth"}]}
        score = scorer.score(query, candidate)
        assert score < 0.1

    def test_value_overlap(self, scorer):
        """Context cues with overlapping values should match."""
        query = {"context_cues": [{"files": ["auth.py", "user.py"]}]}
        candidate = {"context_cues": [{"files": ["auth.py", "admin.py"]}]}
        score = scorer.score(query, candidate)
        # 'auth.py' overlaps
        assert score > 0.3


class TestMultiDimensionalScoring:
    """Test scoring across multiple dimensions."""

    def test_all_dimensions_match(self, scorer):
        """All dimensions matching should score 1.0."""
        query = {
            "topic": ["auth"],
            "domain": "backend",
            "activity": "debugging",
            "sentiment": "frustration",
            "outcome": "resolved",
        }
        candidate = {
            "topic": ["auth"],
            "domain": "backend",
            "activity": "debugging",
            "sentiment": "frustration",
            "outcome": "resolved",
        }
        score = scorer.score(query, candidate)
        assert score == pytest.approx(1.0, abs=0.01)

    def test_no_dimensions_match(self, scorer):
        """No dimensions matching should score 0.0."""
        query = {
            "topic": ["auth"],
            "domain": "backend",
            "activity": "debugging",
            "sentiment": "frustration",
        }
        candidate = {
            "topic": ["frontend"],
            "domain": "frontend",
            "activity": "testing",
            "sentiment": "satisfaction",
        }
        score = scorer.score(query, candidate)
        assert score < 0.1

    def test_mixed_matches(self, scorer):
        """Mixed matches across dimensions should give intermediate score."""
        query = {
            "topic": ["auth"],
            "domain": "backend",
            "activity": "debugging",
            "sentiment": "frustration",
        }
        candidate = {
            "topic": ["authentication"],  # Synonym match
            "domain": "api",  # Hierarchy match (0.7)
            "activity": "bugfix",  # Category match (0.5)
            "sentiment": "confusion",  # Same valence (0.5)
        }
        score = scorer.score(query, candidate)
        # Should be intermediate based on weights
        assert 0.4 < score < 0.8

    def test_normalization(self, scorer):
        """Score should always be normalized to [0.0, 1.0]."""
        # Test with various combinations
        test_cases = [
            ({"topic": ["auth"]}, {"topic": ["auth"]}),
            ({"domain": "backend"}, {"domain": "frontend"}),
            ({"activity": "debugging"}, {"activity": "debugging"}),
            ({"sentiment": "neutral"}, {"sentiment": "neutral"}),
            ({"outcome": "resolved"}, {"outcome": "resolved"}),
        ]
        for query, candidate in test_cases:
            score = scorer.score(query, candidate)
            assert 0.0 <= score <= 1.0

    def test_weights_affect_score(self, scorer):
        """Weights should affect relative importance of dimensions."""
        # Topic has weight 3.0, domain has weight 2.0
        query = {"topic": ["auth"], "domain": "backend"}
        candidate = {"topic": ["frontend"], "domain": "backend"}

        score = scorer.score(query, candidate)
        # Both anchors have topic and domain, so max_possible = 3.0 + 2.0 = 5.0
        # Only domain matches (1.0), so actual = 2.0
        # Score = 2.0 / 5.0 = 0.4
        assert score == pytest.approx(0.4, abs=0.01)


class TestGoldenRatioScenarios:
    """Golden-ratio test cases with known expected scores."""

    def test_high_similarity(self, scorer):
        """High similarity scenario."""
        query = {
            "topic": ["auth", "login"],
            "domain": "backend",
            "activity": "debugging",
            "sentiment": "frustration",
            "outcome": "resolved",
        }
        candidate = {
            "topic": ["authentication", "signin"],
            "domain": "api",
            "activity": "bugfix",
            "sentiment": "confusion",
            "outcome": "partial",
        }
        score = scorer.score(query, candidate)
        # Multiple matches: topic (synonym), domain (hierarchy), activity (category),
        # sentiment (same valence), outcome (related)
        assert 0.6 < score < 0.9

    def test_medium_similarity(self, scorer):
        """Medium similarity scenario."""
        query = {
            "topic": ["auth"],
            "domain": "backend",
            "activity": "debugging",
        }
        candidate = {
            "topic": ["frontend"],
            "domain": "backend",
            "activity": "testing",
        }
        score = scorer.score(query, candidate)
        # Only domain matches exactly
        assert 0.3 < score < 0.5

    def test_low_similarity(self, scorer):
        """Low similarity scenario."""
        query = {
            "topic": ["auth"],
            "domain": "backend",
            "activity": "debugging",
            "sentiment": "frustration",
        }
        candidate = {
            "topic": ["frontend"],
            "domain": "frontend",
            "activity": "testing",
            "sentiment": "satisfaction",
        }
        score = scorer.score(query, candidate)
        # Nothing matches
        assert score < 0.1
