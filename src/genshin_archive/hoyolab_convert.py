"""Turn HoYoLAB `character/detail` entries into the archive's snapshot data.

The result has the same shape as `enka.parse_avatar`, so pages, MCP and GOOD export treat both sources
alike. What was checked against Enka for the same account (12 characters): artifact item IDs, set IDs
(HoYoLAB writes 2<set>1), slots, main stats, levels, constellations, weapons and refinements are equal;
substat values are equal except flat stats, which can differ by 1 through rounding. `times` is how often a
substat was upgraded. Differences that are left:

- HoYoLAB doesn't send the character's ascension phase, only the level. It is exact except at 20/40/50/60/
  70/80, where the base HP is compared with Project Amber's growth tables; no match means unknown (None).
- Talent levels include the +3 from constellations 3 and 5. The constellation text names the talent it
  raises, so the bonus is taken off again and kept separately, as Enka does.
- Stats are the rounded numbers HoYoLAB shows.
"""

from __future__ import annotations

import re
from typing import Any

from .artifacts import TOLERANCE
from .enka import SLOT_ORDER

PROPS = {
    1: "FIGHT_PROP_BASE_HP", 2: "FIGHT_PROP_HP", 3: "FIGHT_PROP_HP_PERCENT", 4: "FIGHT_PROP_BASE_ATTACK",
    5: "FIGHT_PROP_ATTACK", 6: "FIGHT_PROP_ATTACK_PERCENT", 7: "FIGHT_PROP_BASE_DEFENSE", 8: "FIGHT_PROP_DEFENSE",
    9: "FIGHT_PROP_DEFENSE_PERCENT", 20: "FIGHT_PROP_CRITICAL", 22: "FIGHT_PROP_CRITICAL_HURT",
    23: "FIGHT_PROP_CHARGE_EFFICIENCY", 26: "FIGHT_PROP_HEAL_ADD", 28: "FIGHT_PROP_ELEMENT_MASTERY",
    30: "FIGHT_PROP_PHYSICAL_ADD_HURT", 40: "FIGHT_PROP_FIRE_ADD_HURT", 41: "FIGHT_PROP_ELEC_ADD_HURT",
    42: "FIGHT_PROP_WATER_ADD_HURT", 43: "FIGHT_PROP_GRASS_ADD_HURT", 44: "FIGHT_PROP_WIND_ADD_HURT",
    45: "FIGHT_PROP_ROCK_ADD_HURT", 46: "FIGHT_PROP_ICE_ADD_HURT",
}
SLOTS = {1: "flower", 2: "plume", 3: "sands", 4: "goblet", 5: "circlet"}
ICON_SUFFIX = {"flower": 4, "plume": 2, "sands": 5, "goblet": 1, "circlet": 3}
# panel key (enka.PANEL_PROPS) -> HoYoLAB property_type; percent values come as "63.3%"
PANEL = {"hp": 2000, "atk": 2001, "def": 2002, "em": 28, "crit_rate": 20, "crit_dmg": 22,
         "energy_recharge": 23, "healing": 26, "physical_dmg": 30, "pyro_dmg": 40, "electro_dmg": 41,
         "hydro_dmg": 42, "dendro_dmg": 43, "anemo_dmg": 44, "geo_dmg": 45, "cryo_dmg": 46}
ELEMENTS = {"Pyro": "Fire", "Hydro": "Water", "Anemo": "Wind", "Electro": "Electric", "Dendro": "Grass",
            "Cryo": "Ice", "Geo": "Rock"}
# Highest ascension phase reachable below each level cap; at the cap itself both are possible.
BOUNDARIES = {20: (0, 1), 40: (1, 2), 50: (2, 3), 60: (3, 4), 70: (4, 5), 80: (5, 6)}
TAG_RE = re.compile(r"\{[^}]*\}|<[^>]+>")


def is_hoyolab(raw: dict[str, Any] | None) -> bool:
    return bool(raw) and "relics" in raw and "base" in raw  # type: ignore[operator]


def picked_element(raw: dict[str, Any] | None) -> str | None:
    """Element of a character whose element the player picks (Manekin, Manekina), as HoYoLAB names it.
    HoYoLAB snapshots have it in `base`; Enka snapshots don't report it, so it is carried over into them
    as `picked_element` from the entry they follow."""
    if not isinstance(raw, dict):
        return None
    base = raw.get("base")
    return (base or {}).get("element") if isinstance(base, dict) and base.get("element") else raw.get("picked_element")


def number(text: Any) -> float | None:
    if text in (None, ""):
        return None
    try:
        return float(str(text).rstrip("%"))
    except ValueError:
        return None


def _props(char: dict[str, Any]) -> dict[int, dict[str, Any]]:
    out: dict[int, dict[str, Any]] = {}
    for group in ("element_properties", "extra_properties", "selected_properties", "base_properties"):
        for p in char.get(group) or []:
            out[int(p["property_type"])] = p
    return out


def ascension(level: int, base_hp: float | None, promote: dict[str, Any] | None, curve: dict[str, Any]) -> int | None:
    """Ascension phase from level; at a level cap from the base HP (character only, no weapon or bonus)."""
    if level >= 81:
        return 6
    for cap, (low, high) in BOUNDARIES.items():
        if level < cap:
            return low
        if level == cap:
            if not promote or base_hp is None:
                return None
            factor = ((curve.get(str(level)) or {}).get("curveInfos") or {}).get(promote["curve"])
            if factor is None:
                return None
            hits = [a for a in (low, high)
                    if abs(promote["init"] * factor + float(promote["adds"].get(str(a), 0)) - base_hp) <= 1.0]
            return hits[0] if len(hits) == 1 else None
    return None


def _talent_bonus(char: dict[str, Any]) -> dict[int, int]:
    """+3 per active constellation that names a talent ("Increases the Level of X by 3")."""
    active = [s for s in char.get("skills") or [] if s.get("skill_type") == 1]
    bonus: dict[int, int] = {}
    for con in char.get("constellations") or []:
        if not con.get("is_actived"):
            continue
        text = TAG_RE.sub("", con.get("effect") or "")
        m = re.search(r"Increases the Level of (.+?) by (\d+)", text)
        if not m:
            continue
        target = m.group(1)
        hits = sorted((s for s in active if s.get("name") and s["name"] in target), key=lambda s: -len(s["name"]))
        if hits:
            bonus[int(hits[0]["skill_id"])] = bonus.get(int(hits[0]["skill_id"]), 0) + int(m.group(2))
    return bonus


def convert(char: dict[str, Any], *, depot: int | None, proud_map: dict[str, int], weapon_icon: str | None,
            promote: dict[str, Any] | None, curve: dict[str, Any]) -> dict[str, Any]:
    """One HoYoLAB character as archive snapshot data. `depot` is only for the Traveler."""
    base = char["base"]
    props = _props(char)
    level = int(base.get("level") or 1)
    bonus = _talent_bonus(char)
    levels: dict[str, int] = {}
    extra: dict[str, int] = {}
    for s in char.get("skills") or []:
        if s.get("skill_type") != 1:
            continue
        sid = int(s["skill_id"])
        add = bonus.get(sid, 0)
        levels[str(sid)] = int(s.get("level") or 1) - add
        if add:
            # Enka keys the bonus by the talent's proud skill ID; without it (character not in the Enka
            # store yet) the skill ID is kept as "s<id>" so the bonus isn't lost.
            extra[str(proud_map[str(sid)]) if str(sid) in proud_map else f"s{sid}"] = add
    panel = {}
    for key, pid in PANEL.items():
        value = number((props.get(pid) or {}).get("final"))
        if value is None:
            continue
        pct = str((props.get(pid) or {}).get("final", "")).endswith("%")
        panel[key] = round(value / 100, 4) if pct else value
    hp = props.get(2000) or {}
    w = char.get("weapon") or {}
    sub = w.get("sub_property") or None
    data: dict[str, Any] = {
        "avatar_id": str(base["id"]),
        "depot": depot,
        "costume_id": None,
        "level": level,
        "ascension": ascension(level, number(hp.get("base")), promote, curve),
        "constellation": int(base.get("actived_constellation_num") or 0),
        "friendship": int(base.get("fetter") or 0),
        "skill_levels": levels,
        "skill_extra": extra,
        "panel": panel,
        "weapon": {
            "id": w.get("id"),
            "name_hash": None,
            "icon": weapon_icon,
            "rarity": w.get("rarity"),
            "level": int(w.get("level") or 1),
            "ascension": int(w.get("promote_level") or 0),
            "refinement": int(w.get("affix_level") or 1),
            "base_atk": number((w.get("main_property") or {}).get("final")),
            "substat": {"prop": PROPS.get(int(sub["property_type"])), "value": number(sub.get("final"))}
            if sub else None,
        } if w else None,
        "artifacts": [],
    }
    for r in char.get("relics") or []:
        slot = SLOTS.get(int(r.get("pos") or 0))
        set_raw = str((r.get("set") or {}).get("id") or "")
        set_id = int(set_raw[1:-1]) if len(set_raw) > 2 and set_raw.isdigit() else None
        subs = r.get("sub_property_list") or []
        data["artifacts"].append({
            "slot": slot,
            "set_id": set_id,
            "set_hash": None,
            "icon": f"UI_RelicIcon_{set_id}_{ICON_SUFFIX[slot]}" if set_id and slot else None,
            "rarity": r.get("rarity"),
            "level": int(r.get("level") or 0),
            "main": {"prop": PROPS.get(int((r.get("main_property") or {}).get("property_type") or 0)),
                     "value": number((r.get("main_property") or {}).get("value"))},
            "subs": [{"prop": PROPS.get(int(s["property_type"])), "value": number(s.get("value"))} for s in subs],
            "rolls": sum(int(s.get("times") or 0) + 1 for s in subs),
        })
    data["artifacts"].sort(key=lambda a: SLOT_ORDER.index(a["slot"]) if a["slot"] in SLOT_ORDER else 99)
    return data


def substat_upgrades(raw: dict[str, Any]) -> dict[str, list[int | None]]:
    out: dict[str, list[int | None]] = {}
    for r in raw.get("relics") or []:
        slot = SLOTS.get(int(r.get("pos") or 0))
        if slot:
            out[slot] = [int(s["times"]) if s.get("times") is not None else None for s in r.get("sub_property_list") or []]
    return out


def full_stats(raw: dict[str, Any]) -> dict[str, float]:
    """The stats HoYoLAB shows. Only totals and the base HP/ATK/DEF; no flat/percent split."""
    from .stats import PROPS as STAT_PROPS

    props = _props(raw)
    out: dict[str, float] = {}
    for pid, key, _pct in STAT_PROPS:
        p = props.get(int(pid))
        if p is not None:
            value = number(p.get("final"))
            if value is not None:
                out[key] = value
    for pid, key in ((2000, "base_hp"), (2001, "base_atk"), (2002, "base_def")):
        value = number((props.get(pid) or {}).get("base"))
        if value is not None:
            out[key] = value
    return out


def same_build(a: dict[str, Any], b: dict[str, Any]) -> bool:
    """True when two snapshots (any source) describe the same build. Ignores what one source lacks
    (name hashes, costume, unknown ascension), the stat panel (HoYoLAB rounds it) and flat substat
    rounding (±1)."""
    for key in ("avatar_id", "level", "constellation", "friendship"):
        if a.get(key) != b.get(key):
            return False
    if a.get("ascension") is not None and b.get("ascension") is not None and a["ascension"] != b["ascension"]:
        return False

    la, lb = a.get("skill_levels") or {}, b.get("skill_levels") or {}
    # Bonus keys can be proud skill IDs or "s<skill id>" (see convert), so only the bonuses are compared.
    if any(int(la[k]) != int(lb[k]) for k in la.keys() & lb.keys()) or \
            sorted(int(v) for v in (a.get("skill_extra") or {}).values()) != \
            sorted(int(v) for v in (b.get("skill_extra") or {}).values()):
        return False
    wa, wb = a.get("weapon") or {}, b.get("weapon") or {}
    if any(str(wa.get(k)) != str(wb.get(k)) for k in ("id", "level", "ascension", "refinement")):
        return False
    arts_a = {x["slot"]: x for x in a.get("artifacts") or []}
    arts_b = {x["slot"]: x for x in b.get("artifacts") or []}
    if arts_a.keys() != arts_b.keys():
        return False
    for slot, x in arts_a.items():
        y = arts_b[slot]
        if (x.get("set_id"), x.get("rarity"), x.get("level"), x["main"]["prop"]) != \
                (y.get("set_id"), y.get("rarity"), y.get("level"), y["main"]["prop"]):
            return False
        if [s["prop"] for s in x.get("subs", [])] != [s["prop"] for s in y.get("subs", [])]:
            return False
        for s, t in zip(x.get("subs", []), y.get("subs", []), strict=True):
            if abs(float(s["value"] or 0) - float(t["value"] or 0)) > TOLERANCE.get(s["prop"], 0.05):
                return False
    return True
