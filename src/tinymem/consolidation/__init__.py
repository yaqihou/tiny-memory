"""Consolidation module — sleep cycle (LLM-driven)."""
from __future__ import annotations

from tinymem.consolidation.llm_client import (
    LLMClient,
    FakeClient,
    OpenAIClient,
    AnthropicClient,
    ConsolidationNotConfigured,
)
from tinymem.consolidation.cycle import ConsolidationCycle, ConsolidationResult
from tinymem.consolidation.prompts import get_prompt, PROMPTS

__all__ = [
    "LLMClient",
    "FakeClient",
    "OpenAIClient",
    "AnthropicClient",
    "ConsolidationNotConfigured",
    "ConsolidationCycle",
    "ConsolidationResult",
    "get_prompt",
    "PROMPTS",
]
