"""Unit tests for storage backend and schema."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest

from tinymem.schema import (
    Anchor,
    ChainLink,
    ChainRefs,
    EntryFilter,
    MemoryEntry,
    StoreMetadata,
    generate_entry_id,
    generate_link_id,
    now_iso,
)
from tinymem.schema_validator import SchemaValidationError, validate_entry, validate_link
from tinymem.backends.tinydb_backend import TinyDBBackend
from tinymem.backends.protocol import StorageBackend


# === Fixtures ===

@pytest.fixture
def temp_dir():
    """Create a temporary directory for test files."""
    with tempfile.TemporaryDirectory() as td:
        yield Path(td)


@pytest.fixture
def backend(temp_dir):
    """Create a TinyDBBackend instance with temp files."""
    entries = temp_dir / "entries.json"
    links = temp_dir / "links.json"
    metadata = temp_dir / "metadata.json"
    lock = temp_dir / "store.lock"
    
    with TinyDBBackend(entries, links, metadata, lock) as be:
        yield be


@pytest.fixture
def sample_entry():
    """Create a sample MemoryEntry for testing."""
    ts = now_iso()
    return MemoryEntry(
        id=generate_entry_id(),
        scope=["user:alice"],
        memory_class="episodic",
        consolidation_status="raw",
        content_summary="User asked about the project status",
        content_full={"type": "message", "text": "How's the project going?"},
        tags=["conversation", "status"],
        anchor=Anchor(
            topic=["project", "status"],
            domain="general",
            sentiment="neutral",
            activity="researching",
            actors=["alice"],
            temporal={"session": "morning"},
            outcome=None,
            salience=5,
            context_cues=[],
        ),
        chain_refs=ChainRefs(inbound=[], outbound=[]),
        created_at=ts,
        updated_at=ts,
        last_accessed_at=ts,
    )


@pytest.fixture
def sample_link():
    """Create a sample ChainLink for testing."""
    return ChainLink(
        link_id=generate_link_id(),
        source_id="entry-1",
        target_id="entry-2",
        directed=True,
        note="related topic",
        strength=0.8,
        created_at=now_iso(),
        created_by="manual",
    )


# === MemoryEntry tests ===

def test_generate_entry_id():
    """Test entry ID generation produces valid UUIDs."""
    id1 = generate_entry_id()
    id2 = generate_entry_id()
    
    # Should be unique
    assert id1 != id2
    # Should be valid UUID format
    assert len(id1) == 36
    assert id1.count("-") == 4


def test_generate_link_id():
    """Test link ID generation produces valid UUIDs."""
    id1 = generate_link_id()
    id2 = generate_link_id()
    
    assert id1 != id2
    assert len(id1) == 36


def test_now_iso():
    """Test timestamp generation."""
    ts = now_iso()
    
    # Should be ISO format with Z suffix
    assert ts.endswith("Z")
    assert "T" in ts


def test_memory_entry_content_hash():
    """Test content hash computation."""
    entry = MemoryEntry(
        id="test-id",
        scope=["test"],
        memory_class="episodic",
        consolidation_status="raw",
        content_summary="Test",
        content_full={"key": "value"},
        tags=[],
        anchor=Anchor(topic=[], domain="general", sentiment="neutral", activity="researching", actors=[], temporal={}, salience=5, context_cues=[]),
        chain_refs=ChainRefs(inbound=[], outbound=[]),
        created_at=now_iso(),
        updated_at=now_iso(),
        last_accessed_at=now_iso(),
    )
    
    # Hash should be non-empty
    assert entry.content_hash
    assert len(entry.content_hash) == 64  # SHA256 hex


# === Schema validation tests ===

def test_validate_entry_valid(sample_entry):
    """Test validation passes for valid entry."""
    # Should not raise
    validate_entry(sample_entry)


def test_validate_entry_invalid_scope_type():
    """Test validation fails when scope is not a list."""
    ts = now_iso()
    entry = MemoryEntry(
        id="test",
        scope="not-a-list",  # Invalid
        memory_class="episodic",
        consolidation_status="raw",
        content_summary="Test",
        content_full={},
        tags=[],
        anchor=Anchor(topic=[], domain="general", sentiment="neutral", activity="researching", actors=[], temporal={}, salience=5, context_cues=[]),
        chain_refs=ChainRefs(inbound=[], outbound=[]),
        created_at=ts,
        updated_at=ts,
        last_accessed_at=ts,
    )
    
    with pytest.raises(SchemaValidationError) as exc:
        validate_entry(entry)
    assert "scope must be a list" in str(exc.value)


def test_validate_entry_empty_scope():
    """Test validation fails when scope is empty."""
    ts = now_iso()
    entry = MemoryEntry(
        id="test",
        scope=[],  # Empty
        memory_class="episodic",
        consolidation_status="raw",
        content_summary="Test",
        content_full={},
        tags=[],
        anchor=Anchor(topic=[], domain="general", sentiment="neutral", activity="researching", actors=[], temporal={}, salience=5, context_cues=[]),
        chain_refs=ChainRefs(inbound=[], outbound=[]),
        created_at=ts,
        updated_at=ts,
        last_accessed_at=ts,
    )
    
    with pytest.raises(SchemaValidationError) as exc:
        validate_entry(entry)
    assert "scope must not be empty" in str(exc.value)


def test_validate_entry_invalid_memory_class():
    """Test validation fails for invalid memory_class."""
    ts = now_iso()
    entry = MemoryEntry(
        id="test",
        scope=["test"],
        memory_class="invalid-class",  # Invalid
        consolidation_status="raw",
        content_summary="Test",
        content_full={},
        tags=[],
        anchor=Anchor(topic=[], domain="general", sentiment="neutral", activity="researching", actors=[], temporal={}, salience=5, context_cues=[]),
        chain_refs=ChainRefs(inbound=[], outbound=[]),
        created_at=ts,
        updated_at=ts,
        last_accessed_at=ts,
    )
    
    with pytest.raises(SchemaValidationError) as exc:
        validate_entry(entry)
    assert "memory_class must be one of" in str(exc.value)


def test_validate_entry_invalid_status():
    """Test validation fails for invalid status."""
    ts = now_iso()
    entry = MemoryEntry(
        id="test",
        scope=["test"],
        memory_class="episodic",
        consolidation_status="raw",
        content_summary="Test",
        content_full={},
        tags=[],
        anchor=Anchor(topic=[], domain="general", sentiment="neutral", activity="researching", actors=[], temporal={}, salience=5, context_cues=[]),
        chain_refs=ChainRefs(inbound=[], outbound=[]),
        created_at=ts,
        updated_at=ts,
        last_accessed_at=ts,
        status="invalid",  # Invalid
    )
    
    with pytest.raises(SchemaValidationError) as exc:
        validate_entry(entry)
    assert "status must be one of" in str(exc.value)


def test_validate_entry_invalid_salience():
    """Test validation fails when salience is out of range."""
    ts = now_iso()
    entry = MemoryEntry(
        id="test",
        scope=["test"],
        memory_class="episodic",
        consolidation_status="raw",
        content_summary="Test",
        content_full={},
        tags=[],
        anchor=Anchor(topic=[], domain="general", sentiment="neutral", activity="researching", actors=[], temporal={}, salience=15, context_cues=[]),  # Invalid
        chain_refs=ChainRefs(inbound=[], outbound=[]),
        created_at=ts,
        updated_at=ts,
        last_accessed_at=ts,
    )
    
    with pytest.raises(SchemaValidationError) as exc:
        validate_entry(entry)
    assert "salience must be an integer 1-10" in str(exc.value)


def test_validate_link_valid(sample_link):
    """Test validation passes for valid link."""
    validate_link(sample_link)


def test_validate_link_invalid_strength():
    """Test validation fails when strength is out of range."""
    link = ChainLink(
        link_id="test",
        source_id="e1",
        target_id="e2",
        directed=True,
        note=None,
        strength=1.5,  # Invalid
        created_at=now_iso(),
        created_by="manual",
    )
    
    with pytest.raises(SchemaValidationError) as exc:
        validate_link(link)
    assert "strength must be in [0.0, 1.0]" in str(exc.value)


def test_validate_link_invalid_created_by():
    """Test validation fails for invalid created_by."""
    link = ChainLink(
        link_id="test",
        source_id="e1",
        target_id="e2",
        directed=True,
        note=None,
        strength=0.5,
        created_at=now_iso(),
        created_by="invalid",  # Invalid
    )
    
    with pytest.raises(SchemaValidationError) as exc:
        validate_link(link)
    assert "created_by must be one of" in str(exc.value)


# === TinyDBBackend tests ===

def test_backend_insert_get_roundtrip(backend, sample_entry):
    """Test insert and get roundtrip."""
    entry_id = backend.insert_entry(sample_entry)
    
    # Should return the ID
    assert entry_id == sample_entry.id
    
    # Should be retrievable
    retrieved = backend.get_entry(entry_id)
    assert retrieved is not None
    assert retrieved.id == sample_entry.id
    assert retrieved.content_summary == sample_entry.content_summary
    assert retrieved.scope == sample_entry.scope


def test_backend_update(backend, sample_entry):
    """Test entry update."""
    backend.insert_entry(sample_entry)
    
    # Update the entry
    backend.update_entry(sample_entry.id, {"content_summary": "Updated summary"})
    
    # Verify update
    retrieved = backend.get_entry(sample_entry.id)
    assert retrieved.content_summary == "Updated summary"


def test_backend_delete(backend, sample_entry):
    """Test entry deletion."""
    backend.insert_entry(sample_entry)
    
    # Delete
    backend.delete_entry(sample_entry.id)
    
    # Verify deleted
    retrieved = backend.get_entry(sample_entry.id)
    assert retrieved is None


def test_backend_find_by_scope(backend):
    """Test finding entries by scope."""
    # Insert entries with different scopes
    for scope in [["user:alice"], ["user:bob"], ["shared"]]:
        ts = now_iso()
        entry = MemoryEntry(
            id=generate_entry_id(),
            scope=scope,
            memory_class="episodic",
            consolidation_status="raw",
            content_summary="Test",
            content_full={},
            tags=[],
            anchor=Anchor(topic=[], domain="general", sentiment="neutral", activity="researching", actors=[], temporal={}, salience=5, context_cues=[]),
            chain_refs=ChainRefs(inbound=[], outbound=[]),
            created_at=ts,
            updated_at=ts,
            last_accessed_at=ts,
        )
        backend.insert_entry(entry)
    
    # Find by scope
    results = backend.find_entries(EntryFilter(scope=["user:alice"]))
    assert len(results) == 1
    assert results[0].scope == ["user:alice"]
    
    # Find by multiple scopes
    results = backend.find_entries(EntryFilter(scope=["user:alice", "shared"]))
    assert len(results) == 2


def test_backend_find_by_tags(backend):
    """Test finding entries by tags."""
    ts = now_iso()
    
    # Entry with tags
    entry1 = MemoryEntry(
        id=generate_entry_id(),
        scope=["test"],
        memory_class="episodic",
        consolidation_status="raw",
        content_summary="Test 1",
        content_full={},
        tags=["important", "project"],
        anchor=Anchor(topic=[], domain="general", sentiment="neutral", activity="researching", actors=[], temporal={}, salience=5, context_cues=[]),
        chain_refs=ChainRefs(inbound=[], outbound=[]),
        created_at=ts,
        updated_at=ts,
        last_accessed_at=ts,
    )
    
    entry2 = MemoryEntry(
        id=generate_entry_id(),
        scope=["test"],
        memory_class="episodic",
        consolidation_status="raw",
        content_summary="Test 2",
        content_full={},
        tags=["project"],
        anchor=Anchor(topic=[], domain="general", sentiment="neutral", activity="researching", actors=[], temporal={}, salience=5, context_cues=[]),
        chain_refs=ChainRefs(inbound=[], outbound=[]),
        created_at=ts,
        updated_at=ts,
        last_accessed_at=ts,
    )
    
    backend.insert_entry(entry1)
    backend.insert_entry(entry2)
    
    # Find with tag "important"
    results = backend.find_entries(EntryFilter(tags_any=["important"]))
    assert len(results) == 1
    assert results[0].content_summary == "Test 1"
    
    # Find with tag "project"
    results = backend.find_entries(EntryFilter(tags_any=["project"]))
    assert len(results) == 2


def test_backend_find_by_memory_class(backend):
    """Test finding entries by memory_class."""
    ts = now_iso()
    
    episodic = MemoryEntry(
        id=generate_entry_id(),
        scope=["test"],
        memory_class="episodic",
        consolidation_status="raw",
        content_summary="Episodic",
        content_full={},
        tags=[],
        anchor=Anchor(topic=[], domain="general", sentiment="neutral", activity="researching", actors=[], temporal={}, salience=5, context_cues=[]),
        chain_refs=ChainRefs(inbound=[], outbound=[]),
        created_at=ts,
        updated_at=ts,
        last_accessed_at=ts,
    )
    
    semantic = MemoryEntry(
        id=generate_entry_id(),
        scope=["test"],
        memory_class="semantic",
        consolidation_status="processed",
        content_summary="Semantic",
        content_full={},
        tags=[],
        anchor=Anchor(topic=[], domain="general", sentiment="neutral", activity="researching", actors=[], temporal={}, salience=5, context_cues=[]),
        chain_refs=ChainRefs(inbound=[], outbound=[]),
        created_at=ts,
        updated_at=ts,
        last_accessed_at=ts,
    )
    
    backend.insert_entry(episodic)
    backend.insert_entry(semantic)
    
    # Find episodic
    results = backend.find_entries(EntryFilter(memory_class="episodic"))
    assert len(results) == 1
    assert results[0].memory_class == "episodic"
    
    # Find semantic
    results = backend.find_entries(EntryFilter(memory_class="semantic"))
    assert len(results) == 1
    assert results[0].memory_class == "semantic"


def test_backend_find_by_status(backend):
    """Test finding entries by status."""
    ts = now_iso()
    
    active = MemoryEntry(
        id=generate_entry_id(),
        scope=["test"],
        memory_class="episodic",
        consolidation_status="raw",
        content_summary="Active",
        content_full={},
        tags=[],
        status="active",
        anchor=Anchor(topic=[], domain="general", sentiment="neutral", activity="researching", actors=[], temporal={}, salience=5, context_cues=[]),
        chain_refs=ChainRefs(inbound=[], outbound=[]),
        created_at=ts,
        updated_at=ts,
        last_accessed_at=ts,
    )
    
    archived = MemoryEntry(
        id=generate_entry_id(),
        scope=["test"],
        memory_class="episodic",
        consolidation_status="raw",
        content_summary="Archived",
        content_full={},
        tags=[],
        status="archived",
        anchor=Anchor(topic=[], domain="general", sentiment="neutral", activity="researching", actors=[], temporal={}, salience=5, context_cues=[]),
        chain_refs=ChainRefs(inbound=[], outbound=[]),
        created_at=ts,
        updated_at=ts,
        last_accessed_at=ts,
    )
    
    backend.insert_entry(active)
    backend.insert_entry(archived)
    
    # Find active
    results = backend.find_entries(EntryFilter(status="active"))
    assert len(results) == 1
    assert results[0].status == "active"
    
    # Find archived
    results = backend.find_entries(EntryFilter(status="archived"))
    assert len(results) == 1
    assert results[0].status == "archived"


def test_backend_iter_entries(backend, sample_entry):
    """Test iterating over entries."""
    backend.insert_entry(sample_entry)
    
    entries = list(backend.iter_entries())
    assert len(entries) == 1
    assert entries[0].id == sample_entry.id


# === Chain Link tests ===

def test_backend_insert_link(backend, sample_link):
    """Test inserting a chain link."""
    link_id = backend.insert_link(sample_link)
    
    assert link_id == sample_link.link_id
    
    # Find by source
    links = backend.find_links(source_id="entry-1")
    assert len(links) == 1
    assert links[0].target_id == "entry-2"


def test_backend_find_links_by_target(backend, sample_link):
    """Test finding links by target ID."""
    backend.insert_link(sample_link)
    
    links = backend.find_links(target_id="entry-2")
    assert len(links) == 1
    assert links[0].source_id == "entry-1"


def test_backend_delete_link(backend, sample_link):
    """Test deleting a chain link."""
    backend.insert_link(sample_link)
    
    backend.delete_link(sample_link.link_id)
    
    links = backend.find_links(source_id="entry-1")
    assert len(links) == 0


def test_backend_iter_links(backend, sample_link):
    """Test iterating over links."""
    backend.insert_link(sample_link)
    
    links = list(backend.iter_links())
    assert len(links) == 1
    assert links[0].link_id == sample_link.link_id


# === Metadata tests ===

def test_backend_get_put_metadata(backend):
    """Test getting and setting metadata."""
    # Initial metadata
    meta = backend.get_metadata()
    assert meta.write_counter == 0
    assert meta.vocabulary_version == 1
    
    # Update metadata
    new_meta = StoreMetadata(
        write_counter=5,
        last_consolidation_at=now_iso(),
        vocabulary_version=2,
    )
    backend.put_metadata(new_meta)
    
    # Verify
    retrieved = backend.get_metadata()
    assert retrieved.write_counter == 5
    assert retrieved.vocabulary_version == 2


# === Access count batching tests ===

def test_backend_bump_access(backend, sample_entry):
    """Test access count bumping and flushing."""
    backend.insert_entry(sample_entry)
    
    # Bump access multiple times
    backend.bump_access(sample_entry.id)
    backend.bump_access(sample_entry.id)
    backend.bump_access(sample_entry.id)
    
    # Access count should still be 0 before flush
    entry = backend.get_entry(sample_entry.id)
    assert entry.access_count == 0
    
    # Flush bumps
    backend.flush_access_bumps()
    
    # Now access count should be 3
    entry = backend.get_entry(sample_entry.id)
    assert entry.access_count == 3


# === Dedup tests ===

def test_backend_dedup(backend):
    """Test content hash deduplication."""
    ts = now_iso()
    entry = MemoryEntry(
        id="",
        scope=["test"],
        memory_class="episodic",
        consolidation_status="raw",
        content_summary="Same content",
        content_full={"key": "value"},
        tags=[],
        anchor=Anchor(topic=[], domain="general", sentiment="neutral", activity="researching", actors=[], temporal={}, salience=5, context_cues=[]),
        chain_refs=ChainRefs(inbound=[], outbound=[]),
        created_at=ts,
        updated_at=ts,
        last_accessed_at=ts,
    )
    
    # Insert twice with same content
    id1 = backend.insert_entry(entry)
    id2 = backend.insert_entry(entry)
    
    # Should return the same ID
    assert id1 == id2
    
    # Should have only one entry
    entries = list(backend.iter_entries())
    assert len(entries) == 1


# === Context manager tests ===

def test_backend_context_manager(temp_dir):
    """Test context manager acquires/releases lock."""
    entries = temp_dir / "entries.json"
    links = temp_dir / "links.json"
    metadata = temp_dir / "metadata.json"
    lock = temp_dir / "store.lock"
    
    # Should be able to enter context
    with TinyDBBackend(entries, links, metadata, lock) as backend:
        # Insert something to verify it's working
        ts = now_iso()
        entry = MemoryEntry(
            id=generate_entry_id(),
            scope=["test"],
            memory_class="episodic",
            consolidation_status="raw",
            content_summary="Test",
            content_full={},
            tags=[],
            anchor=Anchor(topic=[], domain="general", sentiment="neutral", activity="researching", actors=[], temporal={}, salience=5, context_cues=[]),
            chain_refs=ChainRefs(inbound=[], outbound=[]),
            created_at=ts,
            updated_at=ts,
            last_accessed_at=ts,
        )
        backend.insert_entry(entry)
    
    # After exit, should be able to re-enter
    with TinyDBBackend(entries, links, metadata, lock) as backend:
        entries = list(backend.iter_entries())
        assert len(entries) == 1


# === Protocol compliance test ===

def test_backend_conforms_to_protocol(backend):
    """Test that TinyDBBackend conforms to StorageBackend protocol."""
    # Verify all required methods exist
    assert hasattr(backend, "insert_entry")
    assert hasattr(backend, "get_entry")
    assert hasattr(backend, "update_entry")
    assert hasattr(backend, "delete_entry")
    assert hasattr(backend, "find_entries")
    assert hasattr(backend, "iter_entries")
    assert hasattr(backend, "insert_link")
    assert hasattr(backend, "find_links")
    assert hasattr(backend, "delete_link")
    assert hasattr(backend, "iter_links")
    assert hasattr(backend, "get_metadata")
    assert hasattr(backend, "put_metadata")
    assert hasattr(backend, "bump_access")
    assert hasattr(backend, "flush_access_bumps")
    assert hasattr(backend, "__enter__")
    assert hasattr(backend, "__exit__")
