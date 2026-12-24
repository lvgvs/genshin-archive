"""Weapon inventory a user keeps by hand, linked to the weapons their characters were last seen with.

A profile is in one of two modes:
- "auto": the weapons page lists what the archived characters hold (built from snapshots, nothing stored).
- "manual": the user keeps copies in `weapon_copies`. Each copy can be linked to one character. Links follow
  the characters' latest snapshots: see `WeaponInventory.sync`.
"""

from __future__ import annotations

from typing import Any

from .db import Database, now_iso
from .meta import TRAVELER_IDS

MIN_LEVEL, MAX_LEVEL = 1, 90
MAX_REFINEMENT = 5
LEVEL_CAPS = (20, 40, 50, 60, 70, 80)
DEFAULT_LEVEL = 90
DEFAULT_REFINEMENT = 1


class InventoryError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def ascension_for(level: int) -> int:
    """Lowest ascension that allows this level: 90 -> 6, 80 -> 5, 20 -> 0. GOOD needs a valid pair."""
    return sum(level > cap for cap in LEVEL_CAPS)


def clean_values(refinement: Any, level: Any) -> tuple[int, int]:
    try:
        r, lv = int(refinement), int(level)
    except (TypeError, ValueError) as exc:
        raise InventoryError("weapon_values_invalid") from exc
    if not (1 <= r <= MAX_REFINEMENT and MIN_LEVEL <= lv <= MAX_LEVEL):
        raise InventoryError("weapon_values_invalid")
    return r, lv


def holders_from(items: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Weapon on each archived character's latest snapshot, keyed by character.

    A Traveler element that isn't the latest one is left out: its weapon is the same physical weapon the
    latest element holds, as it was back then.
    """
    holders: dict[str, dict[str, Any]] = {}
    for item in items:
        if item.get("traveler_active") is False:
            continue
        weapon = item["data"].get("weapon")
        if not weapon or weapon.get("id") is None:
            continue
        holders[item["char_key"]] = {
            "char_key": item["char_key"],
            "weapon_id": str(weapon["id"]),
            "level": int(weapon.get("level") or 1),
            "ascension": int(weapon.get("ascension") or 0),
            "refinement": int(weapon.get("refinement") or 1),
            "icon": weapon.get("icon"),
            "name_hash": weapon.get("name_hash"),
            "rarity": weapon.get("rarity"),
            "fetched_at": item.get("fetched_at"),
            "last_seen": item.get("last_seen"),
            "in_showcase": bool(item.get("in_showcase")),
            "traveler": str(item["data"].get("avatar_id")) in TRAVELER_IDS,
            "data": item["data"],
        }
    return holders


def _same_values(copy: dict[str, Any], holder: dict[str, Any]) -> bool:
    return copy["refinement"] == holder["refinement"] and copy["level"] == holder["level"]


def _merged(copy: dict[str, Any], holder: dict[str, Any]) -> tuple[int, int, int]:
    """Refinement, level and ascension never go down in game. A snapshot can be older than what the user
    entered, so a linked copy keeps the higher of its own values and the snapshot's."""
    return (max(copy["refinement"], holder["refinement"]), max(copy["level"], holder["level"]),
            max(copy["ascension"], holder["ascension"]))


class WeaponInventory:
    def __init__(self, db: Database):
        self.db = db

    # ---------------------------------------------------------------- mode

    def mode(self, profile_id: int) -> str:
        with self.db.connect() as conn:
            row = conn.execute("SELECT weapon_mode FROM profiles WHERE id = ?", (profile_id,)).fetchone()
        return row[0] if row else "auto"

    def start_manual(self, profile_id: int, holders: dict[str, dict[str, Any]], seed: bool = True) -> int:
        """Switch to manual mode. With `seed` (the app's only choice), every weapon a character holds becomes a
        linked copy. seed=False is kept for tests of the matching rules."""
        if self.mode(profile_id) == "manual":
            raise InventoryError("inventory_exists")
        with self.db.connect() as conn:
            conn.execute("UPDATE profiles SET weapon_mode = 'manual' WHERE id = ?", (profile_id,))
            conn.execute("DELETE FROM weapon_copies WHERE profile_id = ?", (profile_id,))
            if seed:
                for h in sorted(holders.values(), key=lambda h: h["char_key"]):
                    self._insert(conn, profile_id, h["weapon_id"], h["refinement"], h["level"], h["ascension"],
                                 h["char_key"])
        return len(holders) if seed else 0

    def stop_manual(self, profile_id: int) -> None:
        with self.db.connect() as conn:
            conn.execute("DELETE FROM weapon_link_blocks WHERE profile_id = ?", (profile_id,))
            conn.execute("DELETE FROM weapon_auto_off WHERE profile_id = ?", (profile_id,))
            conn.execute("DELETE FROM weapon_dismissals WHERE profile_id = ?", (profile_id,))
            conn.execute("DELETE FROM weapon_copies WHERE profile_id = ?", (profile_id,))
            conn.execute("UPDATE profiles SET weapon_mode = 'auto' WHERE id = ?", (profile_id,))

    # --------------------------------------------------------------- copies

    def copies(self, profile_id: int) -> list[dict[str, Any]]:
        with self.db.connect() as conn:
            rows = conn.execute("SELECT * FROM weapon_copies WHERE profile_id = ? ORDER BY id",
                                (profile_id,)).fetchall()
        return [dict(r) for r in rows]

    def count(self, profile_id: int) -> int:
        with self.db.connect() as conn:
            return int(conn.execute("SELECT COUNT(*) FROM weapon_copies WHERE profile_id = ?",
                                    (profile_id,)).fetchone()[0])

    def _insert(self, conn: Any, profile_id: int, weapon_id: str, refinement: int, level: int,
                ascension: int | None = None, char_key: str | None = None) -> int:
        cur = conn.execute(
            """INSERT INTO weapon_copies (profile_id, weapon_id, refinement, level, ascension, char_key, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (profile_id, str(weapon_id), refinement, level,
             ascension if ascension is not None else ascension_for(level), char_key, now_iso()),
        )
        return int(cur.lastrowid)

    def _require_manual(self, profile_id: int) -> None:
        if self.mode(profile_id) != "manual":
            raise InventoryError("inventory_not_manual")

    def _free_copy(self, conn: Any, profile_id: int, copy_id: int) -> dict[str, Any]:
        row = conn.execute("SELECT * FROM weapon_copies WHERE id = ? AND profile_id = ?",
                           (copy_id, profile_id)).fetchone()
        if not row:
            raise InventoryError("weapon_copy_not_found")
        if row["char_key"]:
            raise InventoryError("weapon_copy_linked")
        return dict(row)

    def add(self, profile_id: int, weapon_id: str, refinement: Any = DEFAULT_REFINEMENT,
            level: Any = DEFAULT_LEVEL, quantity: Any = 1) -> list[int]:
        self._require_manual(profile_id)
        r, lv = clean_values(refinement, level)
        try:
            n = int(quantity)
        except (TypeError, ValueError) as exc:
            raise InventoryError("weapon_values_invalid") from exc
        if not 1 <= n <= 20:
            raise InventoryError("weapon_values_invalid")
        with self.db.connect() as conn:
            return [self._insert(conn, profile_id, weapon_id, r, lv) for _ in range(n)]

    def update(self, profile_id: int, copy_id: int, refinement: Any, level: Any) -> None:
        """Only free copies can be edited; a linked copy takes its values from the character's snapshot."""
        r, lv = clean_values(refinement, level)
        with self.db.connect() as conn:
            self._free_copy(conn, profile_id, copy_id)
            conn.execute("UPDATE weapon_copies SET refinement = ?, level = ?, ascension = ? WHERE id = ?",
                         (r, lv, ascension_for(lv), copy_id))

    def duplicate(self, profile_id: int, copy_id: int) -> int:
        with self.db.connect() as conn:
            row = conn.execute("SELECT * FROM weapon_copies WHERE id = ? AND profile_id = ?",
                               (copy_id, profile_id)).fetchone()
            if not row:
                raise InventoryError("weapon_copy_not_found")
            return self._insert(conn, profile_id, row["weapon_id"], row["refinement"], row["level"],
                                row["ascension"])

    def delete(self, profile_id: int, copy_id: int) -> None:
        with self.db.connect() as conn:
            self._free_copy(conn, profile_id, copy_id)
            conn.execute("DELETE FROM weapon_copies WHERE id = ?", (copy_id,))

    # ---------------------------------------------------------------- links

    def sync(self, profile_id: int, holders: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
        """Bring links in line with the latest snapshots and return the weapons that still need a decision.

        1. A link stays while the character still holds that weapon; the copy goes up to the snapshot's
           refinement and level when those are higher, never down. Otherwise the link is dropped and the
           copy becomes free.
        2. A character whose weapon has no link gets a free copy with the same weapon, refinement and level.
           Such copies can't be told apart, so the oldest one is used.
        3. A weapon the inventory has no copy of at all becomes a new copy linked to the character (unless the
           user unlinked a copy from that character before).
        4. Everything else is returned with its candidates (free copies of the same weapon with other values)
           for the user to choose from. Nothing is linked by guessing.
        """
        if self.mode(profile_id) != "manual":
            return []
        with self.db.connect() as conn:
            dismissed = self._valid_dismissals(conn, profile_id, holders)
            rows = [dict(r) for r in conn.execute(
                "SELECT * FROM weapon_copies WHERE profile_id = ? ORDER BY id", (profile_id,))]
            linked: set[str] = set()
            for c in rows:
                key = c["char_key"]
                if not key:
                    continue
                h = holders.get(key)
                if h and h["weapon_id"] == c["weapon_id"] and key not in dismissed:
                    linked.add(key)
                    merged = _merged(c, h)
                    if merged != (c["refinement"], c["level"], c["ascension"]):
                        conn.execute("UPDATE weapon_copies SET refinement = ?, level = ?, ascension = ? WHERE id = ?",
                                     (*merged, c["id"]))
                else:
                    conn.execute("UPDATE weapon_copies SET char_key = NULL WHERE id = ?", (c["id"],))
                    c["char_key"] = None
            free = [c for c in rows if not c["char_key"]]
            by_id = {c["id"]: c for c in rows}
            blocked: set[tuple[str, int]] = set()
            for b in conn.execute("SELECT char_key, copy_id FROM weapon_link_blocks WHERE profile_id = ?",
                                  (profile_id,)).fetchall():
                h, c = holders.get(b["char_key"]), by_id.get(b["copy_id"])
                if not h or (c and h["weapon_id"] == c["weapon_id"]):
                    # Kept while the character holds that weapon, and while it isn't in `holders` at all
                    # (a Traveler element that isn't the latest one comes back later).
                    blocked.add((b["char_key"], b["copy_id"]))
                else:  # the character moved on to another weapon: the block has done its job
                    conn.execute("DELETE FROM weapon_link_blocks WHERE profile_id = ? AND char_key = ? AND copy_id = ?",
                                 (profile_id, b["char_key"], b["copy_id"]))
            owned = {c["weapon_id"] for c in rows}
            auto_off = set()
            for a in conn.execute("SELECT char_key, weapon_id FROM weapon_auto_off WHERE profile_id = ?",
                                  (profile_id,)).fetchall():
                h = holders.get(a["char_key"])
                if h is None or h["weapon_id"] == a["weapon_id"]:
                    auto_off.add(a["char_key"])
                else:  # holds another weapon now
                    conn.execute("DELETE FROM weapon_auto_off WHERE profile_id = ? AND char_key = ?",
                                 (profile_id, a["char_key"]))
            pending = []
            for key in sorted(holders):
                if key in linked or key in dismissed:
                    continue
                h = holders[key]
                exact = next((c for c in free if c["weapon_id"] == h["weapon_id"] and _same_values(c, h)
                              and (key, c["id"]) not in blocked), None)
                if exact:
                    conn.execute("UPDATE weapon_copies SET char_key = ?, ascension = ? WHERE id = ?",
                                 (key, max(exact["ascension"], h["ascension"]), exact["id"]))
                    free.remove(exact)
                elif h["weapon_id"] not in owned and key not in auto_off:
                    # The inventory has no copy of this weapon at all, so there is nothing to mix it up with:
                    # it's added. When any copy exists (free or on another character, whose snapshot may be
                    # older than a weapon swap), the user decides.
                    self._insert(conn, profile_id, h["weapon_id"], int(h["refinement"]), int(h["level"]),
                                 int(h["ascension"]), key)
                    owned.add(h["weapon_id"])
                else:
                    pending.append(h)
        return [{**h, "candidates": [c for c in free if c["weapon_id"] == h["weapon_id"]]} for h in pending]

    def _valid_dismissals(self, conn: Any, profile_id: int, holders: dict[str, dict[str, Any]]) -> set[str]:
        """Characters the user said no longer hold their snapshot's weapon, dropping stale entries."""
        valid = set()
        for d in conn.execute("SELECT * FROM weapon_dismissals WHERE profile_id = ?", (profile_id,)).fetchall():
            h = holders.get(d["char_key"])
            if h is None:  # e.g. a Traveler element that isn't the latest one: keep for when it returns
                valid.add(d["char_key"])
            elif h["weapon_id"] == d["weapon_id"] and h["last_seen"] == d["last_seen"]:
                valid.add(d["char_key"])
            else:  # seen in the showcase again or holding another weapon: the new snapshot decides
                conn.execute("DELETE FROM weapon_dismissals WHERE profile_id = ? AND char_key = ?",
                             (profile_id, d["char_key"]))
        return valid

    def dismiss(self, profile_id: int, holder: dict[str, Any]) -> None:
        """The user says the character no longer holds this weapon; its snapshot is older than that."""
        self._require_manual(profile_id)
        with self.db.connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO weapon_dismissals (profile_id, char_key, weapon_id, last_seen) VALUES (?, ?, ?, ?)",
                (profile_id, holder["char_key"], holder["weapon_id"], holder.get("last_seen")),
            )

    def undismiss(self, profile_id: int, char_key: str) -> None:
        with self.db.connect() as conn:
            conn.execute("DELETE FROM weapon_dismissals WHERE profile_id = ? AND char_key = ?", (profile_id, char_key))

    def dismissed(self, profile_id: int, holders: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
        """Holders the user marked as no longer holding their snapshot's weapon (only the current ones)."""
        if self.mode(profile_id) != "manual":
            return []
        with self.db.connect() as conn:
            keys = self._valid_dismissals(conn, profile_id, holders)
        return [{**holders[k], "candidates": []} for k in sorted(keys) if k in holders]

    def status(self, profile_id: int, holders: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
        """Per character holding a weapon: is it matched to a copy, waiting, or marked as not held anymore."""
        if self.mode(profile_id) != "manual":
            return {}
        pending = {p["char_key"] for p in self.sync(profile_id, holders)}
        gone = {d["char_key"] for d in self.dismissed(profile_id, holders)}
        copies = {c["char_key"]: c for c in self.copies(profile_id) if c["char_key"]}
        result: dict[str, dict[str, Any]] = {}
        for key in holders:
            if key in copies:
                result[key] = {"status": "matched", "refinement": copies[key]["refinement"],
                               "level": copies[key]["level"]}
            elif key in gone:
                result[key] = {"status": "not_held_anymore"}
            elif key in pending:
                result[key] = {"status": "unmatched"}
        return result

    def link(self, profile_id: int, holder: dict[str, Any], copy_id: int | None) -> int:
        """Link a character's weapon to a free copy, or to a new copy when `copy_id` is None.

        A chosen copy keeps its values where they are higher than the snapshot's (see `_merged`)."""
        self._require_manual(profile_id)
        with self.db.connect() as conn:
            for table in ("weapon_link_blocks", "weapon_auto_off", "weapon_dismissals"):
                conn.execute(f"DELETE FROM {table} WHERE profile_id = ? AND char_key = ?",  # noqa: S608
                             (profile_id, holder["char_key"]))
            if conn.execute("SELECT 1 FROM weapon_copies WHERE profile_id = ? AND char_key = ?",
                            (profile_id, holder["char_key"])).fetchone():
                raise InventoryError("weapon_already_linked")
            if copy_id is None:
                return self._insert(conn, profile_id, holder["weapon_id"], holder["refinement"], holder["level"],
                                    holder["ascension"], holder["char_key"])
            copy = self._free_copy(conn, profile_id, copy_id)
            if copy["weapon_id"] != holder["weapon_id"]:
                raise InventoryError("weapon_copy_mismatch")
            conn.execute(
                "UPDATE weapon_copies SET char_key = ?, refinement = ?, level = ?, ascension = ? WHERE id = ?",
                (holder["char_key"], *_merged(copy, holder), copy_id),
            )
            return copy_id

    def unlink(self, profile_id: int, copy_id: int) -> str:
        """Free a copy from its character. It won't be linked back to that character by itself; the
        character's weapon waits in the matching list until the user picks a copy. Returns the character."""
        self._require_manual(profile_id)
        with self.db.connect() as conn:
            row = conn.execute("SELECT * FROM weapon_copies WHERE id = ? AND profile_id = ?",
                               (copy_id, profile_id)).fetchone()
            if not row:
                raise InventoryError("weapon_copy_not_found")
            if not row["char_key"]:
                raise InventoryError("weapon_copy_not_linked")
            conn.execute("UPDATE weapon_copies SET char_key = NULL WHERE id = ?", (copy_id,))
            conn.execute("INSERT OR IGNORE INTO weapon_link_blocks (profile_id, char_key, copy_id) VALUES (?, ?, ?)",
                         (profile_id, row["char_key"], copy_id))
            conn.execute("INSERT OR REPLACE INTO weapon_auto_off (profile_id, char_key, weapon_id) VALUES (?, ?, ?)",
                         (profile_id, row["char_key"], row["weapon_id"]))
            return str(row["char_key"])
