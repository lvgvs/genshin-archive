"""Turns stored snapshot data into display models (web) and plain build dicts (MCP)."""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

from .artifacts import TOLERANCE, lock_state, match_artifacts, with_good, worn_pieces
from .enka import char_key, substat_upgrades
from .hoyolab_convert import is_hoyolab, picked_element
from .i18n import LANGS, translate
from .meta import TRAVELER_ICONS, TRAVELER_IDS, MetaStore
from .stats import GROUPS, PERCENT, base_rows, full_stats

# Enka FIGHT_PROP -> (stat key, is percent)
STATS: dict[str, tuple[str, bool]] = {
    "FIGHT_PROP_HP": ("hp", False),
    "FIGHT_PROP_HP_PERCENT": ("hp_", True),
    "FIGHT_PROP_ATTACK": ("atk", False),
    "FIGHT_PROP_ATTACK_PERCENT": ("atk_", True),
    "FIGHT_PROP_DEFENSE": ("def", False),
    "FIGHT_PROP_DEFENSE_PERCENT": ("def_", True),
    "FIGHT_PROP_ELEMENT_MASTERY": ("em", False),
    "FIGHT_PROP_CHARGE_EFFICIENCY": ("er", True),
    "FIGHT_PROP_CRITICAL": ("cr", True),
    "FIGHT_PROP_CRITICAL_HURT": ("cd", True),
    "FIGHT_PROP_HEAL_ADD": ("heal", True),
    "FIGHT_PROP_PHYSICAL_ADD_HURT": ("physical_dmg", True),
    "FIGHT_PROP_FIRE_ADD_HURT": ("pyro_dmg", True),
    "FIGHT_PROP_WATER_ADD_HURT": ("hydro_dmg", True),
    "FIGHT_PROP_WIND_ADD_HURT": ("anemo_dmg", True),
    "FIGHT_PROP_ELEC_ADD_HURT": ("electro_dmg", True),
    "FIGHT_PROP_ICE_ADD_HURT": ("cryo_dmg", True),
    "FIGHT_PROP_ROCK_ADD_HURT": ("geo_dmg", True),
    "FIGHT_PROP_GRASS_ADD_HURT": ("dendro_dmg", True),
    "FIGHT_PROP_BASE_ATTACK": ("base_atk", False),
}
DMG_BONUS = ["physical_dmg", "pyro_dmg", "hydro_dmg", "anemo_dmg", "electro_dmg", "cryo_dmg", "geo_dmg", "dendro_dmg"]
ELEMENTS = {"Fire": "pyro", "Water": "hydro", "Wind": "anemo", "Electric": "electro", "Ice": "cryo",
            "Rock": "geo", "Grass": "dendro"}
TALENT_LABELS = ("normal", "skill", "burst")
TRAVELER_NOTE = (
    "The Traveler is one character in game: talents and constellations are per element, weapon and "
    "artifacts are shared. latest_element: true marks the element of the Traveler's most recent snapshot. "
    "This says what the archive saw last, not what the player uses now. For other elements the weapon and "
    "artifacts are as of their own last_seen."
)
HOYOLAB_NOTE = (
    " This snapshot came from a HoYoLAB import: stats are rounded the way HoYoLAB shows them and there is no "
    "*_flat/*_percent split. The next Enka entry for the same build replaces it with exact values."
)
STATS_NOTE = (
    "Values match the in-game character details screen (out of combat). They include ascension stats, "
    "2-piece set bonuses and always-on weapon and character passives. Conditional or in-combat effects "
    "(stacks, triggers, HP thresholds, team buffs) are not included. hp/atk/def are totals; base_* is the "
    "character base plus weapon base ATK; *_flat and *_percent come from artifacts, weapon substat, set "
    "bonuses and passives. Stat conversions such as Staff of Homa's HP-to-ATK appear only in the totals. "
    "Keys ending in _percent, cr, cd, er, heal, incoming_heal, *_dmg, *_res, shield_strength and "
    "cd_reduction are percents."
)
ICON_RE = re.compile(r"^UI_[A-Za-z0-9_]{1,100}\Z")  # \Z, not $: $ also matches before a trailing newline


def safe_icon(name: str | None) -> str | None:
    """Icon names end up in URLs and inline handlers, so only plain UI_* names are allowed."""
    return name if name and ICON_RE.match(name) else None


def stat_info(prop: str | None) -> tuple[str, bool]:
    return STATS.get(prop or "", (prop or "unknown", False))


def fmt_value(value: float | None, pct: bool, lang: str = "en") -> str:
    if value is None:
        return "-"
    if pct:
        text = f"{value:.1f}"
        return f"%{text.replace('.', ',')}" if lang == "tr" else f"{text}%"
    text = f"{round(value):,}"
    return text.replace(",", ".") if lang == "tr" else text


HOYOLAB_ELEMENTS = {"Pyro": "pyro", "Hydro": "hydro", "Anemo": "anemo", "Electro": "electro", "Cryo": "cryo",
                    "Geo": "geo", "Dendro": "dendro"}


# Manekin and Manekina have a red card of their own in game.
MANNEQUIN_IDS = {"10000117", "10000118"}


def element_key(element: str | None, raw: dict[str, Any] | None = None) -> str | None:
    """Element from the name lists; else from a HoYoLAB snapshot, which names it for characters whose element
    the player picks (Manekin and Manekina have none in the lists)."""
    if ELEMENTS.get(element or ""):
        return ELEMENTS[element]  # type: ignore[index]
    return HOYOLAB_ELEMENTS.get(str(picked_element(raw) or "")) or None


def talents(data: dict[str, Any], skill_order: list[int], proud_map: dict[str, int]) -> list[dict[str, Any]]:
    levels = data.get("skill_levels") or {}
    extra = data.get("skill_extra") or {}
    order = skill_order or sorted(int(k) for k in levels)[:3]
    result = []
    for label, sid in zip(TALENT_LABELS, order, strict=False):
        base = int(levels.get(str(sid), 0))
        proud = proud_map.get(str(sid))
        bonus = int(extra.get(str(proud), 0)) if proud is not None else 0
        bonus = bonus or int(extra.get(f"s{sid}", 0))  # HoYoLAB import of a character Enka doesn't know yet
        result.append({"talent": label, "base": base, "bonus": bonus, "level": base + bonus})
    return result


def crit_value(artifacts: list[dict[str, Any]]) -> float:
    total = 0.0
    for art in artifacts:
        for sub in art.get("subs", []):
            if sub["prop"] == "FIGHT_PROP_CRITICAL":
                total += 2 * float(sub["value"])
            elif sub["prop"] == "FIGHT_PROP_CRITICAL_HURT":
                total += float(sub["value"])
    return round(total, 1)


def _same_piece_levelled(a: dict[str, Any], b: dict[str, Any]) -> bool:
    """True when b is a (possibly levelled) a: same set, rarity and main stat, at least the same level, and
    every old substat still there with at least its old value. The main stat value grows with the level, so it
    can't be compared."""
    if (a.get("set_id"), a.get("rarity"), a["main"]["prop"]) != (b.get("set_id"), b.get("rarity"), b["main"]["prop"]):
        return False
    if int(b.get("level") or 0) < int(a.get("level") or 0):
        return False
    new = {s["prop"]: float(s.get("value") or 0) for s in b.get("subs") or []}
    return all(s["prop"] in new and new[s["prop"]] + TOLERANCE.get(s["prop"], 0.05) >= float(s.get("value") or 0)
               for s in a.get("subs") or [])


def piece_cv(art: dict[str, Any]) -> float:
    return crit_value([art])


def panel_view(panel: dict[str, float]) -> dict[str, float | None]:
    """Panel stats in display units (percent stats multiplied by 100)."""
    pct = lambda k: round(panel[k] * 100, 1) if k in panel else None  # noqa: E731
    flat = lambda k: round(panel[k]) if k in panel else None  # noqa: E731
    best_key = max(DMG_BONUS, key=lambda k: panel.get(k, 0), default=None)
    best_value = panel.get(best_key, 0) if best_key else 0
    return {
        "hp": flat("hp"),
        "atk": flat("atk"),
        "def": flat("def"),
        "em": flat("em"),
        "cr": pct("crit_rate"),
        "cd": pct("crit_dmg"),
        "er": pct("energy_recharge"),
        "heal": pct("healing") if panel.get("healing") else None,
        "dmg_key": best_key if best_value > 0 else None,
        "dmg": round(best_value * 100, 1) if best_value > 0 else None,
    }


class Presenter:
    def __init__(self, meta: MetaStore):
        self.meta = meta

    def char_name(self, data: dict[str, Any], lang: str) -> tuple[str, bool]:
        name = self.meta.display_name(data["avatar_id"], data.get("depot"), lang)
        if name.resolved:
            return name.text, True  # type: ignore[return-value]
        return f"#{data['avatar_id']}", False

    def set_bonuses(self, artifacts: list[dict[str, Any]], lang: str) -> list[dict[str, Any]]:
        counts = Counter(a.get("set_id") for a in artifacts if a.get("set_id") is not None)
        hashes = {a.get("set_id"): a.get("set_hash") for a in artifacts}
        result = []
        for set_id, count in counts.most_common():
            if count >= 2:
                name = self.meta.set_name(set_id, hashes.get(set_id), lang)
                result.append({"set_id": set_id, "name": name.text or f"#{set_id}", "resolved": name.resolved,
                               "pieces": 4 if count >= 4 else 2})
        return result

    def card(self, item: dict[str, Any], lang: str) -> dict[str, Any]:
        data = item["data"]
        info = self.meta.character(data["avatar_id"], data.get("depot"), data.get("costume_id"))
        name, resolved = self.char_name(data, lang)
        weapon = data.get("weapon") or {}
        return {
            "key": item["char_key"],
            "name": name,
            "resolved": resolved,
            "element": element_key(info.element, item.get("raw")),
            "rarity": info.rarity,
            "level": data.get("level"),
            "constellation": data.get("constellation"),
            "icon": safe_icon(info.icon or info.side_icon),
            "special": data["avatar_id"] in MANNEQUIN_IDS,
            "weapon_icon": safe_icon(weapon.get("icon")),
            "refinement": weapon.get("refinement"),
            "weapon_rarity": weapon.get("rarity"),
            "in_showcase": bool(item.get("in_showcase")),
            "fetched_at": item.get("fetched_at"),
            "last_seen": item.get("last_seen"),
            "tags": item.get("tags", []),
            "cv": crit_value(data.get("artifacts", [])),
        }

    def all_stats(self, raw: dict[str, Any] | None, lang: str) -> dict[str, Any]:
        stats = full_stats(raw)
        groups = []
        for name, keys in GROUPS:
            rows = [{"key": k, "text": fmt_value(stats[k], k in PERCENT, lang)} for k in keys if k in stats]
            if rows:
                groups.append({"name": name, "rows": rows})
        base = [{**r, "base_text": fmt_value(r["base"], False, lang), "bonus_text": fmt_value(r["bonus"], False, lang),
                 "total_text": fmt_value(r["total"], False, lang)} for r in base_rows(stats)]
        return {"base": base, "groups": groups}

    def detail(self, data: dict[str, Any], lang: str, raw: dict[str, Any] | None = None,
               good: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        """`good`: the GOOD import, for the lock and unactivated substat of the pieces worn now. Only for the
        latest snapshot; an older one wore other pieces or the same ones at other levels."""
        info = self.meta.character(data["avatar_id"], data.get("depot"), data.get("costume_id"))
        name, resolved = self.char_name(data, lang)
        weapon = data.get("weapon")
        weapon_view = None
        if weapon:
            wname = self.meta.weapon_name(weapon.get("id"), weapon.get("name_hash"), lang)
            sub = weapon.get("substat") or {}
            key, pct = stat_info(sub.get("prop"))
            weapon_view = {
                **weapon,
                "name": wname.text or f"#{weapon.get('id')}",
                "resolved": wname.resolved,
                "icon": safe_icon((weapon.get("icon") or "") + ("_Awaken" if weapon.get("ascension", 0) >= 2 else "")),
                "base_icon": safe_icon(weapon.get("icon")),
                "sub_key": key if sub else None,
                "sub_text": fmt_value(sub.get("value"), pct, lang) if sub else None,
                "base_atk_text": fmt_value(weapon.get("base_atk"), False, lang),
            }
        upgrades = substat_upgrades(raw)
        worn_good = match_artifacts(good, data.get("artifacts", []))[1] if good is not None else {}
        arts = [self.artifact_view(with_good(art, worn_good.get(id(art))) if good is not None else art,
                                   upgrades.get(art["slot"]) or [], lang) for art in data.get("artifacts", [])]
        for view in arts:
            view["lock_mark"] = view["lock_state"] if good else None
        panel = panel_view(data.get("panel") or {})
        panel_text = {
            k: fmt_value(v, k in ("cr", "cd", "er", "heal", "dmg"), lang) if v is not None else None
            for k, v in panel.items() if k != "dmg_key"
        }
        return {
            "name": name,
            "resolved": resolved,
            "element": element_key(info.element, raw),
            # The player picks this character's element and no entry reports it: shown as "?".
            "element_unknown": not element_key(info.element, raw),
            "free_upgrades": str(data["avatar_id"]) in MANNEQUIN_IDS,
            "rarity": info.rarity,
            "level": data.get("level"),
            "ascension": data.get("ascension"),
            "constellation": data.get("constellation"),
            "friendship": data.get("friendship"),
            "splash": safe_icon(info.splash),
            "icon": safe_icon(info.icon),
            "talents": talents(data, info.skill_order, info.proud_map),
            "talents_exact": bool(info.skill_order),
            "weapon": weapon_view,
            "panel": panel,
            "panel_text": panel_text,
            "artifacts": arts,
            "sets": self.set_bonuses(data.get("artifacts", []), lang),
            "cv": crit_value(data.get("artifacts", [])),
            "all_stats": self.all_stats(raw, lang),
            "source": "hoyolab" if is_hoyolab(raw) else "enka",
        }

    def artifact_view(self, art: dict[str, Any], ups: list[int | None], lang: str) -> dict[str, Any]:
        sname = self.meta.set_name(art.get("set_id"), art.get("set_hash"), lang)
        mkey, mpct = stat_info(art["main"]["prop"])
        return {
            **art,
            "icon": safe_icon(art.get("icon")),
            "set_name": sname.text or f"#{art.get('set_id')}",
            "resolved": sname.resolved,
            "main_key": mkey,
            "main_text": fmt_value(art["main"]["value"], mpct, lang),
            "subs_view": [
                {"key": stat_info(s["prop"])[0], "text": fmt_value(s["value"], stat_info(s["prop"])[1], lang),
                 "upgrades": ups[i] if i < len(ups) else None}
                for i, s in enumerate(art.get("subs", []))
            ],
            # The unactivated fourth substat (GOOD files only): shown dimmed, not in crit value.
            "hidden_view": [{"key": stat_info(s["prop"])[0], "text": fmt_value(s["value"], stat_info(s["prop"])[1], lang)}
                            for s in art.get("hidden") or []],
            "lock_state": art.get("lock_state") or "unknown",
            "cv": piece_cv(art),
        }

    def artifacts(self, items: list[dict[str, Any]], lang: str,
                  good: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
        """Every artifact the archived characters wear in their latest snapshot, with who wears it, then the
        pieces of the last GOOD import that aren't among them (the bag, or gear the snapshots don't show).
        Inactive Traveler elements are skipped: their pieces are what the Traveler wore back then."""
        bag, worn_good = match_artifacts(good or [], worn_pieces(items))
        result = self._worn_artifacts(items, lang, worn_good)
        for view in result:
            view["lock_mark"] = view["lock_state"] if good else None
        if good:
            names = self.good_names(items, lang)
            for art in bag:
                view = self.artifact_view({**art, "lock_state": lock_state(art, from_good=True)}, [], lang)
                view["lock_mark"] = view["lock_state"]
                name, key = self.good_holder(names, art.get("location"))
                view["holder"] = None
                view["good"] = {"imported_at": art.get("imported_at"), "location": name, "key": key}
                result.append(view)
        return result

    def good_names(self, items: list[dict[str, Any]], lang: str) -> dict[str, tuple[str, str]]:
        """GOOD character key ("HuTao", "Traveler") -> (name in `lang`, archive char_key)."""
        from .good import good_key

        names = {}
        # Characters not in the archive still get their name in `lang` (char_key None); the archive wins below.
        local = self.meta.yatta.get((lang, "avatar"), {})
        for aid, a in self.meta.yatta.get(("en", "avatar"), {}).items():
            if "-" not in str(aid) and a.get("name") and str(aid) not in TRAVELER_IDS:
                names[good_key(a["name"])] = ((local.get(str(aid)) or {}).get("name") or a["name"], None)
        from .i18n import translate

        # A Traveler in the archive tells which one the player has (Aether or Lumine); the current element
        # wins, any other element still beats the generic name.
        names["Traveler"] = (translate(lang, "calc.traveler"), None)
        traveler_found = False
        for item in items:
            if item["data"]["avatar_id"] in TRAVELER_IDS:
                if item.get("traveler_active") is not False or not traveler_found:
                    names["Traveler"] = (self.char_name(item["data"], lang)[0], item["char_key"])
                    traveler_found = item.get("traveler_active") is not False
                continue
            en = self.meta.char_name(item["data"]["avatar_id"], item["data"].get("depot"), "en")
            if en.resolved:
                names[good_key(en.text)] = (self.char_name(item["data"], lang)[0], item["char_key"])  # type: ignore[arg-type]
        return names

    @staticmethod
    def good_holder(names: dict[str, tuple[str, str]], location: str | None) -> tuple[str | None, str | None]:
        """Who a GOOD item is on: (name, char_key); (GOOD key, None) for a character not in the archive;
        (None, None) for the bag."""
        loc = location or ""
        if loc.startswith("Traveler"):
            loc = "Traveler"
        if not loc:
            return None, None
        return names.get(loc, (loc, None))

    def _worn_artifacts(self, items: list[dict[str, Any]], lang: str,
                        worn_good: dict[int, dict[str, Any]]) -> list[dict[str, Any]]:
        result = []
        for item in items:
            if item.get("traveler_active") is False:
                continue
            data = item["data"]
            upgrades = substat_upgrades(item.get("raw"))
            for art in data.get("artifacts", []):
                view = self.artifact_view(with_good(art, worn_good.get(id(art))), upgrades.get(art["slot"]) or [], lang)
                view["holder"] = {"character": self.char_name(data, lang)[0], "key": item["char_key"],
                                  "in_showcase": bool(item.get("in_showcase")), "fetched_at": item.get("fetched_at")}
                result.append(view)
        return result

    # ----------------------------------------------------------- MCP / JSON

    def build_dict(self, data: dict[str, Any], snapshot_id: int | None = None,
                   fetched_at: str | None = None, raw: dict[str, Any] | None = None,
                   traveler_active: bool | None = None, last_seen: str | None = None) -> dict[str, Any]:
        """Language-neutral build description with English names, for MCP clients."""
        info = self.meta.character(data["avatar_id"], data.get("depot"))
        name, resolved = self.char_name(data, "en")
        unresolved = [] if resolved else [f"character {data['avatar_id']}"]
        weapon = data.get("weapon")
        weapon_out = None
        if weapon:
            wname = self.meta.weapon_name(weapon.get("id"), weapon.get("name_hash"), "en")
            if not wname.resolved:
                unresolved.append(f"weapon {weapon.get('id')}")
            sub = weapon.get("substat")
            weapon_out = {
                "name": wname.text or f"#{weapon.get('id')}",
                "id": weapon.get("id"),
                "rarity": weapon.get("rarity"),
                "level": weapon.get("level"),
                "ascension": weapon.get("ascension"),
                "refinement": weapon.get("refinement"),
                "base_atk": weapon.get("base_atk"),
                "substat": {"stat": stat_info(sub["prop"])[0], "value": sub["value"]} if sub else None,
            }
        artifacts = []
        upgrades = substat_upgrades(raw)
        for art in data.get("artifacts", []):
            ups = upgrades.get(art["slot"]) or []
            sname = self.meta.set_name(art.get("set_id"), art.get("set_hash"), "en")
            if not sname.resolved:
                unresolved.append(f"artifact set {art.get('set_id')}")
            artifacts.append({
                "slot": art["slot"],
                "set": sname.text or f"#{art.get('set_id')}",
                "rarity": art.get("rarity"),
                "level": art.get("level"),
                "main": {"stat": stat_info(art["main"]["prop"])[0], "value": art["main"]["value"]},
                "subs": [{"stat": stat_info(s["prop"])[0], "value": s["value"],
                          **({"upgrades": ups[i]} if i < len(ups) and ups[i] is not None else {})}
                         for i, s in enumerate(art.get("subs", []))],
                "crit_value": piece_cv(art),
            })
        panel = panel_view(data.get("panel") or {})
        out = {
            "character": name,
            "key": char_key(data),
            "element": element_key(info.element, raw),
            "rarity": info.rarity,
            "level": data.get("level"),
            "ascension": data.get("ascension"),
            "constellation": data.get("constellation"),
            "talents": talents(data, info.skill_order, info.proud_map),
            "talent_note": "level = base + constellation bonus" if info.skill_order
            else "talent order and constellation bonus unknown for this character (metadata missing)",
            "weapon": weapon_out,
            "stats": full_stats(raw) if raw else {k: v for k, v in panel.items() if v is not None and k != "dmg_key"},
            "stats_note": STATS_NOTE + (HOYOLAB_NOTE if is_hoyolab(raw) else ""),
            "artifacts": artifacts,
            "set_bonuses": [{"set": s["name"], "pieces": s["pieces"]} for s in self.set_bonuses(
                data.get("artifacts", []), "en")],
            "crit_value": crit_value(data.get("artifacts", [])),
            "snapshot": {"id": snapshot_id, "fetched_at": fetched_at,
                         "source": "hoyolab" if is_hoyolab(raw) else "enka"},
            "unresolved": unresolved,
            "is_traveler": data["avatar_id"] in TRAVELER_IDS,
        }
        if last_seen:
            out["last_seen"] = last_seen
        if out["is_traveler"] and traveler_active is not None:
            out["latest_element"] = traveler_active
            out["traveler_note"] = TRAVELER_NOTE
        return out

    def weapons(self, items: list[dict[str, Any]], lang: str) -> list[dict[str, Any]]:
        """Weapons in the archive grouped by weapon, with their owners. Inactive Traveler elements are
        skipped: they show the weapon the Traveler had back then, not a second copy."""
        groups: dict[Any, dict[str, Any]] = {}
        for item in items:
            if item.get("traveler_active") is False:
                continue
            data = item["data"]
            weapon = data.get("weapon")
            if not weapon:
                continue
            name = self.meta.weapon_name(weapon.get("id"), weapon.get("name_hash"), lang)
            group = groups.setdefault(weapon.get("id"), {
                "id": weapon.get("id"),
                "name": name.text or f"#{weapon.get('id')}",
                "resolved": name.resolved,
                "rarity": weapon.get("rarity"),
                "icon": safe_icon(weapon.get("icon")),
                "owners": [],
            })
            group["owners"].append({
                "character": self.char_name(data, lang)[0],
                "key": item["char_key"],
                "icon": self.face(item)["icon"],
                "level": weapon.get("level"),
                "refinement": weapon.get("refinement"),
                "in_showcase": bool(item.get("in_showcase")),
                "fetched_at": item.get("fetched_at"),
            })
        result = list(groups.values())
        for g in result:
            g["count"] = len(g["owners"])
            g["owners"].sort(key=lambda o: o["character"].casefold())
        result.sort(key=lambda g: (-(g["rarity"] or 0), g["name"].casefold()))
        return result

    # ------------------------------------------------------------ GOOD weapons

    def _weapon_head(self, weapon_id: str, lang: str) -> dict[str, Any]:
        info = self.meta.weapon_info(weapon_id) or {}
        name = self.meta.weapon_name(weapon_id, None, lang)
        return {
            "id": str(weapon_id),
            "name": name.text or f"#{weapon_id}",
            "resolved": name.resolved,
            "rarity": info.get("rarity"),
            "icon": safe_icon(info.get("icon")),
            "type": info.get("type"),
            "type_name": self.meta.weapon_type_name(info.get("type"), lang),
        }

    def face(self, item: dict[str, Any]) -> dict[str, Any]:
        """A character's small portrait: icon, rarity and whether it gets the Manekin background."""
        data = item["data"]
        info = self.meta.character(data["avatar_id"], data.get("depot"), data.get("costume_id"))
        return {"icon": safe_icon(info.icon or info.side_icon), "rarity": info.rarity,
                "special": data["avatar_id"] in MANNEQUIN_IDS}

    def faces(self, items: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
        return {item["char_key"]: self.face(item) for item in items}

    def good_face(self, name: str) -> dict[str, Any] | None:
        """Portrait of a GOOD holder who isn't in the archive, found by name (any language) in Project Amber."""
        for (_, kind), table in self.meta.yatta.items():
            if kind != "avatar":
                continue
            for aid, a in table.items():
                if "-" not in str(aid) and a.get("name") == name:
                    en = self.meta.yatta.get(("en", "avatar"), {}).get(str(aid)) or a
                    return {"icon": safe_icon(en.get("icon")), "rarity": en.get("rank"),
                            "special": str(aid) in MANNEQUIN_IDS}
        return None

    def holder_face(self, faces: dict[str, dict[str, Any]], name: str | None, key: str | None) -> dict[str, Any] | None:
        """Portrait of a weapon's holder. A Traveler with no snapshot shows both looks, split diagonally."""
        if key:
            return faces.get(key)
        if name and name in {translate(lang, "calc.traveler") for lang in LANGS}:
            return {"icon": None, "icons": TRAVELER_ICONS, "rarity": 5, "special": False}
        return self.good_face(name) if name else None

    def good_weapons(self, good: list[dict[str, Any]], items: list[dict[str, Any]],
                     lang: str) -> list[dict[str, Any]]:
        """Weapons of the last GOOD import grouped by weapon, each copy with who holds it in that file."""
        names = self.good_names(items, lang)
        faces = self.faces(items)
        groups: dict[str, dict[str, Any]] = {}
        for w in good:
            group = groups.setdefault(str(w["weapon_id"]), {**self._weapon_head(w["weapon_id"], lang), "copies": []})
            name, key = self.good_holder(names, w.get("location"))
            group["copies"].append({"level": w["level"], "refinement": w["refinement"], "ascension": w["ascension"],
                                    "holder": {"character": name, "key": key,
                                               "icon": (self.holder_face(faces, name, key) or {}).get("icon"),
                                               "icons": (self.holder_face(faces, name, key) or {}).get("icons")}
                                    if name else None})
        result = list(groups.values())
        for g in result:
            g["count"] = len(g["copies"])
            g["free"] = sum(1 for c in g["copies"] if not c["holder"])
            g["copies"].sort(key=lambda c: (c["holder"] is None, (c["holder"] or {}).get("character") or "",
                                            -c["refinement"], -c["level"]))
        result.sort(key=lambda g: (-(g["rarity"] or 0), g["name"].casefold()))
        return result

    def diff(self, old: dict[str, Any], new: dict[str, Any], lang: str = "en") -> list[dict[str, Any]]:
        """What changed between two snapshots of the same character."""
        changes: list[dict[str, Any]] = []
        for field in ("level", "constellation"):
            if old.get(field) != new.get(field):
                changes.append({"field": field, "from": old.get(field), "to": new.get(field)})
        info = self.meta.character(new["avatar_id"], new.get("depot"))
        for a, b in zip(talents(old, info.skill_order, info.proud_map),
                        talents(new, info.skill_order, info.proud_map), strict=False):
            if a["base"] != b["base"]:
                changes.append({"field": f"talent_{a['talent']}", "from": a["base"], "to": b["base"]})
        ow, nw = old.get("weapon") or {}, new.get("weapon") or {}
        if ow.get("id") != nw.get("id"):
            fmt = lambda w: self.meta.weapon_name(w.get("id"), w.get("name_hash"), lang).text or (  # noqa: E731
                f"#{w.get('id')}" if w else "-")
            changes.append({"field": "weapon", "from": fmt(ow), "to": fmt(nw)})
        else:
            for field in ("level", "refinement"):
                if ow.get(field) != nw.get(field):
                    changes.append({"field": f"weapon_{field}", "from": ow.get(field), "to": nw.get(field)})
        oa = {a["slot"]: a for a in old.get("artifacts", [])}
        na = {a["slot"]: a for a in new.get("artifacts", [])}
        for slot in ("flower", "plume", "sands", "goblet", "circlet"):
            a, b = oa.get(slot), na.get(slot)
            if a == b:
                continue
            if a and b and _same_piece_levelled(a, b):
                changes.append({"field": "artifact_upgraded", "slot": slot, "from": piece_cv(a), "to": piece_cv(b)})
            else:
                changes.append({"field": "artifact_replaced", "slot": slot})
        old_cv, new_cv = crit_value(old.get("artifacts", [])), crit_value(new.get("artifacts", []))
        if old_cv != new_cv:
            changes.append({"field": "crit_value", "from": old_cv, "to": new_cv})
        return changes
