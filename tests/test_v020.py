from __future__ import annotations

import asyncio
import sqlite3
from datetime import UTC, datetime, timedelta

import pytest

from genshin_archive.backup import BackupError, check_backup, create_backup, restore_backup
from genshin_archive.db import Database
from genshin_archive.good import export_good
from genshin_archive.service import ArchiveError

from .conftest import UID, load
from .test_core import expire_cooldown, make_archive
from .test_web_mcp import add_profile, client_for


def traveler_payload(upstream, depot: int) -> dict:
    """The showcase with Venti's build worn by the Traveler of the given element depot."""
    payload = load("enka_profile.json")
    venti = next(a for a in payload["avatarInfoList"] if a["avatarId"] == 10000022)
    venti["avatarId"] = 10000005
    venti["skillDepotId"] = depot
    return payload


async def two_elements(settings, transport, upstream):
    archive, presenter, client = make_archive(settings, transport)
    archive.add_profile(UID)
    upstream.profile = traveler_payload(upstream, 504)
    await archive.refresh(UID)
    expire_cooldown(archive)
    with archive.db.connect() as conn:  # make the second refresh clearly later
        conn.execute("UPDATE characters SET last_seen = '2026-01-01T00:00:00+00:00'")
    upstream.profile = traveler_payload(upstream, 508)
    await archive.refresh(UID)
    return archive, presenter, client


def test_traveler_elements_are_separate(settings, transport, upstream):
    async def scenario():
        archive, presenter, client = await two_elements(settings, transport, upstream)
        profile = archive.require_profile(UID)
        chars = {c["char_key"]: c for c in archive.list_characters(profile["id"])}
        assert {"10000005-504", "10000005-508"} <= set(chars)
        assert "10000005" not in chars
        assert chars["10000005-508"]["traveler_active"] is True
        assert chars["10000005-504"]["traveler_active"] is False
        assert chars["10000046"]["traveler_active"] is None
        assert len(archive.snapshots(profile["id"], "10000005-504")) == 1
        assert presenter.char_name(chars["10000005-504"]["data"], "en")[0] == "Traveler (Anemo)"
        assert presenter.char_name(chars["10000005-508"]["data"], "tr")[0] == "Gezgin (Doğa)"
        assert archive.find_char_key(profile["id"], "Traveler") == "10000005-508"
        assert archive.find_char_key(profile["id"], "TravelerAnemo") == "10000005-504"
        assert archive.find_char_key(profile["id"], "gezgin (rüzgar)") == "10000005-504"

        old = chars["10000005-504"]
        build = presenter.build_dict(old["data"], old["latest_snapshot_id"], old["fetched_at"], old["raw"],
                                     old["traveler_active"], old["last_seen"])
        assert build["key"] == "10000005-504" and build["latest_element"] is False
        assert build["last_seen"] and build["traveler_note"]

        good, _ = export_good(presenter.meta, archive.list_characters(profile["id"]))
        keys = {c["key"] for c in good["characters"]}
        assert {"TravelerAnemo", "TravelerDendro"} <= keys
        traveler_weapons = [w for w in good["weapons"] if w["location"] == "Traveler"]
        assert len(traveler_weapons) == 1
        assert len([a for a in good["artifacts"] if a["location"] == "Traveler"]) == len(old["data"]["artifacts"])

        weapons = presenter.weapons(archive.list_characters(profile["id"]), "en")
        owners = [o["key"] for w in weapons for o in w["owners"]]
        assert "10000005-504" not in owners and "10000005-508" in owners
        await client.aclose()

    asyncio.run(scenario())


def test_migration_splits_old_traveler_record(settings, transport, upstream):
    async def scenario():
        archive, _, client = await two_elements(settings, transport, upstream)
        await client.aclose()
        path = settings.db_path
        # Rebuild the v1 layout: one merged Traveler record, with a tag and a note on it.
        conn = sqlite3.connect(path)
        pid = conn.execute("SELECT id FROM profiles").fetchone()[0]
        latest = conn.execute("SELECT MAX(id) FROM snapshots WHERE char_key LIKE '10000005-%'").fetchone()[0]
        conn.execute("UPDATE snapshots SET char_key = '10000005' WHERE char_key LIKE '10000005-%'")
        conn.execute("DELETE FROM characters WHERE char_key LIKE '10000005-%'")
        conn.execute("INSERT INTO characters VALUES (?, '10000005', '2026-01-01T00:00:00+00:00', "
                     "'2100-01-01T00:00:00+00:00', 1, ?)", (pid, latest))
        conn.execute("INSERT INTO tags (profile_id, name, color) VALUES (?, 'Main', '#e0b04a')", (pid,))
        conn.execute("INSERT INTO character_tags VALUES (?, '10000005', 1)", (pid,))
        conn.execute("INSERT INTO notes VALUES (?, '10000005', 'hello', '2026-01-01T00:00:00+00:00')", (pid,))
        conn.execute("ALTER TABLE profiles DROP COLUMN auto_refresh")
        conn.execute("ALTER TABLE profiles DROP COLUMN auto_refresh_minutes")
        conn.execute("DROP TABLE mcp_token_profiles")
        conn.execute("DROP TABLE mcp_tokens")
        conn.execute("DROP TABLE good_artifacts")
        conn.execute("DROP TABLE good_weapons")
        conn.execute("DROP TABLE inventory")
        conn.execute("DROP TABLE inventory_uploads")
        conn.execute("ALTER TABLE profiles DROP COLUMN profile_picture")
        conn.execute("PRAGMA user_version = 1")
        conn.commit()
        conn.close()

        archive2, _, client2 = make_archive(settings, transport)
        chars = {c["char_key"]: c for c in archive2.list_characters(pid)}
        assert "10000005" not in chars
        assert chars["10000005-508"]["traveler_active"] is True
        assert chars["10000005-508"]["in_showcase"] == 1 and chars["10000005-504"]["in_showcase"] == 0
        assert [t["name"] for t in chars["10000005-504"]["tags"]] == ["Main"]
        assert archive2.get_note(pid, "10000005-504") == "hello" == archive2.get_note(pid, "10000005-508")
        assert archive2.get_profile(UID)["auto_refresh"] == 0
        await client2.aclose()

    asyncio.run(scenario())


def test_backup_roundtrip(settings, transport, tmp_path):
    async def scenario():
        archive, _, client = make_archive(settings, transport)
        archive.add_profile(UID)
        await archive.refresh(UID)
        backup = create_backup(archive.db)
        check_backup(backup)
        archive.delete_profile(UID)
        assert archive.list_profiles() == []
        restore_backup(archive.db, backup)
        assert [p["uid"] for p in archive.list_profiles()] == [UID]
        backup.unlink()

        junk = tmp_path / "junk.db"
        junk.write_bytes(b"not a database")
        with pytest.raises(BackupError, match="backup_invalid"):
            check_backup(junk)
        other = tmp_path / "other.db"
        sqlite3.connect(other).execute("CREATE TABLE x (a)").connection.commit()
        with pytest.raises(BackupError, match="backup_invalid"):
            check_backup(other)
        newer = tmp_path / "newer.db"
        Database(newer)
        conn = sqlite3.connect(newer)
        conn.execute("PRAGMA user_version = 99")
        conn.commit()
        conn.close()
        with pytest.raises(BackupError, match="backup_too_new"):
            check_backup(newer)
        await client.aclose()

    asyncio.run(scenario())


def test_auto_refresh_is_opt_in(settings, transport):
    async def scenario():
        archive, _, client = make_archive(settings, transport)
        archive.add_profile(UID)
        await archive.refresh(UID)
        later = datetime.now(UTC) + timedelta(minutes=settings.auto_refresh_minutes + 1)
        expire_cooldown(archive)
        assert archive.auto_refresh_due(later) == []
        archive.set_auto_refresh(UID, True)
        assert archive.auto_refresh_due(later) == [UID]
        assert archive.auto_refresh_due() == []  # just refreshed
        archive.set_auto_refresh(UID, True, 600)
        assert archive.auto_refresh_due(later) == []  # 61 minutes is not enough for a 600-minute interval
        assert archive.auto_refresh_due(later + timedelta(minutes=600)) == [UID]
        with pytest.raises(ArchiveError):
            archive.set_auto_refresh(UID, True, 5)
        archive.set_auto_refresh(UID, False)
        assert archive.auto_refresh_due(later + timedelta(days=30)) == []
        await client.aclose()

    asyncio.run(scenario())


def test_new_pages(settings, transport, upstream):
    upstream.profile = traveler_payload(upstream, 504)
    with client_for(settings, transport) as tc:
        add_profile(tc)
        page = tc.get(f"/p/{UID}")
        assert 'name="on" value="1" >' in page.text and 'value="60"' in page.text and f"/p/{UID}/weapons" in page.text
        r = tc.post(f"/p/{UID}/auto-refresh", data={"on": "1", "minutes": "30"}, follow_redirects=False)
        assert "ok=auto_on" in r.headers["location"]
        page = tc.get(f"/p/{UID}")
        assert 'name="on" value="1" checked' in page.text and 'value="30"' in page.text
        bad = tc.post(f"/p/{UID}/auto-refresh", data={"on": "1", "minutes": "5"}, follow_redirects=False)
        assert "err=auto_minutes_invalid" in bad.headers["location"]
        off = tc.post(f"/p/{UID}/auto-refresh", data={"minutes": "30"}, follow_redirects=False)
        assert "ok=auto_off" in off.headers["location"]

        weapons = tc.get(f"/p/{UID}/weapons")
        assert weapons.status_code == 200 and "Traveler (Anemo)" in weapons.text

        char = tc.get(f"/p/{UID}/c/10000005-504")
        assert char.status_code == 200 and "Traveler (Anemo)" in char.text
        assert "isn't using this element" not in char.text  # the only element so far is the active one
        hu_tao = tc.get(f"/p/{UID}/c/10000046")
        assert "isn't using this element" not in hu_tao.text and "Other elements" not in hu_tao.text

        backup = tc.get("/settings/backup")
        assert backup.status_code == 200 and backup.content.startswith(b"SQLite format 3")
        assert "attachment" in backup.headers["content-disposition"]
        no_confirm = tc.post("/settings/restore", files={"file": ("a.db", backup.content)}, follow_redirects=False)
        assert "err=restore_confirm" in no_confirm.headers["location"]
        bad = tc.post("/settings/restore", files={"file": ("a.db", b"nope")}, data={"confirm": "1"},
                      follow_redirects=False)
        assert "err=backup_invalid" in bad.headers["location"]
        tc.post(f"/p/{UID}/delete")
        ok = tc.post("/settings/restore", files={"file": ("a.db", backup.content)}, data={"confirm": "1"},
                     follow_redirects=False)
        assert "ok=restored" in ok.headers["location"]
        assert tc.get(f"/p/{UID}").status_code == 200
        assert not list((settings.data_dir / "tmp").iterdir())

        tc.cookies.set("lang", "tr")
        tr = tc.get(f"/p/{UID}")
        assert "Otomatik yenileme" in tr.text and "dakikada bir" in tr.text
        assert "Yedeği İndir" in tc.get("/settings").text


def test_traveler_inactive_page_names_latest_element(settings, transport, upstream):
    with client_for(settings, transport) as tc:
        upstream.profile = traveler_payload(upstream, 504)
        add_profile(tc)
        with tc.app.state.archive.db.connect() as conn:
            conn.execute("UPDATE profiles SET next_fetch_at = NULL")
            conn.execute("UPDATE characters SET last_seen = '2026-01-01T00:00:00+00:00'")
        upstream.profile = traveler_payload(upstream, 508)
        tc.post(f"/p/{UID}/refresh")
        old = tc.get(f"/p/{UID}/c/10000005-504").text
        assert "The Traveler&#39;s latest snapshot is Dendro" in old and "Traveler (Dendro)" in old
        assert "latest snapshot is" not in tc.get(f"/p/{UID}/c/10000005-508").text
        tc.cookies.set("lang", "tr")
        assert "Gezgin&#39;in en son kaydı Doğa elementinde" in tc.get(f"/p/{UID}/c/10000005-504").text


def test_reset_needs_confirmation_and_clears_archive(settings, transport):
    from fastapi.testclient import TestClient

    from genshin_archive.app import create_app
    app = create_app(settings, transport)
    with TestClient(app, base_url="http://archive.local") as tc:
        tc.post("/profiles", data={"uid": UID})
        archive = app.state.archive
        pid = archive.get_profile(UID)["id"]
        archive.create_tag(pid, "Main", "#e0b04a")
        app.state.tokens.create("t", {pid})
        page = tc.get("/settings/reset")
        assert page.status_code == 200 and "Profiles: 1" in page.text and "MCP tokens: 1" in page.text
        r = tc.post("/settings/reset", follow_redirects=False)
        assert "err=reset_confirm" in r.headers["location"] and archive.list_profiles()
        r = tc.post("/settings/reset", data={"confirm": "1"}, follow_redirects=False)
        assert "ok=reset_done" in r.headers["location"]
        assert archive.list_profiles() == [] and app.state.tokens.list() == []
        assert "Profiles: 0" in tc.get("/settings/reset").text
        tc.post("/profiles", data={"uid": UID})  # works again after reset
        assert len(archive.list_profiles()) == 1


def test_traveler_calculator_shares_level_but_not_talents(settings, transport, upstream):
    from genshin_archive.planner import Planner

    async def scenario():
        archive, presenter, client = await two_elements(settings, transport, upstream)
        pid = archive.require_profile(UID)["id"]
        planner = Planner(archive, presenter)
        seen = []

        async def info(kind, yatta_id):
            seen.append(yatta_id)
            return {"promote": [{"cap": c} for c in (20, 40, 50, 60, 70, 80, 90)], "rarity": 5}
        planner._info = info
        dendro = await planner.traveler_state(pid, "dendro")
        anemo = await planner.traveler_state(pid, "anemo")
        hydro = await planner.traveler_state(pid, "hydro")
        assert dendro["talents_known"] and anemo["talents_known"] and not hydro["talents_known"]
        assert hydro["talents"] == [1, 1, 1] and hydro["level"] == dendro["level"] == anemo["level"]
        assert hydro["yatta_id"] == "10000005-hydro" and hydro["char_key"] is None
        assert "10000005-hydro" in seen
    asyncio.run(scenario())


def test_traveler_calculator_page(settings, transport, upstream):
    upstream.profile = traveler_payload(upstream, 504)
    with client_for(settings, transport) as tc:
        add_profile(tc)
        every = tc.get(f"/p/{UID}/calculator?pick=all").text
        assert every.count("c=traveler") == 1 and "a:10000005" not in every
        mine = tc.get(f"/p/{UID}/calculator").text
        assert mine.count('href="?c=traveler"') == 1 and "10000005-504" not in mine
        hydro = tc.get(f"/p/{UID}/calculator?c=traveler&el=hydro").text
        assert "No Hydro Traveler in your archive" in hydro and 'data-dual="lv"' in hydro


def test_traveler_holder_face_follows_the_archive(settings, transport, upstream):
    async def scenario():
        archive, presenter, client = await two_elements(settings, transport, upstream)
        items = archive.list_characters(archive.require_profile(UID)["id"])
        faces = presenter.faces(items)
        for subset in (items, [i for i in items if i.get("traveler_active") is False]):
            name, key = presenter.good_holder(presenter.good_names(subset, "en"), "Traveler")
            assert key and key.startswith("10000005-")
            face = presenter.holder_face(faces, name, key)
            assert face["icon"] == faces[key]["icon"] and not face.get("icons")
        name, key = presenter.good_holder(presenter.good_names([], "tr"), "Traveler")
        assert key is None and presenter.holder_face({}, name, None)["icons"] == ["UI_AvatarIcon_PlayerBoy",
                                                                                 "UI_AvatarIcon_PlayerGirl"]
        await client.aclose()

    asyncio.run(scenario())
