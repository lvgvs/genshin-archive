"""MCP access tokens. Each token sees only the profiles it was granted.

Only a SHA-256 hash of the token is stored; the token itself is shown once, when it is created or rotated.
"""

from __future__ import annotations

import hashlib
import secrets
from contextvars import ContextVar
from typing import Any

from .db import Database, now_iso

PREFIX = "ga_"
MAX_NAME = 60

# Profile IDs the current MCP request may use. None means no authenticated request (deny).
current_grants: ContextVar[frozenset[int] | None] = ContextVar("current_grants", default=None)


class TokenError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def new_secret() -> str:
    return PREFIX + secrets.token_urlsafe(32)


class TokenStore:
    def __init__(self, db: Database):
        self.db = db

    def list(self) -> list[dict[str, Any]]:
        with self.db.connect() as conn:
            rows = conn.execute("SELECT * FROM mcp_tokens ORDER BY created_at, id").fetchall()
            grants = conn.execute("SELECT token_id, profile_id FROM mcp_token_profiles").fetchall()
        by_token: dict[int, set[int]] = {}
        for g in grants:
            by_token.setdefault(g["token_id"], set()).add(g["profile_id"])
        return [{**dict(r), "profiles": by_token.get(r["id"], set())} for r in rows]

    def count(self) -> int:
        with self.db.connect() as conn:
            return int(conn.execute("SELECT COUNT(*) FROM mcp_tokens").fetchone()[0])

    def _clean_name(self, name: str) -> str:
        name = " ".join((name or "").split())
        if not name or len(name) > MAX_NAME:
            raise TokenError("token_name_invalid")
        return name

    def create(self, name: str, profile_ids: set[int]) -> str:
        name = self._clean_name(name)
        secret = new_secret()
        with self.db.connect() as conn:
            cur = conn.execute(
                "INSERT INTO mcp_tokens (name, token_hash, hint, created_at) VALUES (?, ?, ?, ?)",
                (name, _hash(secret), secret[-4:], now_iso()),
            )
            self._set_grants(conn, int(cur.lastrowid), profile_ids)
        return secret

    def update(self, token_id: int, name: str, profile_ids: set[int]) -> None:
        name = self._clean_name(name)
        with self.db.connect() as conn:
            if not conn.execute("UPDATE mcp_tokens SET name = ? WHERE id = ?", (name, token_id)).rowcount:
                raise TokenError("token_not_found")
            self._set_grants(conn, token_id, profile_ids)

    def rotate(self, token_id: int) -> str:
        """New secret, same name and profiles. The old secret stops working at once."""
        secret = new_secret()
        with self.db.connect() as conn:
            changed = conn.execute(
                "UPDATE mcp_tokens SET token_hash = ?, hint = ?, rotated_at = ?, last_used_at = NULL WHERE id = ?",
                (_hash(secret), secret[-4:], now_iso(), token_id),
            ).rowcount
        if not changed:
            raise TokenError("token_not_found")
        return secret

    def delete(self, token_id: int) -> None:
        with self.db.connect() as conn:
            conn.execute("DELETE FROM mcp_tokens WHERE id = ?", (token_id,))

    def _set_grants(self, conn: Any, token_id: int, profile_ids: set[int]) -> None:
        conn.execute("DELETE FROM mcp_token_profiles WHERE token_id = ?", (token_id,))
        known = {r[0] for r in conn.execute("SELECT id FROM profiles")}
        for pid in sorted(profile_ids & known):
            conn.execute("INSERT INTO mcp_token_profiles (token_id, profile_id) VALUES (?, ?)", (token_id, pid))

    def authenticate(self, token: str) -> frozenset[int] | None:
        """Profile IDs granted to this token, or None when the token is unknown."""
        if not token.startswith(PREFIX):
            return None
        digest = _hash(token)
        with self.db.connect() as conn:
            row = conn.execute("SELECT id, token_hash FROM mcp_tokens WHERE token_hash = ?", (digest,)).fetchone()
            if not row or not secrets.compare_digest(row["token_hash"], digest):
                return None
            conn.execute("UPDATE mcp_tokens SET last_used_at = ? WHERE id = ?", (now_iso(), row["id"]))
            ids = conn.execute("SELECT profile_id FROM mcp_token_profiles WHERE token_id = ?", (row["id"],)).fetchall()
        return frozenset(r[0] for r in ids)
