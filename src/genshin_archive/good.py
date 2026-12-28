"""Export to GOOD (Genshin Open Object Description), the import format of Genshin Optimizer.

Spec: https://frzyc.github.io/genshin-optimizer/#/doc
Keys are the English in-game names in PascalCase with symbols removed.
Only items with resolved English names are exported; the rest are reported as skipped.
"""

from __future__ import annotations

import math
import re
from typing import Any

from .artifacts import with_good
from .good_keys import GoodKeys
from .meta import TRAVELER_IDS, MetaStore
from .weapons import ascension_for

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


# Names whose GO key isn't plain PascalCase of the English name. Empty today: the weekly key check
# (scripts/check_good_keys.py) found no such case; add entries here when it reports one.
KEY_OVERRIDES: dict[str, str] = {}


def good_key(name: str) -> str:
    return KEY_OVERRIDES.get(name) or pascal_key(name)


def pascal_key(name: str) -> str:
    """'Gladiator's Finale' -> 'GladiatorsFinale', '"The Catch"' -> 'TheCatch'."""
    words = re.sub(r"[^0-9A-Za-z\s]", "", name).split()
    return "".join(w[:1].upper() + w[1:] for w in words)


def _add_artifact(meta: MetaStore, keys: GoodKeys, art: dict[str, Any], location: str, where: str,
                  out: list[dict[str, Any]], skipped: list[str]) -> None:
    sname = meta.set_name(art.get("set_id"), art.get("set_hash"), "en")
    set_key = good_key(sname.text) if sname.resolved else None  # type: ignore[arg-type]
    main = GOOD_STATS.get(art["main"]["prop"] or "")
    if not set_key or not main:
        skipped.append(f"artifact {art.get('slot')} {where} (unknown set or main stat)")
        return
    if keys.known and set_key not in keys.sets:
        skipped.append(f"artifact {art.get('slot')} {where}: set {set_key} not in Genshin Optimizer yet")
        return
    out.append({
        "setKey": set_key,
        "slotKey": art["slot"],
        "level": art.get("level") or 0,
        "rarity": art.get("rarity") or 5,
        "mainStatKey": main,
        "location": location,
        "lock": bool(art.get("lock")),
        "substats": _good_subs(art.get("subs")),
    })
    hidden = _good_subs(art.get("hidden"))
    if hidden:
        out[-1]["unactivatedSubstats"] = hidden
    for field in GOOD_EXTRA:
        if art.get(field) is not None:
            out[-1][field] = art[field]


def _good_subs(subs: Any) -> list[dict[str, Any]]:
    result = []
    for s in subs or []:
        if s["prop"] in GOOD_STATS:
            row = {"key": GOOD_STATS[s["prop"]], "value": s["value"]}
            if s.get("initial") is not None:
                row["initialValue"] = s["initial"]
            result.append(row)
    return result


def export_good(meta: MetaStore, characters: list[dict[str, Any]],
                free_weapons: list[dict[str, Any]] | None = None,
                bag: list[dict[str, Any]] | None = None,
                held_locks: dict[str, bool] | None = None,
                worn_good: dict[int, dict[str, Any]] | None = None,
                materials: dict[str, int] | None = None) -> tuple[dict[str, Any], list[str]]:
    """Build a GOOD document. Returns it with a list of what was left out and why.

    `held_locks` is the lock flag of the GOOD copy each character's weapon was matched to
    (weapons.match_weapons), so a round trip through Genshin Optimizer keeps weapons locked. `worn_good` does
    the same for worn artifacts: the GOOD copy of each worn piece by its id() (artifacts.match_artifacts), for
    the lock and the fields only GOOD has. `materials` is the stored material scan, written back as it came, hidden items
    and keys the app doesn't know included.

    When Genshin Optimizer's key lists are available, every key is checked against them: an unknown
    character is left out (its gear is exported unequipped), an unknown weapon or artifact set is left out.
    GO would otherwise reject the character/weapon or turn the artifact into a different set.
    """
    keys: GoodKeys = meta.good_keys
    out_chars, out_weapons, out_arts = [], [], []
    skipped: list[str] = []
    if not keys.known:
        skipped.append("Genshin Optimizer key lists not loaded yet; keys were not checked")
    for item in characters:
        data = item["data"]
        aid = data["avatar_id"]
        gear = True
        export_char = True
        if aid in TRAVELER_IDS:
            # GOOD has one character per Traveler element ("TravelerAnemo") but the gear sits on
            # location "Traveler". Only the element of the latest snapshot carries the current gear.
            element = ELEMENT_KEYS.get(meta.character(aid, data.get("depot")).element or "")
            gear = item.get("traveler_active") is not False
            if element:
                key, location = f"Traveler{element}", "Traveler"
            else:
                skipped.append(f"character {aid} (Traveler without element; its gear is exported unequipped)")
                key, location, export_char = f"#{aid}", "", False
        else:
            name = meta.char_name(aid, data.get("depot"), "en")
            if name.resolved:
                key = good_key(name.text)  # type: ignore[arg-type]
                location = key
            else:
                # Its weapon and artifacts still go out, unequipped: they are real items in the inventory.
                skipped.append(f"character {aid} (no English name; its gear is exported unequipped)")
                key, location, export_char = f"#{aid}", "", False
        if export_char and keys.known and key not in keys.characters:
            skipped.append(f"character {key} (not in Genshin Optimizer yet; its gear is exported unequipped)")
            location = ""
        elif export_char:
            info = meta.character(aid, data.get("depot"))
            levels = data.get("skill_levels") or {}
            order = info.skill_order or sorted(int(k) for k in levels)[:3]
            base = [int(levels.get(str(s), 1)) for s in order] + [1, 1, 1]
            out_chars.append({
                "key": key,
                "level": data.get("level") or 1,
                "constellation": data.get("constellation") or 0,
                "ascension": data["ascension"] if data.get("ascension") is not None
                else ascension_for(int(data.get("level") or 1)),
                "talent": {"auto": base[0], "skill": base[1], "burst": base[2]},
            })
        if not gear:
            continue
        weapon = data.get("weapon")
        if weapon:
            wname = meta.weapon_name(weapon.get("id"), weapon.get("name_hash"), "en")
            wkey = good_key(wname.text) if wname.resolved else None  # type: ignore[arg-type]
            if not wkey:
                skipped.append(f"weapon {weapon.get('id')} on {key} (no English name)")
            elif keys.known and wkey not in keys.weapons:
                skipped.append(f"weapon {wkey} on {key} (not in Genshin Optimizer yet)")
            else:
                out_weapons.append({
                    "key": wkey,
                    "level": weapon.get("level") or 1,
                    "ascension": weapon.get("ascension") or 0,
                    "refinement": weapon.get("refinement") or 1,
                    "location": location,
                    "lock": bool((held_locks or {}).get(item["char_key"])),
                })
        for art in data.get("artifacts", []):
            copy = (worn_good or {}).get(id(art))
            worn = {**with_good(art, copy), "lock": bool(copy and copy.get("lock"))}
            _add_artifact(meta, keys, worn, location, f"on {key}", out_arts, skipped)
    for copy in free_weapons or []:
        # Weapons from the last GOOD import that no snapshot shows (see weapons.spare_weapons): unequipped.
        wname = meta.weapon_name(copy["weapon_id"], None, "en")
        wkey = good_key(wname.text) if wname.resolved else None  # type: ignore[arg-type]
        if not wkey:
            skipped.append(f"weapon {copy['weapon_id']} from GOOD import (no English name)")
        elif keys.known and wkey not in keys.weapons:
            skipped.append(f"weapon {wkey} from GOOD import (not in Genshin Optimizer yet)")
        else:
            out_weapons.append({
                "key": wkey,
                "level": copy["level"],
                "ascension": copy["ascension"],
                "refinement": copy["refinement"],
                "location": "",
                "lock": bool(copy.get("lock")),
            })
    for art in bag or []:
        # Pieces from the last GOOD import that no snapshot shows (bag, or gear on a character whose snapshot
        # is older): unequipped, so Genshin Optimizer doesn't put two pieces in one slot.
        _add_artifact(meta, keys, art, "", "from GOOD import", out_arts, skipped)
    good = {
        "format": "GOOD",
        "version": 3,
        "source": "Genshin Archive",
        "characters": out_chars,
        "weapons": out_weapons,
        "artifacts": out_arts,
    }
    if materials:
        good["materials"] = dict(materials)
    return good, skipped


# ------------------------------------------------------------------ import

# Other GOOD artifact fields the app keeps and writes back: name -> type.
GOOD_EXTRA: dict[str, type] = {"totalRolls": int, "elixirCrafted": bool, "astralMark": bool}
FLAT_PROPS = {"FIGHT_PROP_HP", "FIGHT_PROP_ATTACK", "FIGHT_PROP_DEFENSE", "FIGHT_PROP_ELEMENT_MASTERY"}
PROP_OF_GOOD = {v: k for k, v in GOOD_STATS.items()}
SLOT_KEYS = ("flower", "plume", "sands", "goblet", "circlet")
ICON_SUFFIX = {"flower": 4, "plume": 2, "sands": 5, "goblet": 1, "circlet": 3}
MAX_GOOD_BYTES = 20 * 1024 * 1024


class GoodImportError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _half_up(value: float, digits: int) -> float:
    scale = 10 ** digits
    return math.floor(value * scale + 0.5) / scale


def main_value(curve: dict[str, Any], rarity: int, level: int, prop: str) -> float | None:
    """Main stat value as the game shows it. GOOD leaves it out; Project Amber's artifact level curve has it.
    Checked against every artifact of a real account (Enka and HoYoLAB)."""
    try:
        raw = float(curve["ranked"][str(rarity)][str(level + 1)][prop])
    except (KeyError, TypeError, ValueError):
        return None
    return _half_up(raw, 0) if prop in FLAT_PROPS else _half_up(raw * 100, 1)


def parse_good_artifacts(meta: MetaStore, doc: Any) -> tuple[list[dict[str, Any]], list[str]]:
    """Artifacts of a GOOD file in the archive's artifact shape, each with its GOOD `location`
    (character key, or "" for the bag). A file without an artifacts list gives none. Returns them with a list
    of what was left out and why."""
    if not isinstance(doc, dict) or doc.get("format") != "GOOD":
        raise GoodImportError("good_invalid")
    if not isinstance(doc.get("artifacts"), list):
        return [], []
    sets = meta.set_ids_by_good_key()
    curve = meta.reliquary_curve()
    out: list[dict[str, Any]] = []
    skipped: list[str] = []
    for i, art in enumerate(doc["artifacts"], start=1):
        if not isinstance(art, dict):
            skipped.append(f"artifact {i}: not an object")
            continue
        set_id = sets.get(str(art.get("setKey")))
        slot = art.get("slotKey")
        main = PROP_OF_GOOD.get(str(art.get("mainStatKey")))
        try:
            rarity, level = int(art.get("rarity")), int(art.get("level"))
        except (TypeError, ValueError, OverflowError):  # OverflowError: JSON allows Infinity
            rarity = level = -1
        if set_id is None or slot not in SLOT_KEYS or not main or not (1 <= rarity <= 5) or not (0 <= level <= 20):
            skipped.append(f"artifact {i}: {art.get('setKey')} {slot} (unknown set, slot, main stat, rarity or level)")
            continue
        subs = _parse_subs(art.get("substats"))
        hidden = _parse_subs(art.get("unactivatedSubstats"))
        out.append({
            "slot": slot,
            "set_id": set_id,
            "set_hash": None,
            "icon": f"UI_RelicIcon_{set_id}_{ICON_SUFFIX[slot]}",
            "rarity": rarity,
            "level": level,
            "main": {"prop": main, "value": main_value(curve, rarity, level, main)},
            "subs": subs,
            "location": str(art.get("location") or ""),
            "lock": bool(art.get("lock")),
        })
        if hidden:
            out[-1]["hidden"] = hidden
        extra = {f: art[f] for f in GOOD_EXTRA if isinstance(art.get(f), GOOD_EXTRA[f]) and
                 not (GOOD_EXTRA[f] is int and isinstance(art[f], bool))}
        out[-1].update(extra)
    return out, skipped


def _parse_subs(raw: Any) -> list[dict[str, Any]]:
    subs = []
    for s in raw if isinstance(raw, list) else []:
        prop = PROP_OF_GOOD.get(str((s or {}).get("key"))) if isinstance(s, dict) else None
        try:
            value = float(s.get("value"))  # type: ignore[union-attr]
        except (TypeError, ValueError, AttributeError):
            continue
        if prop and value and math.isfinite(value):
            row = {"prop": prop, "value": value}
            try:
                initial = float(s["initialValue"])
                if math.isfinite(initial):
                    row["initial"] = initial
            except (KeyError, TypeError, ValueError):
                pass
            subs.append(row)
    return subs


def parse_good_materials(doc: Any) -> tuple[dict[str, int] | None, list[str]]:
    """Materials of a GOOD file as {GOOD key: count}, every key kept, the ones the app can't name too, so an
    export writes them back. None when the file has no materials section."""
    if not isinstance(doc, dict) or doc.get("format") != "GOOD":
        raise GoodImportError("good_invalid")
    raw = doc.get("materials")
    if not isinstance(raw, dict):
        return None, []
    out: dict[str, int] = {}
    skipped: list[str] = []
    for key, count in raw.items():
        if isinstance(key, str) and key and type(count) is int and count >= 0:
            out[key] = count
        else:
            skipped.append(f"material {key!r}: count is not a whole number")
    return out, skipped


def parse_good_weapons(meta: MetaStore, doc: Any) -> tuple[list[dict[str, Any]], list[str]]:
    """Weapons of a GOOD file, each with its weapon ID and GOOD `location` (character key, or "" for the bag).
    A file without a weapons list gives none. Returns them with a list of what was left out and why."""
    if not isinstance(doc, dict) or doc.get("format") != "GOOD":
        raise GoodImportError("good_invalid")
    raw = doc.get("weapons")
    if not isinstance(raw, list):
        return [], []
    ids = meta.weapon_ids_by_good_key()
    out: list[dict[str, Any]] = []
    skipped: list[str] = []
    for i, w in enumerate(raw, start=1):
        if not isinstance(w, dict):
            skipped.append(f"weapon {i}: not an object")
            continue
        weapon_id = ids.get(str(w.get("key")))
        try:
            level, refinement = int(w.get("level")), int(w.get("refinement"))
            ascension = int(w["ascension"]) if w.get("ascension") is not None else ascension_for(level)
        except (TypeError, ValueError, OverflowError):  # OverflowError: JSON allows Infinity
            level = refinement = ascension = -1
        if weapon_id is None or not (1 <= level <= 90) or not (1 <= refinement <= 5) or not (0 <= ascension <= 6):
            skipped.append(f"weapon {i}: {w.get('key')} (unknown weapon, level, refinement or ascension)")
            continue
        out.append({"weapon_id": weapon_id, "level": level, "ascension": ascension, "refinement": refinement,
                    "location": str(w.get("location") or ""), "lock": bool(w.get("lock"))})
    return out, skipped
