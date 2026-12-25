from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from genshin_archive.config import Settings
from genshin_archive.db import Database
from genshin_archive.enka import build_hash, parse_avatar
from genshin_archive.good import export_good, pascal_key
from genshin_archive.meta import MetaStore
from genshin_archive.presenter import Presenter, crit_value, safe_icon
from genshin_archive.service import Archive, ArchiveError

from .conftest import UID


def make_archive(settings: Settings, transport: httpx.MockTransport) -> tuple[Archive, Presenter, httpx.AsyncClient]:
    client = httpx.AsyncClient(transport=transport)
    meta = MetaStore(settings)
    archive = Archive(settings, Database(settings.db_path), meta, client)
    return archive, Presenter(meta), client


def expire_cooldown(archive: Archive) -> None:
    with archive.db.connect() as conn:
        conn.execute("UPDATE profiles SET next_fetch_at = NULL")


# ---------------------------------------------------------------- parsing


def test_parse_avatar_reads_build(upstream):
    data = parse_avatar(upstream.avatar("10000046"))
    assert data["avatar_id"] == "10000046"
    assert data["level"] == 90
    assert data["ascension"] == 6
    assert data["constellation"] == 2
    assert [a["slot"] for a in data["artifacts"]] == ["flower", "plume", "sands", "goblet", "circlet"]
    assert all(a["level"] == 20 for a in data["artifacts"])
    assert data["weapon"]["refinement"] == 1
    assert data["weapon"]["level"] == 90
    assert data["panel"]["crit_rate"] > 0.5


def test_build_hash_is_stable_and_sensitive(upstream):
    a = parse_avatar(upstream.avatar("10000046"))
    b = parse_avatar(upstream.avatar("10000046"))
    assert build_hash(a) == build_hash(b)
    b["level"] = 80
    assert build_hash(a) != build_hash(b)


def test_crit_value_uses_substats_only():
    arts = [{"subs": [{"prop": "FIGHT_PROP_CRITICAL", "value": 3.9}, {"prop": "FIGHT_PROP_CRITICAL_HURT", "value": 7.8}],
             "main": {"prop": "FIGHT_PROP_CRITICAL", "value": 31.1}}]
    assert crit_value(arts) == 15.6


# --------------------------------------------------------------- refresh


def test_refresh_stores_snapshots_and_dedupes(settings, transport, upstream):
    async def scenario():
        archive, _, client = make_archive(settings, transport)
        profile = archive.add_profile(UID)
        first = await archive.refresh(UID)
        assert first["status"] == "ok"
        assert sorted(first["new_snapshots"]) == ["10000022", "10000046", "10000052"]

        cooldown = await archive.refresh(UID)
        assert cooldown["status"] == "cooldown"

        expire_cooldown(archive)
        second = await archive.refresh(UID)
        assert second["new_snapshots"] == []
        assert len(second["unchanged"]) == 3

        # Hu Tao gets a level change, Raiden leaves the showcase.
        changed = upstream.clone()
        changed["avatarInfoList"] = [a for a in changed["avatarInfoList"] if a["avatarId"] != 10000052]
        for a in changed["avatarInfoList"]:
            if a["avatarId"] == 10000046:
                a["propMap"]["4001"]["val"] = "80"
        upstream.profile = changed
        expire_cooldown(archive)
        third = await archive.refresh(UID)
        assert third["new_snapshots"] == ["10000046"]

        chars = {c["char_key"]: c for c in archive.list_characters(profile["id"])}
        assert set(chars) == {"10000022", "10000046", "10000052"}
        assert chars["10000052"]["in_showcase"] == 0  # kept, but no longer live
        assert chars["10000046"]["data"]["level"] == 80
        assert len(archive.snapshots(profile["id"], "10000046")) == 2
        await client.aclose()

    asyncio.run(scenario())


def test_refresh_errors_are_reported(settings, transport, upstream):
    async def scenario():
        archive, _, client = make_archive(settings, transport)
        archive.add_profile("999999999")
        assert (await archive.refresh("999999999"))["error"] == "uid_not_found"
        archive.add_profile(UID)
        upstream.enka_status = 429
        result = await archive.refresh(UID)
        assert result == {"status": "error", "error": "rate_limited"}
        assert (await archive.refresh(UID))["status"] == "cooldown"
        await client.aclose()

    asyncio.run(scenario())


def test_details_hidden(settings, transport, upstream):
    async def scenario():
        archive, _, client = make_archive(settings, transport)
        archive.add_profile(UID)
        hidden = upstream.clone()
        hidden.pop("avatarInfoList")
        upstream.profile = hidden
        result = await archive.refresh(UID)
        assert result["details_hidden"] is True
        await client.aclose()

    asyncio.run(scenario())


def test_invalid_uid_rejected(settings, transport):
    archive, _, _ = make_archive(settings, transport)
    with pytest.raises(ArchiveError):
        archive.add_profile("12ab")


# ------------------------------------------------------- names and views


def refreshed(settings, transport):
    async def go():
        archive, presenter, client = make_archive(settings, transport)
        await archive.meta.refresh(client, force=True)
        profile = archive.add_profile(UID)
        await archive.refresh(UID)
        await client.aclose()
        return archive, presenter, profile

    return asyncio.run(go())


def test_name_resolution_sources(settings, transport, upstream):
    archive, presenter, _ = refreshed(settings, transport)
    meta = archive.meta
    assert meta.char_name("10000046", None, "en").source == "enka"
    raiden = meta.char_name("10000052", None, "en")
    assert raiden.text == "Raiden Shogun" and raiden.source == "yatta"
    venti_weapon = parse_avatar(upstream.avatar("10000022"))["weapon"]
    name = meta.weapon_name(venti_weapon["id"], venti_weapon["name_hash"], "en")
    assert name.source == "yatta" and name.text == "Aqua Simulacra"
    tr = meta.set_name(15006, None, "tr")
    assert tr.resolved and tr.text != meta.set_name(15006, None, "en").text


def test_unknown_ids_stay_unresolved(settings, transport, upstream):
    archive, presenter, _ = refreshed(settings, transport)
    data = parse_avatar(upstream.avatar("10000046"))
    data["avatar_id"] = "10009999"
    data["weapon"]["id"] = 99999
    data["weapon"]["name_hash"] = "1"
    build = presenter.build_dict(data)
    assert build["character"] == "#10009999"
    assert "character 10009999" in build["unresolved"]
    assert "weapon 99999" in build["unresolved"]


def test_talent_bonus_and_inexact_flag(settings, transport, upstream):
    archive, presenter, _ = refreshed(settings, transport)
    data = parse_avatar(upstream.avatar("10000046"))
    proud = archive.meta.character("10000046").proud_map
    burst_skill = str(archive.meta.character("10000046").skill_order[2])
    data["skill_extra"] = {str(proud[burst_skill]): 3}
    talents = presenter.detail(data, "en")["talents"]
    assert talents[2]["bonus"] == 3 and talents[2]["level"] == talents[2]["base"] + 3
    raiden = presenter.detail(parse_avatar(upstream.avatar("10000052")), "en")
    assert raiden["talents_exact"] is False


def test_diff_lists_changes(settings, transport, upstream):
    _, presenter, _ = refreshed(settings, transport)
    old = parse_avatar(upstream.avatar("10000046"))
    new = json.loads(json.dumps(old))
    new["level"] = 80
    new["weapon"]["refinement"] = 2
    new["artifacts"][0]["subs"][0]["value"] = 99
    fields = {c["field"] for c in presenter.diff(old, new)}
    assert {"level", "weapon_refinement", "artifact_upgraded"} <= fields


# ------------------------------------------------------------------ tags


def test_tags_audit_and_undo(settings, transport):
    archive, _, profile = refreshed(settings, transport)
    pid = profile["id"]
    tag = archive.create_tag(pid, "Main team", "#ff0000", "abyss")
    with pytest.raises(ArchiveError):
        archive.create_tag(pid, "main TEAM")
    assert archive.set_tag(pid, "10000046", tag, True, "mcp") is True
    assert archive.set_tag(pid, "10000046", tag, True, "mcp") is False  # idempotent, not audited twice
    log = archive.audit(pid)
    assert [(a["action"], a["source"]) for a in log] == [("add", "mcp"), ("create", "ui")]
    archive.undo(pid, log[0]["id"])
    assert archive.list_characters(pid, tag) == []
    assert archive.audit(pid)[1]["undone_at"]
    with pytest.raises(ArchiveError):
        archive.set_tag(pid, "10000046", 9999, True, "mcp")


def keys(archive, pid, tag_id):
    return sorted(c["char_key"] for c in archive.list_characters(pid, tag_id))


def test_tag_history_undo_edit_and_create(settings, transport):
    archive, _, profile = refreshed(settings, transport)
    pid = profile["id"]
    tag = archive.create_tag(pid, "Main", "#ff0000", "first", "mcp")
    archive.update_tag(pid, tag, "Main", "#ff0000", "first", "ui")  # no change: not logged
    archive.update_tag(pid, tag, "Main team", "#00ff00", "first", "mcp")
    edit = archive.audit(pid)[0]
    assert edit["action"] == "update" and edit["source"] == "mcp" and len(archive.audit(pid)) == 2
    assert edit["detail"]["before"]["name"] == "Main" and edit["detail"]["after"]["color"] == "#00ff00"
    archive.undo(pid, edit["id"])
    back = archive.get_tag(pid, tag)
    assert (back["name"], back["color"]) == ("Main", "#ff0000")
    assert archive.audit(pid)[0]["source"] == "undo" and archive.audit(pid)[1]["undone_at"]
    create = next(a for a in archive.audit(pid) if a["action"] == "create")
    archive.undo(pid, create["id"])
    assert archive.list_tags(pid) == []


def test_tag_history_undo_delete_restores_members_place_and_older_rows(settings, transport):
    archive, _, profile = refreshed(settings, transport)
    pid = profile["id"]
    first = archive.create_tag(pid, "First")
    middle = archive.create_tag(pid, "Middle", "#123456", "keep me")
    archive.create_tag(pid, "Last")
    archive.set_tag(pid, "10000046", middle, True, "ui")
    added = archive.audit(pid)[0]
    deleted = archive.delete_tag(pid, middle, "mcp")
    assert deleted["members"] == ["10000046"] and deleted["position"] == 1
    row = archive.audit(pid)[0]
    assert row["action"] == "delete" and row["source"] == "mcp"
    archive.undo(pid, row["id"])
    tags = archive.list_tags(pid)
    assert [t["name"] for t in tags] == ["First", "Middle", "Last"]
    restored = tags[1]
    assert (restored["color"], restored["description"]) == ("#123456", "keep me")
    assert keys(archive, pid, restored["id"]) == ["10000046"]
    archive.undo(pid, added["id"])  # the older "add" row now points at the restored tag
    assert keys(archive, pid, restored["id"]) == []
    assert archive.get_tag(pid, first)


def test_tag_history_undo_delete_when_the_name_is_taken(settings, transport):
    archive, _, profile = refreshed(settings, transport)
    pid = profile["id"]
    tag = archive.create_tag(pid, "Team")
    archive.delete_tag(pid, tag)
    row = archive.audit(pid)[0]
    archive.create_tag(pid, "team")
    with pytest.raises(ArchiveError, match="tag_exists"):
        archive.undo(pid, row["id"])
    assert not archive.audit(pid)[0]["undone_at"] and archive.audit(pid)[0]["action"] == "create"


def test_tag_order(settings, transport):
    archive, _, profile = refreshed(settings, transport)
    pid = profile["id"]
    a = archive.create_tag(pid, "A")
    b = archive.create_tag(pid, "B")
    archive.move_tag(pid, b, -1)
    assert [t["id"] for t in archive.list_tags(pid)] == [b, a]


# ------------------------------------------------------------------ GOOD


def test_pascal_key():
    assert pascal_key("Gladiator's Finale") == "GladiatorsFinale"
    assert pascal_key("Spirit Locket of Boreas") == "SpiritLocketOfBoreas"
    assert pascal_key('"The Catch"') == "TheCatch"


def test_good_export(settings, transport):
    archive, presenter, profile = refreshed(settings, transport)
    good, skipped = export_good(archive.meta, archive.list_characters(profile["id"]))
    assert good["format"] == "GOOD" and good["source"] == "Genshin Archive"
    keys = {c["key"] for c in good["characters"]}
    assert {"HuTao", "Venti", "RaidenShogun"} <= keys
    hutao = next(c for c in good["characters"] if c["key"] == "HuTao")
    assert hutao["talent"]["auto"] >= 1 and hutao["ascension"] == 6
    weapon = next(w for w in good["weapons"] if w["location"] == "HuTao")
    assert weapon["key"] == "StaffOfHoma"
    sets = {a["setKey"] for a in good["artifacts"] if a["location"] == "HuTao"}
    assert "CrimsonWitchOfFlames" in sets
    stat_keys = {s["key"] for a in good["artifacts"] for s in a["substats"]}
    assert stat_keys <= {"hp", "hp_", "atk", "atk_", "def", "def_", "eleMas", "enerRech_", "critRate_", "critDMG_"}
    assert skipped == []


def test_safe_icon_rejects_markup():
    assert safe_icon("UI_AvatarIcon_Hutao") == "UI_AvatarIcon_Hutao"
    assert safe_icon("UI_x');alert(1);//") is None
    assert safe_icon(None) is None


def test_full_stats_from_raw(upstream):
    from genshin_archive.stats import PROPS, full_stats

    raw = upstream.avatar("10000046")
    stats = full_stats(raw)
    assert set(stats) == {key for _, key, _ in PROPS}
    assert "80" not in raw["fightPropMap"] and stats["cd_reduction"] == 0
    assert {"base_hp", "hp", "atk_percent", "pyro_dmg", "pyro_res", "shield_strength", "cd_reduction"} <= set(stats)
    assert stats["cr"] == round(raw["fightPropMap"]["20"] * 100, 1)
    assert stats["hp"] == round(raw["fightPropMap"]["2000"], 1)


def test_good_export_keeps_every_substat(settings, transport, upstream):
    archive, presenter, profile = refreshed(settings, transport)
    good, skipped = export_good(archive.meta, archive.list_characters(profile["id"]))
    source = sum(len(a["subs"]) for c in archive.list_characters(profile["id"]) for a in c["data"]["artifacts"])
    exported = sum(len(a["substats"]) for a in good["artifacts"])
    assert source == exported and skipped == []
    pieces = sum(len(c["data"]["artifacts"]) for c in archive.list_characters(profile["id"]))
    assert len(good["artifacts"]) == pieces
    assert all(a["mainStatKey"] for a in good["artifacts"])


def test_substat_upgrades_from_roll_list(settings, transport, upstream):
    from genshin_archive.enka import substat_upgrades

    venti = next(a for a in upstream.profile["avatarInfoList"] if a["avatarId"] == 10000022)
    hutao = next(a for a in upstream.profile["avatarInfoList"] if a["avatarId"] == 10000046)
    # Venti's flower: CR 2 rolls (5.8), EM 1 (16), CD 3 (21), ATK 2 (37)
    assert substat_upgrades(venti)["flower"] == [1, 0, 2, 1]
    assert substat_upgrades(hutao)["flower"] == [1, 2, 0, 1]
    assert substat_upgrades(None) == {}


def test_upgrades_on_page_and_mcp(settings, transport):
    import asyncio

    from fastapi.testclient import TestClient

    from genshin_archive.app import create_app
    from genshin_archive.mcp_server import create_mcp
    from genshin_archive.tokens import current_grants

    app = create_app(settings, transport)
    with TestClient(app, base_url="http://archive.local") as tc:
        tc.post("/profiles", data={"uid": UID})
        page = tc.get(f"/p/{UID}/c/10000022").text
        assert 'title="Upgraded 2×"' in page and "••" in page
        archive = app.state.archive
        current_grants.set(frozenset({archive.get_profile(UID)["id"]}))

        async def call():
            from mcp import Client
            async with Client(create_mcp(archive, app.state.presenter)) as c:
                return json.loads((await c.call_tool("get_build", {"character": "Venti"})).content[0].text)
        flower = next(a for a in asyncio.run(call())["artifacts"] if a["slot"] == "flower")
        assert [s["upgrades"] for s in flower["subs"]] == [1, 0, 2, 1]


def test_tag_history_migration_keeps_old_rows(tmp_path):
    import sqlite3

    from genshin_archive.db import MIGRATIONS, Database

    path = tmp_path / "old.db"
    conn = sqlite3.connect(path)
    for index, step in enumerate(MIGRATIONS[:7], start=1):
        for part in step if isinstance(step, list) else [step]:
            part(conn) if callable(part) else conn.executescript(part)
        conn.execute(f"PRAGMA user_version = {index}")
    conn.execute("INSERT INTO profiles (uid, created_at) VALUES ('800000001', '2026-12-01T00:00:00+00:00')")
    conn.execute("""INSERT INTO tag_audit (at, source, action, profile_id, char_key, tag_id, tag_name)
                    VALUES ('2026-12-01T00:00:00+00:00', 'mcp', 'add', 1, '10000046', 3, 'Main')""")
    conn.commit()
    conn.close()
    db = Database(path)
    with db.connect() as c:
        row = dict(c.execute("SELECT * FROM tag_audit").fetchone())
        assert c.execute("PRAGMA user_version").fetchone()[0] == len(MIGRATIONS)
    assert row["char_key"] == "10000046" and row["detail"] is None and row["tag_name"] == "Main"
