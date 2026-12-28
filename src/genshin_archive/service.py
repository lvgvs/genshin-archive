"""Core operations shared by the web UI and the MCP server."""

from __future__ import annotations

import asyncio
import json
import re
import sqlite3
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx

from .config import MIN_AUTO_REFRESH, Settings
from .db import Database, now_iso
from .enka import TRAVELER_AVATARS, EnkaError, build_hash, char_key, fetch_profile, parse_avatar, player_info, valid_uid
from .hoyolab_convert import convert as convert_hoyolab
from .hoyolab_convert import is_hoyolab, picked_element, same_build
from .meta import MetaStore

COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}\Z")
DEFAULT_COLORS = ["#e0b04a", "#5fb3d9", "#8fc97a", "#c78ae0", "#e07a6a", "#7a8fe0", "#d9a35f", "#6ad0b8"]
MAX_TAG_NAME = 40
MAX_TAG_DESC = 200
MAX_NOTE = 4000
MAX_AUTO_REFRESH = 7 * 24 * 60


class ArchiveError(Exception):
    """User-facing error; ``code`` is a locale key suffix."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _parse_time(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


class Archive:
    def __init__(self, settings: Settings, db: Database, meta: MetaStore, client: httpx.AsyncClient):
        self.settings = settings
        self.db = db
        self.meta = meta
        self.client = client
        self._locks: dict[str, asyncio.Lock] = {}

    # ------------------------------------------------------------ profiles

    def list_profiles(self) -> list[dict[str, Any]]:
        with self.db.connect() as conn:
            rows = conn.execute(
                """SELECT p.*, (SELECT COUNT(*) FROM characters c WHERE c.profile_id = p.id) AS char_count
                   FROM profiles p ORDER BY p.created_at"""
            ).fetchall()
        return [dict(r) for r in rows]

    def get_profile(self, uid: str) -> dict[str, Any] | None:
        with self.db.connect() as conn:
            row = conn.execute("SELECT * FROM profiles WHERE uid = ?", (uid,)).fetchone()
        return dict(row) if row else None

    def require_profile(self, uid: str) -> dict[str, Any]:
        profile = self.get_profile(uid)
        if not profile:
            raise ArchiveError("profile_not_found")
        return profile

    def add_profile(self, uid: str) -> dict[str, Any]:
        uid = (uid or "").strip()
        if not valid_uid(uid):
            raise ArchiveError("invalid_uid")
        existing = self.get_profile(uid)
        if existing:
            return existing
        with self.db.connect() as conn:
            conn.execute("INSERT INTO profiles (uid, created_at) VALUES (?, ?)", (uid, now_iso()))
        return self.require_profile(uid)

    def delete_profile(self, uid: str) -> None:
        with self.db.connect() as conn:
            conn.execute("DELETE FROM profiles WHERE uid = ?", (uid,))

    def cooldown_seconds(self, profile: dict[str, Any]) -> int:
        next_at = _parse_time(profile.get("next_fetch_at"))
        if not next_at:
            return 0
        return max(0, int((next_at - datetime.now(UTC)).total_seconds()))

    async def refresh(self, uid: str) -> dict[str, Any]:
        """Fetch the showcase from Enka and store a snapshot for every changed character."""
        profile = self.require_profile(uid)
        lock = self._locks.setdefault(uid, asyncio.Lock())
        async with lock:
            profile = self.require_profile(uid)
            wait = self.cooldown_seconds(profile)
            if wait > 0:
                return {"status": "cooldown", "retry_after": wait}
            if self.meta.is_stale():
                try:
                    await self.meta.refresh(self.client)
                except Exception:  # metadata problems must not block the build fetch
                    pass
            now = datetime.now(UTC).replace(microsecond=0)
            try:
                payload = await fetch_profile(self.client, self.settings.enka_base, uid, self.settings.user_agent)
            except EnkaError as exc:
                retry = 60 if exc.code in ("rate_limited", "maintenance", "enka_unavailable") else 0
                with self.db.connect() as conn:
                    conn.execute(
                        "UPDATE profiles SET last_error = ?, next_fetch_at = ? WHERE id = ?",
                        (exc.code, (now + timedelta(seconds=retry)).isoformat() if retry else None, profile["id"]),
                    )
                return {"status": "error", "error": exc.code}

            info = player_info(payload)
            ttl = max(int(payload.get("ttl") or 60), 30)
            avatars = payload.get("avatarInfoList") or []
            details_hidden = not avatars and bool(info["showcase_ids"])
            added: list[str] = []
            unchanged: list[str] = []
            stamp = now.isoformat()
            with self.db.connect() as conn:
                conn.execute(
                    """UPDATE profiles SET nickname = ?, level = ?, world_level = ?, signature = ?,
                       profile_picture = COALESCE(?, profile_picture),
                       last_fetch_at = ?, next_fetch_at = ?, last_error = ? WHERE id = ?""",
                    (
                        info["nickname"], info["level"], info["world_level"], info["signature"],
                        info["profile_picture"], stamp,
                        (now + timedelta(seconds=ttl)).isoformat(),
                        "details_hidden" if details_hidden else None,
                        profile["id"],
                    ),
                )
                conn.execute("UPDATE characters SET in_showcase = 0 WHERE profile_id = ?", (profile["id"],))
                for avatar in avatars:
                    data = parse_avatar(avatar)
                    key = char_key(data)
                    digest = build_hash(data)
                    row = conn.execute(
                        """SELECT s.id, s.hash, s.data, s.raw FROM characters c
                           JOIN snapshots s ON s.id = c.latest_snapshot_id
                           WHERE c.profile_id = ? AND c.char_key = ?""",
                        (profile["id"], key),
                    ).fetchone()
                    # Enka doesn't report a picked element; keep the one an earlier entry knew, never blank it.
                    picks = row and not self.meta.character(str(data["avatar_id"]), data.get("depot")).element
                    element = self.known_element(profile["id"], key, conn) if picks else None
                    stored = {**avatar, "picked_element": element} if element else avatar
                    if row and row["hash"] != digest and is_hoyolab(json.loads(row["raw"])) \
                            and same_build(data, json.loads(row["data"])):
                        # Same build as the HoYoLAB import: keep the entry, store Enka's exact values in it.
                        conn.execute("UPDATE snapshots SET hash = ?, data = ?, raw = ? WHERE id = ?",
                                     (digest, json.dumps(data), json.dumps(stored), row["id"]))
                        row = {"hash": digest}
                    if row and row["hash"] == digest:
                        conn.execute(
                            "UPDATE characters SET last_seen = ?, in_showcase = 1 WHERE profile_id = ? AND char_key = ?",
                            (stamp, profile["id"], key),
                        )
                        unchanged.append(key)
                        continue
                    cur = conn.execute(
                        "INSERT INTO snapshots (profile_id, char_key, fetched_at, hash, data, raw) VALUES (?,?,?,?,?,?)",
                        (profile["id"], key, stamp, digest, json.dumps(data), json.dumps(stored)),
                    )
                    conn.execute(
                        """INSERT INTO characters (profile_id, char_key, first_seen, last_seen, in_showcase,
                                                   latest_snapshot_id)
                           VALUES (?, ?, ?, ?, 1, ?)
                           ON CONFLICT (profile_id, char_key) DO UPDATE SET
                             last_seen = excluded.last_seen, in_showcase = 1,
                             latest_snapshot_id = excluded.latest_snapshot_id""",
                        (profile["id"], key, stamp, stamp, cur.lastrowid),
                    )
                    added.append(key)
            return {
                "status": "ok",
                "new_snapshots": added,
                "unchanged": unchanged,
                "details_hidden": details_hidden,
                "next_refresh_in": ttl,
            }

    async def import_hoyolab(self, uid: str, entries: list[dict[str, Any]], account: dict[str, Any] | None = None
                             ) -> dict[str, Any]:
        """Store every character HoYoLAB returned for this UID. A character whose build matches its
        latest snapshot gets no new entry. Later updates come from Enka as usual."""
        profile = self.get_profile(uid) or self.add_profile(uid)
        if self.meta.is_stale():
            try:
                await self.meta.refresh(self.client)
            except Exception:
                pass
        stamp = datetime.now(UTC).replace(microsecond=0).isoformat()
        added: list[str] = []
        unchanged: list[str] = []
        skipped: list[str] = []
        converted = []
        for entry in entries:
            base = entry.get("base") or {}
            aid = str(base.get("id") or "")
            depot = None
            if aid in TRAVELER_AVATARS:
                depot = self.meta.traveler_depot(aid, [s.get("skill_id") for s in entry.get("skills") or []])
                if depot is None:
                    skipped.append(aid)
                    continue
            info = self.meta.characters.get(f"{aid}-{depot}" if depot is not None else aid) or {}
            promote, curve = None, {}
            if int(base.get("level") or 0) in (20, 40, 50, 60, 70, 80):
                promote, curve = await self.meta.promote_info(self.client, aid)
            weapon = self.meta.weapon_info((entry.get("weapon") or {}).get("id")) or {}
            converted.append((entry, convert_hoyolab(
                entry, depot=depot, proud_map={str(k): v for k, v in (info.get("ProudMap") or {}).items()},
                weapon_icon=weapon.get("icon"), promote=promote, curve=curve)))
        with self.db.connect() as conn:
            if account:
                # HoYoLAB reads the account live, so its name and Adventure Rank replace older ones.
                conn.execute("UPDATE profiles SET nickname = COALESCE(NULLIF(?, ''), nickname),"
                             " level = COALESCE(NULLIF(?, 0), level) WHERE id = ?",
                             (account.get("nickname"), account.get("level"), profile["id"]))
            for entry, data in converted:
                key = char_key(data)
                row = conn.execute(
                    """SELECT s.data FROM characters c JOIN snapshots s ON s.id = c.latest_snapshot_id
                       WHERE c.profile_id = ? AND c.char_key = ?""",
                    (profile["id"], key),
                ).fetchone()
                if row and same_build(data, json.loads(row["data"])):
                    conn.execute("UPDATE characters SET last_seen = ? WHERE profile_id = ? AND char_key = ?",
                                 (stamp, profile["id"], key))
                    unchanged.append(key)
                    continue
                cur = conn.execute(
                    "INSERT INTO snapshots (profile_id, char_key, fetched_at, hash, data, raw) VALUES (?,?,?,?,?,?)",
                    (profile["id"], key, stamp, build_hash(data), json.dumps(data), json.dumps(entry)),
                )
                conn.execute(
                    """INSERT INTO characters (profile_id, char_key, first_seen, last_seen, in_showcase,
                                               latest_snapshot_id)
                       VALUES (?, ?, ?, ?, 0, ?)
                       ON CONFLICT (profile_id, char_key) DO UPDATE SET
                         last_seen = excluded.last_seen, latest_snapshot_id = excluded.latest_snapshot_id""",
                    (profile["id"], key, stamp, stamp, cur.lastrowid),
                )
                added.append(key)
        return {"status": "ok", "new_snapshots": added, "unchanged": unchanged, "skipped": skipped}

    # ---------------------------------------------------------- GOOD import

    def replace_good(self, profile_id: int, artifacts: list[dict[str, Any]] | None,
                     weapons: list[dict[str, Any]] | None, materials: dict[str, int] | None = None) -> str:
        """Store a GOOD import: its artifacts, weapons and materials replace the previous import of this
        profile. None means the file has no such section; the stored one is kept, so a scan of artifacts only
        doesn't wipe the weapons."""
        stamp = now_iso()
        if materials is not None:
            self.db.replace_inventory(self.uid_of(profile_id), materials, stamp)
        with self.db.connect() as conn:
            for table, rows in (("good_artifacts", artifacts), ("good_weapons", weapons)):
                if rows is None:
                    continue
                conn.execute(f"DELETE FROM {table} WHERE profile_id = ?", (profile_id,))  # noqa: S608
                conn.executemany(
                    f"INSERT INTO {table} (profile_id, imported_at, location, data) VALUES (?, ?, ?, ?)",  # noqa: S608
                    [(profile_id, stamp, r.get("location") or "", json.dumps(r)) for r in rows],
                )
        return stamp

    def delete_good(self, profile_id: int) -> None:
        with self.db.connect() as conn:
            conn.execute("DELETE FROM good_artifacts WHERE profile_id = ?", (profile_id,))
            conn.execute("DELETE FROM good_weapons WHERE profile_id = ?", (profile_id,))
            conn.execute("DELETE FROM inventory WHERE profile_id = ?", (profile_id,))
            conn.execute("DELETE FROM inventory_uploads WHERE profile_id = ?", (profile_id,))

    def _good_rows(self, table: str, profile_id: int) -> list[dict[str, Any]]:
        with self.db.connect() as conn:
            rows = conn.execute(f"SELECT imported_at, data FROM {table} WHERE profile_id = ? ORDER BY id",  # noqa: S608
                                (profile_id,)).fetchall()
        return [{**json.loads(r["data"]), "imported_at": r["imported_at"]} for r in rows]

    def good_artifacts(self, profile_id: int) -> list[dict[str, Any]]:
        return self._good_rows("good_artifacts", profile_id)

    def good_weapons(self, profile_id: int) -> list[dict[str, Any]]:
        return self._good_rows("good_weapons", profile_id)

    def uid_of(self, profile_id: int) -> str:
        with self.db.connect() as conn:
            row = conn.execute("SELECT uid FROM profiles WHERE id = ?", (profile_id,)).fetchone()
        if row is None:
            raise ArchiveError("profile_not_found")
        return row["uid"]

    def inventory(self, profile_id: int) -> dict[str, int]:
        """The last GOOD material scan: GOOD key -> count, items the app hides or can't name included."""
        return self.db.inventory(self.uid_of(profile_id))

    def inventory_info(self, profile_id: int) -> dict[str, Any]:
        return self.db.inventory_info(self.uid_of(profile_id))

    # ---------------------------------------------------------- characters

    def list_characters(self, profile_id: int, tag_id: int | None = None) -> list[dict[str, Any]]:
        sql = """SELECT c.*, s.fetched_at, s.data, s.raw FROM characters c
                 JOIN snapshots s ON s.id = c.latest_snapshot_id WHERE c.profile_id = ?"""
        args: list[Any] = [profile_id]
        if tag_id is not None:
            sql += " AND EXISTS (SELECT 1 FROM character_tags t WHERE t.profile_id = c.profile_id" \
                   " AND t.char_key = c.char_key AND t.tag_id = ?)"
            args.append(tag_id)
        with self.db.connect() as conn:
            rows = conn.execute(sql, args).fetchall()
            tag_rows = conn.execute(
                """SELECT ct.char_key, t.id, t.name, t.color FROM character_tags ct
                   JOIN tags t ON t.id = ct.tag_id WHERE ct.profile_id = ? ORDER BY t.position, t.name""",
                (profile_id,),
            ).fetchall()
        tags: dict[str, list[dict[str, Any]]] = {}
        for t in tag_rows:
            tags.setdefault(t["char_key"], []).append({"id": t["id"], "name": t["name"], "color": t["color"]})
        result = []
        for r in rows:
            item = dict(r)
            item["data"] = json.loads(item["data"])
            item["raw"] = json.loads(item["raw"])
            item["tags"] = tags.get(item["char_key"], [])
            result.append(item)
        active = self._active_travelers(profile_id)
        for item in result:
            aid = str(item["data"]["avatar_id"])
            item["traveler_active"] = (active.get(aid) == item["char_key"]) if aid in TRAVELER_AVATARS else None
            if not self.meta.character(aid, item["data"].get("depot")).element and not picked_element(item["raw"]):
                known = self.known_element(profile_id, item["char_key"])
                if known:
                    item["raw"] = {**item["raw"], "picked_element": known}
        return result

    def known_element(self, profile_id: int, char_key: str, conn: sqlite3.Connection | None = None) -> str | None:
        """Newest picked element any entry of this character reports (Manekin, Manekina): entries saved
        before the element was carried over (1.2.0) don't have it themselves."""
        sql = "SELECT raw FROM snapshots WHERE profile_id = ? AND char_key = ? ORDER BY id DESC"
        if conn is None:
            with self.db.connect() as own:
                rows = own.execute(sql, (profile_id, char_key)).fetchall()
        else:
            rows = conn.execute(sql, (profile_id, char_key)).fetchall()
        return next((e for e in (picked_element(json.loads(r["raw"])) for r in rows) if e), None)

    def _active_travelers(self, profile_id: int) -> dict[str, str]:
        """The Traveler element seen most recently, per Traveler avatar. Only that element's weapon and
        artifacts are current; the other elements keep what they had when they were last in the showcase."""
        with self.db.connect() as conn:
            rows = conn.execute(
                """SELECT char_key FROM characters WHERE profile_id = ? AND (char_key LIKE '10000005%'
                   OR char_key LIKE '10000007%') ORDER BY last_seen, latest_snapshot_id""",
                (profile_id,),
            ).fetchall()
        return {r["char_key"].split("-")[0]: r["char_key"] for r in rows}

    def traveler_variants(self, profile_id: int, key: str) -> list[dict[str, Any]]:
        aid = key.split("-")[0]
        if aid not in TRAVELER_AVATARS:
            return []
        return [c for c in self.list_characters(profile_id) if str(c["data"]["avatar_id"]) == aid]

    def get_character(self, profile_id: int, char_key: str) -> dict[str, Any] | None:
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM characters WHERE profile_id = ? AND char_key = ?", (profile_id, char_key)
            ).fetchone()
        return dict(row) if row else None

    def snapshots(self, profile_id: int, char_key: str) -> list[dict[str, Any]]:
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT id, fetched_at, data, raw FROM snapshots WHERE profile_id = ? AND char_key = ? ORDER BY id DESC",
                (profile_id, char_key),
            ).fetchall()
        return [{"id": r["id"], "fetched_at": r["fetched_at"], "data": json.loads(r["data"]), "raw": json.loads(r["raw"])}
                for r in rows]

    def find_char_key(self, profile_id: int, query: str) -> str | None:
        """Match a character by key or by English/Turkish name, ignoring case, spaces and brackets.
        "Traveler (Anemo)", "TravelerAnemo" and the key pick one element; plain "Traveler" picks the active one."""
        query = (query or "").strip()
        if not query:
            return None
        chars = self.list_characters(profile_id)
        for c in chars:
            if c["char_key"] == query:
                return c["char_key"]
        norm = lambda s: re.sub(r"[\W_]+", "", s.casefold())  # noqa: E731
        q = norm(query)
        plain = []
        for c in chars:
            d = c["data"]
            for lang in ("en", "tr"):
                full = self.meta.display_name(d["avatar_id"], d.get("depot"), lang).text
                base = self.meta.char_name(d["avatar_id"], d.get("depot"), lang).text
                if full and norm(full) == q:
                    return c["char_key"]
                if base and norm(base) == q:
                    plain.append(c)
        if plain:
            plain.sort(key=lambda c: c["traveler_active"] is not False, reverse=True)
            return plain[0]["char_key"]
        return None

    # -------------------------------------------------------- auto refresh

    def auto_minutes(self, profile: dict[str, Any]) -> int:
        """The profile's own interval, or AUTO_REFRESH_MINUTES when it has none."""
        return int(profile.get("auto_refresh_minutes") or self.settings.auto_refresh_minutes)

    def set_auto_refresh(self, uid: str, on: bool, minutes: int | None = None) -> None:
        profile = self.require_profile(uid)
        if minutes is not None and not MIN_AUTO_REFRESH <= minutes <= MAX_AUTO_REFRESH:
            raise ArchiveError("auto_minutes_invalid")
        with self.db.connect() as conn:
            conn.execute(
                "UPDATE profiles SET auto_refresh = ?, auto_refresh_minutes = COALESCE(?, auto_refresh_minutes) WHERE id = ?",
                (1 if on else 0, minutes, profile["id"]),
            )

    def auto_refresh_due(self, now: datetime | None = None) -> list[str]:
        now = now or datetime.now(UTC)
        due = []
        for p in self.list_profiles():
            last = _parse_time(p.get("last_fetch_at"))
            every = timedelta(minutes=self.auto_minutes(p))
            if p.get("auto_refresh") and (last is None or now - last >= every) and self.cooldown_seconds(p) == 0:
                due.append(p["uid"])
        return due

    async def run_auto_refresh(self) -> list[str]:
        done = []
        for uid in self.auto_refresh_due():
            try:
                await self.refresh(uid)
                done.append(uid)
            except Exception:  # one failing profile must not stop the others
                continue
        return done

    # ---------------------------------------------------------------- tags

    def list_tags(self, profile_id: int) -> list[dict[str, Any]]:
        with self.db.connect() as conn:
            rows = conn.execute(
                """SELECT t.*, (SELECT COUNT(*) FROM character_tags ct WHERE ct.tag_id = t.id) AS char_count
                   FROM tags t WHERE t.profile_id = ? ORDER BY t.position, t.name""",
                (profile_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    def get_tag(self, profile_id: int, tag_id: int) -> dict[str, Any] | None:
        with self.db.connect() as conn:
            row = conn.execute("SELECT * FROM tags WHERE profile_id = ? AND id = ?", (profile_id, tag_id)).fetchone()
        return dict(row) if row else None

    def find_tag(self, profile_id: int, name: str) -> dict[str, Any] | None:
        wanted = " ".join((name or "").split()).casefold()
        return next((t for t in self.list_tags(profile_id) if t["name"].casefold() == wanted), None)

    def _clean_tag(self, name: str, color: str, description: str) -> tuple[str, str, str]:
        name = " ".join((name or "").split())
        if not name or len(name) > MAX_TAG_NAME:
            raise ArchiveError("tag_name_invalid")
        if not COLOR_RE.match(color or ""):
            raise ArchiveError("tag_color_invalid")
        return name, color.lower(), (description or "").strip()[:MAX_TAG_DESC]

    def _log(self, conn: Any, source: str, action: str, profile_id: int, tag_id: int | None, tag_name: str,
             char_key: str | None = None, detail: dict[str, Any] | None = None) -> None:
        conn.execute(
            """INSERT INTO tag_audit (at, source, action, profile_id, char_key, tag_id, tag_name, detail)
               VALUES (?,?,?,?,?,?,?,?)""",
            (now_iso(), source, action, profile_id, char_key, tag_id, tag_name,
             json.dumps(detail, ensure_ascii=False) if detail is not None else None),
        )

    @staticmethod
    def _fields(tag: dict[str, Any]) -> dict[str, Any]:
        return {"name": tag["name"], "color": tag["color"], "description": tag["description"]}

    def create_tag(self, profile_id: int, name: str, color: str | None = None, description: str = "",
                   source: str = "ui") -> int:
        with self.db.connect() as conn:
            count, top = conn.execute(
                "SELECT COUNT(*), COALESCE(MAX(position), -1) FROM tags WHERE profile_id = ?", (profile_id,)
            ).fetchone()
        name, color, description = self._clean_tag(name, color or DEFAULT_COLORS[count % len(DEFAULT_COLORS)],
                                                   description)
        if self.find_tag(profile_id, name):
            raise ArchiveError("tag_exists")
        with self.db.connect() as conn:
            cur = conn.execute(
                "INSERT INTO tags (profile_id, name, color, description, position) VALUES (?,?,?,?,?)",
                (profile_id, name, color, description, top + 1),
            )
            tag_id = int(cur.lastrowid)
            self._log(conn, source, "create", profile_id, tag_id, name,
                      detail={"name": name, "color": color, "description": description})
            return tag_id

    def update_tag(self, profile_id: int, tag_id: int, name: str, color: str, description: str,
                   source: str = "ui") -> None:
        before = self.get_tag(profile_id, tag_id)
        if not before:
            raise ArchiveError("tag_not_found")
        name, color, description = self._clean_tag(name, color, description)
        other = self.find_tag(profile_id, name)
        if other and other["id"] != tag_id:
            raise ArchiveError("tag_exists")
        after = {"name": name, "color": color, "description": description}
        if after == self._fields(before):
            return  # nothing changed, nothing logged
        with self.db.connect() as conn:
            conn.execute(
                "UPDATE tags SET name = ?, color = ?, description = ? WHERE profile_id = ? AND id = ?",
                (name, color, description, profile_id, tag_id),
            )
            self._log(conn, source, "update", profile_id, tag_id, name,
                      detail={"before": self._fields(before), "after": after})

    def delete_tag(self, profile_id: int, tag_id: int, source: str = "ui") -> dict[str, Any] | None:
        """Delete a tag. Returns what was deleted (with member keys), which the history keeps for undo."""
        tag = self.get_tag(profile_id, tag_id)
        if not tag:
            return None
        position = [t["id"] for t in self.list_tags(profile_id)].index(tag_id)
        with self.db.connect() as conn:
            members = [r[0] for r in conn.execute(
                "SELECT char_key FROM character_tags WHERE profile_id = ? AND tag_id = ? ORDER BY char_key",
                (profile_id, tag_id))]
            deleted = {**self._fields(tag), "position": position, "members": members}
            conn.execute("DELETE FROM tags WHERE profile_id = ? AND id = ?", (profile_id, tag_id))
            self._log(conn, source, "delete", profile_id, tag_id, tag["name"], detail=deleted)
        return deleted

    def move_tag(self, profile_id: int, tag_id: int, direction: int) -> None:
        tags = self.list_tags(profile_id)
        ids = [t["id"] for t in tags]
        if tag_id not in ids:
            return
        i = ids.index(tag_id)
        j = i + (1 if direction > 0 else -1)
        if 0 <= j < len(ids):
            ids[i], ids[j] = ids[j], ids[i]
        with self.db.connect() as conn:
            for pos, tid in enumerate(ids):
                conn.execute("UPDATE tags SET position = ? WHERE id = ?", (pos, tid))

    def set_tag(self, profile_id: int, char_key: str, tag_id: int, on: bool, source: str) -> bool:
        """Add or remove one tag. Returns True when something changed; every change is audited."""
        tag = self.get_tag(profile_id, tag_id)
        if not tag:
            raise ArchiveError("tag_not_found")
        if not self.get_character(profile_id, char_key):
            raise ArchiveError("character_not_found")
        with self.db.connect() as conn:
            if on:
                cur = conn.execute(
                    "INSERT OR IGNORE INTO character_tags (profile_id, char_key, tag_id) VALUES (?,?,?)",
                    (profile_id, char_key, tag_id),
                )
            else:
                cur = conn.execute(
                    "DELETE FROM character_tags WHERE profile_id = ? AND char_key = ? AND tag_id = ?",
                    (profile_id, char_key, tag_id),
                )
            if cur.rowcount:
                self._log(conn, source, "add" if on else "remove", profile_id, tag_id, tag["name"], char_key)
            return bool(cur.rowcount)

    def audit(self, profile_id: int, limit: int = 50) -> list[dict[str, Any]]:
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM tag_audit WHERE profile_id = ? ORDER BY id DESC LIMIT ?", (profile_id, limit)
            ).fetchall()
        out = []
        for r in rows:
            item = dict(r)
            item["detail"] = json.loads(item["detail"]) if item["detail"] else None
            out.append(item)
        return out

    def undo(self, profile_id: int, audit_id: int) -> None:
        """Reverse one history row. Undoing a deletion brings the tag back where it was, with its members;
        undoing an edit restores the old name, colour and description. Raises tag_exists when another tag
        took the name in the meantime."""
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM tag_audit WHERE profile_id = ? AND id = ?", (profile_id, audit_id)
            ).fetchone()
        if not row or row["undone_at"]:
            return
        action, tag_id = row["action"], row["tag_id"]
        detail = json.loads(row["detail"]) if row["detail"] else {}
        current = self.get_tag(profile_id, tag_id) if tag_id is not None else None
        if action in ("add", "remove"):
            if current:
                self.set_tag(profile_id, row["char_key"], tag_id, action == "remove", "undo")
        elif action == "create":
            if current:
                self.delete_tag(profile_id, tag_id, "undo")
        elif action == "update":
            if current:
                old = detail["before"]
                self.update_tag(profile_id, tag_id, old["name"], old["color"], old["description"], "undo")
        elif action == "delete":
            self._restore_tag(profile_id, tag_id, detail)
        with self.db.connect() as conn:
            conn.execute("UPDATE tag_audit SET undone_at = ? WHERE id = ?", (now_iso(), audit_id))

    def _restore_tag(self, profile_id: int, old_id: int, deleted: dict[str, Any]) -> None:
        new_id = self.create_tag(profile_id, deleted["name"], deleted["color"], deleted["description"], "undo")
        with self.db.connect() as conn:
            # Older history rows point at the deleted id; repoint them so their undo works again.
            conn.execute("UPDATE tag_audit SET tag_id = ? WHERE profile_id = ? AND tag_id = ?",
                         (new_id, profile_id, old_id))
            known = {r[0] for r in conn.execute("SELECT char_key FROM characters WHERE profile_id = ?",
                                                (profile_id,))}
            for key in deleted.get("members", []):
                if key in known:
                    conn.execute("INSERT OR IGNORE INTO character_tags (profile_id, char_key, tag_id) VALUES (?,?,?)",
                                 (profile_id, key, new_id))
        ids = [t["id"] for t in self.list_tags(profile_id) if t["id"] != new_id]
        ids.insert(min(deleted.get("position", len(ids)), len(ids)), new_id)
        with self.db.connect() as conn:
            for pos, tid in enumerate(ids):
                conn.execute("UPDATE tags SET position = ? WHERE id = ?", (pos, tid))

    # --------------------------------------------------------------- notes

    def get_note(self, profile_id: int, char_key: str) -> str:
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT text FROM notes WHERE profile_id = ? AND char_key = ?", (profile_id, char_key)
            ).fetchone()
        return row["text"] if row else ""

    def set_note(self, profile_id: int, char_key: str, text: str) -> None:
        text = (text or "").strip()[:MAX_NOTE]
        with self.db.connect() as conn:
            if text:
                conn.execute(
                    """INSERT INTO notes (profile_id, char_key, text, updated_at) VALUES (?,?,?,?)
                       ON CONFLICT (profile_id, char_key) DO UPDATE SET text = excluded.text,
                       updated_at = excluded.updated_at""",
                    (profile_id, char_key, text, now_iso()),
                )
            else:
                conn.execute("DELETE FROM notes WHERE profile_id = ? AND char_key = ?", (profile_id, char_key))
