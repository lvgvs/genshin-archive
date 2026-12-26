"""What happens between double-click and the web interface, independent of the window toolkit.

The same steps run under the pywebview window (Windows, macOS), the Tk status window (Linux) and a
headless runner (CI): clean up after an earlier update, check for a new one, make sure the port is free,
start the server, show any notice, report readiness to the old version when this is a fresh update, then
show the app.
"""

from __future__ import annotations

import logging
import os
import threading
from typing import Protocol

from .. import __version__
from ..i18n import translate
from . import update
from .server import Server, already_running, free_port, port_free
from .state import RELEASES_URL, DesktopState, log_path, system_lang

log = logging.getLogger("genshin_archive.desktop")


class UI(Protocol):
    lang: str

    def progress(self, title: str, detail: str, fraction: float | None) -> None: ...

    def message(self, title: str, body: str, link: tuple[str, str] | None, buttons: list[tuple[str, str]]) -> str:
        """Show a notice and wait for a button; returns its id, or "closed" if the window was closed."""
        ...

    def hide(self) -> None: ...

    def show(self) -> None: ...

    def open_app(self, server: Server) -> None:
        """The final state: the web interface (pywebview) or the status window (Linux)."""
        ...


class Quit(Exception):
    """The user chose to quit, or closed the window, before the app was up."""


class Flow:
    def __init__(self, ui: UI, state: DesktopState | None = None):
        self.ui = ui
        self.state = state or DesktopState.load()
        if not getattr(ui, "lang", None):
            ui.lang = self.state.lang or system_lang()
        self.server: Server | None = None
        self.ready = threading.Event()

    def t(self, key: str, **kwargs: object) -> str:
        return translate(self.ui.lang, f"desktop.{key}", **kwargs)

    def run(self) -> None:
        """Up to the web interface. Raises Quit; on a successful update this process exits here."""
        if not port_free(self.state.port) and already_running(self.state.port):
            # Before the update check: a second copy must not replace the files of the one that is running.
            self._ask(self.t("already_running_title"), self.t("already_running"), None, ["quit"])
        rolled_back = self._update()
        if not port_free(self.state.port):
            # The port dialogs wait for the user; a fresh update reports now so the old version's watchdog
            # doesn't take the wait for a failed start and roll back.
            update.report_ready()
        self._ensure_port()
        self.server = Server(self.state.port)
        self.server.start()
        if not self.server.wait_ready():
            self._ask(self.t("start_failed_title"), self.t("start_failed", log=log_path()), None, ["quit"])
            raise Quit
        update.report_ready()
        came_from = update.updated_from()
        if came_from and came_from != __version__:
            threading.Thread(target=self._remove_old, daemon=True).start()
            self._ask(self.t("updated_title", version=__version__), self.t("updated", old=came_from),
                      (self.t("release_notes"), f"{RELEASES_URL}/tag/v{__version__}"), ["continue"])
        if rolled_back:
            self._ask(self.t("rollback_title"), self.t("rollback", version=__version__),
                      (self.t("releases"), RELEASES_URL), ["continue"])
        self.ready.set()
        self.ui.open_app(self.server)

    def stop(self) -> None:
        if self.server:
            self.server.stop()

    # --- steps --------------------------------------------------------------------------------------------

    def _ask(self, title: str, body: str, link: tuple[str, str] | None, buttons: list[str]) -> str:
        choice = self.ui.message(title, body, link, [(b, self.t(b)) for b in buttons])
        if choice in ("quit", "closed"):
            raise Quit
        return choice

    def _update(self) -> bool:
        """True when an update failed and was rolled back."""
        if os.environ.get(update.ENV_MARKER):
            return False  # this is the new version starting; the old one is watching
        found = update.check(self.state.failed_version)
        if not found:
            return False
        title = self.t("updating", old=__version__, new=found.version)

        def progress(done: int, total: int) -> None:
            mb = 1024 * 1024
            detail = self.t("downloading", done=f"{done / mb:.0f}", total=f"{total / mb:.0f}") if total else ""
            self.ui.progress(title, detail, done / total if total else None)

        self.ui.progress(title, "", None)
        try:
            result = update.apply(found, progress, self.ui.hide)
        except update.Blocked as blocked:
            log.info("update to %s not possible here: %s", found.version, blocked.key)
            if blocked.key.startswith("desktop."):
                self._ask(self.t("update_blocked_title", version=found.version),
                          translate(self.ui.lang, blocked.key), (self.t("releases"), RELEASES_URL), ["continue"])
            return False
        if result == "updated":
            os._exit(0)  # the new version has its own window now
        if result == "rolled_back":
            self.state.failed_version = found.version
            self.state.save()
            self.ui.show()
            return True
        return False

    def _ensure_port(self) -> None:
        if port_free(self.state.port):
            return
        if already_running(self.state.port):
            self._ask(self.t("already_running_title"), self.t("already_running"), None, ["quit"])
        self._ask(self.t("port_busy_title", port=self.state.port), self.t("port_busy", port=self.state.port), None,
                  ["use_other_port", "quit"])
        self.state.port = free_port()
        self.state.save()
        mcp = Server.mcp_address(self.state.port)
        self._ask(self.t("port_changed_title", port=self.state.port),
                  self.t("port_changed", port=self.state.port, mcp=mcp), None, ["continue"])

    @staticmethod
    def _remove_old() -> None:
        try:
            update.Install.current().remove_old()
        except update.Blocked:
            pass
