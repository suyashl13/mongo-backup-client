import json
import zipfile

import click
from bson import json_util
from pymongo import MongoClient


def backup_database(uri: str, db_name: str, output_path: str) -> None:
    client = MongoClient(uri)
    db = client[db_name]

    collection_names = db.list_collection_names()
    if not collection_names:
        click.echo(f"No collections found in database '{db_name}'.", err=True)
        client.close()
        return

    click.echo(f"Found {len(collection_names)} collection(s): {', '.join(collection_names)}")

    doc_counts: dict[str, int] = {}

    with zipfile.ZipFile(output_path, "w", zipfile.ZIP_DEFLATED) as zf:
        metadata = {"db_name": db_name, "collections": collection_names}
        zf.writestr("metadata.json", json.dumps(metadata, indent=2))

        with click.progressbar(
            collection_names,
            label="Backing up",
            item_show_func=lambda c: f" {c}" if c else "",
        ) as bar:
            for col_name in bar:
                documents = list(db[col_name].find())
                data = json_util.dumps(documents, indent=2)
                zf.writestr(f"collections/{col_name}.json", data)
                doc_counts[col_name] = len(documents)

    client.close()

    click.echo(f"Backup saved to: {output_path}")
    for col_name, count in doc_counts.items():
        click.echo(f"  {col_name}: {count} document(s)")
    click.echo(
        "\nTip: Copy the exports/ folder to the target machine and run "
        "'mongo-backup-client restore --input <file>' to restore."
    )
