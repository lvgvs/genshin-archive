"""Download and restore the whole archive as one SQLite file.

Only the database is included. Metadata and images are downloaded again on demand.
"""

from __future__ import annotations

import secrets
import sqlite3
from pathlib import Path

from .db import MIGRATIONS, Database

REQUIRED_TABLES = {"profiles", "snapshots", "characters", "tags", "character_tags", "tag_audit", "notes"}
MAX_UPLOAD = 512 * 1024 * 1024


class BackupError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def tmp_dir(db: Database) -> Path:
    path = db.path.parent / "tmp"
    path.mkdir(parents=True, exist_ok=True)
    return path


def create_backup(db: Database) -> Path:
    """A consistent copy of the live database (SQLite online backup), in a temp file the caller deletes."""
    path = tmp_dir(db) / f"backup-{secrets.token_hex(8)}.db"
    src = sqlite3.connect(db.path)
    dst = sqlite3.connect(path)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    return path


def check_backup(path: Path) -> None:
    """Refuse anything that is not an intact Genshin Archive database from this or an older version."""
    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    except sqlite3.Error as exc:
        raise BackupError("backup_invalid") from exc
    try:
        if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise BackupError("backup_invalid")
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        version = conn.execute("PRAGMA user_version").fetchone()[0]
    except sqlite3.DatabaseError as exc:
        raise BackupError("backup_invalid") from exc
    finally:
        conn.close()
    if not REQUIRED_TABLES <= tables or version < 1:
        raise BackupError("backup_invalid")
    if version > len(MIGRATIONS):
        raise BackupError("backup_too_new")


def restore_backup(db: Database, path: Path) -> None:
    """Replace the live database with the uploaded one, then bring it to the current schema."""
    check_backup(path)
    src = sqlite3.connect(path)
    dst = sqlite3.connect(db.path, timeout=30)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    db.migrate()
