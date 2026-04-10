from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterator

import filelock
from tinydb import TinyDB, Query
from tinydb.table import Table

from tinymem.schema import (
    MEMORY_CLASSES,
    STATUSES,
    ChainLink,
    EntryFilter,
    MemoryEntry,
    StoreMetadata,
    now_iso,
)
from tinymem.schema_validator import SchemaValidationError, validate_entry, validate_link


# Default deduplication time window (5 minutes)
DEFAULT_DEDUP_WINDOW_SECONDS = 300


class TinyDBBackend:
    """TinyDB-backed storage implementation for TinyMem.
    
    Uses three TinyDB tables: entries, links, and metadata.
    File-level locking via filelock ensures exclusive write access.
    No TinyDB objects leak across the protocol boundary.
    """

    def __init__(
        self,
        entries_path: Path | str,
        links_path: Path | str,
        metadata_path: Path | str,
        lock_path: Path | str,
        dedup_window_seconds: int = DEFAULT_DEDUP_WINDOW_SECONDS,
    ) -> None:
        self.entries_path = Path(entries_path)
        self.links_path = Path(links_path)
        self.metadata_path = Path(metadata_path)
        self.lock_path = Path(lock_path)
        self.dedup_window_seconds = dedup_window_seconds
        
        # Initialize TinyDB
        self._db = TinyDB(str(self.entries_path.parent / ".tinymem.db"))
        self._entries_table: Table = self._db.table("entries")
        self._links_table: Table = self._db.table("links")
        self._metadata_table: Table = self._db.table("metadata")
        
        # Access count buffering
        self._access_bumps: dict[str, int] = {}
        
        # Lock for concurrency
        self._lock = filelock.FileLock(str(self.lock_path))
        self._lock_held = False

    def _ensure_initialized(self) -> None:
        """Ensure metadata is initialized."""
        if self._metadata_table.all():
            return
        
        # Initialize default metadata
        metadata = {
            "write_counter": 0,
            "last_consolidation_at": None,
            "vocabulary_version": 1,
        }
        self._metadata_table.insert(metadata)

    def __enter__(self) -> TinyDBBackend:
        """Acquire exclusive lock on context entry."""
        self._lock.acquire(timeout=15)
        self._lock_held = True
        self._ensure_initialized()
        return self

    def __exit__(self, *a: object) -> None:
        """Release lock and flush pending operations."""
        # Flush any pending access count bumps
        self.flush_access_bumps()
        
        if self._lock_held:
            self._lock.release()
            self._lock_held = False

    # --- Entry helpers ---

    def _entry_to_doc(self, entry: MemoryEntry) -> dict:
        """Convert MemoryEntry dataclass to dict for TinyDB storage."""
        doc = asdict(entry)
        # Remove default values that are None for cleaner storage
        doc = {k: v for k, v in doc.items() if v is not None or k in ("anchor", "chain_refs")}
        return doc

    def _doc_to_entry(self, doc: dict) -> MemoryEntry:
        """Convert TinyDB document to MemoryEntry dataclass."""
        # Handle missing fields with defaults
        kwargs = dict(doc)
        kwargs.setdefault("access_count", 0)
        kwargs.setdefault("schema_version", 1)
        kwargs.setdefault("status", "active")
        kwargs.setdefault("source_entry_ids", [])
        kwargs.setdefault("content_hash", "")
        return MemoryEntry(**kwargs)

    def _compute_content_hash(self, entry: MemoryEntry) -> str:
        """Compute content hash for deduplication."""
        normalized_scope = ",".join(sorted(entry.scope))
        content_str = str(sorted(entry.content_full.items()))
        combined = f"{entry.content_summary}|{content_str}|{normalized_scope}"
        return hashlib.sha256(combined.encode()).hexdigest()

    def _check_dedup(
        self,
        content_hash: str,
        scope: list[str],
    ) -> str | None:
        """Check for duplicate entry within time window.
        
        Returns entry_id if duplicate found, None otherwise.
        """
        if not content_hash:
            return None
        
        now = datetime.now(timezone.utc)
        cutoff = now - timedelta(seconds=self.dedup_window_seconds)
        cutoff_iso = cutoff.isoformat()
        
        # Query for entries with same content_hash and scope within time window
        q = Query()
        results = self._entries_table.search(
            (q.content_hash == content_hash)
            & (q.scope.test(lambda v: set(v) == set(scope)))
            & (q.created_at >= cutoff_iso)
        )
        
        if results:
            return results[0]["id"]
        return None

    # --- Entry operations ---

    def insert_entry(self, entry: MemoryEntry) -> str:
        """Insert a new memory entry.
        
        Returns the entry_id. On duplicate content_hash, returns existing id.
        """
        # Validate entry
        validate_entry(entry)
        
        # Ensure content_hash is computed
        if not entry.content_hash:
            entry.content_hash = self._compute_content_hash(entry)
        
        # Check for duplicates
        existing_id = self._check_dedup(entry.content_hash, entry.scope)
        if existing_id:
            return existing_id
        
        # Generate ID if not provided
        if not entry.id:
            from tinymem.schema import generate_entry_id
            entry.id = generate_entry_id()
        
        # Set timestamps
        ts = now_iso()
        if not entry.created_at:
            entry.created_at = ts
        if not entry.updated_at:
            entry.updated_at = ts
        if not entry.last_accessed_at:
            entry.last_accessed_at = ts
        
        # Store
        doc = self._entry_to_doc(entry)
        self._entries_table.insert(doc)
        
        # Increment write counter
        self._increment_write_counter()
        
        return entry.id

    def get_entry(self, entry_id: str) -> MemoryEntry | None:
        """Retrieve a memory entry by ID."""
        q = Query()
        results = self._entries_table.search(q.id == entry_id)
        
        if results:
            return self._doc_to_entry(results[0])
        return None

    def update_entry(self, entry_id: str, patch: dict) -> None:
        """Update an existing entry with a partial patch."""
        q = Query()
        results = self._entries_table.search(q.id == entry_id)
        
        if not results:
            raise KeyError(f"Entry {entry_id} not found")
        
        # Add updated_at timestamp
        patch["updated_at"] = now_iso()
        
        self._entries_table.update(patch, q.id == entry_id)

    def delete_entry(self, entry_id: str) -> None:
        """Delete an entry by ID."""
        q = Query()
        self._entries_table.remove(q.id == entry_id)

    def find_entries(self, filter: EntryFilter) -> list[MemoryEntry]:
        """Find entries matching the given filter criteria."""
        q = Query()
        conditions = []
        
        if filter.scope:
            conditions.append(q.scope.test(lambda v: bool(set(v) & set(filter.scope))))
        
        if filter.tags_any:
            conditions.append(q.tags.test(lambda v: bool(set(v) & set(filter.tags_any))))
        
        if filter.memory_class:
            conditions.append(q.memory_class == filter.memory_class)
        
        if filter.status:
            conditions.append(q.status == filter.status)
        
        if filter.memory_ids:
            conditions.append(q.id.test(lambda v: v in filter.memory_ids))
        
        if conditions:
            combined = conditions[0]
            for c in conditions[1:]:
                combined = combined & c
            results = self._entries_table.search(combined)
        else:
            results = self._entries_table.all()
        
        return [self._doc_to_entry(doc) for doc in results]

    def iter_entries(self) -> Iterator[MemoryEntry]:
        """Iterate over all entries."""
        for doc in self._entries_table.all():
            yield self._doc_to_entry(doc)

    # --- Link operations ---

    def _link_to_doc(self, link: ChainLink) -> dict:
        """Convert ChainLink dataclass to dict for TinyDB storage."""
        return asdict(link)

    def _doc_to_link(self, doc: dict) -> ChainLink:
        """Convert TinyDB document to ChainLink dataclass."""
        return ChainLink(**doc)

    def insert_link(self, link: ChainLink) -> str:
        """Insert a new chain link."""
        validate_link(link)
        
        if not link.link_id:
            from tinymem.schema import generate_link_id
            link.link_id = generate_link_id()
        
        if not link.created_at:
            link.created_at = now_iso()
        
        doc = self._link_to_doc(link)
        self._links_table.insert(doc)

        return link.link_id

    def find_links(
        self,
        *,
        source_id: str | None = None,
        target_id: str | None = None,
    ) -> list[ChainLink]:
        """Find chain links by source or target ID."""
        q = Query()
        
        if source_id and target_id:
            results = self._links_table.search(
                (q.source_id == source_id) & (q.target_id == target_id)
            )
        elif source_id:
            results = self._links_table.search(q.source_id == source_id)
        elif target_id:
            results = self._links_table.search(q.target_id == target_id)
        else:
            results = []
        
        return [self._doc_to_link(doc) for doc in results]

    def update_link(self, link_id: str, patch: dict) -> None:
        """Update an existing chain link with a partial patch."""
        q = Query()
        results = self._links_table.search(q.link_id == link_id)
        if not results:
            raise KeyError(f"Link {link_id} not found")
        self._links_table.update(patch, q.link_id == link_id)

    def delete_link(self, link_id: str) -> None:
        """Delete a chain link by ID."""
        q = Query()
        self._links_table.remove(q.link_id == link_id)

    def iter_links(self) -> Iterator[ChainLink]:
        """Iterate over all chain links."""
        for doc in self._links_table.all():
            yield self._doc_to_link(doc)

    # --- Metadata operations ---

    def get_metadata(self) -> StoreMetadata:
        """Get the store metadata."""
        all_meta = self._metadata_table.all()
        if not all_meta:
            return StoreMetadata(
                write_counter=0,
                last_consolidation_at=None,
                vocabulary_version=1,
            )
        
        meta = all_meta[0]
        return StoreMetadata(
            write_counter=meta.get("write_counter", 0),
            last_consolidation_at=meta.get("last_consolidation_at"),
            vocabulary_version=meta.get("vocabulary_version", 1),
        )

    def put_metadata(self, metadata: StoreMetadata) -> None:
        """Update the store metadata."""
        # Clear existing and insert new
        self._metadata_table.truncate()
        self._metadata_table.insert(asdict(metadata))

    # --- Access count batching ---

    def bump_access(self, entry_id: str) -> None:
        """Buffer an access count increment."""
        self._access_bumps[entry_id] = self._access_bumps.get(entry_id, 0) + 1

    def flush_access_bumps(self) -> None:
        """Write all buffered access count increments to storage."""
        if not self._access_bumps:
            return
        
        q = Query()
        for entry_id, count in self._access_bumps.items():
            results = self._entries_table.search(q.id == entry_id)
            if results:
                current_count = results[0].get("access_count", 0)
                self._entries_table.update(
                    {"access_count": current_count + count, "last_accessed_at": now_iso()},
                    q.id == entry_id
                )
        
        self._access_bumps.clear()

    # --- Internal ---

    def _increment_write_counter(self) -> None:
        """Increment the write counter in metadata."""
        meta = self.get_metadata()
        meta.write_counter += 1
        self.put_metadata(meta)
