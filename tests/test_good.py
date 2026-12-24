"""GOOD export checks against Genshin Optimizer's own rules.

The validator below mirrors GO's import schema (libs/gi/schema, libs/gi/good) with the key lists read
from GO's source files in tests/fixtures/go_*.ts. It is stricter than GO where GO would silently change
data: an unknown artifact set is an error here, because GO would import it as a different set.
"""

from __future__ import annotations

import asyncio
import json

from genshin_archive.good import GOOD_STATS, export_good
from genshin_archive.good_keys import parse_go_keys, ts_array

from .conftest import FIXTURES, UID
from .test_core import make_archive

GO = {name: (FIXTURES / f"go_{name}.ts").read_text(encoding="utf-8") for name in ("character", "weapon", "artifact")}
KEYS = parse_go_keys(GO["character"], GO["weapon"], GO["artifact"])
LOCATIONS = set(ts_array(GO["character"], "nonTravelerCharacterKeys")) | {"Traveler", ""}
SLOT_MAIN = {
    "flower": {"hp"},
    "plume": {"atk"},
    "sands": set(ts_array(GO["artifact"], "artifactSandsStatKeys")),
    "goblet": set(ts_array(GO["artifact"], "artifactGobletStatKeys")),
    "circlet": set(ts_array(GO["artifact"], "artifactCircletStatKeys")),
}
SUBSTATS = set(ts_array(GO["artifact"], "allSubstatKeys"))


def in_range(value, low, high) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and low <= value <= high


def validate_good(doc: dict) -> list[str]:
    errors: list[str] = []
    if doc.get("format") != "GOOD" or doc.get("version") not in (1, 2, 3) or not isinstance(doc.get("source"), str):
        errors.append("header")
    chars = doc.get("characters", [])
    char_keys = [c.get("key") for c in chars]
    if len(char_keys) != len(set(char_keys)):
        errors.append("duplicate character")
    for c in chars:
        where = f"character {c.get('key')}"
        if c.get("key") not in KEYS["characters"]:
            errors.append(f"{where}: unknown key")
        if not in_range(c.get("level"), 1, 90) or not in_range(c.get("ascension"), 0, 6):
            errors.append(f"{where}: level/ascension")
        if not in_range(c.get("constellation"), 0, 6):
            errors.append(f"{where}: constellation")
        talent = c.get("talent") or {}
        if not all(in_range(talent.get(k), 1, 15) for k in ("auto", "skill", "burst")):
            errors.append(f"{where}: talent")
    present = {("Traveler" if k.startswith("Traveler") else k) for k in char_keys}
    seen_weapon: set[str] = set()
    for w in doc.get("weapons", []):
        where = f"weapon {w.get('key')}"
        if w.get("key") not in KEYS["weapons"]:
            errors.append(f"{where}: unknown key")
        if not in_range(w.get("level"), 1, 90) or not in_range(w.get("ascension"), 0, 6):
            errors.append(f"{where}: level/ascension")
        if not in_range(w.get("refinement"), 1, 5) or not isinstance(w.get("lock"), bool):
            errors.append(f"{where}: refinement/lock")
        loc = w.get("location")
        if loc not in LOCATIONS or (loc and loc not in present):
            errors.append(f"{where}: location {loc!r}")
        if loc and loc in seen_weapon:
            errors.append(f"{where}: second weapon on {loc}")
        seen_weapon.add(loc)
    seen_slot: set[tuple[str, str]] = set()
    for a in doc.get("artifacts", []):
        where = f"artifact {a.get('slotKey')} on {a.get('location')!r}"
        if a.get("setKey") not in KEYS["sets"]:
            errors.append(f"{where}: unknown set {a.get('setKey')}")
        if a.get("slotKey") not in SLOT_MAIN or a.get("mainStatKey") not in SLOT_MAIN.get(a.get("slotKey"), set()):
            errors.append(f"{where}: slot/main stat")
        if not in_range(a.get("level"), 0, 20) or a.get("rarity") not in (3, 4, 5) or not isinstance(a.get("lock"), bool):
            errors.append(f"{where}: level/rarity/lock")
        loc = a.get("location")
        if loc not in LOCATIONS or (loc and loc not in present):
            errors.append(f"{where}: location")
        if loc and (loc, a.get("slotKey")) in seen_slot:
            errors.append(f"{where}: second piece in slot")
        seen_slot.add((loc, a.get("slotKey")))
        subs = a.get("substats", [])
        sub_keys = [s.get("key") for s in subs]
        if len(subs) > 4 or len(sub_keys) != len(set(sub_keys)) or a.get("mainStatKey") in sub_keys:
            errors.append(f"{where}: substat layout")
        for s in subs:
            if s.get("key") not in SUBSTATS or not isinstance(s.get("value"), (int, float)) or s["value"] <= 0:
                errors.append(f"{where}: substat {s}")
    return errors


async def exported(settings, transport, upstream, **tweak):
    archive, _, client = make_archive(settings, transport)
    archive.add_profile(UID)
    await archive.refresh(UID)  # also loads metadata and GO key lists
    meta = archive.meta
    for field, value in tweak.items():
        setattr(meta.good_keys, field, value)
    good, skipped = export_good(meta, archive.list_characters(archive.require_profile(UID)["id"]))
    await client.aclose()
    return good, skipped


def test_go_key_lists_parse():
    assert KEYS and "HuTao" in KEYS["characters"] and "TravelerAnemo" in KEYS["characters"]
    assert "StaffOfHoma" in KEYS["weapons"] and "CrimsonWitchOfFlames" in KEYS["sets"]
    assert set(GOOD_STATS.values()) <= set(KEYS["stats"])
    assert all(SLOT_MAIN.values()) and SUBSTATS


def test_export_passes_go_rules(settings, transport, upstream):
    good, skipped = asyncio.run(exported(settings, transport, upstream))
    assert validate_good(good) == []
    assert good["characters"] and good["weapons"] and good["artifacts"]
    assert not any("not loaded" in s for s in skipped)
    json.dumps(good)  # plain JSON


def test_unknown_keys_are_left_out_not_corrupted(settings, transport, upstream):
    keys = asyncio.run(exported(settings, transport, upstream))[0]
    assert any(c["key"] == "HuTao" for c in keys["characters"])

    chars = set(KEYS["characters"]) - {"HuTao"}
    sets = set(KEYS["sets"]) - {"CrimsonWitchOfFlames"}
    weapons = set(KEYS["weapons"]) - {"StaffOfHoma"}
    good, skipped = asyncio.run(exported(settings, transport, upstream, characters=chars, sets=sets, weapons=weapons))
    assert validate_good(good) == []
    assert "HuTao" not in {c["key"] for c in good["characters"]}
    assert all(a["location"] != "HuTao" for a in good["artifacts"])
    assert all(a["setKey"] != "CrimsonWitchOfFlames" for a in good["artifacts"])
    assert all(w["key"] != "StaffOfHoma" for w in good["weapons"])
    assert any("HuTao" in s and "unequipped" in s for s in skipped)
    assert any("CrimsonWitchOfFlames" in s for s in skipped) and any("StaffOfHoma" in s for s in skipped)


def test_export_without_go_lists_still_has_valid_shape(settings, transport, upstream):
    upstream.go_status = 503
    good, skipped = asyncio.run(exported(settings, transport, upstream))
    assert any("not loaded" in s for s in skipped)
    assert validate_good(good) == []  # the fixture only holds items GO knows
