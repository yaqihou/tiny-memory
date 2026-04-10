"""LLM client protocol and implementations for consolidation."""
from __future__ import annotations

import json
from typing import Protocol


class LLMClient(Protocol):
    """Protocol for LLM client implementations."""
    def complete(self, prompt: str, *, system: str | None = None) -> str: ...


class ConsolidationNotConfigured(Exception):
    """Raised when consolidate() is called without an LLM client."""
    pass


class FakeClient:
    """Returns fixture responses for deterministic unit tests.

    Looks up responses by matching a prefix of the prompt to a key in the
    responses dict. If no match found, returns a default response.
    """

    def __init__(self, responses: dict[str, str] | None = None) -> None:
        self.responses = responses or {}
        self.call_log: list[tuple[str, str | None]] = []

    def complete(self, prompt: str, *, system: str | None = None) -> str:
        self.call_log.append((prompt[:200], system))
        # Match by checking if any key is a substring of the prompt
        for key, response in self.responses.items():
            if key.lower() in prompt.lower():
                return response
        # Default responses based on prompt content
        if "anchor" in prompt.lower() and "enrich" in prompt.lower():
            return self._default_anchor_response()
        if "chain" in prompt.lower() or "link" in prompt.lower():
            return self._default_chain_response()
        if "synthes" in prompt.lower() or "semantic" in prompt.lower():
            return self._default_synthesis_response()
        if "vocab" in prompt.lower() or "harmon" in prompt.lower():
            return self._default_vocab_response()
        return '{"status": "no_changes"}'

    def _default_anchor_response(self) -> str:
        return json.dumps({
            "enriched_anchors": [
                {"entry_id": "all", "anchor_updates": {"context_cues": [{"source": "consolidation"}]}}
            ]
        })

    def _default_chain_response(self) -> str:
        return json.dumps({"proposed_links": []})

    def _default_synthesis_response(self) -> str:
        return json.dumps({"synthesized": []})

    def _default_vocab_response(self) -> str:
        return json.dumps({"promotions": []})


class OpenAIClient:
    """OpenAI implementation. Requires 'openai' package (optional dep)."""

    def __init__(self, model: str = "gpt-4o-mini", api_key: str | None = None) -> None:
        self.model = model
        self.api_key = api_key

    def complete(self, prompt: str, *, system: str | None = None) -> str:
        try:
            import openai
        except ImportError:
            raise ImportError(
                "The 'openai' package is required for OpenAI client. "
                "Install with: pip install tinymem[openai]"
            )
        client = openai.OpenAI(api_key=self.api_key)
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        response = client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=0.1,
        )
        return response.choices[0].message.content


class AnthropicClient:
    """Anthropic implementation. Requires 'anthropic' package (optional dep)."""

    def __init__(self, model: str = "claude-haiku-4-5-20251001", api_key: str | None = None) -> None:
        self.model = model
        self.api_key = api_key

    def complete(self, prompt: str, *, system: str | None = None) -> str:
        try:
            import anthropic
        except ImportError:
            raise ImportError(
                "The 'anthropic' package is required for Anthropic client. "
                "Install with: pip install tinymem[anthropic]"
            )
        client = anthropic.Anthropic(api_key=self.api_key)
        kwargs = {
            "model": self.model,
            "max_tokens": 4096,
            "messages": [{"role": "user", "content": prompt}],
        }
        if system:
            kwargs["system"] = system
        response = client.messages.create(**kwargs)
        return response.content[0].text
