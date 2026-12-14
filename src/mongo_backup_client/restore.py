import json
import os
import zipfile

import click
from bson import json_util
from pymongo import MongoClient


def validate_backup(input_path: str) -> dict:
    """Validate backup zip structure and return its metadata."""
    if not os.path.exists(input_path):
        raise click.ClickException(f"Backup file not found: {input_path}")

    try:
        with zipfile.ZipFile(input_path, "r") as zf:
            namelist = zf.namelist()

            if "metadata.json" not in namelist:
                raise click.ClickException("Invalid backup: missing metadata.json")

            try:
                metadata = json.loads(zf.read("metadata.json"))
            except json.JSONDecodeError as exc:
                raise click.ClickException(f"Invalid backup: corrupt metadata.json — {exc}")

            if "db_name" not in metadata or "collections" not in metadata:
                raise click.ClickException(
                    "Invalid backup: metadata.json missing required keys (db_name, collections)"
                )

            missing = [
                col
                for col in metadata["collections"]
                if f"collections/{col}.json" not in namelist
            ]
            if missing:
                raise click.ClickException(
                    f"Invalid backup: missing collection files: {', '.join(missing)}"
                )

            return metadata
    except zipfile.BadZipFile:
        raise click.ClickException(f"Invalid backup: not a valid zip file: {input_path}")


def restore_database(uri: str, input_path: str, target_db_name: str | None) -> None:
    click.echo("Validating backup file...")
    metadata = validate_backup(input_path)
    original_db_name = metadata["db_name"]
    collections = metadata["collections"]
    click.echo(
        f"Backup is valid — source database '{original_db_name}', "
        f"{len(collections)} collection(s): {', '.join(collections)}"
    )

    if target_db_name is None:
        target_db_name = click.prompt(
            "Enter target database name",
            default=original_db_name,
        )

    client = MongoClient(uri)
    db = client[target_db_name]

    existing = db.list_collection_names()
    if existing:
        click.echo(
            f"Warning: database '{target_db_name}' already exists with collections: {', '.join(existing)}"
        )
        if not click.confirm("Continue and merge data?", default=False):
            client.close()
            raise click.Abort()

    doc_counts: dict[str, int] = {}

    with zipfile.ZipFile(input_path, "r") as zf:
        with click.progressbar(
            collections,
            label="Restoring",
            item_show_func=lambda c: f" {c}" if c else "",
        ) as bar:
            for col_name in bar:
                path = f"collections/{col_name}.json"
                documents = json_util.loads(zf.read(path))
                if documents:
                    db[col_name].insert_many(documents)
                doc_counts[col_name] = len(documents)

    client.close()

    click.echo(f"Database restored as '{target_db_name}'")
    for col_name, count in doc_counts.items():
        click.echo(f"  {col_name}: {count} document(s)")
