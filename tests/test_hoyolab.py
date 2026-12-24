"""HoYoLAB import: cookie parsing and the connection test, with genshin.py replaced by fakes."""

import json

import pytest
from fastapi.testclient import TestClient

from genshin_archive import hoyolab
from genshin_archive.app import create_app
from genshin_archive.hoyolab import HoyolabError, parse_cookie

HEADER = "mi18nLang=en-us; ltuid_v2=123456; ltoken_v2=v2_abc==; ltmid_v2=mid; _ga=x"


def test_parse_cookie_formats():
    assert parse_cookie(HEADER) == {"ltuid_v2": "123456", "ltoken_v2": "v2_abc==", "ltmid_v2": "mid"}
    assert parse_cookie("Cookie: " + HEADER)["ltoken_v2"] == "v2_abc=="
    table = "ltoken_v2\tv2_abc==\t.hoyolab.com\t/\nltuid_v2\t123456\t.hoyolab.com\t/"
    assert parse_cookie(table) == {"ltoken_v2": "v2_abc==", "ltuid_v2": "123456"}
    for bad in ("", "ltuid_v2=1", "ltoken_v2=x", "ltuid_v2=abc; ltoken_v2=x"):
        with pytest.raises(HoyolabError) as e:
            parse_cookie(bad)
        assert e.value.code == "cookie_missing"


@pytest.fixture
def fake(monkeypatch):
    calls = {}

    async def accounts(cookies):
        calls["cookies"] = cookies
        return [{"uid": "700000001", "nickname": "Lumine", "level": 58, "server": "Europe"}]

    async def characters(cookies, uid):
        if uid == "700000009":
            raise HoyolabError("verification")
        return {"list": [{"base": {"id": 10000046}}, {"base": {"id": 10000052}}]}

    monkeypatch.setattr(hoyolab, "accounts", accounts)
    monkeypatch.setattr(hoyolab, "characters", characters)
    return calls


def test_connection_test_and_diagnostic(settings, transport, fake):
    app = create_app(settings, transport)
    with TestClient(app, base_url="http://archive.local") as tc:
        assert "Import from HoYoLAB" in tc.get("/settings").text
        page = tc.get("/hoyolab")
        assert page.headers["cache-control"] == "no-store" and "Test connection" in page.text
        r = tc.post("/hoyolab", data={"cookie": HEADER})
        assert "Lumine" in r.text and "2 characters" in r.text and r.headers["cache-control"] == "no-store"
        assert fake["cookies"]["ltoken_v2"] == "v2_abc=="
        assert "weren" in tc.post("/hoyolab", data={"cookie": "nothing"}).text
        d = tc.post("/hoyolab/diagnostic", data={"cookie": HEADER, "uid": "700000001"})
        assert d.headers["content-disposition"] == 'attachment; filename="hoyolab-700000001.json"'
        body = json.loads(d.text)
        assert body["uid"] == "700000001" and len(body["data"]["list"]) == 2 and "v2_abc" not in d.text
        assert "captcha" in tc.post("/hoyolab/diagnostic", data={"cookie": HEADER, "uid": "700000009"}).text
        # Nothing was written.
        assert app.state.archive.list_profiles() == []
        tc.cookies.set("lang", "tr")
        assert "Bağlantıyı dene" in tc.get("/hoyolab").text
