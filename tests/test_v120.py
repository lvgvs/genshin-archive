"""1.2.0: profile summary, characters page with a star filter, profile picture, Manekin/Manekina, placeholder."""

from __future__ import annotations

import asyncio
import copy
import json
import re

from fastapi.testclient import TestClient

from genshin_archive.app import create_app
from genshin_archive.mcp_server import create_mcp
from genshin_archive.presenter import element_key
from genshin_archive.tokens import current_grants

from .conftest import UID
from .test_hoyolab_import import ENTRIES

MANEKINA = {"id": 10000118, "rank": 5, "name": "Manekina", "element": None, "weaponType": "WEAPON_SWORD_ONE_HAND",
            "icon": "UI_AvatarIcon_MannequinGirl"}


def started(settings, transport):
    app = create_app(settings, transport)
    tc = TestClient(app, base_url="http://archive.local")
    tc.__enter__()
    tc.post("/profiles", data={"uid": UID})
    return app, tc


def with_manekina(app):
    """Enka lists Manekina with an empty entry; Project Amber has her."""
    meta = app.state.presenter.meta
    meta.characters["10000118"] = {}
    meta.yatta.setdefault(("en", "avatar"), {})["10000118"] = MANEKINA
    return meta


def test_empty_enka_entry_falls_back_to_project_amber(settings, transport):
    app, tc = started(settings, transport)
    info = with_manekina(app).character("10000118")
    assert info.icon == "UI_AvatarIcon_MannequinGirl" and info.splash == "UI_Gacha_AvatarImg_MannequinGirl"
    assert info.rarity == 5 and info.element is None
    tc.__exit__(None, None, None)


def test_element_from_hoyolab_snapshot():
    assert element_key("Wind") == "anemo"
    assert element_key(None, {"base": {"element": "Anemo"}, "relics": []}) == "anemo"
    assert element_key(None, {"avatarId": 1}) is None and element_key(None, None) is None


def test_manekina_imported_from_hoyolab(settings, transport):
    app, tc = started(settings, transport)
    with_manekina(app)
    archive = app.state.archive
    entry = copy.deepcopy(next(e for e in ENTRIES if e["base"]["id"] == 10000046))
    entry["base"].update(id=10000118, name="Manekina", element="Anemo", icon="", side_icon="")
    result = asyncio.run(archive.import_hoyolab(UID, [entry]))
    assert "10000118" in result["new_snapshots"], result
    page = tc.get(f"/p/{UID}/characters").text
    card = re.search(r'<a class="card[^"]*" href="/p/\d+/c/10000118">', page).group(0)
    assert "el-anemo" in card and "r5" in card and "special" in card
    assert "/img/UI_AvatarIcon_MannequinGirl.png" in page
    hero = tc.get(f"/p/{UID}/c/10000118").text
    assert "/img/UI_Gacha_AvatarImg_MannequinGirl.png" in hero and "char-hero el-anemo" in hero
    tc.__exit__(None, None, None)


def test_placeholder_for_characters_without_art(settings, transport):
    app, tc = started(settings, transport)
    page = tc.get(f"/p/{UID}/characters").text
    assert "this.src='/static/character-placeholder.svg'" in page
    r = tc.get("/static/character-placeholder.svg")
    assert r.status_code == 200 and "<svg" in r.text
    tc.__exit__(None, None, None)


def test_summary_page(settings, transport):
    app, tc = started(settings, transport)
    page = tc.get(f"/p/{UID}").text
    for href in ("/characters", "/weapons", "/artifacts", "/tags"):
        assert f'href="/p/{UID}{href}"' in page
    assert 'aria-current="page">Summary</a>' in page
    assert "Recently updated" in page and "× 5★" in page and "Best crit value" in page
    assert 'class="grid"' in page
    # The profile picture from Enka (profilePicture.id 2000) sits left of the name.
    assert 'src="/img/UI_AvatarIcon_Venti_Circle.png"' in page
    assert 'src="/img/UI_AvatarIcon_Venti_Circle.png"' in tc.get("/").text
    assert app.state.presenter.meta.profile_icon(1) == "UI_AvatarIcon_PlayerBoy_Circle"
    assert app.state.presenter.meta.profile_icon(999) is None
    tc.cookies.set("lang", "tr")
    tr = tc.get(f"/p/{UID}").text
    assert ">Artifactlar</a>" in tr and ">Etiketler</a>" in tr and "Son güncellenenler" in tr
    tc.__exit__(None, None, None)


def test_characters_page_star_filter(settings, transport):
    app, tc = started(settings, transport)
    archive, presenter = app.state.archive, app.state.presenter
    pid = archive.get_profile(UID)["id"]
    rarities = [presenter.card(i, "en")["rarity"] for i in archive.list_characters(pid)]

    def count(url):
        return tc.get(url).text.count('<a class="card ')

    assert count(f"/p/{UID}/characters") == len(rarities)
    assert count(f"/p/{UID}/characters?stars=5") == rarities.count(5)
    assert count(f"/p/{UID}/characters?stars=4") == rarities.count(4)
    assert count(f"/p/{UID}/characters?stars=9") == len(rarities)
    tag_id = archive.create_tag(pid, "Abyss", "#ff0000", "")
    page = tc.get(f"/p/{UID}/characters?stars=5&sort=level").text
    assert f'href="?tag={tag_id}&amp;stars=5&amp;sort=level"' in page

    mcp = create_mcp(archive, presenter)
    current_grants.set(frozenset({pid}))

    async def tool(name, args=None):
        from mcp import Client
        async with Client(mcp) as c:
            return json.loads((await c.call_tool(name, args or {})).content[0].text)
    five = asyncio.run(tool("list_characters", {"rarity": 5}))["characters"]
    assert len(five) == rarities.count(5) and all(c["rarity"] == 5 for c in five)
    profile = asyncio.run(tool("list_profiles"))["profiles"][0]
    assert "signature" in profile
    tc.__exit__(None, None, None)


def test_hoyolab_import_updates_name_and_rank(settings, transport):
    app, tc = started(settings, transport)
    archive = app.state.archive
    asyncio.run(archive.import_hoyolab(UID, ENTRIES[:1], {"nickname": "Renamed", "level": 61}))
    profile = archive.get_profile(UID)
    assert profile["nickname"] == "Renamed" and profile["level"] == 61
    asyncio.run(archive.import_hoyolab(UID, ENTRIES[:1]))
    assert archive.get_profile(UID)["nickname"] == "Renamed"
    assert archive.get_profile(UID)["profile_picture"] == 2000
    tc.__exit__(None, None, None)


def test_picked_element_survives_enka_refresh(settings, transport, upstream):
    """Enka doesn't report Manekina's element: a refresh keeps the one HoYoLAB gave, never blanks it,
    and without any HoYoLAB entry the element shows as unknown."""
    from .test_core import expire_cooldown

    app, tc = started(settings, transport)
    with_manekina(app)
    archive = app.state.archive
    pid = archive.get_profile(UID)["id"]
    # Before any HoYoLAB entry: Enka sees Manekina, element unknown.
    hutao = copy.deepcopy(upstream.avatar("10000046"))
    hutao["avatarId"] = 10000118
    upstream.profile["avatarInfoList"].append(hutao)
    upstream.profile["playerInfo"]["showAvatarInfoList"].append({"avatarId": 10000118, "level": 90})
    expire_cooldown(archive)
    asyncio.run(archive.refresh(UID))
    page = tc.get(f"/p/{UID}/c/10000118").text
    assert "Enka doesn&#39;t report it" in page and "? Element" in page

    # HoYoLAB tells the element; a later Enka entry with a different build keeps it.
    entry = copy.deepcopy(next(e for e in ENTRIES if e["base"]["id"] == 10000046))
    entry["base"].update(id=10000118, name="Manekina", element="Anemo", level=80)
    asyncio.run(archive.import_hoyolab(UID, [entry]))
    hutao["propMap"]["4001"]["val"] = "89"
    expire_cooldown(archive)
    result = asyncio.run(archive.refresh(UID))
    assert "10000118" in result["new_snapshots"], result
    latest = archive.snapshots(pid, "10000118")[0]
    assert "avatarId" in latest["raw"] and latest["raw"]["picked_element"] == "Anemo"
    card = re.search(r'<a class="card[^"]*" href="/p/\d+/c/10000118">', tc.get(f"/p/{UID}/characters").text)
    assert "el-anemo" in card.group(0)
    # The oldest entry predates the element; its page borrows it from the others.
    oldest = archive.snapshots(pid, "10000118")[-1]
    old_page = tc.get(f"/p/{UID}/c/10000118?snapshot={oldest['id']}").text
    assert "char-hero el-anemo" in old_page and "? Element" not in old_page
    tc.__exit__(None, None, None)


def test_names_from_before_profile_pictures_are_fetched_again(settings, transport):
    """An upgrade from 1.1.x has fresh name lists but no pfps.json: they count as stale, so the profile
    picture appears without waiting for the next scheduled update."""
    app, tc = started(settings, transport)
    meta = app.state.presenter.meta
    assert meta.pfps and not meta.is_stale()
    meta.pfps = {}
    assert meta.is_stale()
    tc.__exit__(None, None, None)
