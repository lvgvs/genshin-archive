"""Application factory: web UI and MCP server behind one ASGI entry point."""

from __future__ import annotations

import asyncio
import base64
import contextlib
import json
import logging
import secrets
from collections.abc import AsyncIterator
from importlib import resources
from typing import Any
from urllib.parse import urlparse

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles

from .config import Settings, load_settings
from .db import Database
from .images import ImageCache
from .mcp_server import create_mcp
from .meta import MetaStore
from .presenter import Presenter
from .service import Archive
from .tokens import TokenStore, current_grants
from .web import router

log = logging.getLogger("genshin_archive")


async def _send_json(send: Any, status: int, body: dict[str, Any], headers: list[tuple[bytes, bytes]] | None = None):
    payload = json.dumps(body).encode()
    await send({
        "type": "http.response.start",
        "status": status,
        "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(payload)).encode())]
        + (headers or []),
    })
    await send({"type": "http.response.body", "body": payload})


class Dispatcher:
    """Routes /mcp to the MCP app (bearer token from Settings) and everything else to the web app."""

    def __init__(self, web: FastAPI, mcp_app: Any, tokens: TokenStore):
        self.web = web
        self.mcp_app = mcp_app
        self.tokens = tokens
        self.state = web.state  # convenient for tests

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        path = scope.get("path", "")
        if scope["type"] == "http" and (path == "/mcp" or path.startswith("/mcp/")):
            headers = dict(scope.get("headers") or [])
            auth = headers.get(b"authorization", b"").decode("latin-1")
            grants = self.tokens.authenticate(auth[7:].strip()) if auth.startswith("Bearer ") else None
            if grants is None:
                await _send_json(send, 401, {"error": "unauthorized", "hint": "Create a token in Settings > MCP access."},
                                 [(b"www-authenticate", b"Bearer")])
                return
            reset = current_grants.set(grants)
            try:
                await self.mcp_app(scope, receive, send)
            finally:
                current_grants.reset(reset)
            return
        await self.web(scope, receive, send)


def create_app(settings: Settings | None = None, transport: httpx.AsyncBaseTransport | None = None) -> Dispatcher:
    settings = settings or load_settings()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    db = Database(settings.db_path)
    client = httpx.AsyncClient(transport=transport, follow_redirects=True)
    meta = MetaStore(settings)
    archive = Archive(settings, db, meta, client)
    presenter = Presenter(meta)
    images = ImageCache(settings, client)
    tokens = TokenStore(db)
    mcp = create_mcp(archive, presenter)
    mcp_app = mcp.streamable_http_app(streamable_http_path="/mcp", stateless_http=True, json_response=True,
                                      host="0.0.0.0")

    @contextlib.asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        task = asyncio.create_task(_meta_and_icons(meta, images, client, refresh=meta.is_stale()))
        auto = asyncio.create_task(_auto_refresh_loop(archive))
        async with mcp.session_manager.run():
            yield
        auto.cancel()
        if task and not task.done():
            task.cancel()
        await client.aclose()

    web = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    web.state.settings = settings
    web.state.archive = archive
    web.state.presenter = presenter
    web.state.images = images
    web.state.client = client
    web.state.meta = meta
    web.state.tokens = tokens
    web.state.background = set()

    @web.middleware("http")
    async def guard(request: Request, call_next: Any) -> Response:
        if request.url.path != "/healthz" and settings.web_password:
            if not _basic_ok(request.headers.get("authorization"), settings.web_user, settings.web_password):
                return Response("Authentication required", status_code=401,
                                headers={"WWW-Authenticate": 'Basic realm="Genshin Archive"'})
        if request.method == "POST" and not _same_origin(request):
            return Response("Cross-site request blocked", status_code=403)
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers.setdefault("X-Frame-Options", "DENY")
        return response

    web.mount("/static", StaticFiles(directory=str(resources.files("genshin_archive").joinpath("static"))),
              name="static")
    web.include_router(router)
    return Dispatcher(web, mcp_app, tokens)


async def _meta_and_icons(meta: MetaStore, images: ImageCache, client: httpx.AsyncClient, refresh: bool) -> None:
    """Refresh names when stale, then download the icon of every weapon and every artifact set piece, so the
    weapon catalog and the artifacts page work offline."""
    if refresh:
        await meta.refresh(client)
    try:
        await images.prefetch([w["icon"] for w in meta.weapon_catalog("en") if w.get("icon")])
        await images.prefetch(meta.set_icon_names())
    except Exception:  # icons are a convenience; the page loads them on demand anyway
        log.warning("icon prefetch failed", exc_info=True)


async def _auto_refresh_loop(archive: Archive) -> None:
    """Refresh profiles that have auto refresh turned on. Off by default; checked once a minute."""
    while True:
        await asyncio.sleep(60)
        try:
            await archive.run_auto_refresh()
        except Exception:
            log.exception("auto refresh failed")


def _basic_ok(header: str | None, user: str, password: str) -> bool:
    if not header or not header.startswith("Basic "):
        return False
    try:
        given_user, _, given_pass = base64.b64decode(header[6:]).decode("utf-8").partition(":")
    except (ValueError, UnicodeDecodeError):
        return False
    return secrets.compare_digest(given_user, user) & secrets.compare_digest(given_pass, password)


def _same_origin(request: Request) -> bool:
    """Reject form posts coming from another site (simple CSRF guard)."""
    source = request.headers.get("origin") or request.headers.get("referer")
    if not source or source == "null":
        return True
    return urlparse(source).netloc == request.headers.get("host", "")



def get_app() -> Dispatcher:
    """Factory for `uvicorn --factory genshin_archive.app:get_app`."""
    return create_app()
