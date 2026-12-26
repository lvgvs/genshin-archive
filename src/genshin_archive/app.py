"""Application factory: web UI and MCP server behind one ASGI entry point."""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from collections.abc import AsyncIterator
from importlib import resources
from typing import Any
from urllib.parse import urlencode, urlparse

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import PlainTextResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles

from .auth import COOKIE, LoginLimiter, basic_credentials, credentials_ok, minutes, session_ok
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


def _loopback(scope: dict[str, Any]) -> bool:
    client = scope.get("client")
    host = client[0] if client else ""
    return host in ("127.0.0.1", "::1", "localhost") or host.startswith("127.") or host == "::ffff:127.0.0.1"


LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}


def _local_host(scope: dict[str, Any]) -> bool:
    """True when the Host header names this machine. Blocks DNS rebinding, where another site's name resolves
    to 127.0.0.1 and its page talks to the app as if it were local."""
    headers = dict(scope.get("headers") or [])
    host = headers.get(b"host", b"").decode("latin-1").strip().lower()
    if host.startswith("["):
        host = host[1:host.find("]")] if "]" in host else host
    elif host.count(":") == 1:
        host = host.rsplit(":", 1)[0]
    return host in LOCAL_HOSTS


class Dispatcher:
    """Routes /mcp to the MCP app (bearer token from Settings) and everything else to the web app."""

    def __init__(self, web: FastAPI, mcp_app: Any, tokens: TokenStore):
        self.web = web
        self.mcp_app = mcp_app
        self.tokens = tokens
        self.state = web.state  # convenient for tests

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        path = scope.get("path", "")
        is_mcp = path == "/mcp" or path.startswith("/mcp/")
        if scope["type"] in ("http", "websocket") and not is_mcp and self.state.settings.web_local_only \
                and not (_loopback(scope) and _local_host(scope)):
            if scope["type"] == "http":
                await _send_json(send, 403, {"error": "local_only",
                                             "hint": "The desktop app answers only /mcp from other computers."})
            return
        if scope["type"] == "http" and is_mcp:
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
    limiter = LoginLimiter()
    web.state.login_limiter = limiter

    @web.middleware("http")
    async def guard(request: Request, call_next: Any) -> Response:
        if settings.web_password and not _public(request.url.path):
            denied = _login_required(request, settings, limiter)
            if denied:
                return denied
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


PUBLIC = ("/healthz", "/login", "/favicon.ico")


def _public(path: str) -> bool:
    """Pages reachable without signing in: the sign-in page itself, its styles and the language switch."""
    return path in PUBLIC or path.startswith(("/static/", "/lang/"))


def _login_required(request: Request, settings: Settings, limiter: LoginLimiter) -> Response | None:
    """None when the request is signed in (session cookie or a correct Basic header), else the response."""
    user, password = settings.web_user, settings.web_password or ""
    if session_ok(request.cookies.get(COOKIE), user, password):
        return None
    given = basic_credentials(request.headers.get("authorization"))
    if given is None:
        if "text/html" in request.headers.get("accept", ""):
            target = request.url.path + (f"?{request.url.query}" if request.url.query else "")
            return RedirectResponse("/login?" + urlencode({"next": target if request.method == "GET" else "/"}),
                                    status_code=303)
        return PlainTextResponse("Sign in first, or send the WEB_USER/WEB_PASSWORD login as HTTP Basic.",
                                 status_code=401)
    ip = request.client.host if request.client else ""
    wait = limiter.locked_for(ip)
    if wait:
        return PlainTextResponse(f"Too many wrong attempts. Try again in {minutes(wait)} min.", status_code=429,
                                 headers={"Retry-After": str(wait)})
    if credentials_ok(user, password, *given):
        limiter.success(ip)
        return None
    left = limiter.fail(ip)
    if not left:
        return PlainTextResponse(f"Too many wrong attempts. Try again in {minutes(limiter.lock)} min.",
                                 status_code=429, headers={"Retry-After": str(limiter.lock)})
    return PlainTextResponse(f"Wrong username or password. {left} attempts left before a {minutes(limiter.lock)} "
                             "min lock.", status_code=401)


def _same_origin(request: Request) -> bool:
    """Reject form posts coming from another site (simple CSRF guard). Browsers send `Origin: null` from
    sandboxed frames and data: pages, so that counts as another site. A request with neither header comes from
    a script, not a browser form."""
    if request.headers.get("sec-fetch-site") == "cross-site":
        return False
    origin = request.headers.get("origin")
    if origin == "null":
        return False
    source = origin or request.headers.get("referer")
    if not source:
        return True
    return urlparse(source).netloc == request.headers.get("host", "")



def get_app() -> Dispatcher:
    """Factory for `uvicorn --factory genshin_archive.app:get_app`."""
    return create_app()
