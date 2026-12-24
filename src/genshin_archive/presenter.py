"""Turns stored snapshot data into display models (web) and plain build dicts (MCP)."""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

from .artifacts import unmatched, worn_pieces
from .enka import char_key, substat_upgrades
from .hoyolab_convert import is_hoyolab
from .meta import TRAVELER_IDS, MetaStore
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
ICON_RE = re.compile(r"^UI_[A-Za-z0-9_]{1,100}$")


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


def element_key(element: str | None) -> str | None:
    return ELEMENTS.get(element or "")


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
            "element": element_key(info.element),
            "rarity": info.rarity,
            "level": data.get("level"),
            "constellation": data.get("constellation"),
            "icon": safe_icon(info.icon or info.side_icon),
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

    def detail(self, data: dict[str, Any], lang: str, raw: dict[str, Any] | None = None) -> dict[str, Any]:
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
        arts = [self.artifact_view(art, upgrades.get(art["slot"]) or [], lang) for art in data.get("artifacts", [])]
        panel = panel_view(data.get("panel") or {})
        panel_text = {
            k: fmt_value(v, k in ("cr", "cd", "er", "heal", "dmg"), lang) if v is not None else None
            for k, v in panel.items() if k != "dmg_key"
        }
        return {
            "name": name,
            "resolved": resolved,
            "element": element_key(info.element),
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
            "cv": piece_cv(art),
        }

    def artifacts(self, items: list[dict[str, Any]], lang: str,
                  good: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
        """Every artifact the archived characters wear in their latest snapshot, with who wears it, then the
        pieces of the last GOOD import that aren't among them (the bag, or gear the snapshots don't show).
        Inactive Traveler elements are skipped: their pieces are what the Traveler wore back then."""
        result = self._worn_artifacts(items, lang)
        if good:
            from .good import good_key

            names = {}
            for item in items:
                if item["data"]["avatar_id"] in TRAVELER_IDS:
                    if item.get("traveler_active") is not False:
                        names["Traveler"] = (self.char_name(item["data"], lang)[0], item["char_key"])
                    continue
                en = self.meta.char_name(item["data"]["avatar_id"], item["data"].get("depot"), "en")
                if en.resolved:
                    names[good_key(en.text)] = (self.char_name(item["data"], lang)[0], item["char_key"])  # type: ignore[arg-type]
            for art in unmatched(good, worn_pieces(items)):
                view = self.artifact_view(art, [], lang)
                loc = art.get("location") or ""
                if loc.startswith("Traveler"):
                    loc = "Traveler"
                name, key = names.get(loc, (loc, None)) if loc else (None, None)
                view["holder"] = None
                view["good"] = {"imported_at": art.get("imported_at"), "location": name, "key": key}
                result.append(view)
        return result

    def _worn_artifacts(self, items: list[dict[str, Any]], lang: str) -> list[dict[str, Any]]:
        result = []
        for item in items:
            if item.get("traveler_active") is False:
                continue
            data = item["data"]
            upgrades = substat_upgrades(item.get("raw"))
            for art in data.get("artifacts", []):
                view = self.artifact_view(art, upgrades.get(art["slot"]) or [], lang)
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
            "element": element_key(info.element),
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

    # ------------------------------------------------------- weapon inventory

    def _weapon_head(self, weapon_id: str, lang: str, holder: dict[str, Any] | None = None) -> dict[str, Any]:
        info = self.meta.weapon_info(weapon_id) or {}
        name = self.meta.weapon_name(weapon_id, holder.get("name_hash") if holder else None, lang)
        return {
            "id": str(weapon_id),
            "name": name.text or f"#{weapon_id}",
            "resolved": name.resolved,
            "rarity": info.get("rarity") or (holder or {}).get("rarity"),
            "icon": safe_icon(info.get("icon") or (holder or {}).get("icon")),
            "type": info.get("type"),
            "type_name": self.meta.weapon_type_name(info.get("type"), lang),
        }

    def catalog(self, lang: str, owned: dict[str, int], weapon_type: str | None = None, query: str = "",
                stars: str = "3+") -> list[dict[str, Any]]:
        """All weapons filtered by type, stars and a name search. `stars` is "3+" (default), "all" or "1"-"5"."""
        q = query.strip().casefold()
        result = []
        for w in self.meta.weapon_catalog(lang):
            rarity = w["rarity"] or 0
            if stars == "3+" and rarity < 3:
                continue
            if stars.isdigit() and rarity != int(stars):
                continue
            if weapon_type and w["type"] != weapon_type:
                continue
            if q and q not in w["name"].casefold():
                continue
            result.append({**w, "icon": safe_icon(w["icon"]), "owned": owned.get(w["id"], 0),
                           "type_name": self.meta.weapon_type_name(w["type"], lang)})
        result.sort(key=lambda w: (-(w["rarity"] or 0), w["type"] or "", w["name"].casefold()))
        return result

    def weapon_types(self, lang: str) -> list[tuple[str, str]]:
        order = ("WEAPON_SWORD_ONE_HAND", "WEAPON_CLAYMORE", "WEAPON_POLE", "WEAPON_CATALYST", "WEAPON_BOW")
        types = sorted({w["type"] for w in self.meta.weapon_catalog("en") if w["type"]},
                       key=lambda t: (order.index(t) if t in order else len(order), t))
        return [(t, self.meta.weapon_type_name(t, lang) or t) for t in types]

    def inventory(self, copies: list[dict[str, Any]], holders: dict[str, dict[str, Any]],
                  lang: str) -> list[dict[str, Any]]:
        """Copies grouped by weapon. Each copy shows who holds it in their latest snapshot, if anyone."""
        groups: dict[str, dict[str, Any]] = {}
        for c in copies:
            holder = holders.get(c["char_key"]) if c["char_key"] else None
            group = groups.setdefault(c["weapon_id"], {**self._weapon_head(c["weapon_id"], lang, holder),
                                                       "copies": []})
            group["copies"].append({
                "id": c["id"], "refinement": c["refinement"], "level": c["level"],
                "holder": {
                    "key": holder["char_key"],
                    "character": self.char_name(holder["data"], lang)[0],
                    "fetched_at": holder["fetched_at"],
                    "in_showcase": holder["in_showcase"],
                    "refinement": holder["refinement"],
                    "level": holder["level"],
                    "differs": (holder["refinement"], holder["level"]) != (c["refinement"], c["level"]),
                } if holder else None,
            })
        result = list(groups.values())
        for g in result:
            g["count"] = len(g["copies"])
            g["free"] = sum(1 for c in g["copies"] if not c["holder"])
            g["copies"].sort(key=lambda c: (c["holder"] is None, -c["refinement"], -c["level"], c["id"]))
        result.sort(key=lambda g: (-(g["rarity"] or 0), g["name"].casefold()))
        return result

    def pending(self, items: list[dict[str, Any]], lang: str) -> list[dict[str, Any]]:
        """Characters' weapons that aren't linked to a copy yet, with the copies they could be."""
        result = []
        for h in items:
            result.append({
                **self._weapon_head(h["weapon_id"], lang, h),
                "char_key": h["char_key"],
                "character": self.char_name(h["data"], lang)[0],
                "refinement": h["refinement"],
                "level": h["level"],
                "fetched_at": h["fetched_at"],
                "in_showcase": h["in_showcase"],
                "candidates": [{"id": c["id"], "refinement": c["refinement"], "level": c["level"],
                                "result_r": max(c["refinement"], h["refinement"]),
                                "result_level": max(c["level"], h["level"])}
                               for c in sorted(h["candidates"], key=lambda c: (-c["refinement"], -c["level"]))],
            })
        result.sort(key=lambda p: (bool(p["candidates"]) is False, p["character"].casefold()))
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
            if a and b and a.get("set_id") == b.get("set_id") and a["main"] == b["main"]:
                changes.append({"field": "artifact_upgraded", "slot": slot, "from": piece_cv(a), "to": piece_cv(b)})
            else:
                changes.append({"field": "artifact_replaced", "slot": slot})
        old_cv, new_cv = crit_value(old.get("artifacts", [])), crit_value(new.get("artifacts", []))
        if old_cv != new_cv:
            changes.append({"field": "crit_value", "from": old_cv, "to": new_cv})
        return changes
