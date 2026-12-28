"""Regression tests for the 2.0.2 bug-fix round."""

from __future__ import annotations

import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from genshin_archive import db as db_mod
from genshin_archive.app import create_app
from genshin_archive.artifacts import match_artifacts, worn_pieces
from genshin_archive.auth import session_ok
from genshin_archive.backup import REQUIRED_TABLES, BackupError, restore_backup
from genshin_archive.desktop import flow as flow_mod
from genshin_archive.desktop import server as server_mod
from genshin_archive.desktop import update
from genshin_archive.desktop.state import DEFAULT_PORT, DesktopState, data_dir
from genshin_archive.enka import parse_avatar
from genshin_archive.good import export_good, parse_good_artifacts, parse_good_weapons
from genshin_archive.images import NAME_RE
from genshin_archive.presenter import safe_icon

from .conftest import UID
from .test_core import refreshed
from .test_desktop import RecordingUI, data, offline_server  # noqa: F401 - pytest fixtures

SAME_SITE = {"origin": "http://archive.local"}


def client(settings, transport) -> TestClient:
    return TestClient(create_app(settings, transport), base_url="http://archive.local")


# --- web ---------------------------------------------------------------------------------------------------

def test_cross_site_posts_are_blocked(settings, transport):
    with client(settings, transport) as tc:
        assert tc.post("/profiles", data={"uid": UID}, headers=SAME_SITE, follow_redirects=False).status_code == 303
        for headers in ({"origin": "null"}, {"sec-fetch-site": "cross-site"}, {"origin": "http://evil.example"}):
            r = tc.post("/settings/reset", data={"confirm": "1"}, headers=headers, follow_redirects=False)
            assert r.status_code == 403, headers
        assert UID in tc.get("/").text  # nothing was reset


def test_odd_numbers_in_links_and_forms_are_not_errors(settings, transport):
    with client(settings, transport) as tc:
        tc.post("/profiles", data={"uid": UID}, headers=SAME_SITE, follow_redirects=False)
        for path in (f"/p/{UID}/characters?tag=--1", f"/p/{UID}/characters?tag=%C2%B2",
                     f"/p/{UID}/artifacts?page=--2", f"/p/{UID}/c/10000046?snapshot=--1"):
            assert tc.get(path).status_code == 200, path
        r = tc.post(f"/p/{UID}/auto-refresh", data={"on": "1", "minutes": "²"}, headers=SAME_SITE,
                    follow_redirects=False)
        assert r.status_code == 303 and "err=auto_minutes_invalid" in r.headers["location"]
        r = tc.post(f"/p/{UID}/c/10000046/tags", data={"tag": "²"}, headers=SAME_SITE, follow_redirects=False)
        assert r.status_code == 303
    assert session_ok("².abc", "admin", "pw") is False


def test_restore_refuses_a_backup_with_missing_tables(settings, transport, tmp_path):
    archive, _, _ = refreshed(settings, transport)
    fake = tmp_path / "fake.db"
    conn = sqlite3.connect(fake)
    for table in REQUIRED_TABLES:
        conn.execute(f"CREATE TABLE {table} (id INTEGER)")
    conn.execute(f"PRAGMA user_version = {len(db_mod.MIGRATIONS)}")
    conn.commit()
    conn.close()
    with pytest.raises(BackupError):
        restore_backup(archive.db, fake)
    assert [p["uid"] for p in archive.list_profiles()] == [UID]  # the live archive is untouched


def test_a_failed_migration_step_leaves_the_previous_version(tmp_path, monkeypatch):
    path = tmp_path / "a.db"

    def boom(conn):
        raise RuntimeError("crash halfway")

    monkeypatch.setattr(db_mod, "MIGRATIONS", [db_mod.SCHEMA_V1, ["ALTER TABLE profiles ADD COLUMN extra INTEGER;",
                                                                  boom]])
    with pytest.raises(RuntimeError):
        db_mod.Database(path)
    conn = sqlite3.connect(path)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 1
    assert "extra" not in {r[1] for r in conn.execute("PRAGMA table_info(profiles)")}
    conn.close()
    monkeypatch.setattr(db_mod, "MIGRATIONS", [db_mod.SCHEMA_V1, ["ALTER TABLE profiles ADD COLUMN extra INTEGER;"]])
    db_mod.Database(path)  # the next start applies the step cleanly


# --- data --------------------------------------------------------------------------------------------------

def test_history_calls_a_levelled_piece_an_upgrade(settings, transport, upstream):
    _, presenter, _ = refreshed(settings, transport)
    new = parse_avatar(upstream.avatar("10000046"))
    old = json.loads(json.dumps(new))
    flower = next(a for a in old["artifacts"] if a["slot"] == "flower")
    flower["level"], flower["main"]["value"] = 16, flower["main"]["value"] - 800
    flower["subs"][0]["value"] -= 5
    changes = [c for c in presenter.diff(old, new) if c.get("slot") == "flower"]
    assert [c["field"] for c in changes] == ["artifact_upgraded"]


def test_good_export_keeps_locks_of_worn_artifacts(settings, transport):
    archive, presenter, profile = refreshed(settings, transport)
    items = archive.list_characters(profile["id"])
    worn = worn_pieces(items)
    assert worn
    bag, matched = match_artifacts([{**w, "lock": True} for w in worn], worn)
    assert bag == [] and len(matched) == len(worn)
    good, _ = export_good(presenter.meta, items, [], bag, {}, matched)
    on_characters = [a for a in good["artifacts"] if a["location"]]
    assert on_characters and all(a["lock"] for a in on_characters)


def test_good_import_survives_infinity(settings, transport):
    archive, _, _ = refreshed(settings, transport)
    doc = json.loads('{"format": "GOOD", "weapons": [{"key": "X", "level": Infinity, "refinement": 1}],'
                     ' "artifacts": [{"setKey": "X", "slotKey": "flower", "rarity": 5, "level": Infinity,'
                     ' "mainStatKey": "hp", "substats": [{"key": "atk", "value": NaN}]}]}')
    assert parse_good_weapons(archive.meta, doc)[0] == []
    assert parse_good_artifacts(archive.meta, doc)[0] == []


def test_names_with_a_trailing_newline_are_refused():
    assert safe_icon("UI_Foo\n") is None and not NAME_RE.match("UI_Foo\n")


# --- desktop -----------------------------------------------------------------------------------------------

def test_desktop_state_ignores_bad_values(data):  # noqa: F811
    for raw in ('{"port": "8780"}', '{"port": 70000}', '{"port": true}', "[1]", '{"lang": 5}'):
        (data_dir() / "desktop.json").write_text(raw, encoding="utf-8")
        state = DesktopState.load()
        assert state.port == DEFAULT_PORT and state.lang is None, raw
    (data_dir() / "desktop.json").write_text('{"port": 9000, "lang": "tr", "failed_version": "2.0.1"}')
    assert DesktopState.load() == DesktopState(port=9000, lang="tr", failed_version="2.0.1")


def test_second_copy_quits_before_looking_for_updates(data, offline_server, monkeypatch):  # noqa: F811
    monkeypatch.setattr(update, "check", lambda failed: None)
    port = server_mod.free_port()
    first = flow_mod.Flow(RecordingUI(), DesktopState(port=port))
    first.run()
    try:
        def no_update_check(failed):
            raise AssertionError("the second copy must not look for updates")

        monkeypatch.setattr(update, "check", no_update_check)
        with pytest.raises(flow_mod.Quit):
            flow_mod.Flow(RecordingUI(), DesktopState(port=port)).run()
    finally:
        first.stop()


def test_failed_database_copy_skips_the_update(data, monkeypatch, tmp_path):  # noqa: F811
    (data / "archive.db").write_bytes(b"not a database")
    target = tmp_path / "app.bin"
    target.write_bytes(b"old")
    monkeypatch.setattr(update.Install, "current", classmethod(lambda cls: cls(target, target)))
    monkeypatch.setattr(update, "download", lambda found, dest, progress: dest.write_bytes(b"new"))
    found = update.Update("9.9.9", "https://example.invalid/app", "0" * 64, 3, "https://example.invalid/notes")
    assert update.apply(found, lambda *_: None, lambda: None) == "skipped"
    assert target.read_bytes() == b"old" and not target.with_name("app.bin.new").exists()


def test_restore_retries_while_the_file_is_locked(tmp_path, monkeypatch):
    target = tmp_path / "app.bin"
    target.write_bytes(b"broken")
    inst = update.Install(target, target)
    inst.old.write_bytes(b"good")
    calls = []
    real_unlink = type(target).unlink

    def locked_once(self, *args, **kwargs):
        if self == target and not calls:
            calls.append(1)
            raise PermissionError("in use")
        return real_unlink(self, *args, **kwargs)

    monkeypatch.setattr(type(target), "unlink", locked_once)
    monkeypatch.setattr(update.time, "sleep", lambda s: None)
    inst.restore()
    assert target.read_bytes() == b"good" and not inst.old.exists()
