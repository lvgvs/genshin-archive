"""SQLite storage. One connection per call; schema versioned with PRAGMA user_version."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

SCHEMA_V1 = """
CREATE TABLE profiles (
    id INTEGER PRIMARY KEY,
    uid TEXT NOT NULL UNIQUE,
    nickname TEXT,
    level INTEGER,
    world_level INTEGER,
    signature TEXT,
    created_at TEXT NOT NULL,
    last_fetch_at TEXT,
    next_fetch_at TEXT,
    last_error TEXT
);

CREATE TABLE snapshots (
    id INTEGER PRIMARY KEY,
    profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    char_key TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    hash TEXT NOT NULL,
    data TEXT NOT NULL,
    raw TEXT NOT NULL
);
CREATE INDEX ix_snapshots_char ON snapshots(profile_id, char_key, id);

CREATE TABLE characters (
    profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    char_key TEXT NOT NULL,
    first_seen TEXT NOT NULL,
    last_seen TEXT NOT NULL,
    in_showcase INTEGER NOT NULL DEFAULT 0,
    latest_snapshot_id INTEGER NOT NULL REFERENCES snapshots(id),
    PRIMARY KEY (profile_id, char_key)
);

CREATE TABLE tags (
    id INTEGER PRIMARY KEY,
    profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    color TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    position INTEGER NOT NULL DEFAULT 0
);
CREATE UNIQUE INDEX ux_tags_name ON tags(profile_id, name COLLATE NOCASE);

CREATE TABLE character_tags (
    profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    char_key TEXT NOT NULL,
    tag_id INTEGER NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
    PRIMARY KEY (profile_id, char_key, tag_id)
);

CREATE TABLE tag_audit (
    id INTEGER PRIMARY KEY,
    at TEXT NOT NULL,
    source TEXT NOT NULL,
    action TEXT NOT NULL,
    profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    char_key TEXT NOT NULL,
    tag_id INTEGER,
    tag_name TEXT NOT NULL,
    undone_at TEXT
);

CREATE TABLE notes (
    profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    char_key TEXT NOT NULL,
    text TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (profile_id, char_key)
);
"""

MIGRATIONS = [SCHEMA_V1]


def now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


class Database:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        self.migrate()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path, timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def migrate(self) -> None:
        with self.connect() as conn:
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            for index, script in enumerate(MIGRATIONS[version:], start=version + 1):
                conn.executescript(script)
                conn.execute(f"PRAGMA user_version = {index}")
