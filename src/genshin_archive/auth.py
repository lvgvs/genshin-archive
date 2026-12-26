"""Web login: a sign-in page with a session cookie, and a limit on wrong passwords per IP address.

Only used when WEB_PASSWORD is set. HTTP Basic (curl -u) still works for scripts and counts against the
same limit. MCP has its own random tokens and doesn't go through here.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import math
import secrets
import time
from collections import deque

MAX_FAILURES = 10        # wrong attempts allowed per IP address within WINDOW
WINDOW = 15 * 60         # seconds
LOCK = 15 * 60           # seconds the address stays locked after MAX_FAILURES
WARN_AT = 5              # show "N attempts left" from this many down to 1
SESSION_DAYS = 30
COOKIE = "ga_session"


class LoginLimiter:
    """Wrong attempts per IP address, kept in memory (a restart clears them)."""

    def __init__(self, max_failures: int = MAX_FAILURES, window: int = WINDOW, lock: int = LOCK,
                 clock=time.monotonic):
        self.max_failures, self.window, self.lock = max_failures, window, lock
        self.clock = clock
        self.failures: dict[str, deque[float]] = {}
        self.locked_until: dict[str, float] = {}

    def locked_for(self, ip: str) -> int:
        """Seconds this address must still wait, 0 when it may try."""
        until = self.locked_until.get(ip)
        if until is None:
            return 0
        left = until - self.clock()
        if left <= 0:
            self.locked_until.pop(ip, None)
            return 0
        return math.ceil(left)

    def fail(self, ip: str) -> int:
        """Record a wrong attempt. Returns the attempts left before the lock (0 = now locked)."""
        now = self.clock()
        tries = self.failures.setdefault(ip, deque())
        while tries and now - tries[0] > self.window:
            tries.popleft()
        tries.append(now)
        left = self.max_failures - len(tries)
        if left <= 0:
            self.locked_until[ip] = now + self.lock
            self.failures.pop(ip, None)
            return 0
        if len(self.failures) > 10_000:  # don't let a scan of many addresses grow this forever
            self._prune(now)
        return left

    def success(self, ip: str) -> None:
        self.failures.pop(ip, None)

    def _prune(self, now: float) -> None:
        for ip in [ip for ip, tries in self.failures.items() if not tries or now - tries[-1] > self.window]:
            del self.failures[ip]
        for ip in [ip for ip, until in self.locked_until.items() if until <= now]:
            del self.locked_until[ip]


def minutes(seconds: int) -> int:
    return max(1, math.ceil(seconds / 60))


def credentials_ok(user: str, password: str, given_user: str, given_pass: str) -> bool:
    return secrets.compare_digest(given_user.encode(), user.encode()) & \
        secrets.compare_digest(given_pass.encode(), password.encode())


def basic_credentials(header: str | None) -> tuple[str, str] | None:
    """User and password from an `Authorization: Basic` header, or None."""
    if not header or not header.startswith("Basic "):
        return None
    try:
        user, _, password = base64.b64decode(header[6:]).decode("utf-8").partition(":")
    except (ValueError, UnicodeDecodeError):
        return ("", "")  # present but unreadable: counts as a wrong attempt
    return user, password


def _key(user: str, password: str) -> bytes:
    # Derived from the login itself: changing WEB_USER or WEB_PASSWORD signs everyone out.
    return hashlib.sha256(f"genshin-archive-session\0{user}\0{password}".encode()).digest()


def make_session(user: str, password: str, now: float | None = None) -> str:
    expires = int((now or time.time()) + SESSION_DAYS * 86400)
    sig = hmac.new(_key(user, password), str(expires).encode(), hashlib.sha256).hexdigest()
    return f"{expires}.{sig}"


def session_ok(cookie: str | None, user: str, password: str, now: float | None = None) -> bool:
    if not cookie or "." not in cookie:
        return False
    expires, _, sig = cookie.partition(".")
    if not (expires.isascii() and expires.isdigit()) or int(expires) < (now or time.time()):
        return False
    good = hmac.new(_key(user, password), expires.encode(), hashlib.sha256).hexdigest()
    return secrets.compare_digest(sig, good)


def safe_next(target: str | None) -> str:
    """Only paths on this site, so the login page can't send someone elsewhere."""
    if target and target.startswith("/") and not target.startswith(("//", "/\\")) and "\\" not in target:
        return target
    return "/"
