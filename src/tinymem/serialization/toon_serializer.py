"""TOON serialization for TinyMem retrieval payloads.

Wraps the toon-format library to provide token-efficient serialization
of memory retrieval results for LLM context injection.

The toon-format package is an optional dependency. Import this module
only when TOON serialization is needed.
"""
from __future__ import annotations

import json
from dataclasses import asdict
from typing import Any

from tinymem.schema import MemoryEntry, ChainRefs


class TOONNotAvailable(Exception):
    """Raised when toon-format package is not installed."""
    pass


def _check_toon_available() -> None:
    """Verify toon-format is importable."""
    try:
        import toon_format
    except ImportError:
        raise TOONNotAvailable(
            "The 'toon-format' package is required for TOON serialization. "
            "Install with: pip install tinymem[toon]"
        )


def encode_payload(data: Any) -> str:
    """Serialize a Python object to TOON format.

    Args:
        data: Any JSON-serializable Python object (dicts, lists, primitives).

    Returns:
        TOON-formatted string.

    Raises:
        TOONNotAvailable: If toon-format is not installed.
    """
    _check_toon_available()
    from toon_format import encode
    return encode(data)


def decode_payload(toon_str: str) -> Any:
    """Deserialize a TOON string back to Python object.

    Args:
        toon_str: TOON-formatted string.

    Returns:
        Original Python object.

    Raises:
        TOONNotAvailable: If toon-format is not installed.
    """
    _check_toon_available()
    from toon_format import decode
    return decode(toon_str)


def entry_to_dict(entry: MemoryEntry) -> dict:
    """Convert a MemoryEntry dataclass to a JSON-friendly dict.

    Strips internal fields that aren't useful for LLM context:
    - content_hash, schema_version, consolidation_status
    
    Keeps all anchor, chain_refs, and content fields.
    """
    d = asdict(entry)
    # Remove internal/overhead fields for LLM context
    for key in ("content_hash", "schema_version", "consolidation_status"):
        d.pop(key, None)
    return d


def entries_to_toon(entries: list[MemoryEntry], *, compact: bool = True) -> str:
    """Serialize a list of MemoryEntry objects to TOON format.

    This is the primary API for LLM context injection — convert retrieval
    results into token-efficient TOON format.

    Args:
        entries: List of MemoryEntry objects (typically from recall_memory()).
        compact: If True, strip internal fields for smaller output.

    Returns:
        TOON-formatted string ready for LLM context.

    Raises:
        TOONNotAvailable: If toon-format is not installed.
    """
    if compact:
        data = [entry_to_dict(e) for e in entries]
    else:
        data = [asdict(e) for e in entries]
    
    return encode_payload(data)


def scored_entries_to_toon(
    scored_entries: list,  # list[ScoredEntry] — avoid circular import
    *,
    include_score: bool = True,
    include_source: bool = True,
) -> str:
    """Serialize ScoredEntry results to TOON format.

    Includes the score and source alongside the entry data,
    giving the LLM full context about retrieval quality.

    Args:
        scored_entries: List of ScoredEntry objects (from recall_memory()).
        include_score: Include retrieval score in output.
        include_source: Include retrieval source (anchor/chain/anchor+chain).

    Returns:
        TOON-formatted string.
    """
    data = []
    for se in scored_entries:
        entry_dict = entry_to_dict(se.entry)
        if include_score:
            entry_dict["_score"] = round(se.score, 4)
        if include_source:
            entry_dict["_source"] = se.source
        data.append(entry_dict)
    
    return encode_payload(data)


def round_trip_check(data: Any) -> bool:
    """Verify TOON round-trip is lossless for given data.

    Useful for testing and validation.

    Args:
        data: Any JSON-serializable Python object.

    Returns:
        True if encode->decode produces identical data.
    """
    toon_str = encode_payload(data)
    decoded = decode_payload(toon_str)
    return decoded == data


def estimate_token_savings(data: Any) -> dict[str, float]:
    """Estimate token savings of TOON vs JSON for given data.

    Uses character-count heuristic if tiktoken is not available.
    Uses actual token counting if tiktoken is installed.

    Args:
        data: Any JSON-serializable Python object.

    Returns:
        Dict with "json_chars", "toon_chars", "char_savings_percent" keys.
        If tiktoken available, also includes "json_tokens", "toon_tokens",
        "token_savings_percent".
    """
    json_str = json.dumps(data, indent=2)
    toon_str = encode_payload(data)
    
    result = {
        "json_chars": len(json_str),
        "toon_chars": len(toon_str),
        "char_savings_percent": round(
            (1 - len(toon_str) / len(json_str)) * 100, 1
        ) if json_str else 0.0,
    }
    
    # Try token-level measurement
    try:
        import tiktoken
        enc = tiktoken.encoding_for_model("gpt-4")
        json_tokens = len(enc.encode(json_str))
        toon_tokens = len(enc.encode(toon_str))
        result["json_tokens"] = json_tokens
        result["toon_tokens"] = toon_tokens
        result["token_savings_percent"] = round(
            (1 - toon_tokens / json_tokens) * 100, 1
        ) if json_tokens else 0.0
    except (ImportError, Exception):
        pass
    
    return result
