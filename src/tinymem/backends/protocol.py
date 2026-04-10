from __future__ import annotations

from typing import Protocol, Iterator

from tinymem.schema import MemoryEntry, ChainLink, StoreMetadata, EntryFilter


class StorageBackend(Protocol):
    """Protocol defining the storage backend interface for TinyMem.
    
    All implementations must provide these methods. No TinyDB objects
    should leak across this protocol boundary — all returns are plain
    dataclasses/dicts.
    """

    # Entry operations
    def insert_entry(self, entry: MemoryEntry) -> str:
        """Insert a new memory entry.
        
        Returns the entry_id. On duplicate content_hash within same scope
        and time window (5 min default), returns existing entry's id instead.
        """
        ...

    def get_entry(self, entry_id: str) -> MemoryEntry | None:
        """Retrieve a memory entry by ID, or None if not found."""
        ...

    def update_entry(self, entry_id: str, patch: dict) -> None:
        """Update an existing entry with a partial patch."""
        ...

    def delete_entry(self, entry_id: str) -> None:
        """Delete an entry by ID."""
        ...

    def find_entries(self, filter: EntryFilter) -> list[MemoryEntry]:
        """Find entries matching the given filter criteria."""
        ...

    def iter_entries(self) -> Iterator[MemoryEntry]:
        """Iterate over all entries in the store."""
        ...

    # Chain link operations
    def insert_link(self, link: ChainLink) -> str:
        """Insert a new chain link.
        
        Returns the link_id.
        """
        ...

    def find_links(
        self,
        *,
        source_id: str | None = None,
        target_id: str | None = None,
    ) -> list[ChainLink]:
        """Find chain links by source or target ID."""
        ...

    def update_link(self, link_id: str, patch: dict) -> None:
        """Update an existing chain link with a partial patch."""
        ...

    def delete_link(self, link_id: str) -> None:
        """Delete a chain link by ID."""
        ...

    def iter_links(self) -> Iterator[ChainLink]:
        """Iterate over all chain links in the store."""
        ...

    # Metadata operations
    def get_metadata(self) -> StoreMetadata:
        """Get the store metadata."""
        ...

    def put_metadata(self, metadata: StoreMetadata) -> None:
        """Update the store metadata."""
        ...

    # Access count batching (D2)
    def bump_access(self, entry_id: str) -> None:
        """Buffer an access count increment."""
        ...

    def flush_access_bumps(self) -> None:
        """Write all buffered access count increments to storage."""
        ...

    # Lifecycle
    def __enter__(self) -> StorageBackend:
        """Enter context manager, acquiring lock."""
        ...

    def __exit__(self, *a: object) -> None:
        """Exit context manager, releasing lock."""
        ...
