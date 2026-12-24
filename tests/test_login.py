"""Sign-in page, session cookie and the limit on wrong passwords (1.2.4)."""

from __future__ import annotations

import base64
from dataclasses import replace

from genshin_archive.auth import LoginLimiter, make_session, safe_next, session_ok

from .test_web_mcp import client_for

HTML = {"accept": "text/html"}


def locked_client(settings, transport):
    return client_for(replace(settings, web_password="secret"), transport)


def sign_in(tc, password, user="admin", next="/"):
    return tc.post("/login", data={"username": user, "password": password, "next": next}, follow_redirects=False)


def test_browser_goes_to_sign_in_page_and_back(settings, transport):
    with locked_client(settings, transport) as tc:
        r = tc.get("/settings?x=1", headers=HTML, follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"] == "/login?next=%2Fsettings%3Fx%3D1"
        page = tc.get("/login?next=/settings", headers=HTML)
        assert page.status_code == 200 and 'name="password"' in page.text
        assert 'href="/settings"' not in page.text  # no menu before signing in
        assert tc.get("/static/style.css").status_code == 200
        r = sign_in(tc, "secret", next="/settings")
        assert r.status_code == 303 and r.headers["location"] == "/settings"
        assert "httponly" in r.headers["set-cookie"].lower()
        home = tc.get("/", headers=HTML)
        assert home.status_code == 200 and 'action="/logout"' in home.text
        tc.post("/logout")
        assert tc.get("/", headers=HTML, follow_redirects=False).status_code == 303


def test_countdown_then_lock(settings, transport):
    with locked_client(settings, transport) as tc:
        texts = [sign_in(tc, "nope").text for _ in range(4)]
        assert not any("attempts left" in t for t in texts)  # 9..6 left: no warning yet
        for left in (5, 4, 3, 2):
            r = sign_in(tc, "nope")
            assert r.status_code == 401 and f"{left} attempts left" in r.text
        r = sign_in(tc, "nope")
        assert "1 attempt left" in r.text
        r = sign_in(tc, "nope")
        assert r.status_code == 429 and "try again in 15 min" in r.text
        # Locked: even the right password isn't checked, and Basic is locked too.
        assert sign_in(tc, "secret").status_code == 429
        auth = "Basic " + base64.b64encode(b"admin:secret").decode()
        assert tc.get("/", headers={"authorization": auth}).status_code == 429
        assert tc.get("/healthz").status_code == 200


def test_countdown_in_turkish(settings, transport):
    with locked_client(settings, transport) as tc:
        tc.cookies.set("lang", "tr")
        for _ in range(6):
            r = sign_in(tc, "nope")
        assert "Kilitlenmeden önce 4 deneme hakkın kaldı" in r.text


def test_right_password_resets_the_count(settings, transport):
    with locked_client(settings, transport) as tc:
        for _ in range(8):
            sign_in(tc, "nope")
        assert sign_in(tc, "secret").status_code == 303
        tc.cookies.clear()
        assert "attempts left" not in sign_in(tc, "nope").text


def test_session_cookie_rules():
    cookie = make_session("admin", "secret", now=1000)
    assert session_ok(cookie, "admin", "secret", now=2000)
    assert not session_ok(cookie, "admin", "changed", now=2000)  # new password signs everyone out
    assert not session_ok(cookie, "admin", "secret", now=10**12)  # expired
    assert not session_ok(cookie.replace(".", ".0"), "admin", "secret", now=2000)
    assert not session_ok("garbage", "admin", "secret")


def test_limiter_window_and_lock():
    now = [0.0]
    limiter = LoginLimiter(max_failures=3, window=60, lock=120, clock=lambda: now[0])
    assert limiter.fail("a") == 2
    now[0] = 61
    assert limiter.fail("a") == 2  # the first one fell out of the window
    assert limiter.fail("a") == 1 and limiter.fail("a") == 0
    assert limiter.locked_for("a") == 120 and limiter.locked_for("b") == 0
    now[0] = 61 + 121
    assert limiter.locked_for("a") == 0 and limiter.fail("a") == 2


def test_next_stays_on_site():
    assert safe_next("/p/1?x=2") == "/p/1?x=2"
    for bad in ("https://evil.example", "//evil.example", "/\\evil", None, ""):
        assert safe_next(bad) == "/"


def test_no_password_no_sign_in(settings, transport):
    with client_for(settings, transport) as tc:
        assert tc.get("/login", follow_redirects=False).headers["location"] == "/"
        assert 'action="/logout"' not in tc.get("/").text
