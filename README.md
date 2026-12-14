# mongo-backup-client

A CLI tool to backup MongoDB databases to a zip file and restore them on another machine, with live progress reporting and pre-restore validation.

## Requirements

- Python 3.13+
- [uv](https://docs.astral.sh/uv/)

## Installation

```bash
uv sync
```

## Usage

### Backup

```bash
uv run mongo-backup-client backup --db <database>
```

By default the zip is written to `exports/<database>_backup.zip`. Pass `--output` to override.

```
Options:
  --uri TEXT     MongoDB connection URI  [default: mongodb://localhost:27017]
  --db TEXT      Name of the database to backup  [required]
  --output TEXT  Output zip file path (default: exports/<db>_backup.zip)
```

**Example**

```bash
uv run mongo-backup-client backup --db myapp
# exports/myapp_backup.zip created
```

After backup completes, copy `exports/` to the target machine, then run restore there.

### Restore

```bash
uv run mongo-backup-client restore --input exports/myapp_backup.zip
```

The restore command **validates the backup file first** — it checks the zip structure and all collection files before connecting to MongoDB or prompting for anything. If the file is corrupt or incomplete you get a clear error immediately.

If `--db` is omitted you are prompted for the target database name (the original name is offered as the default). If the target database already has data, the tool warns you and asks for confirmation before merging.

```
Options:
  --uri TEXT    MongoDB connection URI  [default: mongodb://localhost:27017]
  --input TEXT  Path to the backup zip file  [required]
  --db TEXT     Target database name (prompted if omitted)
```

**Example — restore to a new database name**

```bash
uv run mongo-backup-client restore --input exports/myapp_backup.zip --db myapp_staging
```

## exports/ folder

The `exports/` directory is tracked by git (via `.gitkeep`) but zip files inside it are gitignored. It acts as the standard drop zone for backups — back up into it, copy it across machines, restore from it.

## Backup format

Each backup is a zip file containing:

```
metadata.json              # db name + list of collections
collections/<name>.json    # one file per collection (BSON-safe JSON)
```

`bson.json_util` is used for serialization so MongoDB-specific types (ObjectId, datetime, etc.) survive the round-trip correctly.

## Progress output

Both backup and restore show a live progress bar across collections with the current collection name displayed inline:

```
Backing up  [################]  4/4  orders
```

A per-collection document count summary is printed after each operation completes.
