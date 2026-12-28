"""Artifact search for MCP: filters, a roll count in the stats the assistant asks for, and a short ranking.

The assistant decides which stats matter for a character; this module only counts. A piece's future depends
on its current substats and the upgrades it has left, not on how it got there, so pieces from a GOOD file
(totals only, no roll history) rank the same way as pieces from Enka.

`useful_rolls` is the value in the asked-for substats divided by the highest single roll of that stat at the
piece's rarity (CD 21.0 on a 5-star piece = 21.0 / 7.77 = 2.7 rolls). It is a count, not damage.
"""

from __future__ import annotations

from typing import Any

SLOTS = ("flower", "plume", "sands", "goblet", "circlet")
SUBSTATS = ("hp", "atk", "def", "hp_", "atk_", "def_", "em", "er", "cr", "cd")
MAIN_STATS = ("hp", "atk", "hp_", "atk_", "def_", "em", "er", "cr", "cd", "heal", "physical_dmg", "pyro_dmg",
              "hydro_dmg", "anemo_dmg", "electro_dmg", "cryo_dmg", "geo_dmg", "dendro_dmg")
LEVELS = ("maxed", "not_maxed", "any")
LOCKS = ("locked", "unlocked", "unknown")
WHERE = ("bag", "worn", "any")
MAX_RESULTS = 50

# Highest single substat roll per rarity (the 100% tier).
MAX_ROLL: dict[int, dict[str, float]] = {
    5: {"hp": 298.75, "atk": 19.45, "def": 23.15, "hp_": 5.83, "atk_": 5.83, "def_": 7.29, "em": 23.31,
        "er": 6.48, "cr": 3.89, "cd": 7.77},
    4: {"hp": 239.0, "atk": 15.56, "def": 18.52, "hp_": 4.66, "atk_": 4.66, "def_": 5.83, "em": 18.65,
        "er": 5.18, "cr": 3.11, "cd": 6.22},
    3: {"hp": 143.4, "atk": 9.34, "def": 11.11, "hp_": 3.5, "atk_": 3.5, "def_": 4.37, "em": 13.99,
        "er": 3.89, "cr": 2.33, "cd": 4.66},
}
MAX_LEVEL = {5: 20, 4: 16, 3: 12, 2: 4, 1: 4}


class SearchError(ValueError):
    """A request that can't match anything, with the reason for the assistant."""


def _keys(values: list[str] | None, allowed: tuple[str, ...], name: str) -> list[str]:
    out = []
    for v in values or []:
        key = str(v).strip().lower()
        if key not in allowed:
            raise SearchError(f"invalid_{name}: {v!r}. Use one of: {', '.join(allowed)}")
        if key not in out:
            out.append(key)
    return out


def check(slot: str | None, main_stat: list[str] | None, required: list[str] | None, useful: list[str] | None,
          level: str, where: str, rarity: int) -> tuple[list[str], list[str], list[str]]:
    """Validate the request. Returns (main stats, required, useful) as clean keys."""
    if slot and slot.strip().lower() not in SLOTS:
        raise SearchError(f"invalid_slot: {slot!r}. Use one of: {', '.join(SLOTS)}")
    if level not in LEVELS:
        raise SearchError(f"invalid_level: {level!r}. Use one of: {', '.join(LEVELS)}")
    if where not in WHERE:
        raise SearchError(f"invalid_where: {where!r}. Use one of: {', '.join(WHERE)}")
    if rarity not in MAX_LEVEL:
        raise SearchError("invalid_rarity: use 5, 4, 3, 2 or 1")
    mains = _keys(main_stat, MAIN_STATS, "main_stat")
    req = _keys(required, SUBSTATS, "required")
    use = [k for k in _keys(useful, SUBSTATS, "useful") if k not in req]
    if len(req) > 4:
        raise SearchError("too_many_required: an artifact has at most 4 substats")
    if mains and all(m in req for m in mains):
        raise SearchError(f"impossible: a substat can't be the same as the main stat ({', '.join(mains)})")
    return mains, req, use


def upgrades_left(piece: dict[str, Any]) -> int:
    rarity = piece.get("rarity") or 5
    level = piece.get("level") or 0
    return max(0, MAX_LEVEL.get(rarity, 20) // 4 - level // 4)


def is_maxed(piece: dict[str, Any]) -> bool:
    return (piece.get("level") or 0) >= MAX_LEVEL.get(piece.get("rarity") or 5, 20)


def subs_of(piece: dict[str, Any], hidden: bool = True) -> dict[str, float]:
    """Substat key -> value, from an artifact view (presenter.artifact_view). With `hidden`, the unactivated
    fourth substat counts too: it is known and the next upgrade turns it on."""
    out = {s["key"]: float(sub.get("value") or 0)
           for s, sub in zip(piece.get("subs_view", []), piece.get("subs", []), strict=False) if s.get("key")}
    if hidden:
        out.update(hidden_of(piece))
    return out


def hidden_of(piece: dict[str, Any]) -> dict[str, float]:
    return {s["key"]: float(sub.get("value") or 0)
            for s, sub in zip(piece.get("hidden_view", []), piece.get("hidden", []), strict=False) if s.get("key")}


def free_upgrades(piece: dict[str, Any]) -> int:
    """Upgrades that can still raise a substat: with an unactivated line, the first one only turns it on."""
    return max(0, upgrades_left(piece) - (1 if piece.get("hidden") else 0))


def score(piece: dict[str, Any], stats: list[str], rarity: int | None = None) -> tuple[int, float]:
    """(how many of `stats` the piece has as substats, their value in rolls). Rolls are counted on the table of
    `rarity` when given (to compare pieces of different rarity), else on the piece's own."""
    subs = subs_of(piece)
    table = MAX_ROLL.get(rarity or piece.get("rarity") or 5, MAX_ROLL[5])
    have = [k for k in stats if k in subs]
    return len(have), sum(subs[k] / table[k] for k in have)


def holder_of(piece: dict[str, Any]) -> tuple[str | None, str | None]:
    """(who wears it, where that comes from): from the character's latest entry, else from the GOOD file."""
    if piece.get("holder"):
        return piece["holder"]["character"], "snapshot"
    good = piece.get("good") or {}
    if good.get("location"):
        return good["location"], "good_file"
    return None, None


def holder_key(piece: dict[str, Any]) -> str | None:
    if piece.get("holder"):
        return piece["holder"]["key"]
    return (piece.get("good") or {}).get("key")


def compact(piece: dict[str, Any], stats: list[str]) -> dict[str, Any]:
    worn_by, source = holder_of(piece)
    out: dict[str, Any] = {
        "slot": piece["slot"], "set": piece["set_name"], "rarity": piece.get("rarity"), "level": piece.get("level"),
        "main": piece["main_key"], "subs": {k: round(v, 1) for k, v in subs_of(piece, hidden=False).items()},
        "lock": piece.get("lock_state") or "unknown",
    }
    hidden = hidden_of(piece)
    if hidden:
        out["unactivated"] = {k: round(v, 1) for k, v in hidden.items()}
    ups = {s["key"]: s["upgrades"] for s in piece.get("subs_view", []) if s.get("upgrades") is not None}
    if ups:
        out["upgrades"] = ups
    if stats:
        lines, rolls = score(piece, stats)
        out["useful_lines"] = f"{lines}/{len(piece.get('subs') or []) + len(hidden)}"
        out["useful_rolls"] = round(rolls, 1)
    out["upgrades_left"] = upgrades_left(piece)
    out["worn_by"] = worn_by
    if source:
        out["worn_by_source"] = source
    return out


def lock_counts(pieces: list[dict[str, Any]]) -> dict[str, int]:
    counts = dict.fromkeys(LOCKS, 0)
    for p in pieces:
        counts[p.get("lock_state") or "unknown"] += 1
    return counts


def summary(pieces: list[dict[str, Any]]) -> dict[str, dict[str, dict[str, int]]]:
    """set -> slot -> main stat -> count."""
    out: dict[str, dict[str, dict[str, int]]] = {}
    for p in pieces:
        by_main = out.setdefault(p["set_name"], {}).setdefault(p["slot"], {})
        by_main[p["main_key"]] = by_main.get(p["main_key"], 0) + 1
    return out


def search(pieces: list[dict[str, Any]], *, slot: str | None = None, set_name: str | None = None,
           main_stat: list[str] | None = None, required: list[str] | None = None, useful: list[str] | None = None,
           level: str = "any", where: str = "any", rarity: int = 5, lock: list[str] | None = None,
           compare: dict[str, dict[str, Any]] | None = None, compare_key: str | None = None) -> dict[str, Any]:
    """Filter and rank artifact views. `compare` is the compared character's pieces by slot. `lock` keeps
    pieces in any of the given lock states."""
    mains, req, use = check(slot, main_stat, required, useful, level, where, rarity)
    locks = _keys(lock, LOCKS, "lock")
    stats = req + use
    slot = slot.strip().lower() if slot else None
    filtered = any([slot, set_name, mains, stats, locks, compare is not None])
    if compare is not None and not stats:
        raise SearchError("compare_with needs required or useful: the stats to compare on")
    min_lines = 0 if req or not use else min(2, len(use))

    def keep(p: dict[str, Any]) -> bool:
        if (p.get("rarity") or 5) != rarity:
            return False
        if slot and p["slot"] != slot:
            return False
        if set_name and set_name.strip().casefold() not in p["set_name"].casefold():
            return False
        if mains and p["main_key"] not in mains:
            return False
        if locks and (p.get("lock_state") or "unknown") not in locks:
            return False
        if level != "any" and is_maxed(p) != (level == "maxed"):
            return False
        worn = holder_of(p)[0] is not None
        if where != "any" and worn != (where == "worn"):
            return False
        subs = subs_of(p)
        if any(k not in subs for k in req):
            return False
        if min_lines and sum(1 for k in use if k in subs) < min_lines:
            return False
        return True

    found = [p for p in pieces if keep(p)]
    result: dict[str, Any] = {}
    if compare is not None:
        if compare_key:
            found = [p for p in found if holder_key(p) != compare_key]
        # The current piece is counted on the candidates' table, so a 4-star piece isn't measured in 4-star rolls.
        current = {s: round(score(p, stats, rarity)[1], 1) for s, p in compare.items()}
        result["compared_with"] = {s: dict(compact(p, stats), useful_rolls=current[s])
                                   for s, p in compare.items() if not slot or s == slot}
        # Kept only if every remaining upgrade going into the asked-for stats would pass the current piece.
        found = [p for p in found if p["slot"] not in current
                 or round(score(p, stats)[1], 1) + free_upgrades(p) > current[p["slot"]]]
    if not filtered:
        return {"total": len(found), "summary": summary(found), "locks": lock_counts(found),
                "hint": "No slot, set, main_stat, required, useful or lock given, so this is a count per set, slot "
                        "and main stat (where, level and rarity are applied). Give one of those to get the pieces."}

    if level == "not_maxed":
        def order(p: dict[str, Any]) -> tuple[Any, ...]:
            lines, rolls = score(p, stats)
            return (-lines, -rolls, -(p.get("level") or 0))
    else:
        def order(p: dict[str, Any]) -> tuple[Any, ...]:
            lines, rolls = score(p, stats)
            return (-rolls, -lines, -(p.get("level") or 0))
    found.sort(key=order)
    result.update(total=len(found), shown=min(len(found), MAX_RESULTS),
                  artifacts=[compact(p, stats) for p in found[:MAX_RESULTS]])
    if len(found) > MAX_RESULTS:
        result["note"] = f"{len(found)} pieces match; the best {MAX_RESULTS} are shown. Narrow the filters for others."
    return result
