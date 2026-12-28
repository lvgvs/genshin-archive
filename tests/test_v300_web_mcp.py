"""3.0.0 end to end: GOOD materials, the Inventory and Calculator pages, lock and hidden substats, MCP."""

from __future__ import annotations

import asyncio
import json

from fastapi.testclient import TestClient

from genshin_archive.app import create_app
from genshin_archive.backup import archive_counts, reset_archive
from genshin_archive.mcp_server import create_mcp
from genshin_archive.tokens import current_grants

from .conftest import UID

MATERIALS = {"WhopperflowerNectar": 30, "ShimmeringNectar": 4, "EnergyNectar": 1, "TeachingsOfDiligence": 9,
             "GuideToDiligence": 2, "HerosWit": 40, "DustOfAzoth": 5, "PortableWaypoint": 3, "FutureItem": 7}


def setup(settings, transport):
    app = create_app(settings, transport)
    tc = TestClient(app, base_url="http://archive.local")
    tc.__enter__()
    tc.post("/profiles", data={"uid": UID})
    archive = app.state.archive
    return app, tc, archive, archive.get_profile(UID)["id"]


def upload(tc, doc, back="inventory"):
    return tc.post(f"/p/{UID}/good", data={"back": back},
                   files={"file": ("good.json", json.dumps(doc), "application/json")})


def tool(app, pid, name, args=None):
    mcp = create_mcp(app.state.archive, app.state.presenter)
    current_grants.set(frozenset({pid}))

    async def call():
        from mcp import Client
        async with Client(mcp) as c:
            res = await c.call_tool(name, args or {})
            return res.is_error, (res.content[0].text if res.is_error else json.loads(res.content[0].text))
    return asyncio.run(call())


def test_materials_only_file_is_accepted_and_keeps_other_sections(settings, transport):
    app, tc, archive, pid = setup(settings, transport)
    weapons = {"format": "GOOD", "version": 2, "weapons": [
        {"key": "StaffOfHoma", "level": 90, "ascension": 6, "refinement": 1, "location": "", "lock": True}]}
    assert "Read 0 artifacts, 1 weapons and 0 materials" in upload(tc, weapons, "weapons").text
    r = upload(tc, {"format": "GOOD", "version": 2, "materials": MATERIALS})
    assert r.status_code == 200 and "9 materials" in r.text
    assert len(archive.good_weapons(pid)) == 1 and archive.inventory(pid) == MATERIALS
    upload(tc, weapons, "weapons")  # no materials section: the scan stays
    assert archive.inventory(pid) == MATERIALS
    assert "good_invalid" in str(upload(tc, {"format": "GOOD", "version": 2}).url)
    good = tc.get(f"/p/{UID}/export/good.json").json()
    assert good["version"] == 3 and good["materials"] == MATERIALS
    assert archive_counts(archive.db)["inventory"] == len(MATERIALS)
    reset_archive(archive.db)
    assert archive_counts(archive.db)["inventory"] == 0


def test_inventory_page_groups_families_and_hides_gadgets(settings, transport):
    app, tc, archive, pid = setup(settings, transport)
    upload(tc, {"format": "GOOD", "version": 2, "materials": MATERIALS})
    page = tc.get(f"/p/{UID}/inventory").text
    assert "Energy Nectar" in page and "max 14" in page and "max 5" in page  # 4 + 30 // 3, 1 + 14 // 3
    assert "Portable Waypoint" not in page and "FutureItem" not in page
    tc.get("/lang/tr")
    tr = tc.get(f"/p/{UID}/inventory?q=nektar").text
    assert "Yalancı Çiçek Nektarı" in tr and "Hero" not in tr
    summary = tc.get(f"/p/{UID}").text
    assert f"/p/{UID}/inventory" in summary and f"/p/{UID}/calculator" in summary


def test_hoyolab_link_in_both_languages(settings, transport):
    app, tc, archive, pid = setup(settings, transport)
    for lang, rest in (("en", "</a> in your browser"), ("tr", "</a>&#39;u aç")):
        tc.get(f"/lang/{lang}")
        page = tc.get("/hoyolab").text
        assert f'<a href="https://www.hoyolab.com" target="_blank" rel="noopener">www.hoyolab.com{rest}' in page


def test_all_characters_pick_uses_the_archived_state(settings, transport):
    app, tc, archive, pid = setup(settings, transport)
    page = tc.get(f"/p/{UID}/calculator?c=a:10000046").text
    assert "Not in your archive" not in page and "Now Lv. 90" in page and 'data-dual="wl"' in page


def test_calculator_start_can_move(settings, transport):
    app, tc, archive, pid = setup(settings, transport)
    base = tc.get(f"/p/{UID}/calculator?c=10000022&t=6-9-10&lv=90-6&part=1").text
    earlier = tc.get(f"/p/{UID}/calculator?c=10000022&tf=4-9-10&t=6-9-10&lf=80-6&lv=90-6&part=1").text
    mora = lambda html: int(html.split('class="big">')[1].split("<")[0].replace(" ", ""))  # noqa: E731
    assert mora(base) == 37500 and mora(earlier) > mora(base)
    for bad in ("tf=7-9-10&t=6-9-10", "lf=90-6&lv=80-5"):
        assert "be reached from that start" in tc.get(f"/p/{UID}/calculator?c=10000022&{bad}&part=1").text


def test_weapon_without_character(settings, transport):
    app, tc, archive, pid = setup(settings, transport)
    weapons = {"format": "GOOD", "version": 2, "weapons": [
        {"key": "StaffOfHoma", "level": 60, "ascension": 3, "refinement": 2, "location": "", "lock": True}]}
    upload(tc, weapons, "weapons")
    assert len(archive.good_weapons(pid)) == 1
    picker = tc.get(f"/p/{UID}/calculator").text
    assert "&amp;w=13501&amp;wn=60-3" in picker and "Lv. 60 · R2" in picker
    page = tc.get(f"/p/{UID}/calculator?w=13501&wn=60-3").text
    assert "Now Lv. 60/60" in page and 'data-dual="wl"' in page and 'data-jump=' in page
    assert 'name="c"' not in page
    every = tc.get(f"/p/{UID}/calculator?wpick=all").text
    assert every.count('class="pick') > picker.count('class="pick')
    fresh = tc.get(f"/p/{UID}/calculator?w=13501&wf=40-1&wl=90-6&part=1").text
    assert 'id="calc-result"' in fresh


def test_all_weapons_start_from_scratch(settings, transport):
    app, tc, archive, pid = setup(settings, transport)
    held = tc.get(f"/p/{UID}/calculator?c=10000046").text
    wid = held.split('name="w" value="')[1].split('"')[0]
    assert 'name="wn" value="' in held and "Now Lv." in held.split('data-dual="wl"')[0].rsplit("calc-head", 1)[1]
    fresh = tc.get(f"/p/{UID}/calculator?c=10000046&w={wid}&wpick=all").text
    assert 'name="wn"' not in fresh and "From level 1" in fresh
    assert 'class="pick-face' in tc.get(f"/p/{UID}/calculator?c=10000046").text


def test_clear_buttons_sit_on_the_cards(settings, transport):
    app, tc, archive, pid = setup(settings, transport)
    page = tc.get(f"/p/{UID}/calculator?c=10000046").text
    assert page.count('class="chip calc-clear"') == 2 and "Clear Character" in page and "Clear Weapon" in page
    clear_weapon = page.split("Clear Weapon")[0].rsplit('href="', 1)[1].split('"')[0].replace("&amp;", "&")
    bare = tc.get(f"/p/{UID}/calculator{clear_weapon}").text
    assert "w=none" in clear_weapon and 'name="w" value="none"' in bare and 'data-dual="wl"' not in bare
    assert bare.count('class="panel calc-who') == 1  # no empty weapon card
    clear_char = page.split("Clear Character")[0].rsplit('href="', 1)[1].split('"')[0].replace("&amp;", "&")
    alone = tc.get(f"/p/{UID}/calculator{clear_char}").text
    assert 'name="c"' not in alone and 'data-dual="wl"' in alone and "Now Lv." in alone


def test_calculator_edge_links(settings, transport):
    app, tc, archive, pid = setup(settings, transport)
    assert "Weapon not found." in tc.get(f"/p/{UID}/calculator?w=abc").text
    old = tc.get(f"/p/{UID}/calculator?c=a:10000005-anemo").text
    assert 'chip el-anemo active" href="?c=traveler&el=anemo' in old
    cleared = tc.get(f"/p/{UID}/calculator?c=10000046&w=none").text
    assert "&amp;w=none&amp;" in cleared and "&wpick=all" in cleared  # switching weapon tabs keeps the weapon cleared


def test_good_holders_outside_the_archive_get_names(settings, transport):
    app, tc, archive, pid = setup(settings, transport)
    upload(tc, {"format": "GOOD", "version": 2, "weapons": [
        {"key": "StaffOfHoma", "level": 90, "ascension": 6, "refinement": 1, "location": "Traveler", "lock": True}]},
        "weapons")
    tc.get("/lang/tr")
    page = tc.get(f"/p/{UID}/weapons").text
    assert "Gezgin" in page and ">Traveler<" not in page
    # No Traveler in the archive, so the holder shows both looks
    assert page.count('holder-face split') == 1 and "UI_AvatarIcon_PlayerBoy" in page and "UI_AvatarIcon_PlayerGirl" in page
    calc = tc.get(f"/p/{UID}/calculator?c=10000046").text
    assert 'class="pick-face split r5"' in calc


def test_dust_of_enlightenment_uses_its_real_icon(settings, transport):
    app, tc, archive, pid = setup(settings, transport)
    dust = app.state.meta.material_by_id("en")["105006"]
    assert dust["icon"] == "UI_ItemIcon_TrainingIteration"


def test_manekin_is_left_out(settings, transport):
    app, tc, archive, pid = setup(settings, transport)
    every = tc.get(f"/p/{UID}/calculator?pick=all").text
    assert "a:10000117" not in every and "a:10000118" not in every and "c=traveler" in every
    assert "level up for free" in tc.get(f"/p/{UID}/calculator?c=a:10000117").text


def test_calculator_says_when_counts_are_unknown(settings, transport):
    app, tc, archive, pid = setup(settings, transport)
    blind = tc.get(f"/p/{UID}/calculator?c=10000022&t=6-9-10&lv=90-6&part=1").text
    assert "Inventory unknown" in blind and "You have everything" not in blind and "Items short" not in blind
    upload(tc, {"format": "GOOD", "version": 2, "materials": MATERIALS})
    stella = tc.get(f"/p/{UID}/calculator?c=10000046&lv=100-6&part=1").text
    assert "Items unknown: 1" in stella and "?/3" in stella and "You have everything" not in stella
    short = tc.get(f"/p/{UID}/calculator?c=10000022&t=6-9-10&lv=90-6&part=1").text
    assert "Items short:" in short and 'class="have">2</span>/9' in short


def test_calculator_page_and_mcp_costs(settings, transport):
    app, tc, archive, pid = setup(settings, transport)
    upload(tc, {"format": "GOOD", "version": 2, "materials": MATERIALS})
    page = tc.get(f"/p/{UID}/calculator?c=10000046&lv=100-6").text
    assert 'id="calc-result"' in page and "UI_ItemIcon_104300" in page
    part = tc.get(f"/p/{UID}/calculator?c=10000022&t=6-9-10&lv=90-6&part=1").text
    assert part.strip().startswith('<div id="calc-result"') and "UI_ItemIcon_104314" in part
    assert "invalid_target" not in part
    bad = tc.get(f"/p/{UID}/calculator?c=10000046&lv=93-6").text
    assert "be reached from that start" in bad
    err, cost = tool(app, pid, "upgrade_cost", {"character": "Venti", "target_talents": [6, 9, 10]})
    assert not err and cost["mora"] == 37500
    rows = {r["item"]: r for r in cost["items"]}
    assert rows["Guide to Diligence"] == {"item": "Guide to Diligence", "required": 9, "owned": 2, "crafted": 3,
                                          "missing": 4}
    assert rows["Shimmering Nectar"]["missing"] == 0 and rows["Shimmering Nectar"]["crafted"] == 5
    err, stella = tool(app, pid, "upgrade_cost", {"character": "Hu Tao", "target_level": 100})
    assert stella["items"] == [{"item": "Masterless Stella Fortuna", "required": 3, "owned": None, "crafted": 0,
                                "missing": None}] and stella["mora"] == 0
    err, weapon = tool(app, pid, "upgrade_cost", {"weapon": "Staff of Homa", "weapon_target_level": 20})
    assert not err and weapon["weapon"]["from"] == {"level": 1, "ascension": 0} and weapon["mora"] > 0
    err, msg = tool(app, pid, "upgrade_cost", {"character": "Hu Tao", "target_level": 93})
    assert err and "invalid_target" in msg


def test_mcp_inventory_tags_and_locks(settings, transport):
    app, tc, archive, pid = setup(settings, transport)
    _, empty = tool(app, pid, "list_inventory")
    assert empty["good_import"] is None
    upload(tc, {"format": "GOOD", "version": 2, "materials": MATERIALS})
    _, overview = tool(app, pid, "list_inventory")
    assert set(overview["sections"]) == {"development", "materials"}
    _, nectar = tool(app, pid, "list_inventory", {"query": "nectar"})
    tiers = nectar["families"][0]["tiers"]
    assert [t["owned"] for t in tiers] == [30, 4, 1] and [t["max_after_crafting"] for t in tiers] == [30, 14, 5]
    err, _ = tool(app, pid, "list_inventory", {"section": "food"})
    assert err
    _, build = tool(app, pid, "get_build", {"character": "Hu Tao"})
    assert isinstance(build["materials"], list)
    tc.post(f"/p/{UID}/tags", data={"name": "Main", "color": "#e0b04a", "description": "x"})
    tc.post(f"/p/{UID}/tags", data={"name": "Bench", "color": "#5d8fd6", "description": "y"})
    tool(app, pid, "tag_character", {"tag": "Main", "characters": ["Hu Tao"]})
    tool(app, pid, "tag_character", {"tag": "Bench", "characters": ["Raiden Shogun"]})
    _, listed = tool(app, pid, "list_characters", {"tag": ["Main", "Bench"]})
    assert {c["character"] for c in listed["characters"]} == {"Hu Tao", "Raiden Shogun"}
    _, arts = tool(app, pid, "list_artifacts")
    assert set(arts["locks"]) == {"locked", "unlocked", "unknown"}
    _, unknown = tool(app, pid, "list_artifacts", {"lock": ["unknown"]})
    assert unknown["total"] == arts["total"] and all(a["lock"] == "unknown" for a in unknown["artifacts"])
    err, _ = tool(app, pid, "list_artifacts", {"lock": ["maybe"]})
    assert err
