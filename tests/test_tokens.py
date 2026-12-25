"""MCP tokens: each token sees only its profiles, end to end over Streamable HTTP."""

from __future__ import annotations

import json

import httpx
from fastapi.testclient import TestClient

from genshin_archive.app import create_app

from .conftest import UID

UID2 = "200000002"
INIT = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}}


def two_profile_transport(upstream, nickname: str = "Second") -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url).endswith(f"/api/uid/{UID2}"):
            body = upstream.clone()
            body["avatarInfoList"] = body["avatarInfoList"][:1]
            body["playerInfo"]["nickname"] = nickname
            body["playerInfo"]["level"] = 45
            return httpx.Response(200, json=body)
        return upstream.handler(request)
    return httpx.MockTransport(handler)


def call(tc: TestClient, token: str, tool: str, args: dict | None = None) -> dict:
    headers = {"authorization": f"Bearer {token}", "accept": "application/json, text/event-stream"}
    r = tc.post("/mcp", headers=headers, json={"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                                               "params": {"name": tool, "arguments": args or {}}})
    assert r.status_code == 200, r.text
    result = r.json()["result"]
    text = result["content"][0]["text"]
    return {"error": text} if result.get("isError") else json.loads(text)


def setup(settings, upstream, nickname: str = "Second"):
    app = create_app(settings, two_profile_transport(upstream, nickname))
    tc = TestClient(app, base_url="http://archive.local")
    tc.__enter__()
    for uid in (UID, UID2):
        tc.post("/profiles", data={"uid": uid})
    archive = app.state.archive
    ids = {uid: archive.get_profile(uid)["id"] for uid in (UID, UID2)}
    return app, tc, ids


def test_token_sees_only_granted_profiles(settings, upstream):
    app, tc, ids = setup(settings, upstream)
    tokens = app.state.tokens
    both = tokens.create("both", set(ids.values()))
    second = tokens.create("second only", {ids[UID2]})
    empty = tokens.create("nothing", set())

    listing = call(tc, both, "list_profiles")
    assert listing["profile_required"] is True
    assert {p["nickname"] for p in listing["profiles"]} >= {"Second"} and len(listing["profiles"]) == 2
    need = call(tc, both, "list_characters")
    assert "profile_required" in need["error"] and UID2 in need["error"] and "Second" in need["error"]
    by_name = call(tc, both, "list_characters", {"profile": "second"})
    assert by_name["profile"] == {"uid": UID2, "nickname": "Second"} and len(by_name["characters"]) == 1

    single = call(tc, second, "list_profiles")
    assert single["profile_required"] is False and [p["uid"] for p in single["profiles"]] == [UID2]
    chars = call(tc, second, "list_characters")  # one profile: no need to name it
    assert len(chars["characters"]) == 1 and chars["profile"] == {"uid": UID2, "nickname": "Second"}
    assert call(tc, second, "get_build", {"character": chars["characters"][0]["character"]})["profile"]["uid"] == UID2
    hidden = call(tc, second, "get_build", {"character": "Hu Tao", "profile": UID})
    assert "profile_not_found" in hidden["error"] and UID not in hidden["error"].split("use:")[1]
    tags = call(tc, second, "list_tags", {"profile": UID})
    assert "profile_not_found" in tags["error"]

    assert call(tc, empty, "list_profiles")["profiles"] == []
    assert "no_profiles" in call(tc, empty, "list_characters")["error"]
    tc.__exit__(None, None, None)


def test_token_lifecycle(settings, upstream):
    app, tc, ids = setup(settings, upstream)
    tokens = app.state.tokens
    secret = tokens.create("laptop", {ids[UID]})
    token_id = tokens.list()[0]["id"]
    assert tokens.list()[0]["token_hash"] != secret and secret not in json.dumps(tokens.list(), default=str)
    headers = {"authorization": f"Bearer {secret}", "accept": "application/json, text/event-stream"}
    assert tc.post("/mcp", headers=headers, json=INIT).status_code == 200
    assert tokens.list()[0]["last_used_at"]

    tokens.update(token_id, "laptop", {ids[UID2]})
    assert [p["uid"] for p in call(tc, secret, "list_profiles")["profiles"]] == [UID2]

    new = tokens.rotate(token_id)
    assert tc.post("/mcp", headers=headers, json=INIT).status_code == 401
    assert [p["uid"] for p in call(tc, new, "list_profiles")["profiles"]] == [UID2]  # grants kept

    tc.post(f"/p/{UID2}/delete")
    assert tokens.list()[0]["profiles"] == set()
    tokens.delete(token_id)
    assert tc.post("/mcp", headers={**headers, "authorization": f"Bearer {new}"}, json=INIT).status_code == 401
    tc.__exit__(None, None, None)


def test_token_ui(settings, upstream):
    app, tc, ids = setup(settings, upstream)
    page = tc.post("/settings/tokens", data={"name": "Claude", "profile": [str(ids[UID])]})
    assert page.status_code == 200 and page.headers["cache-control"] == "no-store"
    secret = page.text.split('<code class="secret" id="new-secret">')[1].split("<")[0]
    assert secret.startswith("ga_")
    assert 'id="copy-secret"' in page.text and "Copy token" in page.text
    assert secret not in tc.get("/settings").text  # shown once
    token = app.state.tokens.list()[0]
    assert token["name"] == "Claude" and token["profiles"] == {ids[UID]}

    r = tc.post(f"/settings/tokens/{token['id']}", data={"name": "Claude", "profile": [str(ids[UID]), str(ids[UID2])]},
                follow_redirects=False)
    assert "ok=token_saved" in r.headers["location"]
    assert app.state.tokens.list()[0]["profiles"] == set(ids.values())
    rotated = tc.post(f"/settings/tokens/{token['id']}/rotate")
    assert '<code class="secret" id="new-secret">ga_' in rotated.text and secret not in rotated.text
    bad = tc.post("/settings/tokens", data={"name": " "}, follow_redirects=False)
    assert "err=token_name_invalid" in bad.headers["location"]
    tc.post(f"/settings/tokens/{token['id']}/delete")
    assert app.state.tokens.list() == []
    tc.cookies.set("lang", "tr")
    assert "Henüz token yok" in tc.get("/settings").text
    tc.__exit__(None, None, None)


def test_same_name_profiles(settings, upstream):
    first_name = upstream.profile["playerInfo"]["nickname"]
    app, tc, ids = setup(settings, upstream, nickname=first_name)
    token = app.state.tokens.create("both", set(ids.values()))
    clash = call(tc, token, "list_characters", {"profile": first_name.upper()})
    assert "profile_ambiguous" in clash["error"] and "Use the UID" in clash["error"]
    assert UID in clash["error"] and UID2 in clash["error"]
    assert "AR 45" in clash["error"] and "1 character)" in clash["error"] and "3 characters" in clash["error"]
    need = call(tc, token, "list_characters")
    assert "profile_required" in need["error"] and "AR 45" in need["error"]
    assert call(tc, token, "list_characters", {"profile": UID2})["profile"]["uid"] == UID2
    tc.__exit__(None, None, None)
