"""Running the regular app inside the desktop process."""

from __future__ import annotations

import contextlib
import dataclasses
import logging
import os
import socket
import threading
import time

import httpx
import uvicorn

from ..app import create_app
from ..config import load_settings
from .state import data_dir

log = logging.getLogger("genshin_archive.desktop")


def port_free(port: int) -> bool:
    """True when nothing listens on the port. Checked by binding, like the server will."""
    with contextlib.closing(socket.socket(socket.AF_INET, socket.SOCK_STREAM)) as sock:
        if os.name != "nt":  # on Windows this flag would let two programs share a port
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(("0.0.0.0", port))
        except OSError:
            return False
    return True


def free_port() -> int:
    with contextlib.closing(socket.socket(socket.AF_INET, socket.SOCK_STREAM)) as sock:
        sock.bind(("0.0.0.0", 0))
        return sock.getsockname()[1]


def already_running(port: int) -> bool:
    """True when Genshin Archive itself answers on the port (a second start, not another program)."""
    try:
        return httpx.get(f"http://127.0.0.1:{port}/healthz", timeout=2).json().get("status") == "ok"
    except (httpx.HTTPError, ValueError, AttributeError):
        return False


def lan_address() -> str:
    """This computer's address on the local network, for the MCP address shown to the user."""
    with contextlib.closing(socket.socket(socket.AF_INET, socket.SOCK_DGRAM)) as sock:
        try:
            sock.connect(("192.0.2.1", 9))  # no packet is sent; this only picks the outgoing interface
            return sock.getsockname()[0]
        except OSError:
            return "127.0.0.1"


class Server:
    """The web interface and MCP on 0.0.0.0:port; the web interface answers only this computer."""

    def __init__(self, port: int):
        self.port = port
        settings = dataclasses.replace(load_settings(), data_dir=data_dir(), web_password=None,
                                       web_local_only=True)
        config = uvicorn.Config(create_app(settings), host="0.0.0.0", port=port, log_config=None,
                                proxy_headers=False, lifespan="on")
        self._server = uvicorn.Server(config)
        self._thread = threading.Thread(target=self._server.run, name="server", daemon=True)

    @property
    def local_url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    @property
    def mcp_url(self) -> str:
        return self.mcp_address(self.port)

    @staticmethod
    def mcp_address(port: int) -> str:
        return f"http://{lan_address()}:{port}/mcp"

    def start(self) -> None:
        self._thread.start()

    def wait_ready(self, timeout: float = 60) -> bool:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if not self._thread.is_alive():
                return False
            try:
                if httpx.get(f"{self.local_url}/healthz", timeout=2).status_code == 200:
                    return True
            except httpx.HTTPError:
                pass
            time.sleep(0.25)
        return False

    def stop(self) -> None:
        self._server.should_exit = True
        self._thread.join(timeout=10)
