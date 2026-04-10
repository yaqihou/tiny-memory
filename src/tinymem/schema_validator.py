from __future__ import annotations

from tinymem.schema import MemoryEntry, ChainLink, MEMORY_CLASSES, STATUSES


class SchemaValidationError(Exception):
    """Raised when an entry or link fails schema validation."""
    
    def __init__(self, message: str, field: str | None = None) -> None:
        self.field = field
        super().__init__(message)


def validate_entry(entry: MemoryEntry) -> None:
    """Validate a MemoryEntry against schema rules.
    
    Raises SchemaValidationError on invalid input.
    """
    # Validate scope: must be non-empty list of strings
    if not isinstance(entry.scope, list):
        raise SchemaValidationError(
            f"scope must be a list, got {type(entry.scope).__name__}",
            field="scope"
        )
    if not entry.scope:
        raise SchemaValidationError(
            "scope must not be empty",
            field="scope"
        )
    if not all(isinstance(s, str) for s in entry.scope):
        raise SchemaValidationError(
            "scope must contain only strings",
            field="scope"
        )
    
    # Validate memory_class
    if entry.memory_class not in MEMORY_CLASSES:
        raise SchemaValidationError(
            f"memory_class must be one of {sorted(MEMORY_CLASSES)}, got '{entry.memory_class}'",
            field="memory_class"
        )
    
    # Validate consolidation_status
    if entry.consolidation_status not in {"raw", "processed", "consolidating"}:
        raise SchemaValidationError(
            f"consolidation_status must be one of raw/processed/consolidating, got '{entry.consolidation_status}'",
            field="consolidation_status"
        )
    
    # Validate status
    if entry.status not in STATUSES:
        raise SchemaValidationError(
            f"status must be one of {sorted(STATUSES)}, got '{entry.status}'",
            field="status"
        )
    
    # Validate schema_version
    if entry.schema_version < 1:
        raise SchemaValidationError(
            f"schema_version must be >= 1, got {entry.schema_version}",
            field="schema_version"
        )
    
    # Validate access_count
    if entry.access_count < 0:
        raise SchemaValidationError(
            f"access_count must be >= 0, got {entry.access_count}",
            field="access_count"
        )
    
    # Validate anchor fields
    _validate_anchor(entry.anchor)
    
    # Validate chain_refs structure
    if "inbound" not in entry.chain_refs or "outbound" not in entry.chain_refs:
        raise SchemaValidationError(
            "chain_refs must contain 'inbound' and 'outbound' keys",
            field="chain_refs"
        )
    if not isinstance(entry.chain_refs["inbound"], list):
        raise SchemaValidationError(
            "chain_refs.inbound must be a list",
            field="chain_refs"
        )
    if not isinstance(entry.chain_refs["outbound"], list):
        raise SchemaValidationError(
            "chain_refs.outbound must be a list",
            field="chain_refs"
        )
    
    # Validate source_entry_ids
    if not isinstance(entry.source_entry_ids, list):
        raise SchemaValidationError(
            "source_entry_ids must be a list",
            field="source_entry_ids"
        )


def _validate_anchor(anchor: dict) -> None:
    """Validate anchor structure."""
    # salience must be in range 1-10 if present
    if "salience" in anchor:
        salience = anchor["salience"]
        if not isinstance(salience, int) or salience < 1 or salience > 10:
            raise SchemaValidationError(
                f"anchor.salience must be an integer 1-10, got {salience}",
                field="anchor.salience"
            )
    
    # topic must be list if present
    if "topic" in anchor:
        if not isinstance(anchor["topic"], list):
            raise SchemaValidationError(
                "anchor.topic must be a list",
                field="anchor.topic"
            )
    
    # actors must be list if present
    if "actors" in anchor:
        if not isinstance(anchor["actors"], list):
            raise SchemaValidationError(
                "anchor.actors must be a list",
                field="anchor.actors"
            )
    
    # context_cues must be list if present
    if "context_cues" in anchor:
        if not isinstance(anchor["context_cues"], list):
            raise SchemaValidationError(
                "anchor.context_cues must be a list",
                field="anchor.context_cues"
            )


def validate_link(link: ChainLink) -> None:
    """Validate a ChainLink against schema rules.
    
    Raises SchemaValidationError on invalid input.
    """
    # Validate strength in [0.0, 1.0]
    if not isinstance(link.strength, (int, float)):
        raise SchemaValidationError(
            f"link.strength must be a number, got {type(link.strength).__name__}",
            field="strength"
        )
    if link.strength < 0.0 or link.strength > 1.0:
        raise SchemaValidationError(
            f"link.strength must be in [0.0, 1.0], got {link.strength}",
            field="strength"
        )
    
    # Validate directed is bool
    if not isinstance(link.directed, bool):
        raise SchemaValidationError(
            f"link.directed must be a bool, got {type(link.directed).__name__}",
            field="directed"
        )
    
    # Validate created_by is recognized
    if link.created_by not in {"auto", "consolidation", "co-retrieval", "manual"}:
        raise SchemaValidationError(
            f"link.created_by must be one of auto/consolidation/co-retrieval/manual, got '{link.created_by}'",
            field="created_by"
        )
