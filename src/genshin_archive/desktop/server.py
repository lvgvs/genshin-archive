"""Running the regular app inside the desktop process."""

from __future__ import annotations

import contextlib
import dataclasses
import ipaddress
import logging
import os
import socket
import threading
import time

import httpx
import uvicorn

from ..app import create_app
from ..config import load_settings
from .state import DEFAULT_PORT, data_dir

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


def free_port(start: int = DEFAULT_PORT + 1, tries: int = 20) -> int:
    """The first free port after the default (8781, 8782, ...), so the new address stays easy to remember;
    any free port if all of those are taken."""
    for port in range(start, start + tries):
        if port_free(port):
            return port
    with contextlib.closing(socket.socket(socket.AF_INET, socket.SOCK_STREAM)) as sock:
        sock.bind(("0.0.0.0", 0))
        return sock.getsockname()[1]


def already_running(port: int) -> bool:
    """True when Genshin Archive itself answers on the port (a second start, not another program)."""
    try:
        return httpx.get(f"http://127.0.0.1:{port}/healthz", timeout=2).json().get("status") == "ok"
    except (httpx.HTTPError, ValueError, AttributeError):
        return False


def _rank(address: str) -> int | None:
    """Lower is a better guess for the home network. VPN and link-local ranges are skipped: Tailscale uses
    100.64.0.0/10, and Windows gives unconnected adapters 169.254.x.x."""
    try:
        ip = ipaddress.IPv4Address(address)
    except ValueError:
        return None
    if ip.is_loopback or ip.is_link_local or ip in ipaddress.IPv4Network("100.64.0.0/10"):
        return None
    for rank, net in enumerate(("192.168.0.0/16", "10.0.0.0/8", "172.16.0.0/12")):
        if ip in ipaddress.IPv4Network(net):
            return rank
    return 3


def pick_lan_address(candidates: list[str]) -> str:
    ranked = sorted((r, i, a) for i, a in enumerate(candidates) if (r := _rank(a)) is not None)
    return ranked[0][2] if ranked else "127.0.0.1"


def lan_address() -> str:
    """This computer's address on the home network, for the MCP address shown to the user. A guess: a PC
    can have several adapters (VPN, virtual switches), so private home ranges win over the rest."""
    candidates = []
    with contextlib.suppress(OSError):
        candidates += [info[4][0] for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)]
    with contextlib.closing(socket.socket(socket.AF_INET, socket.SOCK_DGRAM)) as sock, contextlib.suppress(OSError):
        sock.connect(("192.0.2.1", 9))  # no packet is sent; this only picks the outgoing interface
        candidates.append(sock.getsockname()[0])
    return pick_lan_address(candidates)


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
