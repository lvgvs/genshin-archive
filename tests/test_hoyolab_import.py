"""HoYoLAB character/detail -> archive snapshots. The fixture is a handful of real characters from a
diagnostic file with account details removed."""

from __future__ import annotations

import asyncio
import copy
import json

from fastapi.testclient import TestClient

from genshin_archive import hoyolab
from genshin_archive.app import create_app
from genshin_archive.enka import parse_avatar
from genshin_archive.hoyolab_convert import ascension, convert, same_build
from genshin_archive.presenter import Presenter

from .conftest import FIXTURES, UID
from .test_core import expire_cooldown, make_archive

ENTRIES = json.loads((FIXTURES / "hoyolab_characters.json").read_text(encoding="utf-8"))["list"]
PROMOTE = json.loads((FIXTURES / "yatta_en_avatar_10000070.json").read_text(encoding="utf-8"))["data"]["upgrade"]
CURVE = json.loads((FIXTURES / "yatta_static_avatarCurve.json").read_text(encoding="utf-8"))["data"]


def entry(avatar_id: int) -> dict:
    return copy.deepcopy(next(e for e in ENTRIES if e["base"]["id"] == avatar_id))


def promote() -> dict:
    hp = next(p for p in PROMOTE["prop"] if p["propType"] == "FIGHT_PROP_BASE_HP")
    return {"init": hp["initValue"], "curve": hp["type"],
            "adds": {str(p["promoteLevel"]): (p.get("addProps") or {}).get("FIGHT_PROP_BASE_HP", 0)
                     for p in PROMOTE["promote"]}}


def plain(e: dict, **kw) -> dict:
    return convert(e, depot=kw.get("depot"), proud_map=kw.get("proud_map", {}), weapon_icon=None,
                   promote=kw.get("promote"), curve=kw.get("curve", {}))


def test_matches_enka_for_the_same_build(upstream):
    """Hu Tao and Raiden are in both fixtures with the same gear."""
    for aid in ("10000046", "10000052"):
        enka = parse_avatar(upstream.avatar(aid))
        ours = plain(entry(int(aid)))
        assert same_build(ours, enka) and same_build(enka, ours)
        assert [a["subs"] for a in ours["artifacts"]] == [a["subs"] for a in enka["artifacts"]]
        assert [a["set_id"] for a in ours["artifacts"]] == [a["set_id"] for a in enka["artifacts"]]
        assert ours["weapon"]["id"] == enka["weapon"]["id"] and ours["weapon"]["refinement"] == enka["weapon"]["refinement"]
    changed = parse_avatar(upstream.avatar("10000046"))
    changed["artifacts"][0]["subs"][0]["value"] += 5.8
    assert not same_build(plain(entry(10000046)), changed)


def test_constellation_talent_bonus_is_taken_off():
    raiden = plain(entry(10000052))  # C3: burst +3, HoYoLAB sends 13
    assert raiden["skill_levels"]["10525"] == 10 and raiden["skill_extra"] == {"s10525": 3}
    assert plain(entry(10000052), proud_map={"10525": 5239})["skill_extra"] == {"5239": 3}
    mona = plain(entry(10000041))  # an extra talent (alternate sprint) is kept, not special-cased
    assert len(mona["skill_levels"]) == 4


def test_ascension_at_a_level_cap():
    nilou = entry(10000070)
    assert plain(nilou, promote=promote(), curve=CURVE)["ascension"] == 5
    p = promote()
    base_hp = p["init"] * CURVE["80"]["curveInfos"][p["curve"]]
    assert ascension(80, base_hp + float(p["adds"]["6"]), p, CURVE) == 6
    assert ascension(80, base_hp + 1234, p, CURVE) is None  # matches neither phase: unknown
    assert ascension(80, 1.0, None, CURVE) is None
    assert ascension(85, None, None, {}) == 6 and ascension(55, None, None, {}) == 3


def test_empty_slots_and_values():
    noelle = plain(entry(10000034))
    assert noelle["artifacts"] == []
    hutao = plain(entry(10000046))
    flower = hutao["artifacts"][0]
    assert flower["slot"] == "flower" and flower["icon"].startswith("UI_RelicIcon_") and flower["icon"].endswith("_4")
    assert all(isinstance(s["value"], float) for s in flower["subs"])
    assert 0.3 < hutao["panel"]["crit_rate"] < 1


def test_import_then_enka_refresh(settings, transport, upstream):
    archive, presenter, client = make_archive(settings, transport)

    async def run():
        first = await archive.import_hoyolab(UID, ENTRIES, {"nickname": "Lumine", "level": 58})
        again = await archive.import_hoyolab(UID, ENTRIES)
        expire_cooldown(archive)
        enka = await archive.refresh(UID)
        await client.aclose()
        return first, again, enka

    first, again, enka = asyncio.run(run())
    assert set(first["new_snapshots"]) == {"10000052", "10000046", "10000041", "10000005-504", "10000070",
                                           "10000034", "10000079"} and first["skipped"] == []
    assert again["new_snapshots"] == [] and len(again["unchanged"]) == 7
    profile = archive.get_profile(UID)
    hutao = archive.snapshots(profile["id"], "10000046")
    # Enka saw the same build: no second entry, the entry now holds Enka's exact values.
    assert len(hutao) == 1 and "avatarId" in hutao[0]["raw"]
    assert "10000046" in enka["unchanged"]
    nilou = archive.snapshots(profile["id"], "10000070")[0]
    assert nilou["data"]["ascension"] == 5
    view = Presenter(archive.meta).detail(nilou["data"], "en", nilou["raw"])
    assert view["all_stats"]["base"] and any(s["upgrades"] for a in view["artifacts"] for s in a["subs_view"])
    chars = {c["char_key"]: c for c in archive.list_characters(profile["id"])}
    assert chars["10000070"]["in_showcase"] == 0 and chars["10000046"]["in_showcase"] == 1


def test_import_route(settings, transport, monkeypatch):
    async def accounts(cookies):
        return [{"uid": UID, "nickname": "Lumine", "level": 58, "server": "Europe"}]

    async def characters(cookies, uid):
        return {"list": ENTRIES}

    monkeypatch.setattr(hoyolab, "accounts", accounts)
    monkeypatch.setattr(hoyolab, "characters", characters)
    app = create_app(settings, transport)
    with TestClient(app, base_url="http://archive.local") as tc:
        cookie = "ltuid_v2=1234567; ltoken_v2=v2_bogus"
        assert "Import" in tc.post("/hoyolab", data={"cookie": cookie}).text
        r = tc.post("/hoyolab/import", data={"cookie": cookie, "uid": UID})
        assert r.headers["cache-control"] == "no-store" and "New snapshot for 7 characters" in r.text
        # The cookie stays only in the hidden form field so other accounts can be imported without pasting again.
        assert r.text.count("v2_bogus") == r.text.count("v2_bogus</textarea>") and "In the archive: " in r.text
        assert "Unknown account" not in r.text
        bad = tc.post("/hoyolab/import", data={"cookie": cookie, "uid": "700000002"})
        assert "New entry" not in bad.text
        # The import created the profile, then Enka added the showcased Venti (Hu Tao and Raiden were the same).
        assert len(app.state.archive.list_characters(app.state.archive.get_profile(UID)["id"])) == 8


def test_artifacts_page(settings, transport, monkeypatch):
    async def accounts(cookies):
        return [{"uid": UID, "nickname": "Lumine", "level": 58, "server": "Europe"}]

    async def characters(cookies, uid):
        return {"list": ENTRIES}

    monkeypatch.setattr(hoyolab, "accounts", accounts)
    monkeypatch.setattr(hoyolab, "characters", characters)
    app = create_app(settings, transport)
    with TestClient(app, base_url="http://archive.local") as tc:
        tc.post("/hoyolab/import", data={"cookie": "ltuid_v2=1234567; ltoken_v2=v2_bogus", "uid": UID})
        page = tc.get(f"/p/{UID}/artifacts")
        assert page.status_code == 200 and "Pieces in the bag" in page.text
        archive = app.state.archive
        total = sum(len(c["data"]["artifacts"]) for c in archive.list_characters(archive.get_profile(UID)["id"])
                    if c.get("traveler_active") is not False)
        assert f"{total} pieces" in page.text and f"/p/{UID}/c/10000046" in page.text
        flowers = tc.get(f"/p/{UID}/artifacts?slot=flower&sort=set").text
        chars = [c for c in archive.list_characters(archive.get_profile(UID)["id"]) if c.get("traveler_active") is not False]
        assert f"{sum(1 for c in chars for a in c['data']['artifacts'] if a['slot'] == 'flower')} pieces" in flowers
        assert "0 pieces" in tc.get(f"/p/{UID}/artifacts?set=999999").text
        assert f"/p/{UID}/artifacts" in tc.get(f"/p/{UID}").text
        tc.cookies.set("lang", "tr")
        assert "Çantadaki parçalar" in tc.get(f"/p/{UID}/artifacts").text


def test_good_import_round_trip(settings, transport, monkeypatch):
    """Export GOOD, add two bag pieces, import it back: worn pieces show once, the bag pieces are added and
    go back out unequipped. Main stat values are rebuilt from the level curve."""
    async def accounts(cookies):
        return [{"uid": UID, "nickname": "Lumine", "level": 58, "server": "Europe"}]

    async def characters(cookies, uid):
        return {"list": ENTRIES}

    monkeypatch.setattr(hoyolab, "accounts", accounts)
    monkeypatch.setattr(hoyolab, "characters", characters)
    app = create_app(settings, transport)
    with TestClient(app, base_url="http://archive.local") as tc:
        tc.post("/hoyolab/import", data={"cookie": "ltuid_v2=1234567; ltoken_v2=v2_bogus", "uid": UID})
        archive = app.state.archive
        pid = archive.get_profile(UID)["id"]
        assert "HoYoLAB sends stats already rounded" in tc.get(f"/p/{UID}/c/10000070").text
        good = json.loads(tc.get(f"/p/{UID}/export/good.json").text)
        worn = len(good["artifacts"])
        assert worn > 0
        bag = [dict(a, location="", level=0) for a in good["artifacts"][:2]]
        good["artifacts"] += bag
        held = len(good["weapons"])
        assert held > 0
        good["weapons"] += [dict(good["weapons"][0], location="", refinement=5)]
        r = tc.post(f"/p/{UID}/good", data={"back": "artifacts"},
                    files={"file": ("good.json", json.dumps(good), "application/json")})
        assert r.status_code == 200 and f"Read {worn + 2} artifacts, {held + 1} weapons and 0 materials" in r.text
        stored = archive.good_artifacts(pid)
        worn_snap = [a for c in archive.list_characters(pid) for a in c["data"]["artifacts"]]
        # main values from the curve equal the ones HoYoLAB sent, for every worn piece
        for g in stored[:worn]:
            match = [w for w in worn_snap if w["set_id"] == g["set_id"] and w["slot"] == g["slot"]
                     and w["main"]["prop"] == g["main"]["prop"] and w["level"] == g["level"]]
            assert any(abs(w["main"]["value"] - g["main"]["value"]) < 0.05 for w in match)
        page = tc.get(f"/p/{UID}/artifacts").text
        assert f"{len(worn_snap) + 2} pieces" in page and "Bag (GOOD file)" in page
        assert "2 pieces" in tc.get(f"/p/{UID}/artifacts?where=bag").text
        again = json.loads(tc.get(f"/p/{UID}/export/good.json").text)
        assert len(again["artifacts"]) == worn + 2
        assert [a["location"] for a in again["artifacts"][-2:]] == ["", ""]
        # Weapons: each held weapon absorbs its GOOD copy; the bag copy goes back out unequipped, once.
        assert len(again["weapons"]) == held + 1
        assert again["weapons"][-1]["location"] == "" and again["weapons"][-1]["refinement"] == 5
        weapons = tc.get(f"/p/{UID}/weapons").text
        assert f"{held + 1} weapons from your GOOD import" in weapons and "In the bag" in weapons
        assert "Full inventory from a GOOD file" in weapons
        bad = tc.post(f"/p/{UID}/good", data={"back": "weapons"}, files={"file": ("x.json", "{}", "application/json")})
        assert "a GOOD file the app can read" in bad.text and len(archive.good_artifacts(pid)) == worn + 2
        assert str(bad.url).endswith("/weapons?err=good_invalid")
        tc.post(f"/p/{UID}/good/delete", data={"back": "weapons"})
        assert archive.good_artifacts(pid) == [] and archive.good_weapons(pid) == []
        assert "Upload a GOOD file to see your whole inventory" in tc.get(f"/p/{UID}/weapons").text
        tc.cookies.set("lang", "tr")
        assert "GOOD dosyasından" in tc.get(f"/p/{UID}/artifacts").text


def test_set_icon_names(settings, transport):
    from genshin_archive.meta import MetaStore

    archive, _, client = make_archive(settings, transport)
    asyncio.run(archive.meta.refresh(client, force=True))
    names = MetaStore(settings).set_icon_names()
    assert names and all(n.startswith("UI_RelicIcon_") for n in names) and len(names) % 5 == 0
    asyncio.run(client.aclose())


def test_import_two_accounts_without_profiles(settings, transport, monkeypatch):
    """Two servers on one login: no UID added first, both chosen, each gets its own profile."""
    other = "700000002"

    async def accounts(cookies):
        return [{"uid": UID, "nickname": "Lumine", "level": 58, "server": "Europe"},
                {"uid": other, "nickname": "Aether", "level": 30, "server": "Asia"}]

    async def characters(cookies, uid):
        return {"list": ENTRIES if uid == UID else ENTRIES[:2]}

    monkeypatch.setattr(hoyolab, "accounts", accounts)
    monkeypatch.setattr(hoyolab, "characters", characters)
    app = create_app(settings, transport)
    with TestClient(app, base_url="http://archive.local") as tc:
        cookie = "ltuid_v2=1234567; ltoken_v2=v2_bogus"
        assert "HoYoLAB" in tc.get("/").text and 'href="/hoyolab"' in tc.get("/").text
        page = tc.post("/hoyolab", data={"cookie": cookie}).text
        assert page.count('name="uid"') >= 2 and page.count("New profile") == 2
        r = tc.post("/hoyolab/import", data={"cookie": cookie, "uid": [UID, other]})
        assert "Lumine" in r.text and "Aether" in r.text and "New profile" not in r.text
        archive = app.state.archive
        assert {p["uid"] for p in archive.list_profiles()} == {UID, other}
        assert archive.get_profile(other)["nickname"] == "Aether"
        assert "Europe" in tc.get(f"/p/{other}").text and "Europe" in tc.get("/").text
        assert len(archive.list_characters(archive.get_profile(other)["id"])) == 2
        # A UID that isn't on this login is refused and nothing is written for it.
        bad = tc.post("/hoyolab/import", data={"cookie": cookie, "uid": "700000009"})
        assert archive.get_profile("700000009") is None and "flash error" in bad.text
