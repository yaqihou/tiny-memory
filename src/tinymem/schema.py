from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import TypedDict, Iterator

# Memory entry field types
MEMORY_CLASSES = frozenset({"episodic", "semantic", "procedural", "working"})
CONSOLIDATION_STATUSES = frozenset({"raw", "processed", "consolidating"})
STATUSES = frozenset({"active", "archived", "consolidating"})


class Anchor(TypedDict, total=False):
    """Anchor descriptor for multi-dimensional retrieval scoring."""
    topic: list[str]
    domain: str
    sentiment: str
    activity: str
    actors: list[str]
    temporal: dict
    outcome: str | None
    salience: int
    context_cues: list[dict]


class ChainRefs(TypedDict):
    """Inbound and outbound chain references."""
    inbound: list[str]
    outbound: list[str]


@dataclass
class MemoryEntry:
    """A single memory entry stored in TinyMem."""
    id: str
    scope: list[str]
    memory_class: str
    consolidation_status: str
    content_summary: str
    content_full: dict
    tags: list[str]
    anchor: Anchor
    chain_refs: ChainRefs
    created_at: str
    updated_at: str
    last_accessed_at: str
    access_count: int = 0
    schema_version: int = 1
    status: str = "active"
    source_entry_ids: list[str] = field(default_factory=list)
    content_hash: str = ""

    def __post_init__(self) -> None:
        if not self.content_hash:
            self.content_hash = self._compute_hash()

    def _compute_hash(self) -> str:
        """Compute content hash for deduplication."""
        # Normalize: sort scope, serialize content_full consistently
        normalized_scope = ",".join(sorted(self.scope))
        content_str = str(sorted(self.content_full.items()))
        combined = f"{self.content_summary}|{content_str}|{normalized_scope}"
        return hashlib.sha256(combined.encode()).hexdigest()


@dataclass
class ChainLink:
    """Explicit link between two memory entries."""
    link_id: str
    source_id: str
    target_id: str
    directed: bool
    note: str | None
    strength: float
    created_at: str
    created_by: str


@dataclass
class StoreMetadata:
    """Metadata about the memory store."""
    write_counter: int
    last_consolidation_at: str | None
    vocabulary_version: int


@dataclass
class EntryFilter:
    """Filter criteria for querying memory entries."""
    scope: list[str] | None = None
    tags_any: list[str] | None = None
    memory_class: str | None = None
    status: str | None = None
    memory_ids: list[str] | None = None


def generate_entry_id() -> str:
    """Generate a new unique entry ID."""
    return str(uuid.uuid4())


def generate_link_id() -> str:
    """Generate a new unique link ID."""
    return str(uuid.uuid4())


def now_iso() -> str:
    """Return current UTC time as ISO 8601 string."""
    # Use timezone-aware datetime and replace +00:00 with Z for compatibility
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
