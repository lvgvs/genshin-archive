"""Upgrade costs: character level, ascension and talents, weapon level and ascension.

Level EXP comes from the bundled tables (scripts/build_static_data.py). Ascension and talent costs come from
Project Amber, one page per character or weapon (MetaStore.cost_info). Mora: a character spends 1 Mora per
5 EXP, a weapon 1 Mora per 10 EXP. Above level 90 a character needs Masterless Stella Fortuna, one for 95 and
two more for 100, and no EXP or Mora.
"""

from __future__ import annotations

from functools import cache
from typing import Any

from .meta import load_static

STELLA = "104300"
STELLA_STEPS = {95: 1, 100: 2}
MAX_TALENT = 10
MORA_PER_EXP = {"avatar": 5, "weapon": 10}


class CostError(ValueError):
    """A target that can't be reached from the current state (for example a lower level)."""


@cache
def _static() -> dict[str, Any]:
    return load_static()


def exp_items(kind: str) -> list[tuple[str, int]]:
    """EXP items of one kind, biggest first: [("104003", 20000), ...]."""
    items = [(k, v["exp"]) for k, v in _static()["exp_items"].items() if v["kind"] == kind]
    return sorted(items, key=lambda i: -i[1])


def level_exp(kind: str, start: int, end: int, rarity: int = 5) -> int:
    """EXP to go from level `start` to `end` (both at most 90)."""
    table = _static()["avatar_exp" if kind == "avatar" else "weapon_exp"]
    total = 0
    for level in range(start, min(end, 90)):
        row = table[str(level)]
        total += row if kind == "avatar" else row[max(1, min(rarity, 5)) - 1]
    return total


def exp_books(kind: str, exp: int) -> dict[str, int]:
    """Fewest items for `exp`: the biggest items first, the smallest one rounded up for the rest."""
    items = exp_items(kind)
    result: dict[str, int] = {}
    left = exp
    for n, (item, value) in enumerate(items):
        count = -(-left // value) if n == len(items) - 1 else left // value
        if count:
            result[item] = count
            left -= count * value
    return result


def caps(info: dict[str, Any], kind: str) -> list[int]:
    """Level cap of each ascension phase: [20, 40, 50, 60, 70, 80, 90]."""
    caps = [p["cap"] for p in info.get("promote") or []]
    return caps or ([20, 40, 50, 60, 70, 80, 90] if kind == "avatar" else [])


def targets(info: dict[str, Any], kind: str, level: int, phase: int) -> list[dict[str, Any]]:
    """Every level target after the current state, as the game offers them: 80, then 80 ascended, then 90."""
    result = []
    levels = caps(info, kind)
    for p, cap in enumerate(levels):
        low = levels[p - 1] if p else 1
        for lv in range(low + (1 if p else 0), cap + 1):
            if (lv, p) > (level, phase) and lv >= level and p >= phase:
                result.append({"level": lv, "phase": p, "cap": cap})
        if p + 1 < len(levels) and (cap, p + 1) > (level, phase) and cap >= level:
            result.append({"level": cap, "phase": p + 1, "cap": levels[p + 1]})
    if kind == "avatar" and levels and levels[-1] == 90:
        result += [{"level": lv, "phase": len(levels) - 1, "cap": lv} for lv in STELLA_STEPS if lv > level]
    return result


def calculate(kind: str, info: dict[str, Any], *, level: int, phase: int, target_level: int,
              target_phase: int | None = None, rarity: int = 5, talents: list[int] | None = None,
              target_talents: list[int] | None = None) -> dict[str, Any]:
    """Items (by Project Amber ID), Mora and EXP to go from the current state to the target."""
    levels = caps(info, kind)
    last = len(levels) - 1
    if target_phase is None:
        target_phase = next((p for p, cap in enumerate(levels) if cap >= min(target_level, 90)), last)
    if not 0 <= phase <= last or not 0 <= target_phase <= last:
        raise CostError("phase")
    top = 100 if kind == "avatar" and levels[-1] == 90 else levels[-1]
    if not 1 <= level <= top or not 1 <= target_level <= top:
        raise CostError("level")
    if target_level > 90 and target_level not in STELLA_STEPS:
        raise CostError("level")
    if target_level < level or target_phase < phase or min(target_level, 90) > levels[target_phase]:
        raise CostError("target")
    items: dict[str, int] = {}
    mora = 0

    def add(cost: dict[str, int], coins: int) -> None:
        nonlocal mora
        for item, n in cost.items():
            items[item] = items.get(item, 0) + n
        mora += coins

    exp = level_exp(kind, level, target_level, rarity) if level < 90 else 0
    books = exp_books(kind, exp)
    book_exp = sum(n * dict(exp_items(kind))[item] for item, n in books.items())
    add(books, book_exp // MORA_PER_EXP[kind])
    for p in info.get("promote") or []:
        if phase < p["phase"] <= target_phase:
            add(p["items"], p["mora"])
    if kind == "avatar":
        for lv, n in STELLA_STEPS.items():
            if level < lv <= target_level:
                add({STELLA: n}, 0)
        now = list(talents or [1, 1, 1])
        goal = list(target_talents or now)
        table = info.get("talents") or []
        if len(goal) != len(now) or any(not 1 <= g <= MAX_TALENT or g < c for c, g in zip(now, goal, strict=True)):
            raise CostError("talent")
        for t, (c, g) in enumerate(zip(now, goal, strict=True)):
            for lv in range(c + 1, g + 1):
                step = table[t].get(str(lv)) if t < len(table) else None
                if step:
                    add(step["items"], step["mora"])
    return {"items": items, "mora": mora, "exp": exp}
