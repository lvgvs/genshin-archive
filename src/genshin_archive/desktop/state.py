"""Where the desktop app keeps its data, and the small settings file it owns."""

from __future__ import annotations

import json
import locale
import logging
import os
import sys
from dataclasses import asdict, dataclass
from logging.handlers import RotatingFileHandler
from pathlib import Path

DEFAULT_PORT = 8780
REPO = "lvgvs/genshin-archive"
RELEASES_URL = f"https://github.com/{REPO}/releases"

log = logging.getLogger("genshin_archive.desktop")


def data_dir() -> Path:
    """Per-user app data folder. GA_DESKTOP_DATA overrides it (tests and CI)."""
    if os.environ.get("GA_DESKTOP_DATA"):
        return Path(os.environ["GA_DESKTOP_DATA"])
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / "Genshin Archive"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Genshin Archive"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "genshin-archive"


def log_path() -> Path:
    return data_dir() / "desktop.log"


def setup_logging() -> None:
    """Log to a file in the data folder. A windowed app has no console, and on Windows sys.stdout and
    sys.stderr are None, which breaks anything that prints."""
    data_dir().mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(log_path(), maxBytes=1_000_000, backupCount=1, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.addHandler(handler)
    root.setLevel(logging.INFO)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    stream = open(log_path().with_suffix(".out.log"), "a", encoding="utf-8", buffering=1)  # noqa: SIM115
    if sys.stdout is None:
        sys.stdout = stream
    if sys.stderr is None:
        sys.stderr = stream


@dataclass
class DesktopState:
    """desktop.json in the data folder. Not shown anywhere; the app writes it."""

    port: int = DEFAULT_PORT
    lang: str | None = None  # Linux status window language; None = follow the system
    failed_version: str | None = None  # an update that rolled back; not tried again

    @classmethod
    def load(cls) -> DesktopState:
        """Read desktop.json. A field with the wrong type or an impossible value falls back to its default, so
        a hand-edited or damaged file can't stop the app from starting."""
        try:
            raw = json.loads((data_dir() / "desktop.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls()
        if not isinstance(raw, dict):
            return cls()
        state = cls()
        port = raw.get("port")
        if isinstance(port, int) and not isinstance(port, bool) and 1 <= port <= 65535:
            state.port = port
        if raw.get("lang") in ("en", "tr"):
            state.lang = raw["lang"]
        if isinstance(raw.get("failed_version"), str):
            state.failed_version = raw["failed_version"]
        return state

    def save(self) -> None:
        path = data_dir() / "desktop.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
        os.replace(tmp, path)


def system_lang() -> str:
    """'tr' when the system language is Turkish, else 'en'."""
    code = ""
    try:
        if sys.platform == "win32":
            import ctypes

            code = "tr" if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x1F else ""
        elif sys.platform == "darwin":
            from Foundation import NSLocale  # pyobjc, bundled with pywebview on macOS

            code = str(NSLocale.preferredLanguages()[0])
        else:
            code = os.environ.get("LC_ALL") or os.environ.get("LC_MESSAGES") or os.environ.get("LANG") or ""
        if not code:
            code = locale.getlocale()[0] or ""
    except Exception:  # language detection must never stop the app
        log.debug("system language detection failed", exc_info=True)
    return "tr" if code.lower().startswith("tr") else "en"
