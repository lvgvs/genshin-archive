"""Weapons from two places: what characters hold in their latest snapshot, and the user's last GOOD import
(the whole inventory, bag included). The app keeps no weapon inventory of its own."""

from __future__ import annotations

from typing import Any

from .meta import TRAVELER_IDS

LEVEL_CAPS = (20, 40, 50, 60, 70, 80)


def ascension_for(level: int) -> int:
    """Lowest ascension that allows this level: 90 -> 6, 80 -> 5, 20 -> 0. GOOD needs a valid pair."""
    return sum(level > cap for cap in LEVEL_CAPS)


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
            "traveler": str(item["data"].get("avatar_id")) in TRAVELER_IDS,
        }
    return holders


def match_weapons(good: list[dict[str, Any]], items: list[dict[str, Any]]
                  ) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """Pair the weapons characters hold in their latest snapshot with GOOD copies.

    Each held weapon absorbs one GOOD copy of the same weapon: one with the same refinement and level if
    there is one, else any. Returns the copies left over and the absorbed copy per character. What is left
    is in the bag, or on a character whose snapshot is older than the GOOD file. It goes into the GOOD
    export unequipped, so Genshin Optimizer doesn't see one copy twice.
    """
    left = list(good)
    matched: dict[str, dict[str, Any]] = {}
    for key, h in holders_from(items).items():
        same = [i for i, w in enumerate(left) if str(w["weapon_id"]) == h["weapon_id"]]
        exact = [i for i in same if (left[i]["refinement"], left[i]["level"]) == (h["refinement"], h["level"])]
        pick = (exact or same or [None])[0]
        if pick is not None:
            matched[key] = left.pop(pick)
    return left, matched


def spare_weapons(good: list[dict[str, Any]], items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """GOOD weapons that are not one of the weapons the characters hold (see match_weapons)."""
    return match_weapons(good, items)[0]
