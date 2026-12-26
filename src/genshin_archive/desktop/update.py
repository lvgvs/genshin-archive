"""Self-update for the desktop app.

On every start: ask GitHub for the latest release, download this platform's file, check its SHA-256 against
the digest GitHub reports, copy the database, put the new file in place of the running one and start it. The
old process stays alive as a watchdog. When the new version reports ready (a marker file) the old process
exits; when it crashes or doesn't report in time, the old file and the database copy come back, the version
is remembered as failed and the old process carries on as if nothing happened.

Only frozen builds update themselves (and on Linux only the AppImage). GA_UPDATE_URL points the check at a
test server.
"""

from __future__ import annotations

import contextlib
import hashlib
import logging
import os
import platform
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import httpx

from .. import __version__
from .state import REPO, data_dir

log = logging.getLogger("genshin_archive.desktop")

API_URL = f"https://api.github.com/repos/{REPO}/releases/latest"
CHECK_TIMEOUT = 5
READY_TIMEOUT = 120  # first start of a one-file build unpacks itself and may migrate the database
ENV_MARKER = "GA_UPDATE_MARKER"
ENV_FROM = "GA_UPDATED_FROM"


def parse_version(text: str) -> tuple[int, ...] | None:
    parts = text.strip().lstrip("v").split(".")
    if len(parts) != 3 or not all(p.isascii() and p.isdigit() for p in parts):
        return None  # pre-releases (2.1.0-rc.1) and anything odd are never offered
    return tuple(int(p) for p in parts)


def asset_name(system: str | None = None, machine: str | None = None) -> str | None:
    """Release file for this platform, or None where no desktop build exists (Intel macOS)."""
    system = system or sys.platform
    machine = (machine or platform.machine()).lower()
    arch = "arm64" if machine in ("arm64", "aarch64") else "x64" if machine in ("x86_64", "amd64") else None
    if arch is None:
        return None
    if system == "win32":
        return f"genshin-archive-desktop-windows-{arch}.exe"
    if system == "darwin":
        return "genshin-archive-desktop-macos-arm64.zip" if arch == "arm64" else None
    if system.startswith("linux"):
        return f"genshin-archive-desktop-linux-{arch}.AppImage"
    return None


@dataclass(frozen=True)
class Update:
    version: str
    url: str
    sha256: str
    size: int
    notes_url: str


def pick_update(release: dict, current: str, failed: str | None, name: str | None) -> Update | None:
    """The update to install from a /releases/latest answer, or None."""
    version = str(release.get("tag_name", "")).lstrip("v")
    new, cur = parse_version(version), parse_version(current)
    if not new or not cur or new <= cur or version == failed or release.get("draft") or release.get("prerelease"):
        return None
    asset = next((a for a in release.get("assets", []) if a.get("name") == name), None)
    digest = str((asset or {}).get("digest") or "")
    if not asset or not digest.startswith("sha256:"):
        log.warning("release %s has no %s with a digest; not updating", version, name)
        return None  # without a digest the download can't be checked, so it isn't installed
    return Update(version, asset["browser_download_url"], digest.split(":", 1)[1].lower(), int(asset.get("size", 0)),
                  release.get("html_url") or f"https://github.com/{REPO}/releases/tag/v{version}")


def check(failed: str | None) -> Update | None:
    """Ask GitHub; any failure means no update this time."""
    name = asset_name()
    if not name:
        return None
    try:
        resp = httpx.get(os.environ.get("GA_UPDATE_URL") or API_URL, timeout=CHECK_TIMEOUT, follow_redirects=True,
                         headers={"Accept": "application/vnd.github+json", "User-Agent": f"genshin-archive/{__version__}"})
        resp.raise_for_status()
        return pick_update(resp.json(), __version__, failed, name)
    except (httpx.HTTPError, ValueError):
        log.info("update check failed", exc_info=True)
        return None


def download(update: Update, dest: Path, progress: Callable[[int, int], None]) -> None:
    """Download to dest and verify the SHA-256; raises on any mismatch."""
    digest = hashlib.sha256()
    done = 0
    with httpx.stream("GET", update.url, follow_redirects=True, timeout=30,
                      headers={"User-Agent": f"genshin-archive/{__version__}"}) as resp:
        resp.raise_for_status()
        total = int(resp.headers.get("content-length") or update.size or 0)
        with open(dest, "wb") as out:
            for chunk in resp.iter_bytes(1 << 16):
                out.write(chunk)
                digest.update(chunk)
                done += len(chunk)
                progress(done, total)
    if digest.hexdigest() != update.sha256:
        dest.unlink(missing_ok=True)
        raise ValueError("downloaded file does not match the release digest")


# --- database copy --------------------------------------------------------------------------------------------

def backup_database(version: str) -> Path | None:
    """Copy archive.db to archive.db.bak-<version>; only the newest copy is kept. The copy is written under a
    temporary name first, so a failed copy doesn't cost the previous one."""
    db = data_dir() / "archive.db"
    if not db.exists():
        return None
    target = data_dir() / f"archive.db.bak-{version}"
    partial = data_dir() / f"archive.db.bak-{version}.partial"
    partial.unlink(missing_ok=True)
    try:
        with contextlib.closing(sqlite3.connect(db)) as src, contextlib.closing(sqlite3.connect(partial)) as dst:
            src.backup(dst)  # consistent even with a write-ahead log next to the file
    except BaseException:
        partial.unlink(missing_ok=True)
        raise
    for old in data_dir().glob("archive.db.bak-*"):
        if old != partial:
            old.unlink(missing_ok=True)
    os.replace(partial, target)
    return target


def restore_database(copy: Path | None) -> None:
    if not copy or not copy.exists():
        return
    db = data_dir() / "archive.db"
    for side in (db.with_name("archive.db-wal"), db.with_name("archive.db-shm")):
        side.unlink(missing_ok=True)  # left by the new version; would not match the restored file
    shutil.copyfile(copy, db)


# --- putting the new file in place ---------------------------------------------------------------------------

class Blocked(Exception):
    """This copy can't update itself; the message key says why."""

    def __init__(self, key: str):
        super().__init__(key)
        self.key = key


def _writable(folder: Path) -> bool:
    """Try to create a file. os.access ignores Windows ACLs, so it says yes for Program Files."""
    try:
        with tempfile.TemporaryFile(dir=folder):
            return True
    except OSError:
        return False


@dataclass
class Install:
    """The running app on disk: what gets replaced, where the old copy goes and what to start."""

    target: Path  # the .exe, the .app folder or the .AppImage
    executable: Path  # what to run after the swap

    @property
    def old(self) -> Path:
        return self.target.with_name(self.target.name + ".old")

    @classmethod
    def current(cls) -> Install:
        if not getattr(sys, "frozen", False):
            raise Blocked("not_frozen")
        exe = Path(sys.executable).resolve()
        if sys.platform == "darwin":
            bundle = exe.parents[2]
            if "/AppTranslocation/" in str(bundle):
                raise Blocked("desktop.update_blocked_move")
            inst = cls(bundle, exe)
        elif sys.platform == "win32":
            inst = cls(exe, exe)
        else:
            if not os.environ.get("APPIMAGE"):
                raise Blocked("not_appimage")
            image = Path(os.environ["APPIMAGE"]).resolve()
            inst = cls(image, image)
        if not _writable(inst.target.parent):
            raise Blocked("desktop.update_blocked_folder")
        return inst

    def remove_old(self, attempts: int = 30) -> None:
        """Delete what an earlier update left behind. On Windows the old .exe stays locked until the
        watchdog exits, so the new version retries this for a while."""
        for i in range(attempts):
            if not self.old.exists():
                return
            try:
                shutil.rmtree(self.old) if self.old.is_dir() else self.old.unlink()
                return
            except OSError:
                if i + 1 < attempts:
                    time.sleep(2)

    def swap(self, downloaded: Path) -> None:
        """Replace the running app with the downloaded file. A running .exe can't be overwritten but can be
        renamed; the same holds for an open AppImage and a running .app folder. Either both renames happen
        or neither does."""
        if self.old.exists():
            raise OSError(f"{self.old} is still there")
        staging = None
        try:
            if self.target.is_dir():  # macOS .app bundle; the download is a zip of it
                staging = Path(tempfile.mkdtemp(prefix=".ga-update-", dir=self.target.parent))
                subprocess.run(["ditto", "-x", "-k", str(downloaded), str(staging)], check=True)
                new = next(staging.glob("*.app"))
            else:
                os.chmod(downloaded, 0o755)
                new = downloaded
            os.replace(self.target, self.old)
            try:
                os.replace(new, self.target)
            except OSError:
                os.replace(self.old, self.target)
                raise
        finally:
            if staging:
                shutil.rmtree(staging, ignore_errors=True)
                downloaded.unlink(missing_ok=True)

    def restore(self, attempts: int = 15) -> None:
        """Put the old copy back. On Windows the new .exe can stay locked for a moment after it exits
        (antivirus, a child process), so this retries before giving up."""
        for i in range(attempts):
            if not self.old.exists():
                return
            try:
                if self.target.is_dir():
                    shutil.rmtree(self.target)
                elif self.target.exists():
                    self.target.unlink()
                os.replace(self.old, self.target)
                return
            except OSError:
                if i + 1 == attempts:
                    raise
                time.sleep(2)


def child_env(marker: Path) -> dict[str, str]:
    """Environment for the new version: without what the frozen old process set for itself (its unpack
    folder, Tcl/Tk paths, AppImage mount), plus the marker to report readiness."""
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("_PYI", "_MEI")) and k not in ("TCL_LIBRARY", "TK_LIBRARY", "APPDIR", "APPIMAGE",
                                                               "ARGV0", "OWD", ENV_MARKER, ENV_FROM)}
    if "LD_LIBRARY_PATH_ORIG" in env:
        env["LD_LIBRARY_PATH"] = env.pop("LD_LIBRARY_PATH_ORIG")
    else:
        env.pop("LD_LIBRARY_PATH", None)
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"  # the child is a separate app, not a copy of this one
    env[ENV_MARKER] = str(marker)
    env[ENV_FROM] = __version__
    return env


def watch(child: subprocess.Popen, marker: Path, timeout: float = READY_TIMEOUT) -> bool:
    """True once the new version writes its marker; False if it exits first or never reports."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if marker.exists():
            return True
        if child.poll() is not None:
            return marker.exists()
        time.sleep(0.5)
    with contextlib.suppress(OSError):
        child.kill()
        child.wait(10)
    return False


def report_ready() -> None:
    """Called by the new version once its server answers."""
    marker = os.environ.get(ENV_MARKER)
    if marker:
        with contextlib.suppress(OSError):
            Path(marker).write_text(__version__, encoding="utf-8")


def updated_from() -> str | None:
    return os.environ.get(ENV_FROM)


def apply(update: Update, progress: Callable[[int, int], None], hide: Callable[[], None]) -> str:
    """Install `update` and hand over to it. Returns "updated" (the caller exits), "rolled_back" (the new
    version didn't start; the old file and database are back) or "skipped" (download failed, nothing
    changed). Raises Blocked when this copy can't update itself."""
    inst = Install.current()
    downloaded = inst.target.with_name(inst.target.name + ".new")
    try:
        download(update, downloaded, progress)
    except Exception:
        log.warning("update download failed", exc_info=True)
        downloaded.unlink(missing_ok=True)
        return "skipped"
    try:
        copy = backup_database(__version__)
    except Exception:
        log.warning("could not back up the database before updating; update skipped", exc_info=True)
        downloaded.unlink(missing_ok=True)
        return "skipped"
    marker = data_dir() / "update-ready"
    marker.unlink(missing_ok=True)
    inst.remove_old(attempts=1)
    try:
        inst.swap(downloaded)
    except Exception:
        log.warning("could not put the update in place; nothing changed", exc_info=True)
        downloaded.unlink(missing_ok=True)
        return "skipped"
    try:
        hide()  # the new version opens its own window
        child = subprocess.Popen([str(inst.executable)], env=child_env(marker), close_fds=True)
        ok = watch(child, marker)
    except Exception:
        log.exception("update to %s failed while starting it", update.version)
        ok = False
    if ok:
        marker.unlink(missing_ok=True)
        log.info("updated to %s", update.version)
        return "updated"
    log.warning("update to %s did not start; rolling back", update.version)
    try:
        try:
            inst.restore()
        finally:
            restore_database(copy)
    finally:
        downloaded.unlink(missing_ok=True)
    return "rolled_back"
