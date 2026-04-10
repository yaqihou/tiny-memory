"""Unit tests for consolidation structural operations (no LLM)."""
import pytest
from tinymem.consolidation.llm_client import FakeClient, ConsolidationNotConfigured
from tinymem.consolidation.prompts import get_prompt, PROMPTS
from tinymem.chain.link_ops import decay_strengths, prune_weak_links
from tinymem.schema import ChainLink, now_iso


class TestFakeClient:
    def test_fake_client_returns_default(self):
        client = FakeClient()
        result = client.complete("hello world")
        assert isinstance(result, str)

    def test_fake_client_custom_response(self):
        client = FakeClient(responses={"test": '{"result": "ok"}'})
        result = client.complete("This is a test prompt")
        assert "ok" in result

    def test_fake_client_logs_calls(self):
        client = FakeClient()
        client.complete("prompt1", system="sys1")
        client.complete("prompt2")
        assert len(client.call_log) == 2


class TestConsolidationNotConfigured:
    def test_exception_message(self):
        exc = ConsolidationNotConfigured("no client")
        assert "no client" in str(exc)


class TestPromptTemplates:
    def test_get_prompt_v1(self):
        for name in ["anchor_enrichment", "chain_discovery", "semantic_synthesis", "vocabulary_harmonization"]:
            prompt = get_prompt(name, "v1")
            assert isinstance(prompt, str)
            assert len(prompt) > 100  # Substantial prompt

    def test_get_prompt_unknown_raises(self):
        with pytest.raises(KeyError):
            get_prompt("nonexistent")

    def test_get_prompt_unknown_version_raises(self):
        with pytest.raises(KeyError):
            get_prompt("anchor_enrichment", "v99")

    def test_prompts_have_placeholders(self):
        ae = get_prompt("anchor_enrichment")
        assert "{entries}" in ae

        cd = get_prompt("chain_discovery")
        assert "{entries}" in cd
        assert "{existing_links}" in cd

        ss = get_prompt("semantic_synthesis")
        assert "{entries}" in ss

        vh = get_prompt("vocabulary_harmonization")
        assert "{novel_terms}" in vh


class TestDecayAndPruning:
    def test_decay_reduces_strengths(self):
        links = [
            ChainLink(link_id="1", source_id="a", target_id="b", directed=True,
                      note=None, strength=0.8, created_at=now_iso(), created_by="test"),
        ]
        decayed = decay_strengths(links, factor=0.9)
        assert decayed[0].strength == pytest.approx(0.72)

    def test_prune_removes_weak(self):
        links = [
            ChainLink(link_id="1", source_id="a", target_id="b", directed=True,
                      note=None, strength=0.05, created_at=now_iso(), created_by="test"),
            ChainLink(link_id="2", source_id="c", target_id="d", directed=True,
                      note=None, strength=0.5, created_at=now_iso(), created_by="test"),
        ]
        surviving = prune_weak_links(links, min_strength=0.1)
        assert len(surviving) == 1
        assert surviving[0].link_id == "2"
