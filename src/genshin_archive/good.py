"""Export to GOOD (Genshin Open Object Description), the import format of Genshin Optimizer.

Spec: https://frzyc.github.io/genshin-optimizer/#/doc
Keys are the English in-game names in PascalCase with symbols removed.
Only items with resolved English names are exported; the rest are reported as skipped.
"""

from __future__ import annotations

import re
from typing import Any

from .meta import TRAVELER_IDS, MetaStore

GOOD_STATS = {
    "FIGHT_PROP_HP": "hp",
    "FIGHT_PROP_HP_PERCENT": "hp_",
    "FIGHT_PROP_ATTACK": "atk",
    "FIGHT_PROP_ATTACK_PERCENT": "atk_",
    "FIGHT_PROP_DEFENSE": "def",
    "FIGHT_PROP_DEFENSE_PERCENT": "def_",
    "FIGHT_PROP_ELEMENT_MASTERY": "eleMas",
    "FIGHT_PROP_CHARGE_EFFICIENCY": "enerRech_",
    "FIGHT_PROP_HEAL_ADD": "heal_",
    "FIGHT_PROP_CRITICAL": "critRate_",
    "FIGHT_PROP_CRITICAL_HURT": "critDMG_",
    "FIGHT_PROP_PHYSICAL_ADD_HURT": "physical_dmg_",
    "FIGHT_PROP_WIND_ADD_HURT": "anemo_dmg_",
    "FIGHT_PROP_ROCK_ADD_HURT": "geo_dmg_",
    "FIGHT_PROP_ELEC_ADD_HURT": "electro_dmg_",
    "FIGHT_PROP_WATER_ADD_HURT": "hydro_dmg_",
    "FIGHT_PROP_FIRE_ADD_HURT": "pyro_dmg_",
    "FIGHT_PROP_ICE_ADD_HURT": "cryo_dmg_",
    "FIGHT_PROP_GRASS_ADD_HURT": "dendro_dmg_",
}


ELEMENT_KEYS = {"Fire": "Pyro", "Water": "Hydro", "Wind": "Anemo", "Electric": "Electro", "Grass": "Dendro",
                "Ice": "Cryo", "Rock": "Geo"}


def pascal_key(name: str) -> str:
    """'Gladiator's Finale' -> 'GladiatorsFinale', '"The Catch"' -> 'TheCatch'."""
    words = re.sub(r"[^0-9A-Za-z\s]", "", name).split()
    return "".join(w[:1].upper() + w[1:] for w in words)


def export_good(meta: MetaStore, characters: list[dict[str, Any]]) -> tuple[dict[str, Any], list[str]]:
    out_chars, out_weapons, out_arts = [], [], []
    skipped: list[str] = []
    for item in characters:
        data = item["data"]
        aid = data["avatar_id"]
        gear = True
        location = None
        if aid in TRAVELER_IDS:
            # GOOD has one character per Traveler element ("TravelerAnemo") but the gear sits on
            # location "Traveler". Only the active element carries the current weapon and artifacts.
            element = ELEMENT_KEYS.get(meta.character(aid, data.get("depot")).element or "")
            if not element:
                skipped.append(f"character {aid} (Traveler without element)")
                continue
            key = f"Traveler{element}"
            location = "Traveler"
            gear = item.get("traveler_active") is not False
        else:
            name = meta.char_name(aid, data.get("depot"), "en")
            if not name.resolved:
                skipped.append(f"character {aid} (no English name)")
                continue
            key = pascal_key(name.text)  # type: ignore[arg-type]
        info = meta.character(aid, data.get("depot"))
        levels = data.get("skill_levels") or {}
        order = info.skill_order or sorted(int(k) for k in levels)[:3]
        base = [int(levels.get(str(s), 1)) for s in order] + [1, 1, 1]
        out_chars.append({
            "key": key,
            "level": data.get("level", 1),
            "constellation": data.get("constellation", 0),
            "ascension": data.get("ascension", 0),
            "talent": {"auto": base[0], "skill": base[1], "burst": base[2]},
        })
        location = location or key
        weapon = data.get("weapon") if gear else None
        if weapon:
            wname = meta.weapon_name(weapon.get("id"), weapon.get("name_hash"), "en")
            if wname.resolved:
                out_weapons.append({
                    "key": pascal_key(wname.text),  # type: ignore[arg-type]
                    "level": weapon.get("level", 1),
                    "ascension": weapon.get("ascension", 0),
                    "refinement": weapon.get("refinement", 1),
                    "location": location,
                    "lock": False,
                })
            else:
                skipped.append(f"weapon {weapon.get('id')} on {key}")
        for art in data.get("artifacts", []) if gear else []:
            sname = meta.set_name(art.get("set_id"), art.get("set_hash"), "en")
            main = GOOD_STATS.get(art["main"]["prop"] or "")
            if not sname.resolved or not main:
                skipped.append(f"artifact {art.get('slot')} on {key}")
                continue
            out_arts.append({
                "setKey": pascal_key(sname.text),  # type: ignore[arg-type]
                "slotKey": art["slot"],
                "level": art.get("level", 0),
                "rarity": art.get("rarity", 5),
                "mainStatKey": main,
                "location": location,
                "lock": False,
                "substats": [
                    {"key": GOOD_STATS[s["prop"]], "value": s["value"]}
                    for s in art.get("subs", []) if s["prop"] in GOOD_STATS
                ],
            })
    good = {
        "format": "GOOD",
        "version": 2,
        "source": "Genshin Archive",
        "characters": out_chars,
        "weapons": out_weapons,
        "artifacts": out_arts,
    }
    return good, skipped
