"""CLI interface for tab-manager."""

import json
from datetime import datetime
from pathlib import Path
from typing import List, Optional

import typer
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn
from rich.table import Table
from rich import print

from .__about__ import __version__
from .database import TabDatabase
from .extractor import SessionExtractor
from .models import Tab, TabType, TabStatus

app = typer.Typer(
    name="tab-manager",
    help="Browser tab extraction and management CLI",
    add_completion=False,
)
console = Console()


def version_callback(value: bool):
    """Show version information."""
    if value:
        print(f"tab-manager {__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: Optional[bool] = typer.Option(
        None, "--version", callback=version_callback, help="Show version and exit"
    ),
):
    """Browser tab extraction and management CLI."""
    pass


@app.command()
def extract(
    session_path: Optional[str] = typer.Option(
        None,
        "--session-path",
        "-s",
        help="Specific session path to extract. If not provided, finds all sessions."
    ),
    browser: str = typer.Option(
        "edge",
        "--browser",
        "-b",
        help="Browser type to extract from (edge, chrome)"
    ),
    dry_run: bool = typer.Option(
        False,
        "--dry-run",
        help="Show what would be extracted without saving to database"
    )
):
    """Extract browser tabs from sessions."""

    # Check if chrome-session-dump is available
    extractor = SessionExtractor()
    if not extractor.check_chrome_session_dump():
        console.print("[red]Error: chrome-session-dump not found. Please install it first.[/red]")
        console.print("Install with: brew install chrome-session-dump")
        raise typer.Exit(1)

    db = TabDatabase()

    try:
        if session_path:
            session_paths = [session_path]
        else:
            console.print(f"[blue]Finding {browser} browser sessions...[/blue]")
            session_paths = extractor.find_browser_sessions(browser)
            if not session_paths:
                console.print(f"[yellow]No {browser} sessions found.[/yellow]")
                raise typer.Exit(0)
            console.print(f"Found {len(session_paths)} session(s)")

        total_tabs = 0
        total_atlassian = 0

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TaskProgressColumn(),
            console=console
        ) as progress:

            task = progress.add_task("Extracting sessions...", total=len(session_paths))

            for i, session_path in enumerate(session_paths):
                progress.update(task, description=f"Processing session {i+1}/{len(session_paths)}")

                tabs, extraction = extractor.extract_session(session_path)

                if not extraction.success:
                    console.print(f"[red]Failed to extract {session_path}: {extraction.error_message}[/red]")
                    progress.advance(task)
                    continue

                if dry_run:
                    console.print(f"[cyan]Would extract {extraction.tabs_found} tabs ({extraction.atlassian_tabs} Atlassian) from {session_path}[/cyan]")
                else:
                    # Save tabs to database
                    for tab in tabs:
                        db.insert_tab(tab)

                    # Record extraction metadata
                    db.record_session_extraction(extraction)

                    console.print(f"[green]Extracted {extraction.tabs_found} tabs ({extraction.atlassian_tabs} Atlassian) from {Path(session_path).name}[/green]")

                total_tabs += extraction.tabs_found
                total_atlassian += extraction.atlassian_tabs
                progress.advance(task)

        if dry_run:
            console.print(f"\n[cyan]Dry run complete. Would have extracted {total_tabs} total tabs ({total_atlassian} Atlassian)[/cyan]")
        else:
            console.print(f"\n[green]Extraction complete! Processed {total_tabs} total tabs ({total_atlassian} Atlassian)[/green]")

    except KeyboardInterrupt:
        console.print("\n[yellow]Extraction cancelled by user[/yellow]")
        raise typer.Exit(1)
    finally:
        db.close()


@app.command("import")
def import_json(
    file_path: str = typer.Argument(..., help="Path to JSON file containing tab data"),
    dry_run: bool = typer.Option(
        False,
        "--dry-run",
        help="Show what would be imported without saving to database"
    )
):
    """Import tabs from a JSON file with title, url, and group fields."""

    json_path = Path(file_path)

    # Check if file exists
    if not json_path.exists():
        console.print(f"[red]File not found: {file_path}[/red]")
        raise typer.Exit(1)

    # Get file modification time for discovery date
    file_stat = json_path.stat()
    discovery_date = datetime.fromtimestamp(file_stat.st_mtime)

    db = TabDatabase()

    try:
        # Read and parse JSON
        with open(json_path, 'r') as f:
            tab_data_list = json.load(f)

        if not (hasattr(tab_data_list, '__iter__') and not isinstance(tab_data_list, str)):
            console.print("[red]JSON file must contain an array of tab objects[/red]")
            raise typer.Exit(1)

        tabs_to_import = []

        for i, tab_data in enumerate(tab_data_list):
            try:
                # Validate required fields
                if not isinstance(tab_data, dict):
                    console.print(f"[yellow]Skipping item {i}: not a valid object[/yellow]")
                    continue

                title = tab_data.get('title', '').strip()
                url = tab_data.get('url', '').strip()
                group = tab_data.get('group', '').strip()
                groups = [group] if group else []

                # URL is required, but title can be empty
                if not url:
                    console.print(f"[yellow]Skipping item {i}: missing url[/yellow]")
                    continue

                # If no title provided, use a default based on URL
                if not title:
                    title = f"Untitled ({url})"

                if not url.startswith(('http://', 'https://')):
                    console.print(f"[yellow]Skipping item {i}: invalid URL format: {url}[/yellow]")
                    continue

                # Create Tab object
                tab = Tab(
                    title=title,
                    url=url,
                    groups=groups,
                    tab_type=Tab._classify_url(url),
                    discovery_date=discovery_date,
                    session_path=str(json_path)  # Use JSON file path as session path
                )

                tabs_to_import.append(tab)

            except Exception as e:
                console.print(f"[yellow]Skipping item {i}: {e}[/yellow]")
                continue

        if not tabs_to_import:
            console.print("[yellow]No valid tabs found in JSON file[/yellow]")
            return

        # Show what would be imported
        atlassian_count = sum(1 for tab in tabs_to_import if tab.is_atlassian())

        console.print(f"\n[blue]Found {len(tabs_to_import)} tabs ({atlassian_count} Atlassian) in {json_path.name}[/blue]")
        console.print(f"[blue]Discovery date: {discovery_date.strftime('%Y-%m-%d %H:%M:%S')}[/blue]")

        if dry_run:
            console.print("\n[cyan]Would import the following tabs:[/cyan]")
            for tab in tabs_to_import[:10]:  # Show first 10
                console.print(f"  {tab.tab_type.upper()}: {tab.title}")
            if len(tabs_to_import) > 10:
                console.print(f"  ... and {len(tabs_to_import) - 10} more")
            return

        # Import tabs to database
        imported_count = 0
        updated_count = 0

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TaskProgressColumn(),
            console=console
        ) as progress:

            task = progress.add_task("Importing tabs...", total=len(tabs_to_import))

            for tab in tabs_to_import:
                # Check if tab already exists
                existing_tab = db.get_tab_by_url(tab.url)

                if existing_tab:
                    updated_count += 1
                else:
                    imported_count += 1

                db.insert_tab(tab)
                progress.advance(task)

        console.print(f"\n[green]Import complete![/green]")
        console.print(f"  New tabs: {imported_count}")
        console.print(f"  Updated tabs: {updated_count}")
        console.print(f"  Total processed: {len(tabs_to_import)}")

    except json.JSONDecodeError as e:
        console.print(f"[red]Invalid JSON format: {e}[/red]")
        raise typer.Exit(1)
    except FileNotFoundError:
        console.print(f"[red]File not found: {file_path}[/red]")
        raise typer.Exit(1)
    except Exception as e:
        console.print(f"[red]Import failed: {e}[/red]")
        raise typer.Exit(1)
    finally:
        db.close()


@app.command()
def list(
    type_filter: Optional[str] = typer.Option(
        None,
        "--type",
        "-t",
        help="Filter by tab type (jira, confluence, other, atlassian)"
    ),
    status: Optional[str] = typer.Option(
        None,
        "--status",
        "-s",
        help="Filter by status (discovered, processed)"
    ),
    group: Optional[str] = typer.Option(
        None,
        "--group",
        "-g",
        help="Filter by tab group name"
    ),
    limit: Optional[int] = typer.Option(
        50,
        "--limit",
        "-l",
        help="Maximum number of tabs to show"
    ),
    urls_only: bool = typer.Option(
        False,
        "--urls-only",
        "-u",
        help="Show only URLs (useful for piping to other commands)"
    )
):
    """List stored tabs with optional filtering."""

    db = TabDatabase()

    try:
        # Parse filters
        tab_type = None
        if type_filter:
            if type_filter.lower() == "atlassian":
                # Special handling for "atlassian" - we'll handle this separately
                pass
            else:
                try:
                    tab_type = TabType(type_filter.lower())
                except ValueError:
                    console.print(f"[red]Invalid tab type: {type_filter}. Use: jira, confluence, other, atlassian[/red]")
                    raise typer.Exit(1)

        tab_status = None
        if status:
            try:
                tab_status = TabStatus(status.lower())
            except ValueError:
                console.print(f"[red]Invalid status: {status}. Use: discovered, processed[/red]")
                raise typer.Exit(1)

        # Get tabs
        if type_filter and type_filter.lower() == "atlassian":
            tabs = db.list_atlassian_tabs(status=tab_status, limit=limit)
        else:
            tabs = db.list_tabs(tab_type=tab_type, status=tab_status, group=group, limit=limit)

        if not tabs:
            console.print("[yellow]No tabs found matching the criteria.[/yellow]")
            return

        if urls_only:
            for tab in tabs:
                print(tab.url)
            return

        # Display as table
        table = Table(show_header=True, header_style="bold blue")
        table.add_column("Title", max_width=40)
        table.add_column("Type", width=10)
        table.add_column("Status", width=12)
        table.add_column("Group", max_width=15)
        table.add_column("URL", max_width=50)
        table.add_column("Discovered", width=12)

        for tab in tabs:
            # Color code by type
            type_color = {
                TabType.JIRA: "[blue]JIRA[/blue]",
                TabType.CONFLUENCE: "[green]Confluence[/green]",
                TabType.OTHER: "Other"
            }.get(tab.tab_type, "Unknown")

            # Color code by status
            status_color = {
                TabStatus.DISCOVERED: "[yellow]discovered[/yellow]",
                TabStatus.PROCESSED: "[green]processed[/green]"
            }.get(tab.status, str(tab.status))

            table.add_row(
                tab.title[:37] + "..." if len(tab.title) > 40 else tab.title,
                type_color,
                status_color,
                ", ".join(tab.groups) if tab.groups else "",
                tab.url[:47] + "..." if len(tab.url) > 50 else tab.url,
                tab.discovery_date.strftime("%m/%d %H:%M")
            )

        console.print(table)

        if len(tabs) == limit:
            console.print(f"[dim]Showing first {limit} results. Use --limit to see more.[/dim]")

    finally:
        db.close()


@app.command()
def status(
    url: str = typer.Argument(..., help="URL of the tab to update"),
    new_status: str = typer.Argument(..., help="New status (discovered, processed)")
):
    """Update the status of a specific tab."""

    db = TabDatabase()

    try:
        # Validate status
        try:
            status_enum = TabStatus(new_status.lower())
        except ValueError:
            console.print(f"[red]Invalid status: {new_status}. Use: discovered, processed[/red]")
            raise typer.Exit(1)

        # Update tab
        success = db.update_tab_status(url, status_enum)

        if success:
            console.print(f"[green]Updated tab status to '{new_status}' for: {url}[/green]")
        else:
            console.print(f"[red]Tab not found: {url}[/red]")
            raise typer.Exit(1)

    finally:
        db.close()


@app.command()
def stats():
    """Show database statistics."""

    db = TabDatabase()

    try:
        stats = db.get_stats()

        console.print("\n[bold blue]Tab Manager Statistics[/bold blue]")

        # Overall stats
        console.print(f"Total tabs: [bold]{stats['total_tabs']}[/bold]")
        console.print(f"Atlassian tabs: [bold]{stats['atlassian_tabs']}[/bold] ({stats['atlassian_tabs']/stats['total_tabs']*100:.1f}%)" if stats['total_tabs'] > 0 else "Atlassian tabs: 0")

        # By type
        console.print("\n[bold]By Type:[/bold]")
        console.print(f"  JIRA: {stats['jira_tabs']}")
        console.print(f"  Confluence: {stats['confluence_tabs']}")
        console.print(f"  Other: {stats['other_tabs']}")

        # By status
        console.print("\n[bold]By Status:[/bold]")
        console.print(f"  Discovered: {stats['discovered']}")
        console.print(f"  Processed: {stats['processed']}")

    finally:
        db.close()


@app.command()
def delete(
    url: Optional[str] = typer.Option(None, "--url", "-u", help="Delete a specific tab by URL"),
    all_tabs: bool = typer.Option(False, "--all", help="Delete all tabs"),
    group: Optional[str] = typer.Option(None, "--group", "-g", help="Delete all tabs in a specific group"),
    status: Optional[str] = typer.Option(None, "--status", "-s", help="Delete all tabs with specific status"),
    confirm: bool = typer.Option(False, "--yes", "-y", help="Skip confirmation prompt")
):
    """Delete tabs from the database."""

    if not any([url, all_tabs, group, status]):
        console.print("[red]Must specify --url, --all, --group, or --status[/red]")
        raise typer.Exit(1)

    db = TabDatabase()

    try:
        # Handle specific URL deletion
        if url:
            existing_tab = db.get_tab_by_url(url)
            if not existing_tab:
                console.print(f"[red]Tab not found: {url}[/red]")
                raise typer.Exit(1)

            if not confirm:
                if not typer.confirm(f"Delete tab: {existing_tab.title}?"):
                    console.print("[yellow]Cancelled[/yellow]")
                    return

            # Delete from TinyDB
            from tinydb import Query
            TabQuery = Query()
            deleted = db.tabs_table.remove(TabQuery.url == url)

            if deleted:
                console.print(f"[green]Deleted tab: {url}[/green]")
            else:
                console.print(f"[red]Failed to delete tab: {url}[/red]")
            return

        # Handle bulk deletions
        tabs_to_delete = []

        if all_tabs:
            tabs_to_delete = db.list_tabs()
            action_desc = "all tabs"
        elif group:
            tabs_to_delete = db.list_tabs(group=group)
            action_desc = f"all tabs in group '{group}'"
        elif status:
            try:
                status_enum = TabStatus(status.lower())
                tabs_to_delete = db.list_tabs(status=status_enum)
                action_desc = f"all tabs with status '{status}'"
            except ValueError:
                console.print(f"[red]Invalid status: {status}. Use: discovered, processed[/red]")
                raise typer.Exit(1)

        if not tabs_to_delete:
            console.print("[yellow]No tabs found matching criteria[/yellow]")
            return

        console.print(f"[blue]Found {len(tabs_to_delete)} tabs to delete[/blue]")

        if not confirm:
            if not typer.confirm(f"Delete {action_desc} ({len(tabs_to_delete)} tabs)?"):
                console.print("[yellow]Cancelled[/yellow]")
                return

        # Delete the tabs
        from tinydb import Query
        TabQuery = Query()
        deleted_count = 0

        for tab in tabs_to_delete:
            deleted = db.tabs_table.remove(TabQuery.url == tab.url)
            if deleted:
                deleted_count += 1

        console.print(f"[green]Deleted {deleted_count} tabs[/green]")

    finally:
        db.close()


@app.command()
def check():
    """Check system requirements and configuration."""

    console.print("[blue]Checking tab-manager setup...[/blue]\n")

    # Check chrome-session-dump
    extractor = SessionExtractor()
    if extractor.check_chrome_session_dump():
        console.print("[green]✓[/green] chrome-session-dump is available")
    else:
        console.print("[red]✗[/red] chrome-session-dump not found")
        console.print("  Install with: brew install chrome-session-dump")

    # Check database
    db = TabDatabase()
    try:
        stats = db.get_stats()
        console.print(f"[green]✓[/green] Database accessible ({stats['total_tabs']} tabs stored)")
    except Exception as e:
        console.print(f"[red]✗[/red] Database error: {e}")
    finally:
        db.close()

    # Check for browser sessions
    for browser in ["edge", "chrome"]:
        sessions = extractor.find_browser_sessions(browser)
        if sessions:
            console.print(f"[green]✓[/green] Found {len(sessions)} {browser} session(s)")
        else:
            console.print(f"[yellow]![/yellow] No {browser} sessions found")


if __name__ == "__main__":
    app()