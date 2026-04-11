"""Serialization module — TOON (token-efficient) and JSON formats for LLM context.

TOON (Token-Oriented Object Notation) provides 30-60% token reduction vs JSON,
making it ideal for injecting memory retrieval results into LLM prompts.

Requires optional dependency: pip install tinymem[toon]
"""
from __future__ import annotations

from tinymem.serialization.toon_serializer import (
    TOONNotAvailable,
    encode_payload,
    decode_payload,
    entry_to_dict,
    entries_to_toon,
    scored_entries_to_toon,
    round_trip_check,
    estimate_token_savings,
)

__all__ = [
    "TOONNotAvailable",
    "encode_payload",
    "decode_payload",
    "entry_to_dict",
    "entries_to_toon",
    "scored_entries_to_toon",
    "round_trip_check",
    "estimate_token_savings",
]
