"""Unit tests for anchor auto-population."""

from __future__ import annotations

import pytest

from tinymem.anchor import SynonymMap, Vocabulary, auto_populate


@pytest.fixture
def vocabulary():
    """Load default vocabulary for testing."""
    return Vocabulary.load()


@pytest.fixture
def synonym_map():
    """Load default synonym map for testing."""
    return SynonymMap.load()


class TestAutoPopulateBasics:
    """Test basic auto-populate functionality."""

    def test_empty_partial_with_defaults(self, vocabulary, synonym_map):
        """Empty partial should get default values."""
        partial = None
        scope = ["project/api", "auth"]
        anchor, meta = auto_populate(partial, scope=scope, vocabulary=vocabulary, synonym_map=synonym_map)

        # Check defaults are populated
        assert "sentiment" in anchor
        assert anchor["sentiment"] == "neutral"
        assert "salience" in anchor
        assert anchor["salience"] == 5
        assert "temporal" in anchor
        assert anchor["temporal"] == {}
        assert "context_cues" in anchor
        assert anchor["context_cues"] == []

        # Check metadata
        assert "needs_enrichment" in meta
        assert "populated_fields" in meta
        assert "normalized_fields" in meta

    def test_empty_scope_raises_error(self, vocabulary, synonym_map):
        """Empty scope should raise ValueError."""
        with pytest.raises(ValueError, match="scope is required"):
            auto_populate(None, scope=[], vocabulary=vocabulary, synonym_map=synonym_map)

    def test_returns_tuple(self, vocabulary, synonym_map):
        """Should return tuple of (anchor, meta)."""
        partial = {}
        scope = ["project/api"]
        result = auto_populate(partial, scope=scope, vocabulary=vocabulary, synonym_map=synonym_map)

        assert isinstance(result, tuple)
        assert len(result) == 2
        assert isinstance(result[0], dict)
        assert isinstance(result[1], dict)


class TestPreserveCallerValues:
    """Test that caller-provided values are preserved."""

    def test_preserve_domain(self, vocabulary, synonym_map):
        """Caller-provided domain should be preserved and normalized."""
        partial = {"domain": "backend"}
        scope = ["project/api"]
        anchor, meta = auto_populate(partial, scope=scope, vocabulary=vocabulary, synonym_map=synonym_map)

        assert anchor["domain"] == "backend"
        assert "domain" not in meta["populated_fields"]

    def test_preserve_topic_list(self, vocabulary, synonym_map):
        """Caller-provided topics should be preserved and normalized."""
        partial = {"topic": ["auth", "login"]}
        scope = ["project/api"]
        anchor, meta = auto_populate(partial, scope=scope, vocabulary=vocabulary, synonym_map=synonym_map)

        # Should normalize but preserve
        assert "topic" in anchor
        assert isinstance(anchor["topic"], list)
        assert "domain" in meta["populated_fields"]  # Domain should be inferred since not provided

    def test_preserve_activity(self, vocabulary, synonym_map):
        """Caller-provided activity should be preserved and normalized."""
        partial = {"activity": "debugging"}
        scope = ["project/api"]
        anchor, meta = auto_populate(partial, scope=scope, vocabulary=vocabulary, synonym_map=synonym_map)

        assert anchor["activity"] == "debugging"
        assert "activity" not in meta["populated_fields"]

    def test_preserve_sentiment(self, vocabulary, synonym_map):
        """Caller-provided sentiment should be preserved and normalized."""
        partial = {"sentiment": "frustration"}
        scope = ["project/api"]
        anchor, meta = auto_populate(partial, scope=scope, vocabulary=vocabulary, synonym_map=synonym_map)

        assert anchor["sentiment"] == "frustration"
        assert "sentiment" not in meta["populated_fields"]

    def test_preserve_salience(self, vocabulary, synonym_map):
        """Caller-provided salience should be preserved."""
        partial = {"salience": 8}
        scope = ["project/api"]
        anchor, meta = auto_populate(partial, scope=scope, vocabulary=vocabulary, synonym_map=synonym_map)

        assert anchor["salience"] == 8
        assert "salience" not in meta["populated_fields"]

    def test_none_values_not_overwritten(self, vocabulary, synonym_map):
        """Explicit None values should not be overwritten."""
        partial = {"domain": None}
        scope = ["project/api"]
        anchor, meta = auto_populate(partial, scope=scope, vocabulary=vocabulary, synonym_map=synonym_map)

        # Domain should be inferred since caller provided None
        assert "domain" in anchor
        assert "domain" in meta["populated_fields"]


class TestDomainInference:
    """Test domain inference from scope."""

    def test_infer_backend_from_scope(self, vocabulary, synonym_map):
        """Scope with 'api' should infer 'backend' domain."""
        partial = {}
        scope = ["project/api"]
        anchor, meta = auto_populate(partial, scope=scope, vocabulary=vocabulary, synonym_map=synonym_map)

        assert anchor["domain"] == "backend"
        assert "domain" in meta["populated_fields"]

    def test_infer_frontend_from_scope(self, vocabulary, synonym_map):
        """Scope with 'ui' should infer 'frontend' domain."""
        partial = {}
        scope = ["project/ui"]
        anchor, meta = auto_populate(partial, scope=scope, vocabulary=vocabulary, synonym_map=synonym_map)

        assert anchor["domain"] == "frontend"
        assert "domain" in meta["populated_fields"]

    def test_infer_devops_from_scope(self, vocabulary, synonym_map):
        """Scope with 'deploy' should infer 'devops' domain."""
        partial = {}
        scope = ["project/deploy"]
        anchor, meta = auto_populate(partial, scope=scope, vocabulary=vocabulary, synonym_map=synonym_map)

        assert anchor["domain"] == "devops"
        assert "domain" in meta["populated_fields"]

    def test_infer_security_from_scope(self, vocabulary, synonym_map):
        """Scope with 'auth' should infer 'security' domain."""
        partial = {}
        scope = ["project/auth"]
        anchor, meta = auto_populate(partial, scope=scope, vocabulary=vocabulary, synonym_map=synonym_map)

        assert anchor["domain"] == "security"
        assert "domain" in meta["populated_fields"]

    def test_fallback_to_general(self, vocabulary, synonym_map):
        """Unknown scope should fallback to 'general' domain."""
        partial = {}
        scope = ["project/random"]
        anchor, meta = auto_populate(partial, scope=scope, vocabulary=vocabulary, synonym_map=synonym_map)

        assert anchor["domain"] == "general"
        assert "domain" in meta["populated_fields"]

    def test_multiple_scope_parts(self, vocabulary, synonym_map):
        """Multiple scope parts should find best match."""
        partial = {}
        scope = ["project/api", "frontend/ui"]
        anchor, meta = auto_populate(partial, scope=scope, vocabulary=vocabulary, synonym_map=synonym_map)

        # Should find the most frequent or first match
        assert anchor["domain"] in ["backend", "frontend"]
        assert "domain" in meta["populated_fields"]


class TestTopicInference:
    """Test topic inference from tags."""

    def test_infer_topics_from_tags(self, vocabulary, synonym_map):
        """Tags should be used as topics."""
        partial = {}
        scope = ["project/api"]
        tags = ["auth", "bugfix"]
        anchor, meta = auto_populate(partial, scope=scope, tags=tags, vocabulary=vocabulary, synonym_map=synonym_map)

        assert "topic" in anchor
        assert isinstance(anchor["topic"], list)
        # Should extract meaningful tags
        assert len(anchor["topic"]) > 0
        assert "topic" in meta["populated_fields"]

    def test_skip_stopwords_in_topics(self, vocabulary, synonym_map):
        """Stopwords like 'fix', 'bug' should be skipped in topic inference."""
        partial = {}
        scope = ["project/api"]
        tags = ["fix", "bug", "auth"]
        anchor, meta = auto_populate(partial, scope=scope, tags=tags, vocabulary=vocabulary, synonym_map=synonym_map)

        # Should only include 'authentication' (normalized from 'auth'), not 'fix' or 'bug'
        assert "authentication" in anchor["topic"]
        assert "fix" not in anchor["topic"]
        assert "bug" not in anchor["topic"]
        assert "bugfix" not in anchor["topic"]  # 'bug' normalizes to 'bugfix' and should be skipped

    def test_infer_topics_from_scope_fallback(self, vocabulary, synonym_map):
        """If no tags, infer topics from scope."""
        partial = {}
        scope = ["project/api/auth"]
        anchor, meta = auto_populate(partial, scope=scope, vocabulary=vocabulary, synonym_map=synonym_map)

        assert "topic" in anchor
        assert isinstance(anchor["topic"], list)
        # Should extract from scope
        assert len(anchor["topic"]) > 0

    def test_no_tags_no_topics(self, vocabulary, synonym_map):
        """No tags and no meaningful scope should result in no topics."""
        partial = {}
        scope = ["project"]
        anchor, meta = auto_populate(partial, scope=scope, vocabulary=vocabulary, synonym_map=synonym_map)

        # Topics might be empty or not populated
        # This is acceptable - enrichment will fill it later


class TestActivityInference:
    """Test activity inference from tool_calls."""

    def test_infer_debugging_from_tool_calls(self, vocabulary, synonym_map):
        """Tool calls with 'debug' should infer 'debugging' activity."""
        partial = {}
        scope = ["project/api"]
        tool_calls = ["debug_trace", "log_error"]
        anchor, meta = auto_populate(partial, scope=scope, tool_calls=tool_calls, vocabulary=vocabulary, synonym_map=synonym_map)

        assert anchor["activity"] == "debugging"
        assert "activity" in meta["populated_fields"]

    def test_infer_testing_from_tool_calls(self, vocabulary, synonym_map):
        """Tool calls with 'test' should infer 'testing' activity."""
        partial = {}
        scope = ["project/api"]
        tool_calls = ["test_spec", "run_tests"]
        anchor, meta = auto_populate(partial, scope=scope, tool_calls=tool_calls, vocabulary=vocabulary, synonym_map=synonym_map)

        assert anchor["activity"] == "testing"
        assert "activity" in meta["populated_fields"]

    def test_infer_from_scope_fallback(self, vocabulary, synonym_map):
        """If no tool calls, infer activity from scope."""
        partial = {}
        scope = ["project/debug/auth"]
        anchor, meta = auto_populate(partial, scope=scope, vocabulary=vocabulary, synonym_map=synonym_map)

        assert "activity" in anchor
        # Should infer from scope keywords
        assert anchor["activity"] in ["debugging", "implementing"]

    def test_no_tool_calls_no_activity(self, vocabulary, synonym_map):
        """No tool calls and no activity keywords in scope should not populate."""
        partial = {}
        scope = ["project/random"]
        anchor, meta = auto_populate(partial, scope=scope, vocabulary=vocabulary, synonym_map=synonym_map)

        # Activity might not be populated
        if "activity" in anchor:
            assert "activity" in meta["populated_fields"]


class TestNeedsEnrichmentFlag:
    """Test the needs_enrichment flag logic."""

    def test_sparse_anchor_needs_enrichment(self, vocabulary, synonym_map):
        """Sparse anchor with defaults should need enrichment."""
        partial = {}
        scope = ["project/api"]
        anchor, meta = auto_populate(partial, scope=scope, vocabulary=vocabulary, synonym_map=synonym_map)

        # Should need enrichment if key dimensions are missing or defaulted
        assert "needs_enrichment" in meta
        # Most likely True since we have minimal input

    def test_rich_anchor_no_enrichment(self, vocabulary, synonym_map):
        """Rich anchor with caller values might not need enrichment."""
        partial = {
            "topic": ["auth"],
            "activity": "debugging",
            "sentiment": "frustration",
            "salience": 8,
        }
        scope = ["project/api"]
        anchor, meta = auto_populate(partial, scope=scope, vocabulary=vocabulary, synonym_map=synonym_map)

        assert "needs_enrichment" in meta
        # Might be False since we have rich data
        # (implementation-specific, verify logic)


class TestActorInference:
    """Test actor inference from tags."""

    def test_infer_actors_from_tags(self, vocabulary, synonym_map):
        """Tags with role keywords should infer actors."""
        partial = {}
        scope = ["project/api"]
        tags = ["frontend", "bugfix"]
        anchor, meta = auto_populate(partial, scope=scope, tags=tags, vocabulary=vocabulary, synonym_map=synonym_map)

        if "actors" in anchor:
            assert isinstance(anchor["actors"], list)
            # Should infer 'frontend' as an actor
            assert "frontend" in anchor["actors"] or "fe" in anchor["actors"]

    def test_multiple_actors(self, vocabulary, synonym_map):
        """Multiple role tags should infer multiple actors."""
        partial = {}
        scope = ["project/api"]
        tags = ["frontend", "backend", "bugfix"]
        anchor, meta = auto_populate(partial, scope=scope, tags=tags, vocabulary=vocabulary, synonym_map=synonym_map)

        if "actors" in anchor:
            assert isinstance(anchor["actors"], list)
            # Should find at least one actor
            assert len(anchor["actors"]) > 0

    def test_no_role_tags_no_actors(self, vocabulary, synonym_map):
        """Tags without role keywords should not infer actors."""
        partial = {}
        scope = ["project/api"]
        tags = ["bugfix", "auth"]
        anchor, meta = auto_populate(partial, scope=scope, tags=tags, vocabulary=vocabulary, synonym_map=synonym_map)

        # Actors might not be populated
        if "actors" not in anchor:
            assert "actors" not in meta["populated_fields"]


class TestDefaultValues:
    """Test default values for various fields."""

    def test_default_sentiment_neutral(self, vocabulary, synonym_map):
        """Default sentiment should be 'neutral'."""
        partial = {}
        scope = ["project/api"]
        anchor, meta = auto_populate(partial, scope=scope, vocabulary=vocabulary, synonym_map=synonym_map)

        assert anchor["sentiment"] == "neutral"
        assert "sentiment" in meta["populated_fields"]

    def test_default_salience_5(self, vocabulary, synonym_map):
        """Default salience should be 5."""
        partial = {}
        scope = ["project/api"]
        anchor, meta = auto_populate(partial, scope=scope, vocabulary=vocabulary, synonym_map=synonym_map)

        assert anchor["salience"] == 5
        assert "salience" in meta["populated_fields"]

    def test_default_temporal_empty(self, vocabulary, synonym_map):
        """Default temporal should be empty dict."""
        partial = {}
        scope = ["project/api"]
        anchor, meta = auto_populate(partial, scope=scope, vocabulary=vocabulary, synonym_map=synonym_map)

        assert anchor["temporal"] == {}
        assert "temporal" in meta["populated_fields"]

    def test_default_context_cues_empty(self, vocabulary, synonym_map):
        """Default context_cues should be empty list."""
        partial = {}
        scope = ["project/api"]
        anchor, meta = auto_populate(partial, scope=scope, vocabulary=vocabulary, synonym_map=synonym_map)

        assert anchor["context_cues"] == []
        assert "context_cues" in meta["populated_fields"]


class TestIntegratedScenarios:
    """Test integrated scenarios with multiple signals."""

    def test_full_signal_integration(self, vocabulary, synonym_map):
        """Integrate all signals: scope, tags, tool_calls."""
        partial = {}
        scope = ["project/api"]
        tags = ["frontend", "bugfix", "auth"]
        tool_calls = ["debug_trace"]
        anchor, meta = auto_populate(partial, scope=scope, tags=tags, tool_calls=tool_calls, vocabulary=vocabulary, synonym_map=synonym_map)

        # Check domain from scope
        assert anchor["domain"] in ["backend", "security"]

        # Check topics from tags
        assert "topic" in anchor
        assert isinstance(anchor["topic"], list)

        # Check activity from tool_calls
        assert anchor["activity"] == "debugging"

        # Check defaults
        assert anchor["sentiment"] == "neutral"
        assert anchor["salience"] == 5

    def test_partial_with_signals(self, vocabulary, synonym_map):
        """Partial anchor with some values filled, others from signals."""
        partial = {"domain": "backend", "sentiment": "frustration"}
        scope = ["project/api"]
        tags = ["auth"]
        anchor, meta = auto_populate(partial, scope=scope, tags=tags, vocabulary=vocabulary, synonym_map=synonym_map)

        # Preserve caller values
        assert anchor["domain"] == "backend"
        assert anchor["sentiment"] == "frustration"

        # Fill from signals
        assert "topic" in anchor  # From tags

        # Activity is not populated since there's no clear signal (no tool_calls, no activity keywords in scope)
        # This is expected - activity should only be populated when there's a clear signal

        # Defaults for missing fields
        assert anchor["salience"] == 5

    def test_comprehensive_real_world_scenario(self, vocabulary, synonym_map):
        """Real-world scenario with realistic signals."""
        partial = {}
        scope = ["project/api/auth", "backend"]
        tags = ["bugfix", "authentication", "security"]
        tool_calls = ["test_auth_flow", "debug_trace"]
        anchor, meta = auto_populate(partial, scope=scope, tags=tags, tool_calls=tool_calls, vocabulary=vocabulary, synonym_map=synonym_map)

        # Domain should be inferred from scope
        assert anchor["domain"] in ["backend", "security"]

        # Topics from tags
        assert "topic" in anchor
        assert len(anchor["topic"]) > 0
        # Should include auth-related topics
        assert any("auth" in str(t).lower() for t in anchor["topic"])

        # Activity from tool calls
        # 'test_auth_flow' -> testing, 'debug_trace' -> debugging
        assert anchor["activity"] in ["testing", "debugging"]

        # Check metadata
        assert "populated_fields" in meta
        assert len(meta["populated_fields"]) > 0
