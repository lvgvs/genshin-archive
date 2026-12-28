"""Artifacts from two places: what characters wear in their latest snapshot, and the user's last GOOD import
(which has the bag too). A GOOD piece that matches a worn piece is the same artifact and is shown once."""

from __future__ import annotations

from typing import Any

# Flat substats are whole numbers on screen and can differ by one between sources.
TOLERANCE = {"FIGHT_PROP_HP": 1.0, "FIGHT_PROP_ATTACK": 1.0, "FIGHT_PROP_DEFENSE": 1.0,
             "FIGHT_PROP_ELEMENT_MASTERY": 1.0}


def same_artifact(a: dict[str, Any], b: dict[str, Any]) -> bool:
    if (a.get("set_id"), a.get("slot"), a.get("rarity"), a.get("level"), a["main"]["prop"]) != \
            (b.get("set_id"), b.get("slot"), b.get("rarity"), b.get("level"), b["main"]["prop"]):
        return False
    sa, sb = a.get("subs") or [], b.get("subs") or []
    if sorted(s["prop"] for s in sa) != sorted(s["prop"] for s in sb):
        return False
    values = {s["prop"]: float(s["value"] or 0) for s in sb}
    return all(abs(float(s["value"] or 0) - values[s["prop"]]) <= TOLERANCE.get(s["prop"], 0.05) for s in sa)


def unmatched(good: list[dict[str, Any]], worn: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """GOOD pieces that are not one of the worn pieces. Each worn piece absorbs at most one GOOD piece."""
    return match_artifacts(good, worn)[0]


def match_artifacts(good: list[dict[str, Any]], worn: list[dict[str, Any]]
                    ) -> tuple[list[dict[str, Any]], dict[int, dict[str, Any]]]:
    """Pair GOOD pieces with worn pieces. Returns the GOOD pieces left over (the bag) and, by id() of the worn
    piece, the GOOD copy it matched. Snapshots carry no lock flag and no unactivated substat; those come from
    the GOOD copy. A worn piece without one has an unknown lock."""
    left = list(worn)
    bag: list[dict[str, Any]] = []
    matched: dict[int, dict[str, Any]] = {}
    for piece in good:
        hit = next((i for i, w in enumerate(left) if same_artifact(piece, w)), None)
        if hit is None:
            bag.append(piece)
        else:
            matched[id(left.pop(hit))] = piece
    return bag, matched


GOOD_ONLY = ("hidden", "totalRolls", "elixirCrafted", "astralMark")


def lock_state(piece: dict[str, Any], good_copy: dict[str, Any] | None = None, from_good: bool = False) -> str:
    """'locked', 'unlocked' or 'unknown'. Only GOOD files have a lock flag: a GOOD piece knows it, a worn piece
    only through the GOOD copy it matched."""
    source = piece if from_good else good_copy
    if source is None:
        return "unknown"
    return "locked" if source.get("lock") else "unlocked"


def with_good(piece: dict[str, Any], good_copy: dict[str, Any] | None) -> dict[str, Any]:
    """A worn piece with what only its GOOD copy knows: lock, unactivated substat, roll count, initial values."""
    out = {**piece, "lock_state": lock_state(piece, good_copy)}
    if good_copy:
        out.update({k: good_copy[k] for k in GOOD_ONLY if k in good_copy})
        initial = {s["prop"]: s["initial"] for s in good_copy.get("subs") or [] if "initial" in s}
        if initial:
            out["subs"] = [{**s, "initial": initial[s["prop"]]} if s["prop"] in initial else s
                           for s in piece.get("subs") or []]
    return out


def worn_pieces(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Artifacts in latest snapshots. Inactive Traveler elements are skipped (old gear)."""
    return [a for i in items if i.get("traveler_active") is not False for a in i["data"].get("artifacts", [])]
