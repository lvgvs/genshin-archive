"""SQLite storage. One connection per call; schema versioned with PRAGMA user_version."""

from __future__ import annotations

import json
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

SCHEMA_V2 = """
ALTER TABLE profiles ADD COLUMN auto_refresh INTEGER NOT NULL DEFAULT 0;
ALTER TABLE profiles ADD COLUMN auto_refresh_minutes INTEGER;

CREATE TABLE mcp_tokens (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    token_hash TEXT NOT NULL UNIQUE,
    hint TEXT NOT NULL,
    created_at TEXT NOT NULL,
    rotated_at TEXT,
    last_used_at TEXT
);

CREATE TABLE mcp_token_profiles (
    token_id INTEGER NOT NULL REFERENCES mcp_tokens(id) ON DELETE CASCADE,
    profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    PRIMARY KEY (token_id, profile_id)
);
"""

TRAVELERS = ("10000005", "10000007")


def split_travelers(conn: sqlite3.Connection) -> None:
    """v1 stored every Traveler element under one key. Give each element (skill depot) its own record,
    read from the depot saved in every snapshot. Tags and notes are copied to every element; the element
    that held the latest snapshot keeps last_seen and the showcase flag."""
    rows = conn.execute(
        "SELECT id, profile_id, char_key, fetched_at, data FROM snapshots WHERE char_key IN (?, ?) ORDER BY id",
        TRAVELERS,
    ).fetchall()
    groups: dict[tuple[int, str], dict[str, list[tuple[int, str]]]] = {}
    for r in rows:
        depot = json.loads(r["data"]).get("depot")
        if depot is None:
            continue
        new_key = f"{r['char_key']}-{depot}"
        conn.execute("UPDATE snapshots SET char_key = ? WHERE id = ?", (new_key, r["id"]))
        groups.setdefault((r["profile_id"], r["char_key"]), {}).setdefault(new_key, []).append(
            (r["id"], r["fetched_at"]))
    for (pid, old), variants in groups.items():
        char = conn.execute("SELECT * FROM characters WHERE profile_id = ? AND char_key = ?", (pid, old)).fetchone()
        if not char:
            continue
        current = next((k for k, snaps in variants.items() if any(i == char["latest_snapshot_id"] for i, _ in snaps)),
                       None)
        for new_key, snaps in variants.items():
            is_current = new_key == current
            latest_id, latest_at = max(snaps)
            conn.execute(
                """INSERT INTO characters (profile_id, char_key, first_seen, last_seen, in_showcase, latest_snapshot_id)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (pid, new_key, min(at for _, at in snaps), char["last_seen"] if is_current else latest_at,
                 char["in_showcase"] if is_current else 0, latest_id),
            )
            conn.execute(
                """INSERT OR IGNORE INTO character_tags (profile_id, char_key, tag_id)
                   SELECT profile_id, ?, tag_id FROM character_tags WHERE profile_id = ? AND char_key = ?""",
                (new_key, pid, old),
            )
            conn.execute(
                """INSERT OR IGNORE INTO notes (profile_id, char_key, text, updated_at)
                   SELECT profile_id, ?, text, updated_at FROM notes WHERE profile_id = ? AND char_key = ?""",
                (new_key, pid, old),
            )
        for table in ("character_tags", "notes"):
            conn.execute(f"DELETE FROM {table} WHERE profile_id = ? AND char_key = ?", (pid, old))
        if current:
            conn.execute("UPDATE tag_audit SET char_key = ? WHERE profile_id = ? AND char_key = ?", (current, pid, old))
        conn.execute("DELETE FROM characters WHERE profile_id = ? AND char_key = ?", (pid, old))


SCHEMA_V3 = """
ALTER TABLE profiles ADD COLUMN weapon_mode TEXT NOT NULL DEFAULT 'auto';

CREATE TABLE weapon_copies (
    id INTEGER PRIMARY KEY,
    profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    weapon_id TEXT NOT NULL,
    refinement INTEGER NOT NULL,
    level INTEGER NOT NULL,
    ascension INTEGER NOT NULL,
    char_key TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX weapon_copies_profile ON weapon_copies(profile_id);
CREATE UNIQUE INDEX weapon_copies_holder ON weapon_copies(profile_id, char_key) WHERE char_key IS NOT NULL;
"""

SCHEMA_V4 = """
-- A copy the user unlinked from a character: never link it back to that character by itself.
CREATE TABLE weapon_link_blocks (
    profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    char_key TEXT NOT NULL,
    copy_id INTEGER NOT NULL REFERENCES weapon_copies(id) ON DELETE CASCADE,
    PRIMARY KEY (profile_id, char_key, copy_id)
);

-- The user said a character no longer holds the weapon in its latest snapshot (the snapshot is old).
-- Holds until the character is seen in the showcase again (last_seen changes) or holds another weapon.
CREATE TABLE weapon_dismissals (
    profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    char_key TEXT NOT NULL,
    weapon_id TEXT NOT NULL,
    last_seen TEXT,
    PRIMARY KEY (profile_id, char_key)
);
"""

SCHEMA_V5 = """
-- Artifacts from the user's last GOOD import (whole inventory, bag included). Replaced on every import.
CREATE TABLE good_artifacts (
    id INTEGER PRIMARY KEY,
    profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    imported_at TEXT NOT NULL,
    location TEXT NOT NULL DEFAULT '',
    data TEXT NOT NULL
);
CREATE INDEX good_artifacts_profile ON good_artifacts(profile_id);

-- The user unlinked a copy from this character: while it holds this weapon, no copy is added for it by
-- itself, even after that copy is deleted. Cleared when the character holds another weapon or gets linked.
CREATE TABLE weapon_auto_off (
    profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    char_key TEXT NOT NULL,
    weapon_id TEXT NOT NULL,
    PRIMARY KEY (profile_id, char_key)
);
"""

SCHEMA_V6 = """
-- Weapons from the user's last GOOD import (whole inventory, bag included). Replaced with the artifacts on
-- every import. The weapon inventory kept by hand (schema 3-5) is gone: GOOD files carry the real one.
CREATE TABLE good_weapons (
    id INTEGER PRIMARY KEY,
    profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    imported_at TEXT NOT NULL,
    location TEXT NOT NULL DEFAULT '',
    data TEXT NOT NULL
);
CREATE INDEX good_weapons_profile ON good_weapons(profile_id);

DROP TABLE weapon_auto_off;
DROP TABLE weapon_dismissals;
DROP TABLE weapon_link_blocks;
DROP TABLE weapon_copies;
ALTER TABLE profiles DROP COLUMN weapon_mode;
"""

SCHEMA_V7 = """
-- The profile picture the player picked in game (Enka's profilePicture.id); shown next to the name.
ALTER TABLE profiles ADD COLUMN profile_picture INTEGER;
"""

SCHEMA_V8 = """
-- Tag history also records creating, editing and deleting tags. Those rows have no character, and
-- `detail` (JSON) keeps what undo needs: the tag before and after an edit, or the deleted tag and its members.
CREATE TABLE tag_audit_new (
    id INTEGER PRIMARY KEY,
    at TEXT NOT NULL,
    source TEXT NOT NULL,
    action TEXT NOT NULL,
    profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    char_key TEXT,
    tag_id INTEGER,
    tag_name TEXT NOT NULL,
    detail TEXT,
    undone_at TEXT
);
INSERT INTO tag_audit_new (id, at, source, action, profile_id, char_key, tag_id, tag_name, undone_at)
    SELECT id, at, source, action, profile_id, char_key, tag_id, tag_name, undone_at FROM tag_audit;
DROP TABLE tag_audit;
ALTER TABLE tag_audit_new RENAME TO tag_audit;
"""

SCHEMA_V9 = """
CREATE TABLE inventory_uploads (
    profile_id INTEGER PRIMARY KEY REFERENCES profiles(id) ON DELETE CASCADE,
    uploaded_at TEXT NOT NULL
);
CREATE TABLE inventory (
    profile_id INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    key TEXT NOT NULL,
    count INTEGER NOT NULL CHECK (count >= 0),
    PRIMARY KEY (profile_id, key)
);
"""

MIGRATIONS: list = [SCHEMA_V1, [SCHEMA_V2, split_travelers], SCHEMA_V3, SCHEMA_V4, SCHEMA_V5, SCHEMA_V6,
                    SCHEMA_V7, SCHEMA_V8, SCHEMA_V9]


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

    def inventory(self, uid: str) -> dict[str, int]:
        """All GOOD materials, including keys not in the local metadata."""
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT i.key, i.count FROM inventory i JOIN profiles p ON p.id = i.profile_id WHERE p.uid = ?",
                (uid,),
            ).fetchall()
        return {r["key"]: r["count"] for r in rows}

    def inventory_info(self, uid: str) -> dict:
        with self.connect() as conn:
            row = conn.execute(
                """SELECT u.uploaded_at, (SELECT COUNT(*) FROM inventory i WHERE i.profile_id = p.id) AS count
                   FROM profiles p LEFT JOIN inventory_uploads u ON u.profile_id = p.id WHERE p.uid = ?""",
                (uid,),
            ).fetchone()
        return {"count": row["count"], "uploaded_at": row["uploaded_at"]} if row else {"count": 0, "uploaded_at": None}

    def replace_inventory(self, uid: str, materials: dict[str, int], uploaded_at: str) -> None:
        """Replace one profile's material scan atomically, retaining an empty scan's timestamp."""
        if any(not isinstance(k, str) or not k or type(v) is not int or v < 0 for k, v in materials.items()):
            raise ValueError("invalid materials")
        with self.connect() as conn:
            profile = conn.execute("SELECT id FROM profiles WHERE uid = ?", (uid,)).fetchone()
            if profile is None:
                raise ValueError("profile_not_found")
            pid = profile["id"]
            conn.execute("DELETE FROM inventory WHERE profile_id = ?", (pid,))
            conn.executemany("INSERT INTO inventory(profile_id, key, count) VALUES (?, ?, ?)",
                             [(pid, k, v) for k, v in materials.items()])
            conn.execute("""INSERT INTO inventory_uploads(profile_id, uploaded_at) VALUES (?, ?)
                            ON CONFLICT(profile_id) DO UPDATE SET uploaded_at = excluded.uploaded_at""",
                         (pid, uploaded_at))

    def migrate(self) -> None:
        """Bring the schema up to date. Each step runs in one transaction with its user_version bump, so a crash
        halfway leaves the previous version intact instead of a half-applied schema that fails on every start.
        (executescript() would commit before and between its statements.)"""
        conn = sqlite3.connect(self.path, timeout=30, isolation_level=None)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA foreign_keys = ON")
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            for index, step in enumerate(MIGRATIONS[version:], start=version + 1):
                conn.execute("BEGIN IMMEDIATE")
                try:
                    for part in step if isinstance(step, list) else [step]:
                        if callable(part):
                            part(conn)
                        else:
                            for statement in _statements(part):
                                conn.execute(statement)
                    conn.execute(f"PRAGMA user_version = {index}")
                    conn.execute("COMMIT")
                except BaseException:
                    conn.execute("ROLLBACK")
                    raise
        finally:
            conn.close()


def _statements(script: str) -> Iterator[str]:
    """Split a migration script into single statements (sqlite3.complete_statement knows about triggers)."""
    buffer = ""
    for line in script.splitlines(keepends=True):
        buffer += line
        if sqlite3.complete_statement(buffer):
            if buffer.strip():
                yield buffer
            buffer = ""
    if buffer.strip():
        yield buffer
