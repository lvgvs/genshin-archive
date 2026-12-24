"""Web UI routes (server-rendered, plain forms, no JavaScript framework)."""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime
from importlib import resources
from typing import Any
from urllib.parse import urlencode

from fastapi import APIRouter, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from starlette.background import BackgroundTask

from . import __version__
from .artifacts import unmatched, worn_pieces
from .backup import MAX_UPLOAD, BackupError, archive_counts, create_backup, reset_archive, restore_backup, tmp_dir
from .enka import server_of
from .good import MAX_GOOD_BYTES, GoodImportError, export_good, parse_good_artifacts
from .i18n import LANGS, pick_lang, translate
from .presenter import Presenter
from .service import Archive, ArchiveError
from .tokens import TokenError
from .weapons import InventoryError, WeaponInventory, holders_from

templates = Jinja2Templates(directory=str(resources.files("genshin_archive").joinpath("templates")))
log = logging.getLogger(__name__)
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
templates.env.globals["server_of"] = server_of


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


STAR_FILTERS = ("3+", "all", "5", "4", "3", "2", "1")


def inventory_of(request: Request) -> WeaponInventory:
    return WeaponInventory(archive_of(request).db)


def weapons_back(uid: str, weapon_id: str | None = None, **params: Any) -> RedirectResponse:
    response = redirect(f"/p/{uid}/weapons", **params)
    if weapon_id:
        response.headers["location"] += f"#w{weapon_id}"
    return response


@router.get("/p/{uid}/weapons", response_class=HTMLResponse)
async def weapons_page(request: Request, uid: str) -> HTMLResponse:
    profile = profile_or_404(request, uid)
    presenter, lang, inventory = presenter_of(request), lang_of(request), inventory_of(request)
    items = archive_of(request).list_characters(profile["id"])
    if inventory.mode(profile["id"]) != "manual":
        return render(request, "weapons.html", profile=profile, manual=False,
                      weapons=presenter.weapons(items, lang))
    holders = holders_from(items)
    pending = presenter.pending(inventory.sync(profile["id"], holders), lang)
    dismissed = presenter.pending(inventory.dismissed(profile["id"], holders), lang)
    groups = presenter.inventory(inventory.copies(profile["id"]), holders, lang)
    return render(request, "weapons.html", profile=profile, manual=True, groups=groups, pending=pending,
                  dismissed=dismissed,
                  total=sum(g["count"] for g in groups), free=sum(g["free"] for g in groups),
                  no_candidates=sum(1 for p in pending if not p["candidates"]))


ARTIFACT_SORTS = ("cv", "level", "set", "character")
SLOT_KEYS = ("flower", "plume", "sands", "goblet", "circlet")


@router.get("/p/{uid}/artifacts", response_class=HTMLResponse)
async def artifacts_page(request: Request, uid: str, slot: str = "", set: str = "", main: str = "",
                         sort: str = "cv", where: str = "") -> HTMLResponse:
    profile = profile_or_404(request, uid)
    lang = lang_of(request)
    archive = archive_of(request)
    good = archive.good_artifacts(profile["id"])
    every = presenter_of(request).artifacts(archive.list_characters(profile["id"]), lang, good)
    sets: dict[str, dict[str, Any]] = {}
    for a in every:
        s = sets.setdefault(str(a.get("set_id")), {"id": a.get("set_id"), "name": a["set_name"], "count": 0})
        s["count"] += 1
    mains = sorted({a["main_key"] for a in every if a["main_key"]})
    where = where if where in ("worn", "good") else ""
    shown = [a for a in every if (not slot or a["slot"] == slot) and (not set or str(a.get("set_id")) == set)
             and (not main or a["main_key"] == main)
             and (not where or (where == "worn") == bool(a.get("holder")))]
    sort = sort if sort in ARTIFACT_SORTS else "cv"

    def owner(a: dict[str, Any]) -> str:
        if a.get("holder"):
            return a["holder"]["character"].casefold()
        return "\uffff" + (a["good"]["location"] or "").casefold()

    def slot_index(a: dict[str, Any]) -> int:
        return SLOT_KEYS.index(a["slot"]) if a["slot"] in SLOT_KEYS else 9

    order = {
        "cv": lambda a: (-a["cv"], a["set_name"].casefold()),
        "level": lambda a: (-(a.get("rarity") or 0), -(a.get("level") or 0), -a["cv"]),
        "set": lambda a: (a["set_name"].casefold(), slot_index(a)),
        "character": lambda a: (owner(a), slot_index(a)),
    }[sort]
    shown.sort(key=order)
    return render(request, "artifacts.html", profile=profile, artifacts=shown, slots=SLOT_KEYS, slot=slot,
                  sets=sorted(sets.values(), key=lambda s: s["name"].casefold()), set_id=set, mains=mains, main=main,
                  sort=sort, sorts=ARTIFACT_SORTS, sort_labels={s: translate(lang, f"art.sort_{s}") for s in ARTIFACT_SORTS},
                  where=where, good_count=len(good), good_at=good[0]["imported_at"] if good else None,
                  bag_count=sum(1 for a in every if not a.get("holder")))


@router.post("/p/{uid}/artifacts/good")
async def artifacts_good_upload(request: Request, uid: str, file: UploadFile) -> RedirectResponse:
    """Read the artifacts of a GOOD file. Replaces the previous GOOD import of this profile."""
    profile = profile_or_404(request, uid)
    raw = await file.read(MAX_GOOD_BYTES + 1)
    if len(raw) > MAX_GOOD_BYTES:
        return redirect(f"/p/{uid}/artifacts", err="good_invalid")
    try:
        arts, _skipped = parse_good_artifacts(presenter_of(request).meta, json.loads(raw.decode("utf-8-sig")))
    except (GoodImportError, ValueError, UnicodeDecodeError):
        return redirect(f"/p/{uid}/artifacts", err="good_invalid")
    archive_of(request).replace_good_artifacts(profile["id"], arts)
    task = asyncio.create_task(request.app.state.images.prefetch([a["icon"] for a in arts]))
    request.app.state.background.add(task)
    task.add_done_callback(request.app.state.background.discard)
    return redirect(f"/p/{uid}/artifacts", ok="good_imported", new=str(len(arts)), same=str(len(_skipped)))


@router.post("/p/{uid}/artifacts/good/delete")
async def artifacts_good_delete(request: Request, uid: str) -> RedirectResponse:
    profile = profile_or_404(request, uid)
    archive_of(request).delete_good_artifacts(profile["id"])
    return redirect(f"/p/{uid}/artifacts", ok="good_deleted")


@router.get("/p/{uid}/weapons/start", response_class=HTMLResponse)
async def weapons_start_page(request: Request, uid: str) -> Response:
    profile = profile_or_404(request, uid)
    if inventory_of(request).mode(profile["id"]) == "manual":
        return weapons_back(uid)
    holders = holders_from(archive_of(request).list_characters(profile["id"]))
    return render(request, "weapons_start.html", profile=profile, held=len(holders))


@router.post("/p/{uid}/weapons/start")
async def weapons_start(request: Request, uid: str) -> RedirectResponse:
    profile = profile_or_404(request, uid)
    holders = holders_from(archive_of(request).list_characters(profile["id"]))
    try:
        inventory_of(request).start_manual(profile["id"], holders, seed=True)
    except InventoryError as exc:
        return weapons_back(uid, err=exc.code)
    return weapons_back(uid, ok="inventory_started")


@router.post("/p/{uid}/weapons/stop")
async def weapons_stop(request: Request, uid: str, confirm: str = Form("")) -> RedirectResponse:
    profile = profile_or_404(request, uid)
    if confirm != "1":
        return weapons_back(uid, err="inventory_stop_confirm")
    inventory_of(request).stop_manual(profile["id"])
    return weapons_back(uid, ok="inventory_stopped")


@router.get("/p/{uid}/weapons/catalog", response_class=HTMLResponse)
async def weapons_catalog(request: Request, uid: str, type: str = "", q: str = "", stars: str = "3+") -> Response:
    profile = profile_or_404(request, uid)
    inventory = inventory_of(request)
    if inventory.mode(profile["id"]) != "manual":
        return redirect(f"/p/{uid}/weapons/start")
    owned: dict[str, int] = {}
    for c in inventory.copies(profile["id"]):
        owned[c["weapon_id"]] = owned.get(c["weapon_id"], 0) + 1
    presenter, lang = presenter_of(request), lang_of(request)
    if stars not in STAR_FILTERS:
        stars = "3+"
    weapons = presenter.catalog(lang, owned, type or None, q, stars)
    return render(request, "weapons_catalog.html", profile=profile, weapons=weapons, types=presenter.weapon_types(lang),
                  f_type=type, f_q=q, f_stars=stars,
                  star_filters=[(s, translate(lang, f"inv.stars_{'plus' if s == '3+' else s}")) for s in STAR_FILTERS],
                  query=urlencode({k: v for k, v in (("type", type), ("q", q), ("stars", stars)) if v and v != "3+"}))


@router.post("/p/{uid}/weapons/add")
async def weapons_add(request: Request, uid: str) -> RedirectResponse:
    profile = profile_or_404(request, uid)
    form = await request.form()
    weapon_id = str(form.get("weapon_id", ""))
    back = str(form.get("back", ""))
    target = f"/p/{uid}/weapons/catalog" + (f"?{back}&" if back else "?")
    if not presenter_of(request).meta.weapon_info(weapon_id):
        return RedirectResponse(target + "err=weapon_unknown", status_code=303)
    try:
        inventory_of(request).add(profile["id"], weapon_id, form.get("refinement", 1), form.get("level", 90),
                                  form.get("quantity", 1))
    except InventoryError as exc:
        return RedirectResponse(target + urlencode({"err": exc.code}) + f"#w{weapon_id}", status_code=303)
    return RedirectResponse(target + f"ok=weapon_added#w{weapon_id}", status_code=303)


@router.post("/p/{uid}/weapons/copy/{copy_id}/{action}")
async def weapons_copy_action(request: Request, uid: str, copy_id: int, action: str) -> RedirectResponse:
    profile = profile_or_404(request, uid)
    inventory = inventory_of(request)
    form = await request.form()
    weapon_id = next((c["weapon_id"] for c in inventory.copies(profile["id"]) if c["id"] == copy_id), None)
    try:
        if action == "edit":
            inventory.update(profile["id"], copy_id, form.get("refinement"), form.get("level"))
        elif action == "duplicate":
            inventory.duplicate(profile["id"], copy_id)
        elif action == "delete":
            inventory.delete(profile["id"], copy_id)
        elif action == "unlink":
            inventory.unlink(profile["id"], copy_id)
            response = redirect(f"/p/{uid}/weapons", ok="weapon_unlinked")
            response.headers["location"] += "#unlinked"
            return response
        else:
            raise HTTPException(404)
    except InventoryError as exc:
        return weapons_back(uid, weapon_id, err=exc.code)
    return weapons_back(uid, weapon_id, ok=f"weapon_{action}d" if action != "edit" else "weapon_saved")


@router.post("/p/{uid}/weapons/match")
async def weapons_match(request: Request, uid: str, char_key: str = Form(""), choice: str = Form("")) -> RedirectResponse:
    profile = profile_or_404(request, uid)
    inventory = inventory_of(request)
    holders = holders_from(archive_of(request).list_characters(profile["id"]))
    pending = {p["char_key"]: p for p in inventory.sync(profile["id"], holders)}
    item = pending.get(char_key)
    if not item:
        return weapons_back(uid, err="weapon_match_gone")
    if choice == "dismiss":
        inventory.dismiss(profile["id"], item)
        return weapons_back(uid, ok="weapon_dismissed")
    if choice == "new":
        copy_id = None
    elif choice.isdigit() and int(choice) in {c["id"] for c in item["candidates"]}:
        copy_id = int(choice)
    else:
        return weapons_back(uid, err="weapon_match_choose")
    try:
        inventory.link(profile["id"], item, copy_id)
    except InventoryError as exc:
        return weapons_back(uid, err=exc.code)
    return weapons_back(uid, item["weapon_id"], ok="weapon_matched")


@router.post("/p/{uid}/weapons/undismiss")
async def weapons_undismiss(request: Request, uid: str, char_key: str = Form("")) -> RedirectResponse:
    profile = profile_or_404(request, uid)
    inventory_of(request).undismiss(profile["id"], char_key)
    response = redirect(f"/p/{uid}/weapons", ok="weapon_undismissed")
    response.headers["location"] += "#unlinked"
    return response


@router.post("/p/{uid}/weapons/match-new")
async def weapons_match_all_new(request: Request, uid: str) -> RedirectResponse:
    """Add a new copy for every unlinked weapon that has no copy to choose from."""
    profile = profile_or_404(request, uid)
    inventory = inventory_of(request)
    holders = holders_from(archive_of(request).list_characters(profile["id"]))
    for item in inventory.sync(profile["id"], holders):
        if not item["candidates"]:
            inventory.link(profile["id"], item, None)
    return weapons_back(uid, ok="weapon_matched_all")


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


def inventory_for_good(inventory: WeaponInventory, profile_id: int,
                       items: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """Free copies and held copies (by character) for the GOOD export. Links are synced first."""
    if inventory.mode(profile_id) != "manual":
        return [], {}
    inventory.sync(profile_id, holders_from(items))
    copies = inventory.copies(profile_id)
    return [c for c in copies if not c["char_key"]], {c["char_key"]: c for c in copies if c["char_key"]}


@router.get("/p/{uid}/export/good.json")
async def good_json(request: Request, uid: str) -> Response:
    profile = profile_or_404(request, uid)
    items = archive_of(request).list_characters(profile["id"])
    free, held = inventory_for_good(inventory_of(request), profile["id"], items)
    bag = unmatched(archive_of(request).good_artifacts(profile["id"]), worn_pieces(items))
    good, _ = export_good(presenter_of(request).meta, items, free, held, bag)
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
    meta = presenter_of(request).meta
    await meta.refresh(request.app.state.client, force=True)
    icons = [w["icon"] for w in meta.weapon_catalog("en") if w.get("icon")] + meta.set_icon_names()
    task = asyncio.create_task(request.app.state.images.prefetch(icons))
    request.app.state.background.add(task)
    task.add_done_callback(request.app.state.background.discard)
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


# ------------------------------------------------------------------ HoYoLAB (optional, experimental)

async def _hoyolab_accounts(request: Request, cookies: dict[str, str]) -> list[dict[str, Any]]:
    """Genshin accounts on the login (one per server), each with its character count and whether the
    archive already has a profile for that UID."""
    from . import hoyolab

    archive = archive_of(request)
    found = await hoyolab.accounts(cookies)
    for account in found:
        account["characters"] = len((await hoyolab.characters(cookies, account["uid"])).get("list") or [])
        profile = archive.get_profile(account["uid"])
        account["archived"] = len(archive.list_characters(profile["id"])) if profile else None
    return found


@router.get("/hoyolab", response_class=HTMLResponse)
async def hoyolab_page(request: Request) -> Response:
    return no_store(render(request, "hoyolab.html", cookie="", accounts=None, error=None))


@router.post("/hoyolab", response_class=HTMLResponse)
async def hoyolab_check(request: Request) -> Response:
    """Test the pasted cookie: list the Genshin accounts on it. Nothing is written."""
    from .hoyolab import HoyolabError, parse_cookie

    form = await request.form()
    text = str(form.get("cookie", ""))
    try:
        found = await _hoyolab_accounts(request, parse_cookie(text))
        return no_store(render(request, "hoyolab.html", cookie=text, accounts=found, error=None))
    except HoyolabError as exc:
        return no_store(render(request, "hoyolab.html", cookie=text, accounts=None, error=exc,
                                       error_text=translate(lang_of(request), f"err.hoyolab_{exc.code}")))


@router.post("/hoyolab/import", response_class=HTMLResponse)
async def hoyolab_import(request: Request) -> Response:
    """Read every character of the chosen accounts from HoYoLAB and store them as snapshots. A UID without a
    profile gets one. Afterwards each profile is read from Enka once, so showcased characters get exact values."""
    from . import hoyolab
    from .hoyolab import HoyolabError, parse_cookie

    form = await request.form()
    text = str(form.get("cookie", ""))
    uids = [str(u) for u in form.getlist("uid") if str(u).isdigit()]
    archive = archive_of(request)
    results = []
    try:
        if not uids:
            raise HoyolabError("no_account")
        cookies = parse_cookie(text)
        known = {a["uid"]: a for a in await hoyolab.accounts(cookies)}
        for uid in uids:
            if uid not in known:
                raise HoyolabError("no_account")
        for uid in uids:
            body = await hoyolab.characters(cookies, uid)
            result = await archive.import_hoyolab(uid, body.get("list") or [], known[uid])
            try:
                await archive.refresh(uid)
            except Exception:  # Enka is a bonus here; the import is already stored
                log.warning("Enka refresh after HoYoLAB import failed", exc_info=True)
            results.append({**result, "account": known[uid]})
        accounts = await _hoyolab_accounts(request, cookies)
    except HoyolabError as exc:
        return no_store(render(request, "hoyolab.html", cookie=text, accounts=None, error=exc, imported=results,
                               error_text=translate(lang_of(request), f"err.hoyolab_{exc.code}")))
    return no_store(render(request, "hoyolab.html", cookie=text, accounts=accounts, error=None, imported=results))


@router.post("/hoyolab/diagnostic")
async def hoyolab_diagnostic(request: Request) -> Response:
    """The raw HoYoLAB answer for one account, as a file, so the import can be checked against real data.
    The cookie is not in it."""
    from . import hoyolab
    from .hoyolab import HoyolabError, parse_cookie

    form = await request.form()
    text, uid = str(form.get("cookie", "")), str(form.get("uid", ""))
    try:
        if not uid.isdigit():
            raise HoyolabError("no_account")
        body = await hoyolab.characters(parse_cookie(text), uid)
    except HoyolabError as exc:
        return no_store(render(request, "hoyolab.html", cookie=text, accounts=None, error=exc,
                                       error_text=translate(lang_of(request), f"err.hoyolab_{exc.code}")))
    payload = json.dumps({"source": "hoyolab character/detail", "uid": uid, "data": body}, ensure_ascii=False, indent=1)
    return no_store(Response(payload, media_type="application/json", headers={
        "Content-Disposition": f'attachment; filename="hoyolab-{uid}.json"'}))
