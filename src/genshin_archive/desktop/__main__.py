"""Entry point of Genshin Archive Desktop.

    genshin-archive-desktop               normal start (window, or status window on Linux)
    genshin-archive-desktop --self-test   start headless, check the server and the network rule, exit 0/1

GA_HEADLESS=1 runs the whole start-up flow without any window: notices are answered with their first button.
CI uses it to exercise a real update and a real rollback of the built files.
"""

from __future__ import annotations

import logging
import multiprocessing
import os
import sys
import time

import httpx

from .. import __version__
from .flow import Flow, Quit
from .server import Server, lan_address
from .state import setup_logging

log = logging.getLogger("genshin_archive.desktop")


class HeadlessUI:
    lang = "en"

    def __init__(self, linger: float):
        self.linger = linger

    def progress(self, title: str, detail: str, fraction: float | None) -> None:
        log.info("progress: %s %s", title, detail)

    def message(self, title: str, body: str, link: tuple[str, str] | None, buttons: list[tuple[str, str]]) -> str:
        log.info("[notice] %s: %s", title, body)
        print(f"[notice] {title}: {body}", flush=True)
        return buttons[0][0]

    def hide(self) -> None:
        pass

    def show(self) -> None:
        pass

    def open_app(self, server: Server) -> None:
        print(f"[ready] {__version__} {server.local_url}", flush=True)


def self_test(server: Server) -> bool:
    """The web interface answers here, and from the network only /mcp (with a token) does."""
    ok = httpx.get(f"{server.local_url}/healthz", timeout=5).json().get("version") == __version__
    lan = lan_address()
    if lan != "127.0.0.1":
        remote = f"http://{lan}:{server.port}"
        ok &= httpx.get(f"{remote}/", timeout=5).status_code == 403
        ok &= httpx.post(f"{remote}/mcp", json={}, timeout=5).status_code == 401
    return ok


def run_headless(test: bool) -> int:
    ui = HeadlessUI(float(os.environ.get("GA_HEADLESS_SECONDS", "0")))
    flow = Flow(ui)
    try:
        flow.run()
    except Quit:
        return 1
    try:
        if test:
            return 0 if flow.server and self_test(flow.server) else 1
        time.sleep(ui.linger)
        return 0
    finally:
        flow.stop()


def main() -> None:
    multiprocessing.freeze_support()
    setup_logging()
    log.info("Genshin Archive Desktop %s starting (%s)", __version__, sys.platform)
    if "--self-test" in sys.argv or os.environ.get("GA_HEADLESS"):
        code = run_headless("--self-test" in sys.argv)
        os._exit(code)
    if sys.platform.startswith("linux"):
        from .linux import run
    else:
        from .window import run
    try:
        run()
    except Exception:
        log.exception("the window could not start")
        from .dialogs import fatal

        fatal()
        os._exit(1)


if __name__ == "__main__":
    main()
