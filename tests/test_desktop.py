"""Desktop shell: the network rule, the updater and the start-up flow (no window toolkit needed)."""

from __future__ import annotations

import functools
import hashlib
import http.server
import json
import os
import socket
import sqlite3
import sys
import textwrap
import threading
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from genshin_archive import __version__
from genshin_archive.app import create_app
from genshin_archive.config import Settings
from genshin_archive.desktop import flow as flow_mod
from genshin_archive.desktop import server as server_mod
from genshin_archive.desktop import update
from genshin_archive.desktop.__main__ import HeadlessUI
from genshin_archive.desktop.state import DesktopState


@pytest.fixture
def data(tmp_path, monkeypatch) -> Path:
    path = tmp_path / "desktop-data"
    monkeypatch.setenv("GA_DESKTOP_DATA", str(path))
    for var in (update.ENV_MARKER, update.ENV_FROM, "GA_UPDATE_URL"):
        monkeypatch.delenv(var, raising=False)
    path.mkdir()
    return path


# --- network rule --------------------------------------------------------------------------------------------

def test_web_interface_answers_only_this_computer(tmp_path, transport):
    def app():
        return create_app(Settings(data_dir=tmp_path / "d", web_local_only=True), transport)

    with TestClient(app(), client=("192.168.1.50", 50000)) as remote:
        assert remote.get("/").status_code == 403
        assert remote.get("/static/style.css").status_code == 403
        assert remote.post("/mcp", json={}).status_code == 401  # /mcp is reachable, with a token
    with TestClient(app(), client=("127.0.0.1", 50000), base_url="http://127.0.0.1:8780") as local:
        assert local.get("/healthz").status_code == 200 and local.get("/").status_code == 200
        assert local.get("/", headers={"host": "localhost:8780"}).status_code == 200
        assert local.get("/", headers={"host": "[::1]:8780"}).status_code == 200
        # DNS rebinding: another site's name pointed at 127.0.0.1 must not reach the interface
        assert local.get("/", headers={"host": "evil.example:8780"}).status_code == 403
        assert local.get("/settings/backup", headers={"host": "evil.example"}).status_code == 403
    with TestClient(create_app(Settings(data_dir=tmp_path / "e"), transport), client=("192.168.1.50", 1)) as docker:
        assert docker.get("/").status_code == 200  # the Docker image keeps serving its network


def test_lan_address_prefers_the_home_network():
    pick = server_mod.pick_lan_address
    # the adapters on a real Windows PC: ZeroTier, Hyper-V switch, Tailscale, link-local, home network
    assert pick(["10.240.37.77", "172.24.144.1", "100.108.106.106", "169.254.95.119", "192.168.1.37"]) \
        == "192.168.1.37"
    assert pick(["100.108.106.106", "10.0.0.5"]) == "10.0.0.5"
    assert pick(["100.108.106.106", "127.0.0.1"]) == "127.0.0.1"


def test_other_port_is_the_next_free_one():
    blocker = socket.socket()
    blocker.bind(("0.0.0.0", 0))
    blocker.listen()
    taken = blocker.getsockname()[1]
    try:
        assert server_mod.free_port(start=taken, tries=2) == taken + 1 or not server_mod.port_free(taken + 1)
    finally:
        blocker.close()


# --- update check --------------------------------------------------------------------------------------------

def release(version="9.0.0", name="genshin-archive-desktop-linux-x64.AppImage", digest="sha256:" + "a" * 64, **extra):
    asset = {"name": name, "browser_download_url": f"https://example.invalid/{name}", "size": 10}
    if digest:
        asset["digest"] = digest
    return {"tag_name": f"v{version}", "html_url": "https://example.invalid/notes", "assets": [asset], **extra}


def test_asset_names():
    assert update.asset_name("win32", "AMD64") == "genshin-archive-desktop-windows-x64.exe"
    assert update.asset_name("win32", "ARM64") == "genshin-archive-desktop-windows-arm64.exe"
    assert update.asset_name("darwin", "arm64") == "genshin-archive-desktop-macos-arm64.zip"
    assert update.asset_name("darwin", "x86_64") is None  # no Intel macOS build
    assert update.asset_name("linux", "aarch64") == "genshin-archive-desktop-linux-arm64.AppImage"
    assert update.asset_name("linux", "riscv64") is None


def test_pick_update_rules():
    name = "genshin-archive-desktop-linux-x64.AppImage"
    found = update.pick_update(release(), "2.0.0", None, name)
    assert found and found.version == "9.0.0" and found.sha256 == "a" * 64
    assert update.pick_update(release("2.0.0"), "2.0.0", None, name) is None  # same version
    assert update.pick_update(release("1.9.9"), "2.0.0", None, name) is None  # never downgrade
    assert update.pick_update(release("9.0.0-rc.1"), "2.0.0", None, name) is None
    assert update.pick_update(release(prerelease=True), "2.0.0", None, name) is None
    assert update.pick_update(release(), "2.0.0", "9.0.0", name) is None  # rolled back once: not again
    assert update.pick_update(release(digest=None), "2.0.0", None, name) is None  # can't be verified
    assert update.pick_update(release(), "2.0.0", None, "genshin-archive-desktop-windows-x64.exe") is None


class Files(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@pytest.fixture
def file_server(tmp_path):
    root = tmp_path / "www"
    root.mkdir()
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Files, directory=str(root)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield root, f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()


def test_download_checks_the_digest(file_server, tmp_path):
    root, base = file_server
    (root / "app").write_bytes(b"new app")
    good = update.Update("9.0.0", f"{base}/app", hashlib.sha256(b"new app").hexdigest(), 7, "")
    seen = []
    update.download(good, tmp_path / "ok", lambda done, total: seen.append((done, total)))
    assert (tmp_path / "ok").read_bytes() == b"new app" and seen[-1] == (7, 7)
    bad = update.Update("9.0.0", f"{base}/app", "0" * 64, 7, "")
    with pytest.raises(ValueError):
        update.download(bad, tmp_path / "bad", lambda *_: None)
    assert not (tmp_path / "bad").exists()


def test_database_copy_keeps_only_the_newest(data):
    db = sqlite3.connect(data / "archive.db")
    db.execute("create table t (v text)")
    db.execute("insert into t values ('before')")
    db.commit()
    db.close()
    (data / "archive.db.bak-1.0.0").write_text("old copy")
    copy = update.backup_database("2.0.0")
    assert copy and copy.name == "archive.db.bak-2.0.0" and not (data / "archive.db.bak-1.0.0").exists()
    db = sqlite3.connect(data / "archive.db")
    db.execute("update t set v = 'migrated'")
    db.commit()
    db.close()
    (data / "archive.db-wal").write_text("from the new version")
    update.restore_database(copy)
    assert not (data / "archive.db-wal").exists()
    assert sqlite3.connect(data / "archive.db").execute("select v from t").fetchone() == ("before",)


def test_child_env_drops_what_belongs_to_the_old_process(monkeypatch, tmp_path):
    for k, v in {"_PYI_APPLICATION_HOME_DIR": "x", "_MEIPASS2": "x", "TCL_LIBRARY": "x", "APPIMAGE": "x",
                 "LD_LIBRARY_PATH": "/tmp/_MEI/lib", "LD_LIBRARY_PATH_ORIG": "/usr/lib", "HOME_KEEP": "1"}.items():
        monkeypatch.setenv(k, v)
    env = update.child_env(tmp_path / "m")
    assert "_PYI_APPLICATION_HOME_DIR" not in env and "_MEIPASS2" not in env and "TCL_LIBRARY" not in env
    assert "APPIMAGE" not in env and env["LD_LIBRARY_PATH"] == "/usr/lib" and env["HOME_KEEP"] == "1"
    assert env["PYINSTALLER_RESET_ENVIRONMENT"] == "1" and env[update.ENV_FROM] == __version__


# --- swap, watch and rollback with real processes ------------------------------------------------------------

needs_posix = pytest.mark.skipif(os.name == "nt", reason="uses executable scripts")


def script(path: Path, body: str) -> Path:
    path.write_text(f"#!{sys.executable}\nimport os, sys, pathlib\n" + textwrap.dedent(body))
    path.chmod(0o755)
    return path


GOOD_APP = """
marker = os.environ.get("GA_UPDATE_MARKER")
if marker:
    pathlib.Path(marker).write_text("ok")
"""
BROKEN_APP = "sys.exit(3)\n"


@needs_posix
def test_swap_and_restore(tmp_path):
    target = script(tmp_path / "app.AppImage", "print('old')")
    inst = update.Install(target, target)
    new = tmp_path / "app.AppImage.new"
    new.write_text("new")
    inst.swap(new)
    assert target.read_text() == "new" and inst.old.exists() and not new.exists()
    inst.restore()
    assert "old" in target.read_text() and not inst.old.exists()
    inst.old.write_text("left over")
    new.write_text("new")
    with pytest.raises(OSError):
        inst.swap(new)  # an old copy still there: nothing is touched
    assert "old" in target.read_text()


@needs_posix
def test_watch(tmp_path):
    import subprocess

    marker = tmp_path / "ready"
    env = {**os.environ, update.ENV_MARKER: str(marker)}
    ok = subprocess.Popen([str(script(tmp_path / "good", GOOD_APP))], env=env)
    assert update.watch(ok, marker, timeout=20)
    marker.unlink()
    bad = subprocess.Popen([str(script(tmp_path / "bad", BROKEN_APP))], env=env)
    assert not update.watch(bad, marker, timeout=20)
    hung = subprocess.Popen([str(script(tmp_path / "hung", "import time; time.sleep(60)"))], env=env)
    assert not update.watch(hung, marker, timeout=1) and hung.poll() is not None  # killed


@needs_posix
@pytest.mark.parametrize("new_app, expected", [(GOOD_APP, "updated"), (BROKEN_APP, "rolled_back")])
def test_apply_end_to_end(data, file_server, tmp_path, monkeypatch, new_app, expected):
    root, base = file_server
    new_body = script(root / "new", new_app).read_bytes()
    target = script(tmp_path / "Genshin.AppImage", "print('old version')")
    old_body = target.read_bytes()
    monkeypatch.setattr(update.Install, "current", classmethod(lambda cls: cls(target, target)))
    sqlite3.connect(data / "archive.db").execute("create table before_update (x)").connection.commit()
    found = update.Update("9.0.0", f"{base}/new", hashlib.sha256(new_body).hexdigest(), len(new_body), "")
    hidden = []
    assert update.apply(found, lambda *_: None, lambda: hidden.append(1)) == expected
    assert hidden == [1]
    if expected == "updated":
        assert target.read_bytes() == new_body and update.Install(target, target).old.exists()
    else:
        assert target.read_bytes() == old_body and not update.Install(target, target).old.exists()
        assert sqlite3.connect(data / "archive.db").execute(
            "select name from sqlite_master where name='before_update'").fetchone()
    assert (data / "archive.db.bak-" f"{__version__}").exists()


# --- start-up flow -------------------------------------------------------------------------------------------

@pytest.fixture
def offline_server(monkeypatch, transport):
    monkeypatch.setattr(server_mod, "create_app", functools.partial(create_app, transport=transport))


class RecordingUI(HeadlessUI):
    def __init__(self):
        super().__init__(0)
        self.notices: list[str] = []
        self.opened = None

    def message(self, title, body, link, buttons):
        self.notices.append(title)
        return buttons[0][0]

    def open_app(self, server):
        self.opened = server


def test_flow_starts_the_server(data, offline_server, monkeypatch):
    monkeypatch.setattr(update, "check", lambda failed: None)
    ui = RecordingUI()
    flow = flow_mod.Flow(ui, DesktopState(port=server_mod.free_port()))
    try:
        flow.run()
        assert ui.opened and ui.notices == []
        import httpx

        assert httpx.get(f"{ui.opened.local_url}/healthz").json()["version"] == __version__
    finally:
        flow.stop()


def test_flow_busy_port_switches_and_remembers(data, offline_server, monkeypatch):
    monkeypatch.setattr(update, "check", lambda failed: None)
    blocker = socket.socket()
    blocker.bind(("0.0.0.0", 0))
    blocker.listen()
    busy = blocker.getsockname()[1]
    ui = RecordingUI()
    flow = flow_mod.Flow(ui, DesktopState(port=busy))
    try:
        flow.run()
        assert ui.notices == [f"Port {busy} is in use", f"Genshin Archive now uses port {flow.state.port}"]
        assert flow.state.port != busy and DesktopState.load().port == flow.state.port
    finally:
        flow.stop()
        blocker.close()


def test_flow_second_start_says_already_open(data, offline_server, monkeypatch):
    monkeypatch.setattr(update, "check", lambda failed: None)
    port = server_mod.free_port()
    first = flow_mod.Flow(RecordingUI(), DesktopState(port=port))
    first.run()
    try:
        ui = RecordingUI()
        ui.message = lambda title, body, link, buttons: ui.notices.append(title) or buttons[-1][0]
        with pytest.raises(flow_mod.Quit):
            flow_mod.Flow(ui, DesktopState(port=port)).run()
        assert ui.notices == ["Genshin Archive is already open"]
    finally:
        first.stop()


def test_flow_rollback_is_shown_and_remembered(data, offline_server, monkeypatch):
    found = update.Update("9.0.0", "x", "0" * 64, 1, "")
    monkeypatch.setattr(update, "check", lambda failed: None if failed == "9.0.0" else found)
    monkeypatch.setattr(update, "apply", lambda *_: "rolled_back")
    ui = RecordingUI()
    flow = flow_mod.Flow(ui, DesktopState(port=server_mod.free_port()))
    try:
        flow.run()
        assert ui.notices == ["Update rolled back"] and DesktopState.load().failed_version == "9.0.0"
    finally:
        flow.stop()
    assert "rolled back to version" in json.loads(
        (Path(flow_mod.__file__).parents[1] / "locales" / "en.json").read_text())["desktop.rollback"]


def test_flow_new_version_reports_ready_and_says_updated(data, offline_server, monkeypatch, tmp_path):
    marker = tmp_path / "ready"
    monkeypatch.setenv(update.ENV_MARKER, str(marker))
    monkeypatch.setenv(update.ENV_FROM, "1.0.0")
    monkeypatch.setattr(update, "check", lambda failed: pytest.fail("the new version must not check"))
    ui = RecordingUI()
    flow = flow_mod.Flow(ui, DesktopState(port=server_mod.free_port()))
    try:
        flow.run()
        assert marker.read_text() == __version__ and ui.notices == [f"Updated to {__version__}"]
    finally:
        flow.stop()


def test_flow_blocked_update_explains(data, offline_server, monkeypatch):
    monkeypatch.setattr(update, "check", lambda failed: update.Update("9.0.0", "x", "0" * 64, 1, ""))

    def blocked(*_):
        raise update.Blocked("desktop.update_blocked_folder")

    monkeypatch.setattr(update, "apply", blocked)
    ui = RecordingUI()
    flow = flow_mod.Flow(ui, DesktopState(port=server_mod.free_port()))
    try:
        flow.run()
        assert ui.notices == ["Version 9.0.0 is available"] and ui.opened
    finally:
        flow.stop()
