from __future__ import annotations

import asyncio
import base64
import json
from dataclasses import replace

from fastapi.testclient import TestClient
from mcp import Client

from genshin_archive.app import create_app
from genshin_archive.mcp_server import create_mcp
from genshin_archive.tokens import current_grants

from .conftest import UID


def client_for(settings, transport) -> TestClient:
    return TestClient(create_app(settings, transport), base_url="http://archive.local")


def add_profile(tc: TestClient) -> None:
    r = tc.post("/profiles", data={"uid": UID}, follow_redirects=False)
    assert r.status_code == 303
    assert "ok=refreshed" in r.headers["location"]


def test_pages_render(settings, transport):
    with client_for(settings, transport) as tc:
        assert tc.get("/healthz").json()["status"] == "ok"
        assert "Genshin Archive" in tc.get("/").text
        add_profile(tc)
        page = tc.get(f"/p/{UID}")
        assert page.status_code == 200 and "Hu Tao" in page.text and "Raiden Shogun" in page.text
        char = tc.get(f"/p/{UID}/c/10000046")
        assert char.status_code == 200 and "Staff of Homa" in char.text and "Crimson Witch of Flames" in char.text
        assert tc.get(f"/p/{UID}/c/10000046?snapshot=1").status_code == 200
        assert tc.get(f"/p/{UID}/tags").status_code == 200
        assert tc.get("/settings").status_code == 200
        assert tc.get(f"/p/{UID}/c/nope").status_code == 404
        assert tc.get("/p/123456789").status_code == 404
        good = tc.get(f"/p/{UID}/export/good.json")
        assert good.json()["format"] == "GOOD"
        api = tc.get(f"/api/profiles/{UID}/characters").json()
        assert len(api) == 3 and all("shield_strength" in b["stats"] and "base_atk" in b["stats"] for b in api)
        exported = tc.get(f"/p/{UID}/export/builds.json")
        assert exported.json() == api and "attachment" in exported.headers["content-disposition"]
        assert "All Stats" in char.text and "Shield Strength" in char.text and "Pyro RES" in char.text


def test_turkish_interface(settings, transport):
    with client_for(settings, transport) as tc:
        add_profile(tc)
        tc.cookies.set("lang", "tr")
        page = tc.get(f"/p/{UID}/c/10000046")
        assert "Yetenekler" in page.text and "Kritik Oranı" in page.text
        assert "İstatistikler" in page.text and "Tüm İstatistikler" in page.text and "Kalkan Gücü" in page.text
        for target in ("//evil.example", "/\\evil.example", "https://evil.example"):
            r = tc.get("/lang/en", params={"next": target}, follow_redirects=False)
            assert r.headers["location"] == "/"
        assert tc.get("/lang/en", params={"next": "/settings"}, follow_redirects=False).headers["location"] == "/settings"


def test_accept_language(settings, transport):
    with client_for(settings, transport) as tc:
        assert "Profiller" in tc.get("/", headers={"accept-language": "tr-TR,tr;q=0.9"}).text


def test_tag_flow_in_ui(settings, transport):
    with client_for(settings, transport) as tc:
        add_profile(tc)
        tc.post(f"/p/{UID}/tags", data={"name": "Abyss", "color": "#112233", "description": ""})
        tags_page = tc.get(f"/p/{UID}/tags").text
        assert "Abyss" in tags_page
        tc.post(f"/p/{UID}/c/10000046/tags", data={"tag": "1"})
        assert "Abyss" in tc.get(f"/p/{UID}?tag=1").text
        tc.post(f"/p/{UID}/c/10000046/note", data={"text": "farm more crit"})
        assert "farm more crit" in tc.get(f"/p/{UID}/c/10000046").text
        bad = tc.post(f"/p/{UID}/tags", data={"name": "x", "color": "red"}, follow_redirects=False)
        assert "err=tag_color_invalid" in bad.headers["location"]


def test_cross_site_post_blocked(settings, transport):
    with client_for(settings, transport) as tc:
        r = tc.post("/profiles", data={"uid": UID}, headers={"origin": "http://evil.example"})
        assert r.status_code == 403
        ok = tc.post("/profiles", data={"uid": UID}, headers={"origin": "http://archive.local"}, follow_redirects=False)
        assert ok.status_code == 303


def test_web_password(settings, transport):
    """Scripts can still send the login as HTTP Basic; browsers get the sign-in page (tests/test_login.py)."""
    locked = replace(settings, web_password="secret")
    with client_for(locked, transport) as tc:
        assert tc.get("/").status_code == 401
        assert tc.get("/healthz").status_code == 200
        auth = "Basic " + base64.b64encode(b"admin:secret").decode()
        assert tc.get("/", headers={"authorization": auth}).status_code == 200
        wrong = "Basic " + base64.b64encode(b"admin:nope").decode()
        r = tc.get("/", headers={"authorization": wrong})
        assert r.status_code == 401 and "9 attempts left" in r.text
        assert "www-authenticate" not in r.headers  # no browser login popup any more


def test_images_cached_and_validated(settings, transport, upstream):
    with client_for(settings, transport) as tc:
        assert tc.get("/img/UI_AvatarIcon_Hutao.png").status_code == 200
        calls = len(upstream.calls)
        assert tc.get("/img/UI_AvatarIcon_Hutao.png").status_code == 200
        assert len(upstream.calls) == calls  # served from disk
        assert tc.get("/img/UI_RelicIcon_15006_4.png").status_code == 200  # yatta reliquary fallback
        assert tc.get("/img/UI_Missing.png").status_code == 404
        assert tc.get("/img/..%2Fsecret.png").status_code == 404


def test_mcp_auth(settings, transport):
    with client_for(settings, transport) as tc:
        assert tc.post("/mcp", json={}).status_code == 401  # no tokens yet: closed
        assert tc.post("/mcp", json={}, headers={"authorization": "Bearer ga_wrong"}).status_code == 401
        assert "Settings" in tc.post("/mcp", json={}).json()["hint"]


def test_mcp_tools_in_process(settings, transport):
    app = create_app(settings, transport)
    with TestClient(app, base_url="http://archive.local") as tc:
        add_profile(tc)
        archive = app.state.archive
        archive.create_tag(archive.get_profile(UID)["id"], "Main team")
        mcp = create_mcp(archive, app.state.presenter)
        current_grants.set(frozenset({archive.get_profile(UID)["id"]}))

        async def scenario():
            async with Client(mcp) as c:
                names = {t.name for t in (await c.list_tools()).tools}
                assert names == {"list_profiles", "list_characters", "get_build", "get_build_history", "list_tags",
                                 "refresh_profile", "tag_character", "untag_character", "export_good", "list_weapons",
                                 "list_artifacts", "create_tag", "update_tag", "delete_tag", "list_inventory",
                                 "upgrade_cost"}
                arts = json.loads((await c.call_tool("list_artifacts", {"slot": "flower"})).content[0].text)
                assert arts["total"] >= 1 and all(a["slot"] == "flower" and a["worn_by"] for a in arts["artifacts"])
                assert any(a.get("upgrades") for a in arts["artifacts"])
                build = json.loads((await c.call_tool("get_build", {"character": "hu tao"})).content[0].text)
                assert build["character"] == "Hu Tao" and build["weapon"]["name"] == "Staff of Homa"
                assert build["stats"]["cr"] > 50 and build["snapshot"]["source"] == "enka"
                assert {"base_hp", "hp_percent", "em", "shield_strength", "pyro_res", "hydro_dmg"} <= set(build["stats"])
                res = await c.call_tool("tag_character", {"characters": ["Hu Tao"], "tag": "main team"})
                assert json.loads(res.content[0].text) == {"changed": ["Hu Tao"], "unchanged": []}
                again = await c.call_tool("tag_character", {"characters": ["hu tao", "Hu Tao"], "tag": "main team"})
                assert json.loads(again.content[0].text) == {"changed": [], "unchanged": ["hu tao"]}
                missing = await c.call_tool("tag_character", {"characters": ["Hu Tao"], "tag": "nope"})
                assert missing.is_error and "tag_not_found" in missing.content[0].text
                unknown = await c.call_tool("untag_character", {"characters": ["Hu Tao", "Nobody"], "tag": "main team"})
                assert unknown.is_error and "Nobody" in unknown.content[0].text
                tags = json.loads((await c.call_tool("list_tags", {})).content[0].text)
                assert tags["tags"][0]["characters"] == ["Hu Tao"]  # the failed call changed nothing

                async def call(tool, args):
                    res = await c.call_tool(tool, args)
                    return res, (None if res.is_error else json.loads(res.content[0].text))

                _, made = await call("create_tag", {"name": "Abyss", "description": "Floor 12"})
                assert made == {"name": "Abyss", "description": "Floor 12", "color": made["color"], "characters": []}
                bad, _ = await call("create_tag", {"name": "abyss"})
                assert bad.is_error and "tag_exists" in bad.content[0].text
                bad, _ = await call("create_tag", {"name": "Other", "color": "red"})
                assert bad.is_error and "#rrggbb" in bad.content[0].text
                _, edited = await call("update_tag", {"tag": "abyss", "name": "Spiral Abyss", "color": "#112233"})
                assert edited["name"] == "Spiral Abyss" and edited["color"] == "#112233"
                assert edited["description"] == "Floor 12"  # untouched fields stay
                _, cleared = await call("update_tag", {"tag": "Spiral Abyss", "description": ""})
                assert cleared["description"] == "" and cleared["name"] == "Spiral Abyss"
                await call("tag_character", {"characters": ["Hu Tao"], "tag": "Spiral Abyss"})
                _, gone = await call("delete_tag", {"tag": "spiral abyss"})
                assert gone["deleted"]["name"] == "Spiral Abyss" and gone["deleted"]["characters"] == ["Hu Tao"]
                tags = json.loads((await c.call_tool("list_tags", {})).content[0].text)
                assert [t["name"] for t in tags["tags"]] == ["Main team"]
                _, removed = await call("untag_character", {"characters": ["Hu Tao"], "tag": "main team"})
                assert removed == {"changed": ["Hu Tao"], "unchanged": []}
                hist = json.loads((await c.call_tool("get_build_history", {"character": "10000046"})).content[0].text)
                assert hist["snapshots"][0]["changes"] == "first snapshot"

        asyncio.run(scenario())
        audit = archive.audit(archive.get_profile(UID)["id"])
        assert audit[0]["source"] == "mcp" and audit[0]["action"] == "remove"


def test_mcp_over_http(settings, transport):
    """Full Streamable HTTP round trip through the bearer-token dispatcher."""
    app = create_app(settings, transport)
    with TestClient(app, base_url="http://archive.local") as tc:
        add_profile(tc)
        token = app.state.tokens.create("test", {app.state.archive.get_profile(UID)["id"]})
        init = tc.post(
            "/mcp",
            headers={"authorization": f"Bearer {token}", "accept": "application/json, text/event-stream"},
            json={"jsonrpc": "2.0", "id": 1, "method": "initialize",
                  "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                             "clientInfo": {"name": "t", "version": "1"}}},
        )
        assert init.status_code == 200, init.text
        assert "genshin-archive" in init.text



def test_tag_history_page_shows_every_change_with_undo(settings, transport):
    import re

    with client_for(settings, transport) as tc:
        add_profile(tc)
        tc.post(f"/p/{UID}/tags", data={"name": "Main", "color": "#ff0000", "description": ""})
        archive = tc.app.state.archive
        pid = archive.get_profile(UID)["id"]
        tag = archive.find_tag(pid, "Main")["id"]
        tc.post(f"/p/{UID}/tags/{tag}", data={"name": "Main team", "color": "#00ff00", "description": "Abyss"})
        tc.post(f"/p/{UID}/c/10000046/tags", data={"tag": str(tag)})
        tc.post(f"/p/{UID}/tags/{tag}/delete")
        tc.cookies.set("lang", "en")
        page = tc.get(f"/p/{UID}/tags").text
        for text in ("Created Main", "Main team: renamed from Main, colour changed, description changed",
                     "Hu Tao: added Main team", "Deleted Main team (1 characters)"):
            assert text in page, text
        assert page.count("/undo") == 4
        delete_row = archive.audit(pid)[0]["id"]
        r = tc.post(f"/p/{UID}/audit/{delete_row}/undo", follow_redirects=False)
        assert "ok=undone" in r.headers["location"]
        back = archive.find_tag(pid, "Main team")
        assert back and [c["char_key"] for c in archive.list_characters(pid, back["id"])] == ["10000046"]
        tc.cookies.set("lang", "tr")
        tr = tc.get(f"/p/{UID}/tags").text
        assert "Main team silindi (1 karakter)" in tr and "Main oluşturuldu" in tr
        assert "Main team geri getirildi" in tr
        assert re.search(r"geri alındı", tr)


def test_instructions_keep_character_groups_in_tags():
    from genshin_archive.mcp_server import INSTRUCTIONS
    text = " ".join(INSTRUCTIONS.split())
    assert "Tags are the user's groups of characters" in text
    assert "change tags only after the user agrees" in text
    assert "Never create a tag without a description" in text
