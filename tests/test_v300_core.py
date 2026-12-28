"""3.0.0: inventory sections, crafting families and upgrade costs. Synthetic data only."""

from __future__ import annotations

import pytest

from genshin_archive.materials import section_of, shortfall, tier_maxima
from genshin_archive.meta import craft_source, parse_costs
from genshin_archive.upgrade import CostError, calculate, exp_books, level_exp, targets

PROMOTE = [{"promoteLevel": 0, "unlockMaxLevel": 20}] + [
    {"promoteLevel": p, "unlockMaxLevel": cap, "coinCost": 20000 * p, "costItems": {"g1": p}}
    for p, cap in enumerate((40, 50, 60, 70, 80, 90), start=1)]
AVATAR = {"rank": 5, "upgrade": {"promote": PROMOTE}, "talent": {
    "0": {"promote": {"1": {"level": 1}, "2": {"costItems": {"b1": 3}, "coinCost": 12500},
                      "3": {"costItems": {"b2": 2}, "coinCost": 17500}}},
    "1": {"promote": {"2": {"costItems": {"b1": 3}, "coinCost": 12500}}},
    "2": {"promote": {}},
    "3": {"promote": {"2": {"costItems": {"b1": 3}, "coinCost": 12500}}}}}


def test_exp_tables_match_the_known_totals():
    assert level_exp("avatar", 1, 90) == 8362650
    assert level_exp("weapon", 1, 90, 5) == 9064450
    assert exp_books("avatar", 46000) == {"104003": 2, "104002": 1, "104001": 1}
    assert exp_books("weapon", 10400) == {"104013": 1, "104011": 1}


def test_parse_costs_keeps_three_talents_in_order():
    info = parse_costs("avatar", AVATAR)
    assert [p["cap"] for p in info["promote"]] == [20, 40, 50, 60, 70, 80, 90]
    assert len(info["talents"]) == 3 and info["talents"][0]["3"] == {"items": {"b2": 2}, "mora": 17500}


def test_ascension_without_levels_and_talents_add_up():
    info = parse_costs("avatar", AVATAR)
    r = calculate("avatar", info, level=80, phase=5, target_level=80, target_phase=6,
                  talents=[1, 1, 1], target_talents=[3, 2, 1])
    assert r["items"] == {"g1": 6, "b1": 6, "b2": 2} and r["exp"] == 0
    assert r["mora"] == 120000 + 12500 * 2 + 17500


def test_levels_above_90_use_stella_only():
    info = parse_costs("avatar", AVATAR)
    assert calculate("avatar", info, level=90, phase=6, target_level=100) == {
        "items": {"104300": 3}, "mora": 0, "exp": 0}
    assert calculate("avatar", info, level=95, phase=6, target_level=100)["items"] == {"104300": 2}
    for bad in ({"target_level": 93}, {"target_level": 80}):
        with pytest.raises(CostError):
            calculate("avatar", info, level=90, phase=6, **bad)
    with pytest.raises(CostError):
        calculate("avatar", info, level=90, phase=6, target_level=90, talents=[5, 1, 1], target_talents=[4, 1, 1])


def test_level_mora_follows_the_books_used():
    info = parse_costs("avatar", AVATAR)
    r = calculate("avatar", info, level=1, phase=0, target_level=20)
    assert r["exp"] == level_exp("avatar", 1, 20)
    value = {"104003": 20000, "104002": 5000, "104001": 1000}
    books = exp_books("avatar", r["exp"])
    assert r["items"] == books
    assert r["mora"] == sum(n * value[k] for k, n in books.items()) // 5
    assert {"level": 20, "phase": 1, "cap": 40} in targets(info, "avatar", 1, 0)
    assert targets(info, "avatar", 90, 6) == [{"level": 95, "phase": 6, "cap": 95}, {"level": 100, "phase": 6, "cap": 100}]


def test_crafting_keeps_lower_tiers_for_their_own_need():
    family = ["a", "b", "c"]
    assert tier_maxima(family, {"a": 258, "b": 15, "c": 19}) == {"a": 258, "b": 101, "c": 52}
    rows = shortfall({"a": 6, "b": 2, "c": 1}, {"a": 9}, [family])
    assert rows["a"]["missing"] == 0 and rows["b"] == {"required": 2, "owned": 0, "crafted": 1, "missing": 1}
    assert rows["c"]["missing"] == 1
    rows = shortfall({"c": 1}, {"a": 9}, [family])
    assert rows["c"] == {"required": 1, "owned": 0, "crafted": 1, "missing": 0}


def test_recipe_chain_ignores_element_conversions():
    items = {"1": {"type": "characterAscensionMaterial", "rank": 2}, "2": {"type": "characterAscensionMaterial", "rank": 3},
             "9": {"type": "characterAscensionMaterial", "rank": 3}, "7": {"type": "consumable", "rank": 2}}
    recipe = {"r1": {"1": {"count": 3}}, "r2": {"9": {"count": 1}, "7": {"count": 3}}}
    assert craft_source("2", recipe, items) == "1"
    assert craft_source("2", {"r2": recipe["r2"]}, items) is None


def test_sections():
    assert section_of({"key": "DustOfAzoth", "type": "consumable"}) == "development"
    assert section_of({"key": "SlimeCondensate", "type": "characterandWeaponEnhancementMaterial"}) == "development"
    assert section_of({"key": "Medaka", "type": "fish"}) == "materials"
    assert section_of({"key": "WindwheelAster", "type": "localSpecialtyMondstadt"}) == "materials"
    assert section_of({"key": "PortableWaypoint", "type": "consumable"}) is None
    assert section_of({"key": "Sweet", "type": "gadget"}) is None
