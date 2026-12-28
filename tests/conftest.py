from __future__ import annotations

import copy
import json
import re
from pathlib import Path

import httpx
import pytest

from genshin_archive.config import Settings

FIXTURES = Path(__file__).parent / "fixtures"
PNG = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89"
       b"\x00\x00\x00\rIDATx\x9cc\xf8\x0f\x00\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82")
UID = "100000001"


def load(name: str):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


class FakeUpstream:
    """Stands in for Enka, the API-docs store and Project Amber."""

    def __init__(self):
        self.profile = load("enka_profile.json")
        self.enka_status = 200
        self.go_status = 200
        self.calls: list[str] = []
        self.images = {"UI_AvatarIcon_Hutao"}  # served by "enka"
        self.yatta_images = {"reliquary/UI_RelicIcon_15006_4"}

    def handler(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        self.calls.append(url)
        if "enka.network/api/uid/" in url:
            assert request.headers.get("user-agent", "").startswith("genshin-archive")
            uid = url.rsplit("/", 1)[1]
            if uid != UID:
                return httpx.Response(404)
            if self.enka_status != 200:
                return httpx.Response(self.enka_status)
            return httpx.Response(200, json=self.profile)
        if url.endswith("/store/characters.json"):
            return httpx.Response(200, json=load("characters.json"))
        if url.endswith("/store/pfps.json"):
            return httpx.Response(200, json=load("pfps.json"))
        if url.endswith("/store/loc.json"):
            return httpx.Response(200, json=load("loc.json"))
        m = re.search(r"genshin-optimizer/master/libs/gi/consts/src/(\w+)\.ts$", url)
        if m:
            if self.go_status != 200:
                return httpx.Response(self.go_status)
            return httpx.Response(200, text=(FIXTURES / f"go_{m.group(1)}.ts").read_text(encoding="utf-8"))
        m = re.search(r"gi\.yatta\.moe/api/v2/en/(avatar|weapon)/(\d+(?:-[a-z]+)?)$", url)
        if m:
            for name in (f"yatta_en_{m.group(1)}_{m.group(2)}.json", f"yatta_en_{m.group(1)}_cost_{m.group(2)}.json"):
                if (FIXTURES / name).exists():
                    return httpx.Response(200, json=load(name))
            return httpx.Response(404)
        m = re.search(r"gi\.yatta\.moe/api/v2/en/material/(\d+)$", url)
        if m:
            recipes = load("yatta_material_recipes.json")
            return httpx.Response(200, json={"response": 200, "data": recipes.get(m.group(1), {"recipe": None})})
        m = re.search(r"gi\.yatta\.moe/api/v2/(\w+)/(\w+)$", url)
        if m:
            return httpx.Response(200, json=load(f"yatta_{m.group(1)}_{m.group(2)}.json"))
        m = re.search(r"enka\.network/ui/(\w+)\.png$", url)
        if m and m.group(1) in self.images:
            return httpx.Response(200, content=PNG, headers={"content-type": "image/png"})
        m = re.search(r"gi\.yatta\.moe/assets/UI/([\w/]+)\.png$", url)
        if m and m.group(1) in self.yatta_images:
            return httpx.Response(200, content=PNG, headers={"content-type": "image/png"})
        return httpx.Response(404)

    def avatar(self, avatar_id: str) -> dict:
        return next(a for a in self.profile["avatarInfoList"] if str(a["avatarId"]) == avatar_id)

    def clone(self) -> dict:
        return copy.deepcopy(self.profile)


@pytest.fixture
def upstream() -> FakeUpstream:
    return FakeUpstream()


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(data_dir=tmp_path / "data")


@pytest.fixture
def transport(upstream: FakeUpstream) -> httpx.MockTransport:
    return httpx.MockTransport(upstream.handler)
