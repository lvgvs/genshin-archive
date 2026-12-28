"""Weapons: what characters hold, the whole inventory from a GOOD import, the export and MCP."""

from __future__ import annotations

import asyncio
import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from genshin_archive.app import create_app
from genshin_archive.backup import reset_archive
from genshin_archive.good import GoodImportError, parse_good_weapons
from genshin_archive.mcp_server import create_mcp
from genshin_archive.tokens import current_grants
from genshin_archive.weapons import ascension_for, spare_weapons

from .conftest import UID
from .test_good import validate_good

AQUA, HOMA, ENGULFING, SILVER = "15508", "13501", "13509", "11201"


def client(settings, transport):
    app = create_app(settings, transport)
    tc = TestClient(app, base_url="http://archive.local")
    tc.__enter__()
    tc.post("/profiles", data={"uid": UID})
    archive = app.state.archive
    return app, tc, archive, archive.get_profile(UID)["id"]


def good_file(weapons):
    return {"format": "GOOD", "version": 2, "source": "test", "characters": [], "artifacts": [], "weapons": weapons}


def upload(tc, doc, back="weapons"):
    return tc.post(f"/p/{UID}/good", data={"back": back},
                   files={"file": ("good.json", json.dumps(doc), "application/json")})


def w(key, location="", level=90, refinement=1, **extra):
    return {"key": key, "level": level, "ascension": ascension_for(level), "refinement": refinement,
            "location": location, "lock": False, **extra}


def test_ascension_for_level():
    assert [ascension_for(lv) for lv in (1, 20, 21, 40, 41, 80, 81, 90)] == [0, 0, 1, 1, 2, 5, 6, 6]


def test_parse_good_weapons(settings, transport):
    app, tc, archive, pid = client(settings, transport)
    meta = app.state.presenter.meta
    doc = good_file([w("StaffOfHoma", "HuTao"), {"key": "AquaSimulacra", "level": 80, "refinement": 2},
                     w("NoSuchSword"), w("SilverSword", level=0), "junk"])
    out, skipped = parse_good_weapons(meta, doc)
    assert [(x["weapon_id"], x["location"], x["ascension"]) for x in out] == [(HOMA, "HuTao", 6), (AQUA, "", 5)]
    assert len(skipped) == 3
    no_weapons = dict(doc)
    del no_weapons["weapons"]
    assert parse_good_weapons(meta, no_weapons) == ([], [])
    with pytest.raises(GoodImportError):
        parse_good_weapons(meta, {"weapons": []})
    tc.__exit__(None, None, None)


def test_spare_weapons_one_copy_per_held_weapon(settings, transport):
    """A held weapon takes the GOOD copy with its refinement and level, else any copy of that weapon.
    What is left is the bag, plus copies a newer snapshot shows on nobody."""
    app, tc, archive, pid = client(settings, transport)
    items = archive.list_characters(pid)
    good = [
        {"weapon_id": HOMA, "level": 80, "refinement": 1, "ascension": 5, "location": ""},
        {"weapon_id": HOMA, "level": 90, "refinement": 1, "ascension": 6, "location": "HuTao"},
        {"weapon_id": ENGULFING, "level": 90, "refinement": 1, "ascension": 6, "location": "RaidenShogun"},
        {"weapon_id": SILVER, "level": 1, "refinement": 5, "ascension": 0, "location": ""},
    ]
    left = spare_weapons(good, items)
    # Hu Tao's Homa (R1 Lv. 90) takes the exact copy; Raiden's R2 Engulfing takes the only one there is.
    assert [(x["weapon_id"], x["level"]) for x in left] == [(HOMA, 80), (SILVER, 1)]
    assert spare_weapons([], items) == []
    tc.__exit__(None, None, None)


def test_weapons_page_export_and_mcp_from_good(settings, transport):
    app, tc, archive, pid = client(settings, transport)
    page = tc.get(f"/p/{UID}/weapons").text
    assert "Upload a GOOD file to see your whole inventory" in page and "Staff of Homa" in page
    doc = good_file([w("StaffOfHoma", "HuTao"), w("EngulfingLightning", "RaidenShogun", refinement=2),
                     w("AquaSimulacra", "Venti"), w("SilverSword", refinement=5), w("SilverSword", "Albedo")])
    r = upload(tc, doc)
    assert r.status_code == 200 and str(r.url).split("?")[0].endswith("/weapons")
    assert "Read 0 artifacts, 5 weapons and 0 materials" in r.text
    page = r.text
    assert "5 weapons from your GOOD import" in page and "2 of them in the bag" not in page
    assert "1 of them in the bag" in page and "In the bag" in page
    assert f'href="/p/{UID}/c/10000046">Hu Tao</a>' in page
    assert "Albedo" in page  # a character the archive doesn't have keeps its GOOD key
    assert 'weapon-row r5' in page and 'weapon-row r2' in page

    good = json.loads(tc.get(f"/p/{UID}/export/good.json").text)
    assert validate_good(good) == []
    silver = [x for x in good["weapons"] if x["key"] == "SilverSword"]
    # Both Silver Swords go out unequipped: the archive has no Albedo, so nobody in it holds one.
    assert [(x["refinement"], x["location"]) for x in silver] == [(5, ""), (1, "")]
    assert sum(1 for x in good["weapons"] if x["key"] == "StaffOfHoma") == 1

    mcp = create_mcp(archive, app.state.presenter)
    current_grants.set(frozenset({pid}))

    async def tool(name, args=None):
        from mcp import Client
        async with Client(mcp) as c:
            return json.loads((await c.call_tool(name, args or {})).content[0].text)
    listed = asyncio.run(tool("list_weapons"))
    assert listed["source"] == "good" and listed["imported_at"]
    homa = next(x for x in listed["weapons"] if x["weapon"] == "Staff of Homa")
    assert homa["copies"] == [{"refinement": 1, "level": 90, "held_by": "Hu Tao"}]
    silver = next(x for x in listed["weapons"] if x["weapon"] == "Silver Sword")
    assert sorted(str(c["held_by"]) for c in silver["copies"]) == ["Albedo", "None"]
    chars = asyncio.run(tool("list_characters"))["characters"]
    assert all("weapon_inventory" not in c for c in chars)
    assert "weapon_inventory" not in asyncio.run(tool("get_build", {"character": "Hu Tao"}))
    exported = asyncio.run(tool("export_good"))
    assert exported["weapons"] == len(good["weapons"]) and exported["download"] == f"/p/{UID}/export/good.json"
    assert "good" not in exported  # the file itself is only offered as a download

    tc.post(f"/p/{UID}/good/delete", data={"back": "weapons"})
    assert archive.good_weapons(pid) == [] and asyncio.run(tool("list_weapons"))["source"] == "snapshots"
    tc.cookies.set("lang", "tr")
    assert "Bütün envanterini görmek için GOOD dosyası yükle" in tc.get(f"/p/{UID}/weapons").text
    tc.__exit__(None, None, None)


def test_good_import_is_one_import_for_both_pages(settings, transport):
    """Uploading from the Artifacts page fills the Weapons page too, and the other way round."""
    app, tc, archive, pid = client(settings, transport)
    r = upload(tc, good_file([w("SilverSword")]), back="artifacts")
    assert str(r.url).split("?")[0].endswith("/artifacts")
    assert len(archive.good_weapons(pid)) == 1 and "In the bag" in tc.get(f"/p/{UID}/weapons").text
    upload(tc, good_file([w("StaffOfHoma", "HuTao")]))
    assert [x["weapon_id"] for x in archive.good_weapons(pid)] == [HOMA]  # replaced, not merged
    assert "Full inventory from a GOOD file" in tc.get(f"/p/{UID}/artifacts").text
    tc.__exit__(None, None, None)


def test_reset_and_profile_delete_remove_good_weapons(settings, transport):
    app, tc, archive, pid = client(settings, transport)
    upload(tc, good_file([w("SilverSword")]))
    reset_archive(archive.db)
    with archive.db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM good_weapons").fetchone()[0] == 0
    tc.post("/profiles", data={"uid": UID})
    upload(tc, good_file([w("SilverSword")]))
    archive.delete_profile(UID)
    with archive.db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM good_weapons").fetchone()[0] == 0
    tc.__exit__(None, None, None)


def test_migration_drops_the_manual_inventory(settings, transport):
    """Schema 6 removes the weapon inventory kept by hand; profiles and snapshots stay."""
    app, tc, archive, pid = client(settings, transport)
    tc.__exit__(None, None, None)
    conn = sqlite3.connect(archive.db.path)
    conn.executescript("""
        DROP TABLE good_weapons;
        DROP TABLE inventory;
        DROP TABLE inventory_uploads;
        ALTER TABLE profiles DROP COLUMN profile_picture;
        ALTER TABLE profiles ADD COLUMN weapon_mode TEXT NOT NULL DEFAULT 'auto';
        CREATE TABLE weapon_copies (id INTEGER PRIMARY KEY, profile_id INTEGER, weapon_id TEXT, refinement INTEGER,
            level INTEGER, ascension INTEGER, char_key TEXT, created_at TEXT);
        CREATE TABLE weapon_link_blocks (profile_id INTEGER, char_key TEXT, copy_id INTEGER);
        CREATE TABLE weapon_dismissals (profile_id INTEGER, char_key TEXT, weapon_id TEXT, last_seen TEXT);
        CREATE TABLE weapon_auto_off (profile_id INTEGER, char_key TEXT, weapon_id TEXT);
        INSERT INTO weapon_copies VALUES (1, 1, '11201', 5, 1, 0, NULL, '2026-01-01');
        UPDATE profiles SET weapon_mode = 'manual';
        PRAGMA user_version = 5;
    """)
    conn.close()
    app2 = create_app(settings, transport)
    archive2 = app2.state.archive
    with archive2.db.connect() as c:
        tables = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        cols = {r[1] for r in c.execute("PRAGMA table_info(profiles)")}
    assert "good_weapons" in tables and not any(t.startswith("weapon_") for t in tables)
    assert "weapon_mode" not in cols and archive2.get_profile(UID) and archive2.list_characters(pid)


def test_artifacts_page_is_paged(settings, transport):
    """50 pieces a page; filters and sort carry over to the page links, an out-of-range page shows the last."""
    app, tc, archive, pid = client(settings, transport)
    piece = {"setKey": "GladiatorsFinale", "slotKey": "flower", "level": 20, "rarity": 5, "mainStatKey": "hp",
             "location": "", "lock": False, "substats": [{"key": "critRate_", "value": 3.9}]}
    doc = good_file([])
    doc["artifacts"] = [dict(piece, level=i % 21) for i in range(100)]
    upload(tc, doc, back="artifacts")
    worn = sum(len(c["data"]["artifacts"]) for c in archive.list_characters(pid))
    total = worn + 100
    first = tc.get(f"/p/{UID}/artifacts?sort=level").text
    assert f"{total} pieces" in first and "page 1 of 3" in first
    assert first.count('class="artifact ') == 50
    assert 'href="?sort=level&amp;page=2"' in first
    last = tc.get(f"/p/{UID}/artifacts?sort=level&page=99").text
    assert "page 3 of 3" in last and last.count('class="artifact ') == total - 100
    one = tc.get(f"/p/{UID}/artifacts?slot=plume").text
    assert 'class="pager"' not in one
    tc.cookies.set("lang", "tr")
    assert "sayfa 1 / 3" in tc.get(f"/p/{UID}/artifacts").text
    tc.__exit__(None, None, None)
