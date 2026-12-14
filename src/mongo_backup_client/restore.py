import json
import os
import zipfile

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
from rich.prompt import Confirm, Prompt
from rich.table import Table

from .ui import console, format_bytes, print_header, print_section


def validate_backup(input_path: str) -> dict:
    if not os.path.exists(input_path):
        console.print(f"  [error]✗  Backup file not found: {input_path}[/error]")
        raise SystemExit(1)

    try:
        with zipfile.ZipFile(input_path, "r") as zf:
            namelist = zf.namelist()

            if "metadata.json" not in namelist:
                console.print("  [error]✗  Invalid backup: missing metadata.json[/error]")
                raise SystemExit(1)

            try:
                metadata = json.loads(zf.read("metadata.json"))
            except json.JSONDecodeError as exc:
                console.print(f"  [error]✗  Corrupt metadata.json — {exc}[/error]")
                raise SystemExit(1)

            for key in ("db_name", "collections"):
                if key not in metadata:
                    console.print(f"  [error]✗  metadata.json missing key: {key}[/error]")
                    raise SystemExit(1)

            missing = [
                col
                for col in metadata["collections"]
                if f"collections/{col}.json" not in namelist
            ]
            if missing:
                console.print(
                    f"  [error]✗  Missing collection files: {', '.join(missing)}[/error]"
                )
                raise SystemExit(1)

            return metadata

    except zipfile.BadZipFile:
        console.print(f"  [error]✗  Not a valid zip file: {input_path}[/error]")
        raise SystemExit(1)


def restore_database(uri: str, input_path: str, target_db_name: str | None) -> None:
    print_header(f"Restoring from  {os.path.basename(input_path)}  ·  {uri}")

    # ── Validate ──────────────────────────────────────────────────────────────
    print_section("Validating Backup")
    with console.status("[muted]Validating backup file…[/muted]", spinner="dots"):
        metadata = validate_backup(input_path)

    original_db_name: str = metadata["db_name"]
    collections: list[str] = metadata["collections"]
    doc_counts_meta: dict[str, int] = metadata.get("doc_counts", {})
    created_at: str = metadata.get("created_at", "unknown")
    zip_size = os.path.getsize(input_path)

    console.print(
        f"  [success]✓[/success]  Valid backup file  [muted]({format_bytes(zip_size)})[/muted]"
    )
    console.print(
        f"  [success]✓[/success]  Source database: [accent]{original_db_name}[/accent]"
    )
    console.print(
        f"  [success]✓[/success]  {len(collections)} collection(s)"
        f"  [muted]·  Created {created_at}[/muted]"
    )
    console.print()

    # ── Backup contents ───────────────────────────────────────────────────────
    print_section("Backup Contents")

    contents = Table(box=box.ROUNDED, header_style="bold cyan", padding=(0, 1), show_edge=True)
    contents.add_column("Collection", style="white", no_wrap=True)
    if doc_counts_meta:
        contents.add_column("Documents", justify="right")

    for col in collections:
        if doc_counts_meta:
            contents.add_row(col, f"{doc_counts_meta.get(col, 0):,}")
        else:
            contents.add_row(col)

    if doc_counts_meta:
        total_meta = sum(doc_counts_meta.get(c, 0) for c in collections)
        contents.add_section()
        contents.add_row("[bold]Total[/bold]", f"[bold]{total_meta:,}[/bold]")

    console.print(contents)
    console.print()

    # ── Target DB name ────────────────────────────────────────────────────────
    if target_db_name is None:
        target_db_name = Prompt.ask(
            "  [bold]Target database name[/bold]",
            default=original_db_name,
            console=console,
        )
    console.print()

    # ── Connect ───────────────────────────────────────────────────────────────
    print_section("Connecting")
    with console.status("[muted]Connecting to MongoDB…[/muted]", spinner="dots"):
        client = MongoClient(uri, serverSelectionTimeoutMS=5_000)
        db = client[target_db_name]
        existing = db.list_collection_names()

    console.print(f"  [success]✓[/success]  Connected to [accent]{uri}[/accent]")

    if existing:
        console.print(
            f"\n  [warning]⚠  Database [accent]{target_db_name}[/accent] already exists[/warning]"
            f"  [muted]({len(existing)} existing collection(s))[/muted]"
        )

        existing_tbl = Table(
            box=box.SIMPLE, header_style="bold yellow", padding=(0, 2), show_edge=False
        )
        existing_tbl.add_column("Existing Collection", style="yellow")
        for col in sorted(existing):
            existing_tbl.add_row(col)
        console.print(existing_tbl)

        if not Confirm.ask(
            "  Merge restored data into this database?", default=False, console=console
        ):
            client.close()
            console.print("\n  [muted]Aborted.[/muted]\n")
            raise SystemExit(0)
    else:
        console.print(
            f"  [success]✓[/success]  Target [accent]{target_db_name}[/accent]"
            f" is empty — ready to restore"
        )

    console.print()

    # ── Restore ───────────────────────────────────────────────────────────────
    print_section("Restoring")

    restored_counts: dict[str, int] = {}

    with zipfile.ZipFile(input_path, "r") as zf:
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
            task = progress.add_task("Restoring", total=len(collections), col="")
            for col in collections:
                progress.update(task, col=col)
                documents = json_util.loads(zf.read(f"collections/{col}.json"))
                if documents:
                    db[col].insert_many(documents)
                restored_counts[col] = len(documents)
                progress.advance(task)
            progress.update(task, col="")

    client.close()
    console.print()

    # ── Summary ───────────────────────────────────────────────────────────────
    print_section("Summary")

    summary = Table(box=box.ROUNDED, header_style="bold cyan", padding=(0, 1), show_edge=True)
    summary.add_column("Collection", style="white", no_wrap=True)
    summary.add_column("Documents Restored", justify="right")

    total = 0
    for col in collections:
        count = restored_counts[col]
        total += count
        summary.add_row(col, f"{count:,}")

    summary.add_section()
    summary.add_row("[bold]Total[/bold]", f"[bold]{total:,}[/bold]")

    console.print(summary)
    console.print()
    console.print(
        f"  [success]✓[/success]  Database [accent]{target_db_name}[/accent] restored"
        f"  [muted]({total:,} documents)[/muted]"
    )
    console.print()
