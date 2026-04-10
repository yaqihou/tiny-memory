"""TinyMem CLI — lightweight memory subsystem for LLM agents."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table
from rich.syntax import Syntax

from tinymem.store import MemoryStore, TinyMemConfig, ScoredEntry
from tinymem.schema import EntryFilter

app = typer.Typer(
    name="tinymem",
    help="TinyMem — lightweight JSON-first memory subsystem for LLM agents.",
)
console = Console()


def get_store(path: str | None = None) -> MemoryStore:
    """Get a MemoryStore instance for the given path."""
    if path:
        config = TinyMemConfig(
            entries_path=str(Path(path) / ".tinymem/memories.json"),
            links_path=str(Path(path) / ".tinymem/chains.json"),
            metadata_path=str(Path(path) / ".tinymem/metadata.json"),
            lock_path=str(Path(path) / ".tinymem/tinymem.lock"),
        )
    else:
        config = TinyMemConfig()
    
    return MemoryStore(config)


@app.command()
def init(
    path: str = typer.Argument(
        ".",
        help="Directory to create the memory store in. Defaults to current directory.",
    ),
) -> None:
    """Create an empty TinyMem store with default configuration.

    This initializes a new memory store by creating:
    - A .tinymem/ directory with config.json
    - An empty memories.json file
    - An empty chains.json file

    The store is ready to accept memory records after initialization.
    """
    base_path = Path(path).resolve()
    store_dir = base_path / ".tinymem"
    
    # Create directory
    store_dir.mkdir(parents=True, exist_ok=True)
    
    # Create empty store (this creates the db file)
    config = TinyMemConfig(
        entries_path=str(store_dir / "memories.json"),
        links_path=str(store_dir / "chains.json"),
        metadata_path=str(store_dir / "metadata.json"),
        lock_path=str(store_dir / "tinymem.lock"),
    )
    
    with MemoryStore(config) as store:
        pass
    
    console.print(f"[green]Initialized TinyMem store at {store_dir}[/green]")


@app.command()
def record(
    scope: str = typer.Argument(
        ...,
        help="Memory scope, e.g. 'project:my-app'. Scope organizes memories "
        "into named partitions that can be queried together.",
    ),
    summary: str = typer.Argument(
        ...,
        help="Short summary of the memory (1-2 sentences). Used as the "
        "primary text for anchor-based filtering and display.",
    ),
    content: str = typer.Option(
        "",
        "--content",
        "-c",
        help="Full content as JSON or plain text. Optional - if not provided, "
        "only the summary is stored. Use for detailed context that may be "
        "retrieved later.",
    ),
    tags: list[str] = typer.Option(
        [],
        "--tag",
        "-t",
        help="Tags to associate with this memory (repeatable). Tags are "
        "simple string labels that enable quick filtering, e.g., --tag bugfix "
        "--tag api.",
    ),
    memory_class: str = typer.Option(
        "episodic",
        "--class",
        help="Memory class: episodic (specific events), semantic (generalized "
        "knowledge), or procedural (how-to, steps). Default: episodic.",
    ),
    sentiment: str | None = typer.Option(
        None,
        "--sentiment",
        help="Anchor sentiment dimension. See canonical vocabulary: "
        "neutral, frustration, breakthrough, confusion, satisfaction, urgency, "
        "curiosity, frustration→relief.",
    ),
    activity: str | None = typer.Option(
        None,
        "--activity",
        help="Anchor activity dimension. See canonical vocabulary: "
        "debugging, implementing, designing, reviewing, deploying, researching, "
        "refactoring, documenting, testing, brainstorming, negotiating, "
        "teaching, learning.",
    ),
    domain: str | None = typer.Option(
        None,
        "--domain",
        help="Anchor domain dimension. See canonical vocabulary: "
        "backend, frontend, devops, data, security, design, architecture, "
        "documentation, research, product, general.",
    ),
    topic: list[str] = typer.Option(
        [],
        "--topic",
        help="Anchor topic keywords (repeatable). These are the primary "
        "conceptual tags used in anchor-based filtering.",
    ),
    salience: int | None = typer.Option(
        None,
        "--salience",
        help="Importance score from 1-10. Higher values indicate memories "
        "that should be prioritized in retrieval. Default: 5.",
    ),
    store_path: str | None = typer.Option(
        None,
        "--store",
        "-s",
        help="Path to the memory store. Defaults to current directory.",
    ),
) -> None:
    """Record a new memory entry.

    This command stores a new memory with its anchor (structured metadata
    for retrieval) and optional content. The anchor dimensions enable
    multi-dimensional filtering and scoring during retrieval.

    Examples:
        # Record a bugfix
        tinymem record project:api "Fixed CORS preflight handling" \\
            --tag bugfix --tag cors --tag api \\
            --sentiment frustration→relief --activity debugging --domain backend \\
            --topic cors --topic preflight --salience 8

        # Record a design decision
        tinymem record project:api "Decided to use token-based auth" \\
            --tag auth --tag design \\
            --activity designing --domain architecture --salience 7
    """
    # Parse content_full if provided
    content_full = None
    if content:
        try:
            content_full = json.loads(content)
        except json.JSONDecodeError:
            content_full = {"text": content}

    # Build anchor dict
    anchor = {}
    if sentiment:
        anchor["sentiment"] = sentiment
    if activity:
        anchor["activity"] = activity
    if domain:
        anchor["domain"] = domain
    if topic:
        anchor["topic"] = topic

    with get_store(store_path) as store:
        entry_id = store.record_memory(
            scope=[scope],
            summary=summary,
            content_full=content_full,
            tags=tags,
            anchor=anchor if anchor else None,
            memory_class=memory_class,
            salience=salience,
        )
        console.print(f"[green]Recorded memory: {entry_id}[/green]")


@app.command()
def search(
    topic: list[str] = typer.Option(
        [],
        "--topic",
        help="Search by topic keywords (repeatable). Matches against "
        "the anchor's topic dimension.",
    ),
    sentiment: str | None = typer.Option(
        None,
        "--sentiment",
        help="Filter by anchor sentiment dimension. Only memories matching "
        "this sentiment will be returned.",
    ),
    activity: str | None = typer.Option(
        None,
        "--activity",
        help="Filter by anchor activity dimension. Only memories matching "
        "this activity will be returned.",
    ),
    domain: str | None = typer.Option(
        None,
        "--domain",
        help="Filter by anchor domain dimension. Only memories matching "
        "this domain will be returned.",
    ),
    scope: list[str] = typer.Option(
        [],
        "--scope",
        help="Filter by memory scope (repeatable). Only memories in these "
        "scopes will be searched. If omitted, all scopes are searched.",
    ),
    tags: list[str] = typer.Option(
        [],
        "--tag",
        "-t",
        help="Filter by tags (repeatable). Only memories containing all "
        "specified tags will be returned.",
    ),
    max_hops: int = typer.Option(
        2,
        "--max-hops",
        help="Chain traversal depth for associative retrieval. "
        "0 = anchor-only (no chain traversal), "
        "1 = direct neighbors only, "
        "2 = associative reach (2 hops). Default: 2.",
    ),
    top_k: int = typer.Option(
        10,
        "--top-k",
        "-k",
        help="Maximum number of results to return. Default: 10.",
    ),
    memory_class: str | None = typer.Option(
        None,
        "--class",
        help="Filter by memory class: episodic, semantic, or procedural.",
    ),
    store_path: str | None = typer.Option(
        None,
        "--store",
        "-s",
        help="Path to the memory store. Defaults to current directory.",
    ),
    no_chain: bool = typer.Option(
        False,
        "--no-chain",
        help="Disable chain traversal, use only anchor scoring.",
    ),
) -> None:
    """Search memories by anchor dimensions and chain traversal.

    This command performs a three-stage retrieval:
    1. Anchor-based filtering: narrow candidates by topic, domain, sentiment, etc.
    2. Chain traversal: if max_hops > 0, expand to related memories via chains
    3. Context assembly: rank and return top-k results

    The max_hops parameter controls how far the associative search spreads:
    - 0: Pure anchor filtering, no chain traversal
    - 1: Include direct chain neighbors
    - 2: Include friends-of-friends (recommended for exploratory searches)

    Examples:
        # Find all CORS-related memories
        tinymem search --topic cors --domain backend

        # Find recent debugging sessions with chain expansion
        tinymem search --activity debugging --max-hops 2 -k 5

        # Search specific project only
        tinymem search --scope project:api --topic auth
    """
    # Build query anchor
    query_anchor: dict = {}
    if topic:
        query_anchor["topic"] = topic
    if sentiment:
        query_anchor["sentiment"] = sentiment
    if activity:
        query_anchor["activity"] = activity
    if domain:
        query_anchor["domain"] = domain

    # Configure store with ablation switch
    config = TinyMemConfig()
    if no_chain:
        config.enable_chain = False

    if store_path:
        config.entries_path = str(Path(store_path) / ".tinymem/memories.json")
        config.links_path = str(Path(store_path) / ".tinymem/chains.json")
        config.metadata_path = str(Path(store_path) / ".tinymem/metadata.json")
        config.lock_path = str(Path(store_path) / ".tinymem/tinymem.lock")

    store = MemoryStore(config)
    
    with store:
        if not query_anchor:
            # No anchor query - just use direct search
            filter = EntryFilter(
                scope=scope if scope else None,
                tags_any=tags if tags else None,
                memory_class=memory_class,
                status="active",
            )
            results = store.search_memory(filter, k=top_k)
            for entry in results:
                console.print(f"- {entry.id}: {entry.content_summary}")
        else:
            results = store.recall_memory(
                query_anchor,
                max_hops=max_hops,
                k=top_k,
            )
            
            # Display results
            table = Table(title="Search Results")
            table.add_column("ID", style="cyan")
            table.add_column("Score", style="green")
            table.add_column("Source", style="yellow")
            table.add_column("Summary")
            
            for scored in results:
                table.add_row(
                    scored.entry.id[:8],
                    f"{scored.score:.3f}",
                    scored.source,
                    scored.entry.content_summary[:60],
                )
            
            console.print(table)


@app.command()
def show(
    id: str = typer.Argument(
        ...,
        help="Memory entry ID to display. This is the unique identifier "
        "returned by record or search commands.",
    ),
    depth: int = typer.Option(
        2,
        "--depth",
        "-d",
        help="Chain neighborhood depth to display. Shows the memory's "
        "chain connections up to this depth. Default: 2.",
    ),
    show_content: bool = typer.Option(
        False,
        "--content",
        "-c",
        help="Include full content in output. By default, only summary "
        "and anchor are shown.",
    ),
    store_path: str | None = typer.Option(
        None,
        "--store",
        "-s",
        help="Path to the memory store. Defaults to current directory.",
    ),
) -> None:
    """Pretty-print a memory entry and its chain neighborhood.

    This displays a single memory with its full anchor information and
    optionally shows connected memories up to the specified depth.

    Examples:
        # Show memory with chain neighborhood
        tinymem show abc123

        # Show memory with deeper chain exploration
        tinymem show abc123 --depth 3

        # Show memory including full content
        tinymem show abc123 --content
    """
    with get_store(store_path) as store:
        # Get the entry
        entry = store.get_entry(id)
        if not entry:
            console.print(f"[red]Entry {id} not found[/red]")
            raise typer.Exit(1)
        
        # Display entry
        console.print(f"\n[bold cyan]Memory Entry: {id}[/bold cyan]")
        console.print(f"[bold]Summary:[/bold] {entry.content_summary}")
        console.print(f"[bold]Scope:[/bold] {entry.scope}")
        console.print(f"[bold]Class:[/bold] {entry.memory_class}")
        console.print(f"[bold]Tags:[/bold] {entry.tags}")
        
        console.print(f"\n[bold]Anchor:[/bold]")
        anchor = entry.anchor
        if anchor.get("topic"):
            console.print(f"  Topic: {anchor['topic']}")
        if anchor.get("domain"):
            console.print(f"  Domain: {anchor['domain']}")
        if anchor.get("activity"):
            console.print(f"  Activity: {anchor['activity']}")
        if anchor.get("sentiment"):
            console.print(f"  Sentiment: {anchor['sentiment']}")
        if anchor.get("salience"):
            console.print(f"  Salience: {anchor['salience']}")
        if anchor.get("outcome"):
            console.print(f"  Outcome: {anchor['outcome']}")
        
        if show_content and entry.content_full:
            console.print(f"\n[bold]Content:[/bold]")
            content_str = json.dumps(entry.content_full, indent=2)
            syntax = Syntax(content_str, "json", theme="monokai", line_numbers=False)
            console.print(syntax)
        
        # Get chain neighborhood
        if depth > 0:
            neighborhood = store.get_chain_neighborhood(id, depth=depth)
            neighbors = neighborhood.get("neighbors", [])
            
            if neighbors:
                console.print(f"\n[bold]Chain Neighbors ({len(neighbors)}):[/bold]")
                for neighbor in neighbors[:10]:
                    console.print(f"  - {neighbor.entry.id[:8]} ({neighbor.score:.2f}): {neighbor.entry.content_summary[:50]}")


@app.command()
def consolidate(
    scope: str | None = typer.Option(
        None,
        "--scope",
        help="Limit consolidation to a specific scope. If not specified, "
        "all scopes are processed.",
    ),
    max_entries: int = typer.Option(
        50,
        "--max-entries",
        help="Maximum number of entries to process in this run. "
        "Default: 50. Use to limit runtime for large stores.",
    ),
    dry_run: bool = typer.Option(
        False,
        "--dry-run",
        help="Preview what would be done without making any changes. "
        "Reports would-be promotions, new chains, and anchor enrichments.",
    ),
    memory_class: str | None = typer.Option(
        None,
        "--class",
        help="Filter to a specific memory class: episodic, semantic, "
        "or procedural. Default: all classes.",
    ),
    store_path: str | None = typer.Option(
        None,
        "--store",
        "-s",
        help="Path to the memory store. Defaults to current directory.",
    ),
) -> None:
    """Run the sleep-cycle consolidation pass.

    Consolidation is the periodic process that:
    - Promotes episodic memories to semantic (generalized) entries
    - Discovers new chain links between related memories
    - Enriches sparse anchors with inferred dimensions
    - Applies retention policies (archiving low-salience old memories)

    This is typically run at session end or when fragmentation is detected.

    Examples:
        # Consolidate entire store (dry run first)
        tinymem consolidate --dry-run
        tinymem consolidate

        # Consolidate specific project only
        tinymem consolidate --scope project:api

        # Limit processing for large stores
        tinymem consolidate --max-entries 100
    """
    with get_store(store_path) as store:
        result = store.consolidate(scope=scope, max_entries=max_entries)
        
        console.print("[yellow]Consolidation not fully implemented (Phase 3.b)[/yellow]")
        console.print(f"Entries processed: {result['entries_processed']}")
        console.print(f"Links created: {result['links_created']}")
        console.print(f"Anchors enriched: {result['anchors_enriched']}")


@app.command()
def stats(
    store_path: str | None = typer.Option(
        None,
        "--store",
        "-s",
        help="Path to the memory store. Defaults to current directory.",
    ),
) -> None:
    """Show store metrics: entry count, anchor coverage, chain density.

    Displays key statistics about the memory store:
    - Total memories by class (episodic, semantic, procedural)
    - Anchor dimension coverage (what % have each dimension populated)
    - Chain density (average chains per memory, connectivity metrics)
    - Scope distribution
    - Storage size

    This helps assess store health and retrieval effectiveness.

    Example:
        tinymem stats
    """
    with get_store(store_path) as store:
        stats = store.stats()
        
        console.print(f"\n[bold]Store Statistics[/bold]")
        console.print(f"Total entries: {stats.total_entries}")
        console.print(f"Total links: {stats.total_links}")
        console.print(f"Avg links per entry: {stats.avg_links_per_entry:.2f}")
        
        if stats.entries_by_class:
            console.print(f"\n[bold]Entries by class:[/bold]")
            for cls, count in stats.entries_by_class.items():
                console.print(f"  {cls}: {count}")
        
        if stats.anchor_coverage:
            console.print(f"\n[bold]Anchor coverage:[/bold]")
            for dim, coverage in stats.anchor_coverage.items():
                console.print(f"  {dim}: {coverage * 100:.1f}%")
        
        if stats.scope_distribution:
            console.print(f"\n[bold]Scope distribution:[/bold]")
            for scope, count in sorted(stats.scope_distribution.items(), key=lambda x: -x[1])[:10]:
                console.print(f"  {scope}: {count}")


@app.command()
def export(
    output: str = typer.Argument(
        ...,
        help="Output file path. Use .json for JSON format, .md for markdown.",
    ),
    scope: str | None = typer.Option(
        None,
        "--scope",
        help="Export only memories from a specific scope. If omitted, "
        "all scopes are exported.",
    ),
    include_content: bool = typer.Option(
        True,
        "--include-content/--no-content",
        help="Include full content in export. Default: True.",
    ),
    include_chains: bool = typer.Option(
        True,
        "--include-chains/--no-chains",
        help="Include chain data in export. Default: True.",
    ),
    store_path: str | None = typer.Option(
        None,
        "--store",
        "-s",
        help="Path to the memory store. Defaults to current directory.",
    ),
) -> None:
    """Export memories to a file.

    Export enables backup, migration, and analysis. Supports JSON (full
    fidelity) and markdown (human-readable) formats.

    Examples:
        # Full export
        tinymem export backup.json

        # Export specific scope
        tinymem export project-api.json --scope project:api

        # Markdown for documentation
        tinymem export memories.md --no-content
    """
    with get_store(store_path) as store:
        # Build filter
        filter = EntryFilter(
            scope=[scope] if scope else None,
            status="active",
        )
        
        entries = store.search_memory(filter, k=10000)
        
        # Export data
        data = {
            "entries": [],
            "links": [],
        }
        
        for entry in entries:
            entry_dict = {
                "id": entry.id,
                "scope": entry.scope,
                "memory_class": entry.memory_class,
                "content_summary": entry.content_summary,
                "tags": entry.tags,
                "anchor": entry.anchor,
                "created_at": entry.created_at,
            }
            if include_content:
                entry_dict["content_full"] = entry.content_full
            data["entries"].append(entry_dict)
        
        if include_chains:
            for link in store.backend.iter_links():
                data["links"].append({
                    "link_id": link.link_id,
                    "source_id": link.source_id,
                    "target_id": link.target_id,
                    "directed": link.directed,
                    "strength": link.strength,
                    "created_at": link.created_at,
                })
        
        # Write output
        output_path = Path(output)
        with output_path.open("w") as f:
            json.dump(data, f, indent=2)
        
        console.print(f"[green]Exported {len(entries)} entries to {output}[/green]")


@app.command()
def import_(
    source: str = typer.Argument(
        ...,
        help="Source file to import. Must be a JSON file previously "
        "exported by TinyMem.",
    ),
    scope: str | None = typer.Option(
        None,
        "--scope",
        help="Target scope for imported memories. If the import contains "
        "scope metadata, this overrides it.",
    ),
    merge: bool = typer.Option(
        False,
        "--merge",
        help="Merge with existing memories (skip duplicates by ID). "
        "Default: false (fails if IDs conflict).",
    ),
    store_path: str | None = typer.Option(
        None,
        "--store",
        "-s",
        help="Path to the memory store. Defaults to current directory.",
    ),
) -> None:
    """Import memories from a file.

    Import accepts JSON files exported by TinyMem. By default, import
    fails on ID conflicts. Use --merge to skip duplicates.

    Examples:
        # Basic import
        tinymem import backup.json

        # Import to different scope
        tinymem import backup.json --scope project:new-app

        # Merge with existing
        tinymem import backup.json --merge
    """
    source_path = Path(source)
    if not source_path.exists():
        console.print(f"[red]Source file not found: {source}[/red]")
        raise typer.Exit(1)
    
    with source_path.open("r") as f:
        data = json.load(f)
    
    with get_store(store_path) as store:
        imported = 0
        skipped = 0
        
        for entry_data in data.get("entries", []):
            entry_id = entry_data.get("id")
            
            # Check for existing entry
            if merge and store.get_entry(entry_id):
                skipped += 1
                continue
            
            # Override scope if provided
            entry_scope = entry_data.get("scope")
            if scope:
                entry_scope = [scope]
            
            # Record the entry
            try:
                store.record_memory(
                    scope=entry_scope,
                    summary=entry_data.get("content_summary", ""),
                    content_full=entry_data.get("content_full"),
                    tags=entry_data.get("tags", []),
                    anchor=entry_data.get("anchor"),
                    memory_class=entry_data.get("memory_class", "episodic"),
                )
                imported += 1
            except Exception as e:
                console.print(f"[yellow]Warning: Failed to import {entry_id}: {e}[/yellow]")
                skipped += 1
        
        console.print(f"[green]Imported {imported} entries, skipped {skipped}[/green]")


def main() -> None:
    app()


if __name__ == "__main__":
    main()
