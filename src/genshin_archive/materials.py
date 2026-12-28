"""Inventory sections, 3-to-1 crafting families and what an upgrade still lacks.

Crafting here is the plain 3-to-1 recipe. Random refunds from character passives, element conversions with
Dust of Azoth or Dream Solvent and the Mora a craft costs are left out, so the numbers are a floor.
"""

from __future__ import annotations

from typing import Any

from .meta import CRAFT_TYPES

DEVELOPMENT_TYPES = (*CRAFT_TYPES, "characterLevelUpMaterial", "characterEXPMaterial", "weaponEnhancementMaterial")
# Precious items in game, but used to level up characters and artifacts.
DEVELOPMENT_KEYS = {"DustOfAzoth", "DreamSolvent", "FragileResin"}
MATERIAL_TYPES = ("cookingIngredient", "localSpecialty", "material", "forgingOre", "fish", "bait")
SECTIONS = ("development", "materials")
# Display order of the item types inside each section.
TYPE_ORDER = ("characterEXPMaterial", "weaponEnhancementMaterial", "fixed", "characterAscensionMaterial",
              "characterLevelUpMaterial", "characterandWeaponEnhancementMaterial", "characterTalentMaterial",
              "weaponAscensionMaterial", "consumable", *MATERIAL_TYPES)


def type_group(item: dict[str, Any]) -> str:
    kind = item.get("type") or ""
    return "localSpecialty" if kind.startswith("localSpecialty") else kind


def section_of(item: dict[str, Any]) -> str | None:
    """'development', 'materials' or None for items the inventory page hides (food, gadgets, quest items...)."""
    kind = type_group(item)
    if kind == "fixed" or kind in DEVELOPMENT_TYPES or item.get("key") in DEVELOPMENT_KEYS:
        return "development"
    if kind in MATERIAL_TYPES:
        return "materials"
    return None


def tier_maxima(family: list[str], owned: dict[str, int]) -> dict[str, int]:
    """The most of each tier you could hold if every lower tier were crafted up. Alternatives, not a sum:
    Slime 258 / 15 / 19 gives 258 / 101 / 52."""
    result, carry = {}, 0
    for item in family:
        carry = owned.get(item, 0) + carry // 3
        result[item] = carry
    return result


def shortfall(required: dict[str, int], owned: dict[str, int], families: list[list[str]]) -> dict[str, dict[str, int]]:
    """Per required item: owned, required, how many come from crafting lower tiers and what is still missing.
    A family's lower tiers are kept for their own requirement first; only what is left is crafted up, so no
    item is counted twice."""
    rows = {k: {"required": n, "owned": owned.get(k, 0), "crafted": 0, "missing": max(0, n - owned.get(k, 0))}
            for k, n in required.items()}
    for family in families:
        if not any(k in required for k in family):
            continue
        carry = 0
        for item in family:
            have = owned.get(item, 0)
            need = required.get(item, 0)
            available = have + carry
            used = min(available, need)
            if item in rows:
                rows[item]["crafted"] = max(0, used - have)
                rows[item]["missing"] = need - used
            carry = (available - used) // 3
    return rows


def family_index(families: list[list[str]]) -> dict[str, list[str]]:
    return {item: family for family in families for item in family}


def inventory_groups(meta: Any, owned_keys: dict[str, int], lang: str, section: str | None = None,
                     query: str | None = None) -> list[dict[str, Any]]:
    """Owned materials of the visible sections, a crafting family as one group with every tier."""
    catalog = meta.material_by_id(lang)
    owned = {mid: owned_keys.get(m["key"], 0) for mid, m in catalog.items()}
    families = family_index(meta.material_families())
    q = (query or "").casefold().strip()
    names = {}
    if q:
        for code in ("en", "tr"):
            for mid, m in meta.material_by_id(code).items():
                names.setdefault(mid, []).append(m["name"].casefold())
    seen: set[str] = set()
    groups = []
    for mid, item in catalog.items():
        if mid in seen:
            continue
        family = [i for i in families.get(mid, [mid]) if i in catalog]
        seen.update(family)
        sec = section_of(item)
        if sec is None or (section and sec != section) or not any(owned.get(i) for i in family):
            continue
        if q and not any(q in n for i in family for n in names.get(i, [])):
            continue
        maxima = tier_maxima(family, owned) if len(family) > 1 else {}
        tiers = [{"id": i, "key": catalog[i]["key"], "name": catalog[i]["name"], "icon": catalog[i]["icon"],
                  "rarity": catalog[i]["rarity"], "owned": owned.get(i, 0), "max": maxima.get(i)} for i in family]
        groups.append({"section": sec, "type": type_group(item), "name": tiers[-1]["name"], "ids": family,
                       "tiers": tiers})
    order = {t: n for n, t in enumerate(TYPE_ORDER)}
    groups.sort(key=lambda g: (SECTIONS.index(g["section"]), order.get(g["type"], 99), g["name"].casefold()))
    return groups
