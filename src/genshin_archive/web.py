"""Web UI routes (server-rendered, plain forms, no JavaScript framework)."""

from __future__ import annotations

import json
from datetime import datetime
from importlib import resources
from typing import Any
from urllib.parse import urlencode

from fastapi import APIRouter, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from starlette.background import BackgroundTask

from . import __version__
from .backup import MAX_UPLOAD, BackupError, archive_counts, create_backup, reset_archive, restore_backup, tmp_dir
from .good import export_good
from .i18n import LANGS, pick_lang, translate
from .presenter import Presenter
from .service import Archive, ArchiveError
from .tokens import TokenError

templates = Jinja2Templates(directory=str(resources.files("genshin_archive").joinpath("templates")))
router = APIRouter()

SORTS = ("name", "element", "level", "constellation", "cv", "recent")
ELEMENT_ORDER = ["pyro", "hydro", "anemo", "electro", "dendro", "cryo", "geo", None]


def local_time(value: str | None) -> str:
    if not value:
        return "-"
    return datetime.fromisoformat(value).astimezone().strftime("%Y-%m-%d %H:%M")


def local_date(value: str | None) -> str:
    if not value:
        return "-"
    return datetime.fromisoformat(value).astimezone().strftime("%Y-%m-%d")


templates.env.filters["localtime"] = local_time
templates.env.filters["localdate"] = local_date


def archive_of(request: Request) -> Archive:
    return request.app.state.archive


def presenter_of(request: Request) -> Presenter:
    return request.app.state.presenter


def lang_of(request: Request) -> str:
    return pick_lang(request.cookies.get("lang"), request.headers.get("accept-language"))


def render(request: Request, name: str, **ctx: Any) -> HTMLResponse:
    lang = lang_of(request)

    def t(key: str, **kw: Any) -> str:
        return translate(lang, key, **kw)

    ctx.update(
        request=request,
        lang=lang,
        langs=LANGS,
        t=t,
        version=__version__,
        current_url=str(request.url.path) + (f"?{request.url.query}" if request.url.query else ""),
        flash=flash_message(request, t),
    )
    return templates.TemplateResponse(request, name, ctx)


def flash_message(request: Request, t: Any) -> dict[str, str] | None:
    q = request.query_params
    if q.get("err"):
        return {"kind": "error", "text": t(f"err.{q['err']}", wait=q.get("wait", ""))}
    if q.get("ok"):
        return {"kind": "ok", "text": t(f"ok.{q['ok']}", new=q.get("new", "0"), same=q.get("same", "0"))}
    return None


def redirect(path: str, **params: Any) -> RedirectResponse:
    query = urlencode({k: v for k, v in params.items() if v is not None})
    return RedirectResponse(path + (f"?{query}" if query else ""), status_code=303)


def profile_or_404(request: Request, uid: str) -> dict[str, Any]:
    profile = archive_of(request).get_profile(uid)
    if not profile:
        raise HTTPException(404)
    return profile


def refresh_redirect(uid: str, result: dict[str, Any]) -> RedirectResponse:
    path = f"/p/{uid}"
    if result["status"] == "cooldown":
        return redirect(path, err="cooldown", wait=result["retry_after"])
    if result["status"] == "error":
        return redirect(path, err=result["error"])
    if result.get("details_hidden"):
        return redirect(path, err="details_hidden")
    return redirect(path, ok="refreshed", new=len(result["new_snapshots"]), same=len(result["unchanged"]))


# --------------------------------------------------------------- pages


@router.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


@router.get("/", response_class=HTMLResponse)
async def index(request: Request) -> HTMLResponse:
    return render(request, "index.html", profiles=archive_of(request).list_profiles())


@router.post("/profiles")
async def add_profile(request: Request, uid: str = Form("")) -> RedirectResponse:
    archive = archive_of(request)
    try:
        profile = archive.add_profile(uid)
    except ArchiveError as exc:
        return redirect("/", err=exc.code)
    if profile["last_fetch_at"]:
        return redirect(f"/p/{profile['uid']}")
    return refresh_redirect(profile["uid"], await archive.refresh(profile["uid"]))


@router.get("/p/{uid}", response_class=HTMLResponse)
async def profile_page(request: Request, uid: str, tag: int | None = None, element: str | None = None,
                       sort: str = "name") -> HTMLResponse:
    archive, presenter, lang = archive_of(request), presenter_of(request), lang_of(request)
    profile = profile_or_404(request, uid)
    tags = archive.list_tags(profile["id"])
    cards = [presenter.card(item, lang) for item in archive.list_characters(profile["id"], tag)]
    elements = sorted({c["element"] for c in cards}, key=lambda e: ELEMENT_ORDER.index(e)
                      if e in ELEMENT_ORDER else 99)
    if element:
        cards = [c for c in cards if c["element"] == element]
    sort = sort if sort in SORTS else "name"
    keys = {
        "name": lambda c: c["name"].casefold(),
        "element": lambda c: (ELEMENT_ORDER.index(c["element"]) if c["element"] in ELEMENT_ORDER else 99,
                              c["name"].casefold()),
        "level": lambda c: (-(c["level"] or 0), c["name"].casefold()),
        "constellation": lambda c: (-(c["constellation"] or 0), c["name"].casefold()),
        "cv": lambda c: (-c["cv"], c["name"].casefold()),
        "recent": lambda c: (c["fetched_at"] or ""),
    }
    cards.sort(key=keys[sort], reverse=(sort == "recent"))
    return render(
        request, "profile.html", profile=profile, cards=cards, tags=tags, elements=elements,
        active_tag=tag, active_element=element, sort=sort, sorts=SORTS,
        cooldown=archive.cooldown_seconds(profile),
        auto_minutes=archive.auto_minutes(profile),
    )


@router.post("/p/{uid}/auto-refresh")
async def auto_refresh(request: Request, uid: str, on: str = Form("0"), minutes: str = Form("")) -> RedirectResponse:
    profile_or_404(request, uid)
    value = int(minutes) if minutes.strip().isdigit() else None
    if minutes.strip() and value is None:
        return redirect(f"/p/{uid}", err="auto_minutes_invalid")
    try:
        archive_of(request).set_auto_refresh(uid, on == "1", value)
    except ArchiveError as exc:
        return redirect(f"/p/{uid}", err=exc.code)
    return redirect(f"/p/{uid}", ok="auto_on" if on == "1" else "auto_off")


@router.get("/p/{uid}/weapons", response_class=HTMLResponse)
async def weapons_page(request: Request, uid: str) -> HTMLResponse:
    profile = profile_or_404(request, uid)
    weapons = presenter_of(request).weapons(archive_of(request).list_characters(profile["id"]), lang_of(request))
    return render(request, "weapons.html", profile=profile, weapons=weapons)


@router.post("/p/{uid}/refresh")
async def refresh(request: Request, uid: str) -> RedirectResponse:
    profile_or_404(request, uid)
    return refresh_redirect(uid, await archive_of(request).refresh(uid))


@router.post("/p/{uid}/delete")
async def delete_profile(request: Request, uid: str) -> RedirectResponse:
    archive_of(request).delete_profile(uid)
    return redirect("/", ok="profile_deleted")


@router.get("/p/{uid}/c/{key}", response_class=HTMLResponse)
async def character_page(request: Request, uid: str, key: str, snapshot: int | None = None) -> HTMLResponse:
    archive, presenter, lang = archive_of(request), presenter_of(request), lang_of(request)
    profile = profile_or_404(request, uid)
    char = archive.get_character(profile["id"], key)
    if not char:
        raise HTTPException(404)
    snaps = archive.snapshots(profile["id"], key)
    current = next((s for s in snaps if s["id"] == snapshot), snaps[0]) if snapshot else snaps[0]
    history = []
    for i, snap in enumerate(snaps):
        prev = snaps[i + 1] if i + 1 < len(snaps) else None
        history.append({
            "id": snap["id"],
            "fetched_at": snap["fetched_at"],
            "changes": presenter.diff(prev["data"], snap["data"], lang) if prev else None,
        })
    char_tags = {t["id"] for c in archive.list_characters(profile["id"]) if c["char_key"] == key for t in c["tags"]}
    variants = archive.traveler_variants(profile["id"], key)
    this = next((v for v in variants if v["char_key"] == key), None)
    latest_variant = next((v for v in variants if v["traveler_active"]), None)
    traveler = {
        "active": this["traveler_active"],
        "last_seen": this["last_seen"],
        "latest_element": presenter.card(latest_variant, lang)["element"] if latest_variant else None,
        "others": [{"key": v["char_key"], "name": presenter.char_name(v["data"], lang)[0], "active": v["traveler_active"]}
                   for v in variants if v["char_key"] != key],
    } if this else None
    return render(
        request, "character.html", profile=profile, char=char, key=key, traveler=traveler,
        view=presenter.detail(current["data"], lang, current["raw"]), snapshot=current, latest=current["id"] == snaps[0]["id"],
        history=history, tags=archive.list_tags(profile["id"]), char_tags=char_tags,
        note=archive.get_note(profile["id"], key),
    )


@router.post("/p/{uid}/c/{key}/tags")
async def character_tags(request: Request, uid: str, key: str) -> RedirectResponse:
    archive = archive_of(request)
    profile = profile_or_404(request, uid)
    form = await request.form()
    wanted = {int(v) for v in form.getlist("tag") if str(v).isdigit()}
    for tag in archive.list_tags(profile["id"]):
        archive.set_tag(profile["id"], key, tag["id"], tag["id"] in wanted, "ui")
    return redirect(f"/p/{uid}/c/{key}", ok="tags_saved")


@router.post("/p/{uid}/c/{key}/note")
async def character_note(request: Request, uid: str, key: str, text: str = Form("")) -> RedirectResponse:
    profile = profile_or_404(request, uid)
    archive_of(request).set_note(profile["id"], key, text)
    return redirect(f"/p/{uid}/c/{key}", ok="note_saved")


@router.get("/p/{uid}/tags", response_class=HTMLResponse)
async def tags_page(request: Request, uid: str) -> HTMLResponse:
    archive, presenter, lang = archive_of(request), presenter_of(request), lang_of(request)
    profile = profile_or_404(request, uid)
    names = {c["char_key"]: presenter.char_name(c["data"], lang)[0] for c in archive.list_characters(profile["id"])}
    return render(request, "tags.html", profile=profile, tags=archive.list_tags(profile["id"]),
                  audit=archive.audit(profile["id"]), names=names)


@router.post("/p/{uid}/tags")
async def create_tag(request: Request, uid: str, name: str = Form(""), color: str = Form(""),
                     description: str = Form("")) -> RedirectResponse:
    profile = profile_or_404(request, uid)
    try:
        archive_of(request).create_tag(profile["id"], name, color or None, description)
    except ArchiveError as exc:
        return redirect(f"/p/{uid}/tags", err=exc.code)
    return redirect(f"/p/{uid}/tags", ok="tag_created")


@router.post("/p/{uid}/tags/{tag_id}")
async def update_tag(request: Request, uid: str, tag_id: int, name: str = Form(""), color: str = Form(""),
                     description: str = Form("")) -> RedirectResponse:
    profile = profile_or_404(request, uid)
    try:
        archive_of(request).update_tag(profile["id"], tag_id, name, color, description)
    except ArchiveError as exc:
        return redirect(f"/p/{uid}/tags", err=exc.code)
    return redirect(f"/p/{uid}/tags", ok="tag_saved")


@router.post("/p/{uid}/tags/{tag_id}/delete")
async def delete_tag(request: Request, uid: str, tag_id: int) -> RedirectResponse:
    profile = profile_or_404(request, uid)
    archive_of(request).delete_tag(profile["id"], tag_id)
    return redirect(f"/p/{uid}/tags", ok="tag_deleted")


@router.post("/p/{uid}/tags/{tag_id}/move")
async def move_tag(request: Request, uid: str, tag_id: int, direction: str = Form("down")) -> RedirectResponse:
    profile = profile_or_404(request, uid)
    archive_of(request).move_tag(profile["id"], tag_id, 1 if direction == "down" else -1)
    return redirect(f"/p/{uid}/tags")


@router.post("/p/{uid}/audit/{audit_id}/undo")
async def undo(request: Request, uid: str, audit_id: int) -> RedirectResponse:
    profile = profile_or_404(request, uid)
    archive_of(request).undo(profile["id"], audit_id)
    return redirect(f"/p/{uid}/tags", ok="undone")


@router.get("/p/{uid}/export/good.json")
async def good_json(request: Request, uid: str) -> Response:
    profile = profile_or_404(request, uid)
    good, _ = export_good(presenter_of(request).meta, archive_of(request).list_characters(profile["id"]))
    return Response(
        json.dumps(good, ensure_ascii=False, indent=1),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="genshin-archive-{uid}-good.json"'},
    )


@router.get("/settings", response_class=HTMLResponse)
async def settings_page(request: Request) -> HTMLResponse:
    return settings_view(request)


def settings_view(request: Request, **extra: Any) -> HTMLResponse:
    archive, presenter, lang = archive_of(request), presenter_of(request), lang_of(request)
    unresolved: list[dict[str, Any]] = []
    for profile in archive.list_profiles():
        for item in archive.list_characters(profile["id"]):
            d = item["data"]
            build = presenter.build_dict(d)
            for entry in build["unresolved"]:
                unresolved.append({"uid": profile["uid"], "character": presenter.char_name(d, lang)[0],
                                   "item": entry})
    settings = request.app.state.settings
    meta_status = presenter.meta.status()
    return render(request, "settings.html", meta=meta_status, unresolved=unresolved,
                  auto_minutes=settings.auto_refresh_minutes,
                  meta_time=datetime.fromtimestamp(meta_status["fetched_at"]).strftime("%Y-%m-%d %H:%M")
                  if meta_status["fetched_at"] else None,
                  web_auth=bool(settings.web_password), mcp_url=str(request.base_url).rstrip("/") + "/mcp",
                  tokens=request.app.state.tokens.list(), profiles=archive.list_profiles(),
                  legacy_mcp_env=settings.legacy_mcp_env, **extra)


def _profile_ids(form: Any) -> set[int]:
    return {int(v) for v in form.getlist("profile") if str(v).isdigit()}


@router.post("/settings/tokens", response_class=HTMLResponse)
async def create_token(request: Request) -> Response:
    form = await request.form()
    try:
        secret = request.app.state.tokens.create(str(form.get("name", "")), _profile_ids(form))
    except TokenError as exc:
        return redirect("/settings", err=exc.code)
    return no_store(settings_view(request, new_secret=secret, new_secret_name=" ".join(str(form.get("name", "")).split())))


@router.post("/settings/tokens/{token_id}")
async def update_token(request: Request, token_id: int) -> RedirectResponse:
    form = await request.form()
    try:
        request.app.state.tokens.update(token_id, str(form.get("name", "")), _profile_ids(form))
    except TokenError as exc:
        return redirect("/settings", err=exc.code)
    return redirect("/settings", ok="token_saved")


@router.post("/settings/tokens/{token_id}/rotate", response_class=HTMLResponse)
async def rotate_token(request: Request, token_id: int) -> Response:
    tokens = request.app.state.tokens
    try:
        secret = tokens.rotate(token_id)
    except TokenError as exc:
        return redirect("/settings", err=exc.code)
    name = next((t["name"] for t in tokens.list() if t["id"] == token_id), "")
    return no_store(settings_view(request, new_secret=secret, new_secret_name=name))


def no_store(response: Response) -> Response:
    response.headers["Cache-Control"] = "no-store"
    return response


@router.post("/settings/tokens/{token_id}/delete")
async def delete_token(request: Request, token_id: int) -> RedirectResponse:
    request.app.state.tokens.delete(token_id)
    return redirect("/settings", ok="token_deleted")


@router.get("/settings/backup")
async def download_backup(request: Request) -> FileResponse:
    archive = archive_of(request)
    path = create_backup(archive.db)
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    return FileResponse(path, media_type="application/vnd.sqlite3", filename=f"genshin-archive-{stamp}.db",
                        background=BackgroundTask(path.unlink, missing_ok=True))


@router.post("/settings/restore")
async def upload_backup(request: Request, file: UploadFile, confirm: str = Form("")) -> RedirectResponse:
    if confirm != "1":
        return redirect("/settings", err="restore_confirm")
    archive = archive_of(request)
    target = tmp_dir(archive.db) / f"restore-{datetime.now().strftime('%Y%m%d%H%M%S%f')}.db"
    size = 0
    try:
        with target.open("wb") as out:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_UPLOAD:
                    return redirect("/settings", err="backup_too_big")
                out.write(chunk)
        restore_backup(archive.db, target)
    except BackupError as exc:
        return redirect("/settings", err=exc.code)
    finally:
        target.unlink(missing_ok=True)
    return redirect("/settings", ok="restored")


@router.get("/settings/reset", response_class=HTMLResponse)
async def reset_page(request: Request) -> HTMLResponse:
    return render(request, "reset.html", counts=archive_counts(archive_of(request).db))


@router.post("/settings/reset")
async def reset_app(request: Request, confirm: str = Form("")) -> RedirectResponse:
    if confirm != "1":
        return redirect("/settings/reset", err="reset_confirm")
    reset_archive(archive_of(request).db)
    return redirect("/", ok="reset_done")


@router.post("/settings/meta")
async def refresh_meta(request: Request) -> RedirectResponse:
    await presenter_of(request).meta.refresh(request.app.state.client, force=True)
    return redirect("/settings", ok="meta_refreshed")


@router.get("/lang/{code}")
async def set_lang(code: str, next: str = "/") -> RedirectResponse:
    safe = next.startswith("/") and not next.startswith(("//", "/\\")) and "\\" not in next
    target = next if safe else "/"
    response = RedirectResponse(target, status_code=303)
    if code in LANGS:
        response.set_cookie("lang", code, max_age=365 * 86400, samesite="lax")
    return response


@router.get("/img/{name}.png")
async def image(request: Request, name: str) -> Response:
    path = await request.app.state.images.get(name)
    if not path:
        return Response(status_code=404)
    return FileResponse(path, media_type="image/png", headers={"Cache-Control": "public, max-age=604800"})


def builds_json(request: Request, profile: dict[str, Any]) -> list[dict[str, Any]]:
    presenter = presenter_of(request)
    items = archive_of(request).list_characters(profile["id"])
    return [presenter.build_dict(i["data"], i["latest_snapshot_id"], i["fetched_at"], i["raw"], i["traveler_active"],
                                 i["last_seen"]) for i in items]


@router.get("/api/profiles/{uid}/characters")
async def api_characters(request: Request, uid: str) -> JSONResponse:
    """Read-only JSON with the latest build and full stats of every archived character."""
    return JSONResponse(builds_json(request, profile_or_404(request, uid)))


@router.get("/p/{uid}/export/builds.json")
async def builds_export(request: Request, uid: str) -> Response:
    profile = profile_or_404(request, uid)
    return Response(
        json.dumps(builds_json(request, profile), ensure_ascii=False, indent=1),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="genshin-archive-{uid}-builds.json"'},
    )

