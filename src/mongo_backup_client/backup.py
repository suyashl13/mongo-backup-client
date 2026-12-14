import json
import os
import zipfile
from datetime import datetime, timezone

from bson import json_util
from pymongo import MongoClient
from rich import box
from rich.progress import (
    BarColumn,
    MofNCompleteColumn,
    Progress,
    SpinnerColumn,
    TextColumn,
    TimeElapsedColumn,
)
from rich.table import Table

from .ui import console, format_bytes, print_header, print_section


def backup_database(uri: str, db_name: str, output_path: str) -> None:
    print_header(f"Backing up  {db_name}  ·  {uri}")

    # ── Connect ───────────────────────────────────────────────────────────────
    print_section("Connecting")
    with console.status("[muted]Connecting to MongoDB…[/muted]", spinner="dots"):
        client = MongoClient(uri, serverSelectionTimeoutMS=5_000)
        db = client[db_name]
        collection_names = sorted(db.list_collection_names())

    if not collection_names:
        console.print("  [warning]⚠  No collections found in this database.[/warning]")
        client.close()
        return

    console.print(f"  [success]✓[/success]  Connected to [accent]{uri}[/accent]")
    console.print(
        f"  [success]✓[/success]  Found [bold]{len(collection_names)}[/bold] "
        f"collection(s) in [accent]{db_name}[/accent]"
    )
    console.print()

    # ── Collections preview ───────────────────────────────────────────────────
    print_section("Collections")

    est_counts: dict[str, int] = {}
    with console.status("[muted]Fetching collection stats…[/muted]", spinner="dots"):
        for col in collection_names:
            est_counts[col] = db[col].estimated_document_count()

    preview = Table(box=box.ROUNDED, header_style="bold cyan", padding=(0, 1), show_edge=True)
    preview.add_column("Collection", style="white", no_wrap=True)
    preview.add_column("Est. Documents", justify="right", style="muted")

    for col in collection_names:
        preview.add_row(col, f"{est_counts[col]:,}")

    preview.add_section()
    preview.add_row(
        "[bold]Total[/bold]",
        f"[bold]{sum(est_counts.values()):,}[/bold]",
    )

    console.print(preview)
    console.print()

    # ── Read from MongoDB ─────────────────────────────────────────────────────
    print_section("Backing Up")

    doc_data: dict[str, str] = {}
    doc_counts: dict[str, int] = {}
    sizes: dict[str, int] = {}

    with Progress(
        SpinnerColumn(),
        TextColumn("  [bold cyan]{task.description}[/bold cyan]"),
        BarColumn(bar_width=40),
        MofNCompleteColumn(),
        TextColumn("  [muted]{task.fields[col]}[/muted]"),
        TimeElapsedColumn(),
        console=console,
        transient=False,
    ) as progress:
        task = progress.add_task("Backing up", total=len(collection_names), col="")
        for col in collection_names:
            progress.update(task, col=col)
            documents = list(db[col].find())
            data = json_util.dumps(documents, indent=2)
            doc_data[col] = data
            doc_counts[col] = len(documents)
            sizes[col] = len(data.encode("utf-8"))
            progress.advance(task)
        progress.update(task, col="")

    client.close()
    console.print()

    # ── Write zip ─────────────────────────────────────────────────────────────
    with console.status("[muted]Writing archive…[/muted]", spinner="dots"):
        with zipfile.ZipFile(output_path, "w", zipfile.ZIP_DEFLATED) as zf:
            metadata = {
                "db_name": db_name,
                "collections": collection_names,
                "doc_counts": doc_counts,
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
            zf.writestr("metadata.json", json.dumps(metadata, indent=2))
            for col, data in doc_data.items():
                zf.writestr(f"collections/{col}.json", data)

    # ── Summary ───────────────────────────────────────────────────────────────
    print_section("Summary")

    summary = Table(box=box.ROUNDED, header_style="bold cyan", padding=(0, 1), show_edge=True)
    summary.add_column("Collection", style="white", no_wrap=True)
    summary.add_column("Documents", justify="right")
    summary.add_column("Uncompressed Size", justify="right", style="muted")

    total_docs = 0
    total_size = 0
    for col in collection_names:
        count = doc_counts[col]
        size = sizes[col]
        total_docs += count
        total_size += size
        summary.add_row(col, f"{count:,}", format_bytes(size))

    summary.add_section()
    summary.add_row(
        "[bold]Total[/bold]",
        f"[bold]{total_docs:,}[/bold]",
        f"[bold]{format_bytes(total_size)}[/bold]",
    )

    console.print(summary)
    console.print()

    zip_size = os.path.getsize(output_path)
    console.print(
        f"  [success]✓[/success]  Backup saved to [accent]{output_path}[/accent]"
        f"  [muted]({format_bytes(zip_size)} compressed)[/muted]"
    )
    console.print()
    console.print(f"  [muted]💡 To restore on another machine:[/muted]")
    console.print(f"  [muted]   mongo-backup-client restore --input {output_path}[/muted]")
    console.print()
