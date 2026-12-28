"""Private, offline recovery archives. Run with the application stopped.

The SQLite backup API preserves every table, including future tables. Restores
only target a new directory and never overwrite an existing database.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import sqlite3
import tempfile
import zipfile

VERSION = 1
MAX_BYTES = 8 * 1024**3


def digest(data):
    return hashlib.sha256(data).hexdigest()


def inventory(connection):
    tables = [row[0] for row in connection.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    return {table: connection.execute('SELECT count(*) FROM "' + table.replace('"', '""') + '"').fetchone()[0]
            for table in tables}


def validate_database(connection):
    if connection.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise ValueError("SQLite integrity check failed")
    if connection.execute("PRAGMA foreign_key_check").fetchone():
        raise ValueError("Database contains broken foreign key references")


def referenced_paths(connection):
    tables = inventory(connection)
    for table, column in (("screenshots", "file_path"), ("scan_job_files", "file_path")):
        if table in tables:
            for (value,) in connection.execute(f'SELECT "{column}" FROM "{table}" WHERE "{column}" IS NOT NULL'):
                if value:
                    yield value


def create_backup(data_dir, destination):
    root = Path(data_dir).resolve()
    destination = Path(destination).resolve()
    if destination.is_relative_to(root):
        raise ValueError("Write recovery archives outside the data directory")
    if destination.exists():
        raise ValueError("Destination already exists")
    database = root / "offsec.db"
    if not database.is_file():
        raise ValueError("Data directory has no database")
    with tempfile.TemporaryDirectory(prefix="redledger-recovery-") as temporary:
        staged = Path(temporary) / "offsec.db"
        with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True) as source, sqlite3.connect(staged) as target:
            source.backup(target)
            validate_database(target)
            table_counts = inventory(target)
            for reference in referenced_paths(target):
                path = Path(reference).resolve()
                if not path.is_relative_to(root) or not path.is_file():
                    raise ValueError("Referenced file is missing or outside DATA_DIR; backup aborted")
        files = {"offsec.db": staged}
        for path in sorted(root.rglob("*")):
            if path.is_symlink():
                raise ValueError("Data directory contains a symlink; backup aborted")
            if path.is_file() and path.relative_to(root).as_posix() not in {"offsec.db", "offsec.db-wal", "offsec.db-shm", "offsec.db-journal"}:
                files[path.relative_to(root).as_posix()] = path
        if "manifest.json" in files:
            raise ValueError("DATA_DIR contains reserved recovery filename manifest.json")
        if sum(path.stat().st_size for path in files.values()) > MAX_BYTES:
            raise ValueError("Data exceeds the supported recovery archive size limit")
        manifest = {"version": VERSION, "purpose": "private-recovery", "source_root": str(root),
                    "tables": table_counts, "files": {}}
        # Exclusive creation prevents overwriting another backup; owner-only mode.
        fd = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        try:
            with os.fdopen(fd, "wb") as output, zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
                for name, path in files.items():
                    content = path.read_bytes()
                    manifest["files"][name] = {"size": len(content), "sha256": digest(content)}
                    archive.writestr(name, content)
                archive.writestr("manifest.json", json.dumps(manifest, sort_keys=True))
        except Exception:
            destination.unlink(missing_ok=True)
            raise
    return manifest


def restore_backup(archive_path, destination, runtime_data_dir=None):
    destination = Path(destination).resolve()
    runtime_root = Path(runtime_data_dir) if runtime_data_dir is not None else destination
    if not runtime_root.is_absolute() or ".." in runtime_root.parts:
        raise ValueError("Runtime data directory must be an absolute path without parent traversal")
    if destination.exists():
        raise ValueError("Restore requires a new destination directory")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".redledger-restore-", dir=destination.parent) as temporary:
        staged = Path(temporary) / "data"
        staged.mkdir(mode=0o700)
        with zipfile.ZipFile(archive_path) as archive:
            names = archive.namelist()
            if len(names) != len(set(names)):
                raise ValueError("Duplicate archive members")
            if sum(info.file_size for info in archive.infolist()) > MAX_BYTES:
                raise ValueError("Archive exceeds restore size limit")
            for name in names:
                path = PurePosixPath(name)
                if path.is_absolute() or ".." in path.parts or "\\" in name:
                    raise ValueError("Unsafe archive path")
            manifest = json.loads(archive.read("manifest.json"))
            if manifest.get("version") != VERSION or manifest.get("purpose") != "private-recovery":
                raise ValueError("Unsupported recovery archive")
            if set(names) != set(manifest["files"]) | {"manifest.json"} or "offsec.db" not in names:
                raise ValueError("Archive inventory mismatch")
            for name, expected in manifest["files"].items():
                content = archive.read(name)
                if len(content) != expected["size"] or digest(content) != expected["sha256"]:
                    raise ValueError("Archive integrity check failed")
                path = staged / name
                path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
                path.write_bytes(content)
                path.chmod(0o600)
        with sqlite3.connect(staged / "offsec.db") as connection:
            validate_database(connection)
            if inventory(connection) != manifest["tables"]:
                raise ValueError("Database inventory mismatch")
            old_root = Path(manifest["source_root"])
            for reference in referenced_paths(connection):
                path = Path(reference)
                if not path.is_absolute() or not path.is_relative_to(old_root):
                    raise ValueError("Unsupported stored file path")
                if path.relative_to(old_root).as_posix() not in manifest["files"]:
                    raise ValueError("Referenced file is absent from archive")
            for table, column in (("screenshots", "file_path"), ("scan_job_files", "file_path")):
                if table not in manifest["tables"]:
                    continue
                for rowid, value in connection.execute(f'SELECT id, "{column}" FROM "{table}"').fetchall():
                    if value:
                        mapped = runtime_root / Path(value).relative_to(old_root)
                        connection.execute(f'UPDATE "{table}" SET "{column}"=? WHERE id=?', (str(mapped), rowid))
            connection.commit()
        staged.rename(destination)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    backup = commands.add_parser("backup")
    backup.add_argument("--data-dir", required=True)
    backup.add_argument("--output", required=True)
    restore = commands.add_parser("restore")
    restore.add_argument("--archive", required=True)
    restore.add_argument("--destination", required=True)
    restore.add_argument("--runtime-data-dir", help="Absolute DATA_DIR seen by the deployed app, e.g. /app/data for a container bind mount")
    args = parser.parse_args()
    try:
        if args.command == "backup":
            manifest = create_backup(args.data_dir, args.output)
        else:
            manifest = restore_backup(args.archive, args.destination, args.runtime_data_dir)
    except (ValueError, OSError, sqlite3.Error, zipfile.BadZipFile, KeyError) as error:
        parser.exit(1, f"Recovery failed: {error}\n")
    print(f"Recovery {args.command} complete: {len(manifest['tables'])} tables, {len(manifest['files'])} files")


if __name__ == "__main__":
    main()
