"""Image cache. Images are fetched on first request and kept on disk."""

from __future__ import annotations

import asyncio
import re
import time
from pathlib import Path

import httpx

from .config import Settings

NAME_RE = re.compile(r"^UI_[A-Za-z0-9_]{1,100}\Z")  # \Z, not $: $ also matches before a trailing newline
MAX_BYTES = 5 * 1024 * 1024
MISS_TTL = 3600


class ImageCache:
    def __init__(self, settings: Settings, client: httpx.AsyncClient):
        self.settings = settings
        self.client = client
        self.dir: Path = settings.image_dir
        self.dir.mkdir(parents=True, exist_ok=True)
        self._misses: dict[str, float] = {}
        self._aliases: dict[str, Path] = {}
        self._locks: dict[str, asyncio.Lock] = {}

    def sources(self, name: str) -> list[str]:
        enka = f"{self.settings.enka_base}/ui/{name}.png"
        yatta = f"{self.settings.yatta_base}/assets/UI"
        urls = [enka]
        if name.startswith("UI_RelicIcon_"):
            urls.append(f"{yatta}/reliquary/{name}.png")
        else:
            urls.append(f"{yatta}/{name}.png")
        return urls

    async def prefetch(self, names: list[str], concurrency: int = 4) -> int:
        """Download images that aren't on disk yet, a few at a time. Returns how many are now cached."""
        todo = [n for n in dict.fromkeys(names) if NAME_RE.match(n) and not (self.dir / f"{n}.png").exists()]
        sem = asyncio.Semaphore(concurrency)

        async def one(name: str) -> bool:
            async with sem:
                return await self.get(name) is not None

        return sum(await asyncio.gather(*(one(n) for n in todo)))

    async def get(self, name: str) -> Path | None:
        if not NAME_RE.match(name):
            return None
        path = self.dir / f"{name}.png"
        if path.exists():
            return path
        if name in self._aliases:
            return self._aliases[name]
        missed = self._misses.get(name)
        if missed and time.time() - missed < MISS_TTL:
            return None
        lock = self._locks.setdefault(name, asyncio.Lock())
        async with lock:
            if path.exists():
                return path
            for url in self.sources(name):
                try:
                    response = await self.client.get(
                        url, headers={"User-Agent": self.settings.user_agent}, timeout=30
                    )
                except httpx.HTTPError:
                    continue
                if (response.status_code == 200 and response.headers.get("content-type", "").startswith("image/")
                        and 0 < len(response.content) <= MAX_BYTES):
                    tmp = path.with_suffix(".tmp")
                    tmp.write_bytes(response.content)
                    tmp.replace(path)
                    return path
            if name.endswith("_Awaken"):
                base = await self.get(name[: -len("_Awaken")])
                if base:
                    self._aliases[name] = base
                    return base
            self._misses[name] = time.time()
            return None
