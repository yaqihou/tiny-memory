"""Unit tests for TOON serialization integration."""
import pytest
import json
from dataclasses import asdict

from tinymem.schema import MemoryEntry, ChainRefs, now_iso, generate_entry_id
from tinymem.store import MemoryStore, TinyMemConfig, ScoredEntry


# --- Helpers ---

def _make_entry(summary: str, **anchor_overrides) -> MemoryEntry:
    """Create a test MemoryEntry."""
    now = now_iso()
    anchor = {
        "topic": ["test"],
        "domain": "backend",
        "sentiment": "neutral",
        "salience": 5,
        "temporal": {},
        "context_cues": [],
    }
    anchor.update(anchor_overrides)
    return MemoryEntry(
        id=generate_entry_id(),
        scope=["project/test"],
        memory_class="episodic",
        consolidation_status="raw",
        content_summary=summary,
        content_full={},
        tags=["test"],
        anchor=anchor,
        chain_refs=ChainRefs(inbound=[], outbound=[]),
        created_at=now,
        updated_at=now,
        last_accessed_at=now,
    )


# --- Test encoding/decoding ---

class TestEncodeDecode:
    def test_simple_dict_round_trip(self):
        from tinymem.serialization.toon_serializer import encode_payload, decode_payload
        data = {"name": "Alice", "age": 30, "active": True}
        toon_str = encode_payload(data)
        decoded = decode_payload(toon_str)
        assert decoded == data

    def test_list_of_dicts_round_trip(self):
        from tinymem.serialization.toon_serializer import encode_payload, decode_payload
        data = [
            {"id": 1, "name": "CORS bug", "domain": "backend"},
            {"id": 2, "name": "Auth error", "domain": "backend"},
        ]
        toon_str = encode_payload(data)
        decoded = decode_payload(toon_str)
        assert decoded == data

    def test_nested_structure_round_trip(self):
        from tinymem.serialization.toon_serializer import encode_payload, decode_payload
        data = {
            "entries": [
                {"summary": "test", "anchor": {"topic": ["cors"], "domain": "backend"}},
            ],
            "metadata": {"count": 1},
        }
        toon_str = encode_payload(data)
        decoded = decode_payload(toon_str)
        assert decoded == data

    def test_empty_list_round_trip(self):
        from tinymem.serialization.toon_serializer import encode_payload, decode_payload
        assert decode_payload(encode_payload([])) == []

    def test_none_value_round_trip(self):
        from tinymem.serialization.toon_serializer import encode_payload, decode_payload
        data = {"key": None, "other": "value"}
        assert decode_payload(encode_payload(data)) == data


class TestRoundTripCheck:
    def test_round_trip_check_true(self):
        from tinymem.serialization.toon_serializer import round_trip_check
        assert round_trip_check({"a": 1, "b": [1, 2, 3]}) is True

    def test_round_trip_check_empty(self):
        from tinymem.serialization.toon_serializer import round_trip_check
        assert round_trip_check({}) is True


class TestEntryToDict:
    def test_strips_internal_fields(self):
        from tinymem.serialization.toon_serializer import entry_to_dict
        entry = _make_entry("Test entry")
        d = entry_to_dict(entry)
        assert "content_hash" not in d
        assert "schema_version" not in d
        assert "consolidation_status" not in d

    def test_preserves_content_fields(self):
        from tinymem.serialization.toon_serializer import entry_to_dict
        entry = _make_entry("Test entry with details")
        d = entry_to_dict(entry)
        assert d["content_summary"] == "Test entry with details"
        assert "anchor" in d
        assert "tags" in d
        assert "scope" in d

    def test_preserves_anchor(self):
        from tinymem.serialization.toon_serializer import entry_to_dict
        entry = _make_entry("Test", topic=["cors", "auth"], domain="backend")
        d = entry_to_dict(entry)
        assert d["anchor"]["topic"] == ["cors", "auth"]
        assert d["anchor"]["domain"] == "backend"


class TestEntriesToToon:
    def test_single_entry(self):
        from tinymem.serialization.toon_serializer import entries_to_toon, decode_payload
        entries = [_make_entry("First entry")]
        toon_str = entries_to_toon(entries)
        assert isinstance(toon_str, str)
        decoded = decode_payload(toon_str)
        assert len(decoded) == 1
        assert decoded[0]["content_summary"] == "First entry"

    def test_multiple_entries(self):
        from tinymem.serialization.toon_serializer import entries_to_toon, decode_payload
        entries = [
            _make_entry("Entry A", topic=["cors"]),
            _make_entry("Entry B", topic=["auth"]),
            _make_entry("Entry C", topic=["api"]),
        ]
        toon_str = entries_to_toon(entries)
        decoded = decode_payload(toon_str)
        assert len(decoded) == 3

    def test_compact_strips_internals(self):
        from tinymem.serialization.toon_serializer import entries_to_toon, decode_payload
        entries = [_make_entry("Test")]
        toon_str = entries_to_toon(entries, compact=True)
        decoded = decode_payload(toon_str)
        assert "content_hash" not in decoded[0]

    def test_non_compact_keeps_internals(self):
        from tinymem.serialization.toon_serializer import entries_to_toon, decode_payload
        entries = [_make_entry("Test")]
        toon_str = entries_to_toon(entries, compact=False)
        decoded = decode_payload(toon_str)
        assert "content_hash" in decoded[0]
        assert "schema_version" in decoded[0]


class TestScoredEntriesToToon:
    def test_includes_score_and_source(self):
        from tinymem.serialization.toon_serializer import scored_entries_to_toon, decode_payload
        entry = _make_entry("Scored entry")
        scored = ScoredEntry(entry=entry, score=0.85, source="anchor+chain")
        toon_str = scored_entries_to_toon([scored])
        decoded = decode_payload(toon_str)
        assert decoded[0]["_score"] == 0.85
        assert decoded[0]["_source"] == "anchor+chain"

    def test_excludes_score_when_disabled(self):
        from tinymem.serialization.toon_serializer import scored_entries_to_toon, decode_payload
        entry = _make_entry("Scored entry")
        scored = ScoredEntry(entry=entry, score=0.85, source="anchor")
        toon_str = scored_entries_to_toon([scored], include_score=False)
        decoded = decode_payload(toon_str)
        assert "_score" not in decoded[0]
        assert "_source" in decoded[0]


class TestEstimateTokenSavings:
    def test_returns_char_metrics(self):
        from tinymem.serialization.toon_serializer import estimate_token_savings
        data = [{"id": i, "summary": f"Entry {i}", "domain": "backend"} for i in range(10)]
        result = estimate_token_savings(data)
        assert "json_chars" in result
        assert "toon_chars" in result
        assert "char_savings_percent" in result
        assert result["char_savings_percent"] > 0

    def test_toon_is_compact(self):
        from tinymem.serialization.toon_serializer import estimate_token_savings
        data = [
            {"id": 1, "summary": "Fixed CORS bug in auth middleware", "domain": "backend", "topic": ["cors"]},
            {"id": 2, "summary": "Resolved CORS error in API gateway", "domain": "backend", "topic": ["cors"]},
            {"id": 3, "summary": "Added rate limiting to API endpoints", "domain": "backend", "topic": ["api"]},
        ]
        result = estimate_token_savings(data)
        assert result["toon_chars"] < result["json_chars"]


# --- Integration with MemoryStore ---

class TestMemoryStoreTOON:
    def test_recall_to_toon(self, tmp_path):
        """recall_to_toon returns valid TOON string."""
        config = TinyMemConfig(
            entries_path=str(tmp_path / "entries.json"),
            links_path=str(tmp_path / "chains.json"),
            metadata_path=str(tmp_path / "metadata.json"),
            lock_path=str(tmp_path / "tinymem.lock"),
            enable_auto_link=False,
            enable_hebbian=False,
        )
        store = MemoryStore(config)
        with store:
            store.record_memory(
                scope=["project/api"],
                summary="Fixed CORS bug",
                anchor={"topic": ["cors"], "domain": "backend"},
            )
            store.record_memory(
                scope=["project/api"],
                summary="Resolved CORS error",
                anchor={"topic": ["cors"], "domain": "backend"},
            )
            
            toon_str = store.recall_to_toon({"topic": ["cors"], "domain": "backend"})
            assert isinstance(toon_str, str)
            assert len(toon_str) > 0
            
            # Verify it decodes back
            from tinymem.serialization.toon_serializer import decode_payload
            decoded = decode_payload(toon_str)
            assert len(decoded) >= 1

    def test_estimate_savings(self, tmp_path):
        """estimate_savings returns metrics for a recall result."""
        config = TinyMemConfig(
            entries_path=str(tmp_path / "entries.json"),
            links_path=str(tmp_path / "chains.json"),
            metadata_path=str(tmp_path / "metadata.json"),
            lock_path=str(tmp_path / "tinymem.lock"),
            enable_auto_link=False,
            enable_hebbian=False,
        )
        store = MemoryStore(config)
        with store:
            for i in range(5):
                store.record_memory(
                    scope=["project/api"],
                    summary=f"Entry {i}: CORS-related backend work",
                    anchor={"topic": ["cors"], "domain": "backend", "sentiment": "frustration"},
                )
            
            result = store.estimate_savings({"topic": ["cors"], "domain": "backend"})
            assert result["char_savings_percent"] > 0
