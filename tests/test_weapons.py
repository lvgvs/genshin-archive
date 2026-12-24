"""Manual weapon inventory: modes, links to characters' latest snapshots, the matching page, export and MCP."""

from __future__ import annotations

import asyncio
import json

from fastapi.testclient import TestClient

from genshin_archive.app import create_app
from genshin_archive.backup import reset_archive
from genshin_archive.good import export_good
from genshin_archive.mcp_server import create_mcp
from genshin_archive.tokens import current_grants
from genshin_archive.weapons import InventoryError, WeaponInventory, ascension_for, holders_from

from .conftest import UID
from .test_good import validate_good
from .test_v020 import two_elements

AQUA, HOMA, ENGULFING, SILVER, SKIN = "15508", "13501", "13509", "11201", "310001"


def client(settings, transport):
    app = create_app(settings, transport)
    tc = TestClient(app, base_url="http://archive.local")
    tc.__enter__()
    tc.post("/profiles", data={"uid": UID})
    archive = app.state.archive
    return app, tc, archive, archive.get_profile(UID)["id"]


def holders(archive, pid):
    return holders_from(archive.list_characters(pid))


def h_key(h, weapon_id):
    return next(k for k, v in h.items() if v["weapon_id"] == weapon_id)


def test_auto_add_only_without_any_copy(settings, transport):
    """A copy on another character may be the same weapon seen in an older snapshot: ask, don't add.
    A character the user unlinked a copy from isn't given a new copy by itself."""
    app, tc, archive, pid = client(settings, transport)
    inv = WeaponInventory(archive.db)
    h = holders(archive, pid)
    inv.start_manual(pid, h, seed=True)
    homa = next(c for c in inv.copies(pid) if c["weapon_id"] == HOMA)
    raiden = dict(h["10000052"], weapon_id=HOMA)  # Raiden's snapshot now shows a Homa too
    pending = inv.sync(pid, {**h, "10000052": raiden})
    assert [p["char_key"] for p in pending] == ["10000052"] and pending[0]["candidates"] == []
    assert [c["id"] for c in inv.copies(pid) if c["weapon_id"] == HOMA] == [homa["id"]]
    aqua = next(c for c in inv.copies(pid) if c["weapon_id"] == AQUA)
    inv.unlink(pid, aqua["id"])
    inv.delete(pid, aqua["id"])
    assert h_key(h, AQUA) in {p["char_key"] for p in inv.sync(pid, h)}
    assert not any(c["weapon_id"] == AQUA for c in inv.copies(pid))
    tc.__exit__(None, None, None)


def test_ascension_for_level():
    assert [ascension_for(lv) for lv in (1, 20, 21, 40, 41, 80, 81, 90)] == [0, 0, 1, 1, 2, 5, 6, 6]


def test_seeded_inventory_links_every_held_weapon(settings, transport):
    app, tc, archive, pid = client(settings, transport)
    inv = WeaponInventory(archive.db)
    h = holders(archive, pid)
    assert {x["weapon_id"] for x in h.values()} == {AQUA, HOMA, ENGULFING}
    assert inv.start_manual(pid, h, seed=True) == 3
    assert inv.sync(pid, h) == []
    assert {c["char_key"] for c in inv.copies(pid)} == set(h)
    try:
        inv.start_manual(pid, h, seed=True)
        raise AssertionError("second start must fail")
    except InventoryError as exc:
        assert exc.code == "inventory_exists"
    tc.__exit__(None, None, None)


def test_sync_follows_snapshots_and_never_guesses(settings, transport):
    app, tc, archive, pid = client(settings, transport)
    inv = WeaponInventory(archive.db)
    h = holders(archive, pid)
    inv.start_manual(pid, h, seed=False)
    # An identical free copy is linked without asking; identical copies can't be told apart.
    first, second = inv.add(pid, HOMA, 1, 90, quantity=2)
    # Two Engulfing copies that differ from what Raiden holds (R2, Lv. 90): the user decides.
    inv.add(pid, ENGULFING, 1, 90)
    inv.add(pid, ENGULFING, 3, 80)
    pending = {p["weapon_id"]: p for p in inv.sync(pid, h)}
    copies = {c["id"]: c for c in inv.copies(pid)}
    assert copies[first]["char_key"] == "10000046" and copies[second]["char_key"] is None
    assert set(pending) == {ENGULFING} and len(pending[ENGULFING]["candidates"]) == 2
    assert all(c["char_key"] is None for c in inv.copies(pid) if c["weapon_id"] == ENGULFING)
    # No Aqua copy at all: nothing to mix it up with, so it's added and linked.
    aqua = [c for c in inv.copies(pid) if c["weapon_id"] == AQUA]
    assert len(aqua) == 1 and aqua[0]["char_key"] == h_key(h, AQUA)

    # Snapshot shows R2 Lv. 80: refinement goes up, level stays at 90 because it never goes down.
    h["10000046"].update(refinement=2, level=80, ascension=5)
    inv.sync(pid, h)
    homa = next(c for c in inv.copies(pid) if c["id"] == first)
    assert (homa["refinement"], homa["level"], homa["ascension"]) == (2, 90, 6)
    # Hu Tao now holds another weapon: the Homa copy becomes free.
    h["10000046"]["weapon_id"] = AQUA
    inv.sync(pid, h)
    assert next(c for c in inv.copies(pid) if c["id"] == first)["char_key"] is None
    tc.__exit__(None, None, None)


def test_traveler_link_moves_with_the_latest_element(settings, transport, upstream):
    async def scenario():
        archive, _, client = await two_elements(settings, transport, upstream)
        return archive, client
    archive, client_ = asyncio.run(scenario())
    pid = archive.get_profile(UID)["id"]
    inv = WeaponInventory(archive.db)
    h = holders(archive, pid)
    assert "10000005-508" in h and "10000005-504" not in h  # older element doesn't hold a second copy
    inv.start_manual(pid, h, seed=True)
    linked = {c["char_key"] for c in inv.copies(pid)}
    assert "10000005-508" in linked and "10000005-504" not in linked
    # Pretend the Anemo element is the latest again: the same copy moves over.
    moved = {k: v for k, v in h.items() if k != "10000005-508"}
    moved["10000005-504"] = {**h["10000005-508"], "char_key": "10000005-504"}
    assert inv.sync(pid, moved) == []
    assert "10000005-504" in {c["char_key"] for c in inv.copies(pid)}
    assert len(inv.copies(pid)) == len(h)
    asyncio.run(client_.aclose())


def test_weapons_pages(settings, transport):
    app, tc, archive, pid = client(settings, transport)
    page = tc.get(f"/p/{UID}/weapons")
    assert "built automatically" in page.text and f"/p/{UID}/weapons/start" in page.text
    assert tc.get(f"/p/{UID}/weapons/catalog", follow_redirects=False).headers["location"].endswith("/weapons/start")
    assert "3 weapons" in tc.get(f"/p/{UID}/weapons/start").text

    tc.post(f"/p/{UID}/weapons/start")
    page = tc.get(f"/p/{UID}/weapons").text
    assert 'id="unlinked"' not in page and len(WeaponInventory(archive.db).copies(pid)) == 3
    with archive.db.connect() as conn:  # an inventory started empty in an older version
        conn.execute("DELETE FROM weapon_copies")

    catalog = tc.get(f"/p/{UID}/weapons/catalog").text
    assert "Staff of Homa" in catalog and "Silver Sword" not in catalog and "Serpent Devourer" not in catalog
    assert "Silver Sword" in tc.get(f"/p/{UID}/weapons/catalog?stars=all").text
    two = tc.get(f"/p/{UID}/weapons/catalog?stars=2").text
    assert "Silver Sword" in two and "Staff of Homa" not in two
    assert "Staff of Homa" in tc.get(f"/p/{UID}/weapons/catalog?stars=bogus").text  # falls back to 3+
    bows = tc.get(f"/p/{UID}/weapons/catalog?type=WEAPON_BOW").text
    assert "Aqua Simulacra" in bows and "Staff of Homa" not in bows
    tc.cookies.set("lang", "tr")
    assert "Homa&#39;nın Asası" in tc.get(f"/p/{UID}/weapons/catalog?q=homa").text
    assert "Mızrak" in tc.get(f"/p/{UID}/weapons/catalog").text
    tc.cookies.set("lang", "en")

    r = tc.post(f"/p/{UID}/weapons/add", data={"weapon_id": ENGULFING, "refinement": "1", "level": "90",
                                                "quantity": "2", "back": "type=WEAPON_POLE"}, follow_redirects=False)
    assert r.headers["location"] == f"/p/{UID}/weapons/catalog?type=WEAPON_POLE&ok=weapon_added#w{ENGULFING}"
    assert "err=weapon_unknown" in tc.post(f"/p/{UID}/weapons/add", data={"weapon_id": SKIN},
                                           follow_redirects=False).headers["location"]
    bad = tc.post(f"/p/{UID}/weapons/add", data={"weapon_id": HOMA, "refinement": "6"}, follow_redirects=False)
    assert "err=weapon_values_invalid" in bad.headers["location"]
    inv = WeaponInventory(archive.db)
    defaults = inv.copies(pid)
    assert [(c["weapon_id"], c["refinement"], c["level"], c["ascension"]) for c in defaults] == [(ENGULFING, 1, 90, 6)] * 2

    # Raiden holds Engulfing R2: two candidates, the user picks one.
    page = tc.get(f"/p/{UID}/weapons").text
    assert "Free copy: R1 · Lv. 90" in page and "becomes R2 · Lv. 90" in page
    pick = defaults[1]["id"]
    tc.post(f"/p/{UID}/weapons/match", data={"char_key": "10000052", "choice": str(pick)})
    linked = next(c for c in inv.copies(pid) if c["id"] == pick)
    assert linked["char_key"] == "10000052" and linked["refinement"] == 2
    assert "err=weapon_match_gone" in tc.post(f"/p/{UID}/weapons/match", data={"char_key": "10000052",
                                              "choice": "new"}, follow_redirects=False).headers["location"]
    assert inv.sync(pid, holders(archive, pid)) == []
    page = tc.get(f"/p/{UID}/weapons").text
    assert 'id="unlinked"' not in page and "Not held by any character" in page

    # Linked copies can't be edited or deleted; free ones can.
    assert "err=weapon_copy_linked" in tc.post(f"/p/{UID}/weapons/copy/{pick}/delete",
                                               follow_redirects=False).headers["location"]
    free = next(c for c in inv.copies(pid) if not c["char_key"])
    tc.post(f"/p/{UID}/weapons/copy/{free['id']}/edit", data={"refinement": "5", "level": "70"})
    edited = next(c for c in inv.copies(pid) if c["id"] == free["id"])
    assert (edited["refinement"], edited["level"], edited["ascension"]) == (5, 70, 4)
    tc.post(f"/p/{UID}/weapons/copy/{free['id']}/duplicate")
    tc.post(f"/p/{UID}/weapons/copy/{free['id']}/delete")
    assert len(inv.copies(pid)) == 4  # 3 held + the duplicate of the deleted free copy

    tc.cookies.set("lang", "tr")
    assert "Hiçbir karakterde değil" in tc.get(f"/p/{UID}/weapons").text
    tc.cookies.set("lang", "en")
    assert "err=inventory_stop_confirm" in tc.post(f"/p/{UID}/weapons/stop",
                                                   follow_redirects=False).headers["location"]
    tc.post(f"/p/{UID}/weapons/stop", data={"confirm": "1"})
    assert inv.mode(pid) == "auto" and inv.copies(pid) == []
    tc.__exit__(None, None, None)


def test_good_and_mcp_include_free_copies(settings, transport):
    app, tc, archive, pid = client(settings, transport)
    inv = WeaponInventory(archive.db)
    inv.start_manual(pid, holders(archive, pid), seed=True)
    inv.add(pid, HOMA, 3, 80)
    good = json.loads(tc.get(f"/p/{UID}/export/good.json").text)
    assert validate_good(good) == []
    homas = [w for w in good["weapons"] if w["key"] == "StaffOfHoma"]
    assert sorted(w["location"] for w in homas) == ["", "HuTao"]
    assert next(w for w in homas if not w["location"])["ascension"] == 5
    assert len(good["weapons"]) == 4  # three held, one free, nothing twice
    _, skipped = export_good(app.state.meta, archive.list_characters(pid), [{"weapon_id": "99999", "level": 1,
                                                                            "ascension": 0, "refinement": 1}])
    assert any("99999" in s for s in skipped)

    mcp = create_mcp(archive, app.state.presenter)
    current_grants.set(frozenset({pid}))

    async def call():
        from mcp import Client
        async with Client(mcp) as c:
            return json.loads((await c.call_tool("list_weapons", {})).content[0].text)
    data = asyncio.run(call())
    assert data["mode"] == "manual" and data["unlinked"] == []
    free = [c for c in data["copies"] if c["held_by"] is None]
    assert [(c["weapon"], c["refinement"], c["level"]) for c in free] == [("Staff of Homa", 3, 80)]
    assert any(c["held_by"] and c["held_by"]["character"] == "Hu Tao" for c in data["copies"])
    inv.stop_manual(pid)
    assert asyncio.run(call())["mode"] == "auto"
    tc.__exit__(None, None, None)


def test_reset_and_profile_delete_remove_copies(settings, transport):
    app, tc, archive, pid = client(settings, transport)
    inv = WeaponInventory(archive.db)
    inv.start_manual(pid, holders(archive, pid), seed=True)
    reset_archive(archive.db)
    assert inv.copies(pid) == []
    tc.post("/profiles", data={"uid": UID})
    pid = archive.get_profile(UID)["id"]
    inv.start_manual(pid, holders(archive, pid), seed=True)
    tc.post(f"/p/{UID}/delete")
    with archive.db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM weapon_copies").fetchone()[0] == 0
    tc.__exit__(None, None, None)


def test_linked_copy_never_goes_below_an_older_snapshot(settings, transport):
    app, tc, archive, pid = client(settings, transport)
    inv = WeaponInventory(archive.db)
    h = holders(archive, pid)
    inv.start_manual(pid, h, seed=False)
    # Hu Tao's snapshot shows Homa R1 Lv. 90; the user has refined it to R3 since.
    (copy_id,) = inv.add(pid, HOMA, 3, 90)
    page = tc.get(f"/p/{UID}/weapons").text
    assert "Free copy: R3 · Lv. 90" in page and "becomes R1" not in page
    tc.post(f"/p/{UID}/weapons/match", data={"char_key": "10000046", "choice": str(copy_id)})
    copy = next(c for c in inv.copies(pid) if c["id"] == copy_id)
    assert (copy["char_key"], copy["refinement"]) == ("10000046", 3)
    inv.sync(pid, holders(archive, pid))
    assert next(c for c in inv.copies(pid) if c["id"] == copy_id)["refinement"] == 3
    assert "shows R1 · Lv. 90" in tc.get(f"/p/{UID}/weapons").text
    tc.cookies.set("lang", "tr")
    assert "son kayıtta R1 · Sv. 90" in tc.get(f"/p/{UID}/weapons").text
    tc.cookies.set("lang", "en")

    good = json.loads(tc.get(f"/p/{UID}/export/good.json").text)
    assert validate_good(good) == []
    assert next(w for w in good["weapons"] if w["key"] == "StaffOfHoma")["refinement"] == 3

    mcp = create_mcp(archive, app.state.presenter)
    current_grants.set(frozenset({pid}))

    async def call():
        from mcp import Client
        async with Client(mcp) as c:
            return json.loads((await c.call_tool("list_weapons", {})).content[0].text)
    homa = next(c for c in asyncio.run(call())["copies"] if c["weapon"] == "Staff of Homa")
    assert homa["refinement"] == 3 and homa["held_by"]["snapshot_refinement"] == 1
    tc.__exit__(None, None, None)


def test_unlink_frees_the_copy_and_never_relinks_it_by_itself(settings, transport):
    app, tc, archive, pid = client(settings, transport)
    inv = WeaponInventory(archive.db)
    inv.start_manual(pid, holders(archive, pid), seed=True)
    homa = next(c for c in inv.copies(pid) if c["char_key"] == "10000046")
    (other,) = inv.add(pid, HOMA, 1, 90)  # identical spare: the right one, say
    assert "Unlink" in tc.get(f"/p/{UID}/weapons").text
    r = tc.post(f"/p/{UID}/weapons/copy/{homa['id']}/unlink", follow_redirects=False)
    assert r.headers["location"] == f"/p/{UID}/weapons?ok=weapon_unlinked#unlinked"
    # The identical spare links by itself; the unlinked copy stays free.
    assert inv.sync(pid, holders(archive, pid)) == []
    copies = {c["id"]: c for c in inv.copies(pid)}
    assert copies[homa["id"]]["char_key"] is None and copies[other]["char_key"] == "10000046"
    # Unlink the spare too: now nothing may link by itself and Hu Tao waits, both copies offered.
    tc.post(f"/p/{UID}/weapons/copy/{other}/unlink")
    pending = inv.sync(pid, holders(archive, pid))
    assert [p["char_key"] for p in pending] == ["10000046"]
    assert {c["id"] for c in pending[0]["candidates"]} == {homa["id"], other}
    assert "Weapons to match (1)" in tc.get(f"/p/{UID}/weapons").text
    # Picking a copy by hand works, even one unlinked before, and clears the blocks.
    tc.post(f"/p/{UID}/weapons/match", data={"char_key": "10000046", "choice": str(homa["id"])})
    assert next(c for c in inv.copies(pid) if c["id"] == homa["id"])["char_key"] == "10000046"
    with archive.db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM weapon_link_blocks").fetchone()[0] == 0
    assert "err=weapon_copy_not_linked" in tc.post(f"/p/{UID}/weapons/copy/{other}/unlink",
                                                   follow_redirects=False).headers["location"]
    tc.cookies.set("lang", "tr")
    assert "Bağı kaldır" in tc.get(f"/p/{UID}/weapons").text
    tc.__exit__(None, None, None)


def test_unlink_survives_refreshes(settings, transport, upstream):
    """Real refreshes after an unlink: unchanged build, a refinement change, then a weapon change."""
    from .test_core import expire_cooldown

    app, tc, archive, pid = client(settings, transport)
    inv = WeaponInventory(archive.db)
    inv.start_manual(pid, holders(archive, pid), seed=True)
    homa = next(c for c in inv.copies(pid) if c["char_key"] == "10000046")
    tc.post(f"/p/{UID}/weapons/copy/{homa['id']}/unlink")

    def refresh():
        expire_cooldown(archive)
        assert tc.post(f"/p/{UID}/refresh", follow_redirects=False).status_code == 303
        return {p["char_key"]: p for p in inv.sync(pid, holders(archive, pid))}

    hutao = next(a for a in upstream.profile["avatarInfoList"] if a["avatarId"] == 10000046)
    weapon = next(e for e in hutao["equipList"] if e["flat"]["itemType"] == "ITEM_WEAPON")
    assert "10000046" in refresh()  # same build: still waiting, copy still free
    weapon["weapon"]["affixMap"] = {"113501": 2}  # refined to R3 in game
    pending = refresh()
    assert pending["10000046"]["refinement"] == 3
    assert next(c for c in inv.copies(pid) if c["id"] == homa["id"])["char_key"] is None
    weapon["itemId"] = 15508  # Hu Tao switched weapons: block expires, Homa stays free
    weapon["flat"]["nameTextMapHash"] = next(
        e for a in upstream.profile["avatarInfoList"] if a["avatarId"] == 10000022
        for e in a["equipList"] if e["flat"]["itemType"] == "ITEM_WEAPON")["flat"]["nameTextMapHash"]
    refresh()
    with archive.db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM weapon_link_blocks").fetchone()[0] == 0
    assert next(c for c in inv.copies(pid) if c["id"] == homa["id"])["char_key"] is None
    tc.__exit__(None, None, None)


def test_unlink_block_kept_while_traveler_element_is_inactive(settings, transport, upstream):
    async def scenario():
        archive, _, client = await two_elements(settings, transport, upstream)
        return archive, client
    archive, client_ = asyncio.run(scenario())
    pid = archive.get_profile(UID)["id"]
    inv = WeaponInventory(archive.db)
    h = holders(archive, pid)
    inv.start_manual(pid, h, seed=True)
    copy = next(c for c in inv.copies(pid) if c["char_key"] == "10000005-508")
    inv.unlink(pid, copy["id"])
    swapped = {k: v for k, v in h.items() if k != "10000005-508"}
    swapped["10000005-504"] = {**h["10000005-508"], "char_key": "10000005-504"}
    inv.sync(pid, swapped)  # Dendro is not the latest element now
    pending = inv.sync(pid, h)  # back to Dendro: the block is still there
    assert [p["char_key"] for p in pending] == ["10000005-508"]
    asyncio.run(client_.aclose())


def test_not_held_anymore_until_seen_again(settings, transport, upstream):
    """Stale snapshot: the user says Hu Tao no longer holds Homa. It stays out of the matching list and
    nothing is added, until Hu Tao shows up in the showcase again."""
    from .test_core import expire_cooldown

    app, tc, archive, pid = client(settings, transport)
    inv = WeaponInventory(archive.db)
    inv.start_manual(pid, holders(archive, pid), seed=True)
    homa = next(c for c in inv.copies(pid) if c["char_key"] == "10000046")
    tc.post(f"/p/{UID}/weapons/copy/{homa['id']}/unlink")
    assert "No longer holds this weapon" in tc.get(f"/p/{UID}/weapons").text
    tc.post(f"/p/{UID}/weapons/match", data={"char_key": "10000046", "choice": "dismiss"})
    count = len(inv.copies(pid))
    assert inv.sync(pid, holders(archive, pid)) == []
    page = tc.get(f"/p/{UID}/weapons").text
    assert 'id="unlinked"' not in page and "Marked as no longer held (1)" in page
    assert len(inv.copies(pid)) == count

    mcp = create_mcp(archive, app.state.presenter)
    current_grants.set(frozenset({pid}))

    async def tool(name, args=None):
        from mcp import Client
        async with Client(mcp) as c:
            return json.loads((await c.call_tool(name, args or {})).content[0].text)
    chars = {c["key"]: c for c in asyncio.run(tool("list_characters"))["characters"]}
    assert chars["10000046"]["weapon_inventory"] == {"status": "not_held_anymore"}
    assert chars["10000052"]["weapon_inventory"]["status"] == "matched"
    assert asyncio.run(tool("get_build", {"character": "Hu Tao"}))["weapon_inventory"]["status"] == "not_held_anymore"
    assert [d["character"] for d in asyncio.run(tool("list_weapons"))["not_held_anymore"]] == ["Hu Tao"]

    # Undo brings it back; dismiss again, then Hu Tao appears in the showcase: back in the list.
    tc.post(f"/p/{UID}/weapons/undismiss", data={"char_key": "10000046"})
    assert [p["char_key"] for p in inv.sync(pid, holders(archive, pid))] == ["10000046"]
    tc.post(f"/p/{UID}/weapons/match", data={"char_key": "10000046", "choice": "dismiss"})
    expire_cooldown(archive)
    with archive.db.connect() as conn:  # make the next refresh clearly later than the dismissal
        conn.execute("UPDATE characters SET last_seen = '2026-01-01T00:00:00+00:00'")
        conn.execute("UPDATE weapon_dismissals SET last_seen = '2026-01-01T00:00:00+00:00'")
    tc.post(f"/p/{UID}/refresh")
    assert [p["char_key"] for p in inv.sync(pid, holders(archive, pid))] == ["10000046"]
    chars = {c["key"]: c for c in asyncio.run(tool("list_characters"))["characters"]}
    assert chars["10000046"]["weapon_inventory"] == {"status": "unmatched"}
    tc.__exit__(None, None, None)


def test_weapon_type_names_without_downloaded_types(settings, transport):
    """Data files from before 0.3.0 lack weapon type names: show the interface's own labels, refetch once."""
    app, tc, archive, pid = client(settings, transport)
    WeaponInventory(archive.db).start_manual(pid, holders(archive, pid), seed=False)
    meta = app.state.presenter.meta
    meta.weapon_types = {"en": {}, "tr": {}}
    assert meta.is_stale()
    page = tc.get(f"/p/{UID}/weapons/catalog").text
    assert ">Bow<" in page and "WEAPON_BOW<" not in page
    tc.cookies.set("lang", "tr")
    assert ">Yay<" in tc.get(f"/p/{UID}/weapons/catalog").text
    tc.__exit__(None, None, None)
