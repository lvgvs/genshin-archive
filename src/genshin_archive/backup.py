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


# User data, children first. Images and name lists are caches outside the database and stay.
RESET_TABLES = ("inventory", "inventory_uploads", "good_artifacts", "good_weapons",
                "mcp_token_profiles", "mcp_tokens", "tag_audit", "character_tags", "notes", "tags",
                "characters", "snapshots", "profiles")


def archive_counts(db: Database) -> dict[str, int]:
    with db.connect() as conn:
        return {t: int(conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0])  # noqa: S608 - fixed names
                for t in ("profiles", "snapshots", "tags", "notes", "good_weapons", "good_artifacts", "mcp_tokens",
                          "inventory")}


def reset_archive(db: Database) -> None:
    """Delete every profile, snapshot, tag, note and MCP token in one transaction."""
    with db.connect() as conn:
        for table in RESET_TABLES:
            conn.execute(f"DELETE FROM {table}")  # noqa: S608 - fixed names


def restore_backup(db: Database, path: Path) -> None:
    """Replace the live database with the uploaded one, brought to the current schema. The upgrade runs on a
    copy first, so a file that passes the checks but can't be used (missing tables, wrong columns) is refused
    before it touches the live archive."""
    check_backup(path)
    staged = tmp_dir(db) / f"restore-{secrets.token_hex(8)}.db"
    fresh = tmp_dir(db) / f"schema-{secrets.token_hex(8)}.db"
    try:
        _copy(path, staged)
        try:
            want, have = _columns(Database(fresh)), _columns(Database(staged))
            if any(not cols <= have.get(table, frozenset()) for table, cols in want.items()):
                raise BackupError("backup_invalid")
        except sqlite3.Error as exc:
            raise BackupError("backup_invalid") from exc
        _copy(staged, db.path)
    finally:
        staged.unlink(missing_ok=True)
        fresh.unlink(missing_ok=True)


def _columns(db: Database) -> dict[str, frozenset[str]]:
    """Every table with its column names."""
    with db.connect() as conn:
        tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
        return {t: frozenset(r[1] for r in conn.execute(f"PRAGMA table_info({t})")) for t in tables}


def _copy(source: Path, target: Path) -> None:
    src = sqlite3.connect(source)
    dst = sqlite3.connect(target, timeout=30)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
