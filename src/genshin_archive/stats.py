"""Full combat stats read from Enka's fightPropMap.

IDs come from the Enka API docs (docs/gi/api.md, "FightProp"). The stored snapshot keeps the raw
Enka block, so these are read at display time and old snapshots get the full list too.
"""

from __future__ import annotations

from typing import Any

# (fightProp id, key, is_percent)
PROPS: list[tuple[str, str, bool]] = [
    ("1", "base_hp", False),
    ("2", "hp_flat", False),
    ("3", "hp_percent", True),
    ("2000", "hp", False),
    ("4", "base_atk", False),
    ("5", "atk_flat", False),
    ("6", "atk_percent", True),
    ("2001", "atk", False),
    ("7", "base_def", False),
    ("8", "def_flat", False),
    ("9", "def_percent", True),
    ("2002", "def", False),
    ("28", "em", False),
    ("20", "cr", True),
    ("22", "cd", True),
    ("23", "er", True),
    ("26", "heal", True),
    ("27", "incoming_heal", True),
    ("81", "shield_strength", True),
    ("80", "cd_reduction", True),
    ("30", "physical_dmg", True),
    ("40", "pyro_dmg", True),
    ("42", "hydro_dmg", True),
    ("44", "anemo_dmg", True),
    ("41", "electro_dmg", True),
    ("43", "dendro_dmg", True),
    ("46", "cryo_dmg", True),
    ("45", "geo_dmg", True),
    ("29", "physical_res", True),
    ("50", "pyro_res", True),
    ("52", "hydro_res", True),
    ("54", "anemo_res", True),
    ("51", "electro_res", True),
    ("53", "dendro_res", True),
    ("56", "cryo_res", True),
    ("55", "geo_res", True),
]
PERCENT = {key for _, key, pct in PROPS if pct}

GROUPS: list[tuple[str, list[str]]] = [
    ("advanced", ["em", "cr", "cd", "er", "heal", "incoming_heal", "shield_strength", "cd_reduction"]),
    ("dmg", ["physical_dmg", "pyro_dmg", "hydro_dmg", "anemo_dmg", "electro_dmg", "dendro_dmg", "cryo_dmg",
             "geo_dmg"]),
    ("res", ["physical_res", "pyro_res", "hydro_res", "anemo_res", "electro_res", "dendro_res", "cryo_res",
             "geo_res"]),
]


def full_stats(raw: dict[str, Any] | None) -> dict[str, float]:
    """All known stats. Percent stats are in percent (CRIT Rate 0.532 -> 53.2).

    Enka leaves out some props when they are zero (e.g. Shield Strength), so a missing known prop is 0.
    """
    from .hoyolab_convert import full_stats as hoyolab_stats
    from .hoyolab_convert import is_hoyolab

    if is_hoyolab(raw):
        return hoyolab_stats(raw)  # type: ignore[arg-type]
    fight = (raw or {}).get("fightPropMap") or {}
    if not fight:
        return {}
    out: dict[str, float] = {}
    for pid, key, pct in PROPS:
        value = float(fight.get(pid) or 0)
        out[key] = round(value * 100, 1) if pct else round(value, 1)
    return out


def base_rows(stats: dict[str, float]) -> list[dict[str, Any]]:
    """HP/ATK/DEF split into base, bonus and total, like the in-game details screen."""
    rows = []
    for key in ("hp", "atk", "def"):
        if key in stats and f"base_{key}" in stats:
            rows.append({"key": key, "base": stats[f"base_{key}"], "bonus": round(stats[key] - stats[f"base_{key}"], 1),
                         "total": stats[key]})
    return rows
