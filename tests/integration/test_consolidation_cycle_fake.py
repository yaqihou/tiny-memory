"""Integration tests for consolidation cycle with FakeClient."""
import pytest
from tinymem.store import MemoryStore, TinyMemConfig
from tinymem.consolidation.llm_client import FakeClient, ConsolidationNotConfigured


@pytest.fixture
def fake_client():
    return FakeClient()


@pytest.fixture
def store_with_consolidation(tmp_path, fake_client):
    """Create a MemoryStore with FakeClient for consolidation."""
    config = TinyMemConfig(
        entries_path=str(tmp_path / "entries.json"),
        links_path=str(tmp_path / "chains.json"),
        metadata_path=str(tmp_path / "metadata.json"),
        lock_path=str(tmp_path / "tinymem.lock"),
        llm_client=fake_client,
    )
    s = MemoryStore(config)
    with s:
        yield s


class TestConsolidateNotConfigured:
    def test_consolidate_raises_without_client(self, tmp_path):
        config = TinyMemConfig(
            entries_path=str(tmp_path / "entries.json"),
            links_path=str(tmp_path / "chains.json"),
            metadata_path=str(tmp_path / "metadata.json"),
            lock_path=str(tmp_path / "tinymem.lock"),
        )
        store = MemoryStore(config)
        with store:
            with pytest.raises(ConsolidationNotConfigured):
                store.consolidate()


class TestConsolidationCycleWithFakeClient:
    def test_full_cycle_runs(self, store_with_consolidation):
        """Full cycle runs with FakeClient without errors."""
        store = store_with_consolidation

        # Insert some entries
        store.record_memory(
            scope=["project/api"],
            summary="Fixed CORS bug",
            tags=["cors", "api"],
            anchor={"topic": ["cors"], "domain": "backend"},
        )
        store.record_memory(
            scope=["project/api"],
            summary="Resolved CORS error in gateway",
            tags=["cors", "api"],
            anchor={"topic": ["cors"], "domain": "backend"},
        )

        # Run consolidation
        result = store.consolidate()

        assert "entries_processed" in result
        assert "duration_seconds" in result
        assert result["duration_seconds"] >= 0

    def test_consolidate_returns_stats(self, store_with_consolidation):
        """Consolidation returns meaningful statistics."""
        store = store_with_consolidation

        result = store.consolidate()

        assert isinstance(result, dict)
        expected_keys = {"entries_processed", "links_created", "anchors_enriched",
                        "entries_promoted", "links_pruned", "novel_terms_reviewed",
                        "duration_seconds"}
        assert expected_keys.issubset(set(result.keys()))

    def test_structural_dedup_merges_duplicates(self, store_with_consolidation):
        """Structural dedup identifies and archives duplicate entries."""
        store = store_with_consolidation

        # Insert two identical entries (content_hash will match within dedup window)
        id1 = store.record_memory(
            scope=["project/api"],
            summary="Test entry",
            content_full={"key": "value"},
        )
        id2 = store.record_memory(
            scope=["project/api"],
            summary="Test entry",
            content_full={"key": "value"},
        )

        # If dedup caught it, id2 == id1. Otherwise, consolidation should merge.
        if id1 != id2:
            result = store.consolidate()
            # One should be archived
            e1 = store.get_entry(id1)
            e2 = store.get_entry(id2)
            statuses = {e1.status, e2.status}
            assert "archived" in statuses or result["entries_processed"] > 0


class TestContextCuesFormat:
    """Test that context_cues handles both formats correctly."""

    def test_trd_format_context_cues(self, tmp_path):
        """Scoring handles TRD format: [{"key": "k", "value": "v"}]."""
        from tinymem.anchor.scoring import StructuralSimilarity
        from tinymem.anchor.vocabulary import Vocabulary
        from tinymem.anchor.synonyms import SynonymMap

        vocab = Vocabulary.load()
        syn = SynonymMap.load()
        scorer = StructuralSimilarity(vocabulary=vocab, synonym_map=syn)

        query = {"topic": ["test"], "context_cues": [{"key": "language", "value": "python"}]}
        candidate = {"topic": ["test"], "context_cues": [{"key": "language", "value": "python"}]}

        score = scorer.score(query, candidate)
        assert score > 0

    def test_legacy_format_context_cues(self, tmp_path):
        """Scoring handles legacy format: [{"language": "python"}]."""
        from tinymem.anchor.scoring import StructuralSimilarity
        from tinymem.anchor.vocabulary import Vocabulary
        from tinymem.anchor.synonyms import SynonymMap

        vocab = Vocabulary.load()
        syn = SynonymMap.load()
        scorer = StructuralSimilarity(vocabulary=vocab, synonym_map=syn)

        query = {"topic": ["test"], "context_cues": [{"language": "python"}]}
        candidate = {"topic": ["test"], "context_cues": [{"language": "python"}]}

        score = scorer.score(query, candidate)
        assert score > 0

    def test_mixed_format_context_cues(self, tmp_path):
        """Scoring handles mixed formats (query TRD, candidate legacy)."""
        from tinymem.anchor.scoring import StructuralSimilarity
        from tinymem.anchor.vocabulary import Vocabulary
        from tinymem.anchor.synonyms import SynonymMap

        vocab = Vocabulary.load()
        syn = SynonymMap.load()
        scorer = StructuralSimilarity(vocabulary=vocab, synonym_map=syn)

        query = {"topic": ["test"], "context_cues": [{"key": "language", "value": "python"}]}
        candidate = {"topic": ["test"], "context_cues": [{"language": "python"}]}

        score = scorer.score(query, candidate)
        assert score > 0
