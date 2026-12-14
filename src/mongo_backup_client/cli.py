import os

import click

from .backup import backup_database
from .restore import restore_database

EXPORTS_DIR = "exports"


@click.group()
def main() -> None:
    """MongoDB backup and restore CLI — move databases between machines."""


@main.command()
@click.option(
    "--uri",
    default="mongodb://localhost:27017",
    show_default=True,
    help="MongoDB connection URI",
)
@click.option("--db", "db_name", required=True, help="Name of the database to backup")
@click.option(
    "--output",
    default=None,
    help=f"Output zip file path (default: {EXPORTS_DIR}/<db>_backup.zip)",
)
def backup(uri: str, db_name: str, output: str | None) -> None:
    """Backup a MongoDB database to a zip file."""
    if output is None:
        os.makedirs(EXPORTS_DIR, exist_ok=True)
        output = os.path.join(EXPORTS_DIR, f"{db_name}_backup.zip")
    backup_database(uri, db_name, output)


@main.command()
@click.option(
    "--uri",
    default="mongodb://localhost:27017",
    show_default=True,
    help="MongoDB connection URI",
)
@click.option("--input", "input_path", required=True, help="Path to the backup zip file")
@click.option("--db", "db_name", default=None, help="Target database name (prompted if omitted)")
def restore(uri: str, input_path: str, db_name: str | None) -> None:
    """Restore a MongoDB database from a backup zip file."""
    restore_database(uri, input_path, db_name)
