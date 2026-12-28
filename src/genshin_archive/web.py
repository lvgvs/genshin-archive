"""Web UI routes (server-rendered, plain forms, no JavaScript framework)."""

from __future__ import annotations

import asyncio
import json
import logging
import re
from datetime import datetime
from importlib import resources
from typing import Any
from urllib.parse import urlencode

from fastapi import APIRouter, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from starlette.background import BackgroundTask

from . import __version__
from .artifacts import match_artifacts, same_artifact, worn_pieces
from .auth import COOKIE, SESSION_DAYS, WARN_AT, credentials_ok, make_session, minutes, safe_next, session_ok
from .backup import MAX_UPLOAD, BackupError, archive_counts, create_backup, reset_archive, restore_backup, tmp_dir
from .enka import TRAVELER_AVATARS, server_of
from .good import MAX_GOOD_BYTES, GoodImportError, export_good, parse_good_artifacts, parse_good_materials, parse_good_weapons
from .i18n import LANGS, pick_lang, translate
from .materials import SECTIONS, inventory_groups
from .meta import MORA_ICON
from .planner import TRAVELER_ELEMENTS, PlanError, Planner, avatar_catalog, free_upgrades
from .presenter import Presenter, element_key
from .service import Archive, ArchiveError
from .tokens import TokenError
from .upgrade import targets
from .weapons import match_weapons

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
CHARACTER_PLACEHOLDER = "/static/character-placeholder.svg"
templates.env.globals["placeholder"] = CHARACTER_PLACEHOLDER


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
        profile_icon=presenter_of(request).meta.profile_icon,
        login_on=bool(request.app.state.settings.web_password),
    )
    return templates.TemplateResponse(request, name, ctx)


def flash_message(request: Request, t: Any) -> dict[str, str] | None:
    q = request.query_params
    if q.get("err"):
        return {"kind": "error", "text": t(f"err.{q['err']}", wait=q.get("wait", ""))}
    if q.get("ok"):
        return {"kind": "ok", "text": t(f"ok.{q['ok']}", new=q.get("new", "0"), same=q.get("same", "0"),
                                        arts=q.get("arts", "0"), weapons=q.get("weapons", "0"),
                                        materials=q.get("materials", "0"), left=q.get("left", "0"))}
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


STAR_CHOICES = ("5", "4")


@router.get("/p/{uid}", response_class=HTMLResponse)
async def profile_page(request: Request, uid: str) -> HTMLResponse:
    """Summary of the profile: characters, weapons, artifacts and tags, each linking to its own page."""
    archive, presenter, lang = archive_of(request), presenter_of(request), lang_of(request)
    profile = profile_or_404(request, uid)
    items = archive.list_characters(profile["id"])
    cards = [presenter.card(item, lang) for item in items]
    recent = sorted(cards, key=lambda c: c["fetched_at"] or "", reverse=True)[:6]
    good_weapons = archive.good_weapons(profile["id"])
    if good_weapons:
        weapons = {"total": len(good_weapons), "good_at": good_weapons[0]["imported_at"],
                   "five": sum(g["count"] for g in presenter.good_weapons(good_weapons, items, lang)
                               if g["rarity"] == 5),
                   "bag": len([w for w in good_weapons if not w.get("location")])}
    else:
        held = presenter.weapons(items, lang)
        weapons = {"total": sum(w["count"] for w in held), "good_at": None,
                   "five": sum(w["count"] for w in held if w["rarity"] == 5), "bag": None}
    good_arts = archive.good_artifacts(profile["id"])
    every = presenter.artifacts(items, lang, good_arts)
    artifacts = {"total": len(every), "good_at": good_arts[0]["imported_at"] if good_arts else None,
                 # Worn by the latest entry, or by the GOOD file for gear no entry shows (same rule as MCP).
                 "worn": sum(1 for a in every if a.get("holder") or (a.get("good") or {}).get("location")),
                 "maxed": sum(1 for a in every if a.get("rarity") == 5 and a.get("level") == 20),
                 "best": max(every, key=lambda a: a["cv"], default=None)}
    summary = {
        "characters": {"total": len(cards), "five": sum(1 for c in cards if c["rarity"] == 5),
                       "four": sum(1 for c in cards if c["rarity"] == 4),
                       "showcase": sum(1 for c in cards if c["in_showcase"])},
        "weapons": weapons, "artifacts": artifacts, "inventory": inventory_summary(presenter.meta, archive, profile, lang),
    }
    return render(
        request, "profile.html", profile=profile, summary=summary, recent=recent,
        tags=archive.list_tags(profile["id"]), cooldown=archive.cooldown_seconds(profile),
        auto_minutes=archive.auto_minutes(profile), section="summary",
    )


def int_param(value: str | None) -> int | None:
    """A whole number from a query string; anything else counts as not given (a typo in a link shouldn't
    end in a raw validation error)."""
    return int(value) if value and re.fullmatch(r"-?[0-9]+", value) else None


@router.get("/p/{uid}/characters", response_class=HTMLResponse)
async def characters_page(request: Request, uid: str, tag: str | None = None, element: str | None = None,
                          stars: str = "", sort: str = "name") -> HTMLResponse:
    archive, presenter, lang = archive_of(request), presenter_of(request), lang_of(request)
    profile = profile_or_404(request, uid)
    tag_id = int_param(tag)
    tags = archive.list_tags(profile["id"])
    cards = [presenter.card(item, lang) for item in archive.list_characters(profile["id"], tag_id)]
    elements = sorted({c["element"] for c in cards}, key=lambda e: ELEMENT_ORDER.index(e)
                      if e in ELEMENT_ORDER else 99)
    if element:
        cards = [c for c in cards if c["element"] == element]
    stars = stars if stars in STAR_CHOICES else ""
    if stars:
        cards = [c for c in cards if c["rarity"] == int(stars)]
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
    keep = {k: v for k, v in (("element", element or ""), ("stars", stars), ("sort", sort)) if v}

    def tag_url(tag_id: int | None) -> str:
        return "?" + urlencode({**({"tag": tag_id} if tag_id else {}), **keep})

    return render(
        request, "characters.html", profile=profile, cards=cards, tags=tags, elements=elements,
        active_tag=tag_id, active_element=element, stars=stars, star_choices=STAR_CHOICES, sort=sort, sorts=SORTS,
        tag_url=tag_url, section="characters",
    )


@router.post("/p/{uid}/auto-refresh")
async def auto_refresh(request: Request, uid: str, on: str = Form("0"), minutes: str = Form("")) -> RedirectResponse:
    profile_or_404(request, uid)
    value = int(minutes) if re.fullmatch(r"[0-9]+", minutes.strip()) else None
    if minutes.strip() and value is None:
        return redirect(f"/p/{uid}", err="auto_minutes_invalid")
    try:
        archive_of(request).set_auto_refresh(uid, on == "1", value)
    except ArchiveError as exc:
        return redirect(f"/p/{uid}", err=exc.code)
    return redirect(f"/p/{uid}", ok="auto_on" if on == "1" else "auto_off")


@router.get("/p/{uid}/weapons", response_class=HTMLResponse)
async def weapons_page(request: Request, uid: str) -> HTMLResponse:
    """The whole inventory from the last GOOD import; without one, what the characters hold."""
    profile = profile_or_404(request, uid)
    presenter, lang, archive = presenter_of(request), lang_of(request), archive_of(request)
    items = archive.list_characters(profile["id"])
    good = archive.good_weapons(profile["id"])
    if good:
        groups = presenter.good_weapons(good, items, lang)
        return render(request, "weapons.html", profile=profile, groups=groups, weapons=None,
                      good_at=good[0]["imported_at"], total=len(good), free=sum(g["free"] for g in groups),
                      section="weapons")
    return render(request, "weapons.html", profile=profile, groups=None, weapons=presenter.weapons(items, lang),
                  good_at=None, section="weapons")


def inventory_summary(meta: Any, archive: Archive, profile: dict[str, Any], lang: str) -> dict[str, Any]:
    """Visible item kinds you own, per section, and when the scan was uploaded."""
    groups = inventory_groups(meta, archive.inventory(profile["id"]), lang)
    kinds = {s: sum(1 for g in groups if g["section"] == s for t in g["tiers"] if t["owned"]) for s in SECTIONS}
    info = archive.inventory_info(profile["id"])
    return {"total": sum(kinds.values()), "kinds": kinds, "uploaded_at": info["uploaded_at"]}


def prefetch(request: Request, icons: list[str]) -> None:
    task = asyncio.create_task(request.app.state.images.prefetch([i for i in icons if i]))
    request.app.state.background.add(task)
    task.add_done_callback(request.app.state.background.discard)


@router.get("/p/{uid}/inventory", response_class=HTMLResponse)
async def inventory_page(request: Request, uid: str, section: str = "", q: str = "") -> HTMLResponse:
    """Materials from the last GOOD scan: Character Development and Materials, crafting families together."""
    profile = profile_or_404(request, uid)
    meta, lang, archive = presenter_of(request).meta, lang_of(request), archive_of(request)
    section = section if section in SECTIONS else ""
    owned = archive.inventory(profile["id"])
    groups = inventory_groups(meta, owned, lang, section or None, q.strip() or None)
    prefetch(request, [t["icon"] for g in groups for t in g["tiers"]])
    types = {g["type"]: meta.material_types.get(lang, {}).get(g["type"]) or translate(lang, f"inv.type_{g['type']}")
             for g in groups}
    return render(request, "inventory.html", profile=profile, groups=groups, section=section, q=q.strip(),
                  sections=SECTIONS, types=types, info=archive.inventory_info(profile["id"]))


def _pair(value: str, size: int) -> list[int] | None:
    try:
        parts = [int(x) for x in value.split("-")]
    except ValueError:
        return None
    return parts if len(parts) == size else None


def level_stops(state: dict[str, Any], kind: str) -> tuple[list[dict[str, Any]], int]:
    """Every level a slider can stop at, from 1 to the top, and the index of where the character is now."""
    caps = [p["cap"] for p in state["info"]["promote"]]
    stops = [{"level": 1, "phase": 0, "cap": caps[0]}, *targets(state["info"], kind, 1, 0)]
    level, phase = state["level"], state["phase"]
    now = next((i for i, s in enumerate(stops) if (s["level"], s["phase"]) == (level, phase)), None)
    if now is None:  # a state the stops don't list; keep it as its own stop
        cap = caps[phase] if level <= 90 and phase < len(caps) else level
        now = next((i for i, s in enumerate(stops) if (s["level"], s["phase"]) > (level, phase)), len(stops))
        stops.insert(now, {"level": level, "phase": phase, "cap": cap})
    return stops, now


def _stop(stops: list[dict[str, Any]], value: str, default: int) -> int:
    """Index of the stop picked in the URL (level-phase), or the default."""
    pair = _pair(value, 2)
    if not pair:
        return default
    found = next((i for i, s in enumerate(stops) if [s["level"], s["phase"]] == pair), None)
    if found is None:
        raise PlanError("invalid_target")
    return found


def level_range(state: dict[str, Any], kind: str, start: str, goal: str) -> dict[str, Any]:
    """From and to stops of a level slider. From defaults to now; to defaults to the highest level below 95,
    since 95 and 100 are an explicit choice."""
    stops, now = level_stops(state, kind)
    lo = _stop(stops, start, now)
    top = max((i for i, s in enumerate(stops) if s["level"] <= 90), default=len(stops) - 1)
    hi = _stop(stops, goal, max(top, lo))
    if hi < lo:
        raise PlanError("invalid_target")
    return {"stops": stops, "now": now, "lo": lo, "hi": hi, "from": stops[lo], "to": stops[hi]}


def talent_range(now: list[int], start: str, goal: str) -> tuple[list[int], list[int]]:
    lo = _pair(start, 3) or now
    hi = _pair(goal, 3) or lo
    if any(not 1 <= a <= b <= 10 for a, b in zip(lo, hi, strict=True)):
        raise PlanError("invalid_target")
    return lo, hi


def weapon_copies(presenter: Presenter, archive: Archive, profile_id: int, lang: str) -> list[dict[str, Any]]:
    """Weapons you own, one entry per copy: from the GOOD import, else what the characters hold."""
    meta = presenter.meta
    items = archive.list_characters(profile_id)
    faces = presenter.faces(items)
    good = archive.good_weapons(profile_id)
    raw: list[tuple[str, int, int | None, int | None, tuple[str | None, str | None]]] = []
    if good:
        names = presenter.good_names(items, lang)
        for w in good:
            raw.append((str(w["weapon_id"]), w["level"], w.get("ascension"), w.get("refinement"),
                        presenter.good_holder(names, w.get("location"))))
    else:
        for item in items:
            weapon = item["data"].get("weapon") or {}
            if item.get("traveler_active") is not False and weapon.get("id"):
                raw.append((str(weapon["id"]), weapon.get("level") or 1, weapon.get("ascension"),
                            weapon.get("refinement"), (presenter.char_name(item["data"], lang)[0], item["char_key"])))
    copies = []
    for wid, level, phase, refinement, (holder, holder_key) in raw:
        info = meta.weapon_info(wid) or {}
        if phase is None:
            phase = next((p for p, cap in enumerate((20, 40, 50, 60, 70, 80, 90)) if cap >= level), 6)
        copies.append({"id": wid, "name": meta.weapon_name(wid, None, lang).text or f"#{wid}", "icon": info.get("icon"),
                       "rarity": info.get("rarity"), "type": info.get("type"), "level": level, "phase": phase,
                       "refinement": refinement, "holder": holder, "face": presenter.holder_face(faces, holder, holder_key)})
    copies.sort(key=lambda x: (-(x["rarity"] or 0), x["name"].casefold(), -x["level"]))
    return copies


def calc_characters(presenter: Presenter, archive: Archive, profile_id: int, lang: str) -> list[dict[str, Any]]:
    """Archived characters for the picker: one Traveler for every element, no Manekin or Manekina (they
    level up for free)."""
    items = archive.list_characters(profile_id)
    result, travelers = [], []
    for item in items:
        if free_upgrades(item["data"]["avatar_id"]):
            continue
        if str(item["data"]["avatar_id"]) in TRAVELER_AVATARS:
            travelers.append(item)
            continue
        result.append(presenter.card(item, lang) | {"char_key": item["char_key"]})
    if travelers:
        newest = max(travelers, key=lambda c: c["fetched_at"])
        card = presenter.card(newest, lang)
        result.append(card | {"char_key": "traveler", "name": translate(lang, "calc.traveler"), "element": None})
    result.sort(key=lambda x: (-(x.get("rarity") or 0), x["name"].casefold()))
    return result


@router.get("/p/{uid}/calculator", response_class=HTMLResponse)
async def calculator_page(request: Request, uid: str, c: str = "", el: str = "", w: str = "", wn: str = "",
                          lv: str = "", t: str = "", wl: str = "", lf: str = "", tf: str = "", wf: str = "",
                          pick: str = "", wpick: str = "", part: str = "") -> HTMLResponse:
    """Upgrade costs of a character and its weapon, or of a weapon alone.

    `c` is an archived character key, `a:<Project Amber ID>` for one not in the archive or `traveler` with
    `el` for its element. `w` is a weapon ID and `wn` the level-phase a copy of it is at now. Targets: `lv`/`wl`
    as level-phase, `t` as 3 talents; `lf`/`wf`/`tf` the same for where to start, by default where the
    character and weapon are now. A weapon can be picked without a character."""
    profile = profile_or_404(request, uid)
    presenter, lang, archive = presenter_of(request), lang_of(request), archive_of(request)
    meta = presenter.meta
    planner = Planner(archive, presenter)
    owned_chars = calc_characters(presenter, archive, profile["id"], lang)
    # Project Amber ID -> archive key, so a pick from "All characters" opens an archived character's state.
    archived = {meta.avatar_yatta_id(x["data"]["avatar_id"], x["data"].get("depot")): x["char_key"]
                for x in archive.list_characters(profile["id"]) if x.get("traveler_active") is not False}
    if c.startswith("a:") and c[2:] in archived:
        c = archived[c[2:]]
    if c.startswith(("a:10000005", "a:10000007")) or c == "a:traveler":
        # An older link to one Traveler element: the single Traveler entry with that element picked.
        el = el or (c.split("-", 1)[1] if "-" in c else "")
        c = "traveler"
    weapon_mode = not c and bool(w) and w != "none"  # a weapon on its own
    ctx: dict[str, Any] = {"archived": archived, "profile": profile, "section": "calculator", "owned": owned_chars,
                           "pick": pick, "wpick": wpick, "weapon_mode": weapon_mode, "c": c, "el": el, "w": w, "wn": wn,
                           "state": None, "weapon": None, "result": None, "error": None,
                           "elements": TRAVELER_ELEMENTS, "copies": [], "weapons": []}
    if pick == "all":
        ctx["catalog"] = avatar_catalog(meta, lang)
        prefetch(request, [a["icon"] for a in ctx["catalog"]])
    try:
        state = None
        if c and not weapon_mode:
            if c == "traveler":
                travelers = planner.travelers(profile["id"])
                ctx["traveler_entries"] = {meta.avatar_yatta_id(x["data"]["avatar_id"], x["data"].get("depot"))
                                           .split("-")[-1] for x in travelers}
                newest = max(travelers, key=lambda x: x["fetched_at"]) if travelers else None
                icon = presenter.card(newest, lang)["icon"] if newest else "UI_AvatarIcon_PlayerGirl"
                if el:
                    state = await planner.traveler_state(profile["id"], el)
                ctx["char_view"] = {"name": translate(lang, "calc.traveler") + (f" ({translate(lang, 'el.' + el)})"
                                                                                if el else ""),
                                    "icon": icon, "rarity": 5, "element": el or None, "special": False}
            elif c.startswith("a:"):
                if free_upgrades(c[2:]):
                    raise PlanError("free_upgrades")
                state = await planner.character_state(profile["id"], avatar=c[2:])
                found = next((a for a in avatar_catalog(meta, lang) if a["id"] == c[2:]), None)
                if not found:
                    raise PlanError("character_not_found")
                ctx["char_view"] = {"name": found["name"], "icon": found["icon"], "rarity": found["rarity"],
                                    "element": found["element"], "special": found["special"]}
            else:
                item = planner.owned_character(profile["id"], c)
                if item and free_upgrades(item["data"]["avatar_id"]):
                    raise PlanError("free_upgrades")
                state = await planner.character_state(profile["id"], char_key=c)
                ctx["char_view"] = next((x for x in owned_chars if x["char_key"] == c), None) or presenter.card(item, lang)
        parts = []
        weapon_type = None
        if state:
            ctx["state"] = state
            levels = level_range(state, "avatar", lf, lv)
            ctx["levels"] = levels
            talents_from, talents_goal = talent_range(state["talents"], tf, t)
            ctx["talents_from"], ctx["talents_goal"] = talents_from, talents_goal
            start = {**state, "level": levels["from"]["level"], "phase": levels["from"]["phase"],
                     "talents": talents_from}
            parts.append(planner.cost(start, "avatar", levels["to"]["level"], levels["to"]["phase"], talents_goal))
            if state["owned"]:
                weapon_type = meta.character(state["avatar_id"], state["depot"]).weapon_type
            else:
                weapon_type = (meta.yatta.get(("en", "avatar"), {}).get(state["yatta_id"]) or {}).get("weaponType")
        held = (state or {}).get("weapon") or {}
        if w == "none":  # weapon cleared: no weapon, not even the one the character holds
            weapon_id = ""
        else:
            weapon_id = w or (str(held.get("id")) if state and state["owned"] and held.get("id") else "")
        if weapon_mode and not meta.weapon_info(weapon_id):
            raise PlanError("weapon_not_found")
        if weapon_id and (state or weapon_mode):
            # A copy you own starts where it is now (`wn`); with no `w` that is the weapon the character holds.
            # A weapon picked from All weapons (`w` without `wn`) starts from scratch, even if you own copies.
            now = _pair(wn, 2)
            same = not now and not w and bool(held)
            start_level, start_phase = (now if now else
                                        (held.get("level"), held.get("ascension")) if same else (None, None))
            try:
                wstate = await planner.weapon_state(str(weapon_id), start_level, start_phase)
            except PlanError:
                if weapon_mode:  # nothing else to show
                    raise
                wstate = None
                ctx["weapon_error"] = True
            if wstate:
                wlevels = level_range(wstate, "weapon", wf, wl)
                winfo = meta.weapon_info(weapon_id) or {}
                if same:  # keep the held copy's start when the sliders reload the page, and mark it in the list
                    ctx["w"], ctx["wn"] = str(weapon_id), f"{wstate['level']}-{wstate['phase']}"
                ctx["weapon"] = {"state": wstate, "levels": wlevels, "owned": bool(now) or same,
                                 "name": meta.weapon_name(weapon_id, None, lang).text or f"#{weapon_id}",
                                 "icon": winfo.get("icon"), "rarity": wstate["rarity"]}
                wstart = {**wstate, "level": wlevels["from"]["level"], "phase": wlevels["from"]["phase"]}
                parts.append(planner.cost(wstart, "weapon", wlevels["to"]["level"], wlevels["to"]["phase"]))
        # The weapon list is always there; with a character picked, only its weapon type.
        copies = weapon_copies(presenter, archive, profile["id"], lang)
        every = [x for x in meta.weapon_catalog(lang) if (x["rarity"] or 0) >= 3]
        if weapon_type:
            copies = [x for x in copies if x["type"] == weapon_type]
            every = [x for x in every if x["type"] == weapon_type]
        every.sort(key=lambda x: (-(x["rarity"] or 0), x["name"].casefold()))
        ctx["copies"], ctx["weapons"] = copies, every
        prefetch(request, [x["icon"] for x in (every if wpick == "all" else copies)])
        if parts:
            ctx["result"] = planner.rows(profile["id"], parts, lang)
            prefetch(request, [r["icon"] for r in ctx["result"]["rows"]] + [MORA_ICON])
    except PlanError as exc:
        ctx["error"] = str(exc).split(":", 1)[0]
    return render(request, "calculator_part.html" if part else "calculator.html", **ctx)


ARTIFACT_SORTS = ("cv", "level", "set", "character")
LOCK_STATES = ("locked", "unlocked", "unknown")
SLOT_KEYS = ("flower", "plume", "sands", "goblet", "circlet")


ARTIFACTS_PER_PAGE = 50


@router.get("/p/{uid}/artifacts", response_class=HTMLResponse)
async def artifacts_page(request: Request, uid: str, slot: str = "", set: str = "", main: str = "",
                         sort: str = "cv", where: str = "", char: str = "", rarity: str = "5",
                         lock: str = "", page: str = "1") -> HTMLResponse:
    profile = profile_or_404(request, uid)
    lang = lang_of(request)
    archive = archive_of(request)
    good = archive.good_artifacts(profile["id"])
    every = presenter_of(request).artifacts(archive.list_characters(profile["id"]), lang, good)
    rarities = sorted({a.get("rarity") or 0 for a in every}, reverse=True)
    if rarity != "all" and rarity not in {str(r) for r in rarities}:
        rarity = "5" if 5 in rarities else "all"
    # Sets, main stats and characters on offer follow the rarity, so the counts match what the list shows.
    pool = [a for a in every if rarity == "all" or str(a.get("rarity") or 0) == rarity]
    sets: dict[str, dict[str, Any]] = {}
    for a in pool:
        s = sets.setdefault(str(a.get("set_id")), {"id": a.get("set_id"), "name": a["set_name"], "count": 0})
        s["count"] += 1
    mains = sorted({a["main_key"] for a in pool if a["main_key"]})
    where = where if where in ("worn", "bag") else ""

    def wearer(a: dict[str, Any]) -> str | None:
        """Who wears the piece: the character's latest entry, else the GOOD file."""
        if a.get("holder"):
            return a["holder"]["key"]
        good = a.get("good") or {}
        # A character the archive doesn't have yet has no key; its GOOD name stands in.
        return good.get("key") or (f"good:{good['location']}" if good.get("location") else None)

    wearers: dict[str, str] = {}
    for a in pool:
        if a.get("holder"):
            wearers.setdefault(a["holder"]["key"], a["holder"]["character"])
        elif wearer(a):
            wearers.setdefault(wearer(a), a["good"]["location"])
    char = char if char in wearers else ""
    lock = lock if lock in LOCK_STATES else ""
    shown = [a for a in pool if (not slot or a["slot"] == slot) and (not set or str(a.get("set_id")) == set)
             and (not lock or a["lock_state"] == lock)
             and (not main or a["main_key"] == main)
             and (not where or (where == "worn") == bool(wearer(a)))
             and (not char or wearer(a) == char)]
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
    pages = max(1, -(-len(shown) // ARTIFACTS_PER_PAGE))
    page = min(max(int_param(page) or 1, 1), pages)
    keep = {k: v for k, v in (("slot", slot), ("set", set), ("main", main), ("sort", sort), ("where", where),
                              ("char", char), ("rarity", "" if rarity == "5" else rarity), ("lock", lock)) if v}

    def page_url(n: int) -> str:
        return "?" + urlencode({**keep, "page": n} if n > 1 else keep)

    pager = {"page": page, "pages": pages, "prev": page_url(page - 1) if page > 1 else None,
             "next": page_url(page + 1) if page < pages else None,
             "links": [(n, page_url(n)) for n in range(1, pages + 1)
                       if n in (1, pages) or abs(n - page) <= 2]}
    start = (page - 1) * ARTIFACTS_PER_PAGE
    return render(request, "artifacts.html", profile=profile, artifacts=shown[start:start + ARTIFACTS_PER_PAGE],
                  total=len(shown), pager=pager, slots=SLOT_KEYS, slot=slot, section="artifacts",
                  sets=sorted(sets.values(), key=lambda s: s["name"].casefold()), set_id=set, mains=mains, main=main,
                  sort=sort, sorts=ARTIFACT_SORTS, sort_labels={s: translate(lang, f"art.sort_{s}") for s in ARTIFACT_SORTS},
                  where=where, char=char, chars=sorted(wearers.items(), key=lambda c: c[1].casefold()),
                  rarity=rarity, rarities=rarities, lock=lock, locks=LOCK_STATES,
                  good_count=len(good), good_at=good[0]["imported_at"] if good else None,
                  bag_count=sum(1 for a in every if not a.get("holder")))


GOOD_PAGES = ("artifacts", "weapons", "inventory")


@router.post("/p/{uid}/good")
async def good_upload(request: Request, uid: str, file: UploadFile, back: str = Form("artifacts")) -> RedirectResponse:
    """Read the artifacts and weapons of a GOOD file. Replaces the previous GOOD import of this profile.
    The same import feeds the Artifacts and Weapons pages, the GOOD export and MCP, whichever page it came from."""
    profile = profile_or_404(request, uid)
    target = f"/p/{uid}/{back if back in GOOD_PAGES else 'artifacts'}"
    raw = await file.read(MAX_GOOD_BYTES + 1)
    if len(raw) > MAX_GOOD_BYTES:
        return redirect(target, err="good_invalid")
    meta = presenter_of(request).meta
    try:
        doc = json.loads(raw.decode("utf-8-sig"))
        arts, skipped_arts = parse_good_artifacts(meta, doc)
        weapons, skipped_weapons = parse_good_weapons(meta, doc)
        materials, skipped_materials = parse_good_materials(doc)
    except (GoodImportError, ValueError, UnicodeDecodeError):
        return redirect(target, err="good_invalid")
    has_arts, has_weapons = isinstance(doc.get("artifacts"), list), isinstance(doc.get("weapons"), list)
    if not (has_arts or has_weapons or materials is not None):
        return redirect(target, err="good_invalid")
    archive_of(request).replace_good(profile["id"], arts if has_arts else None, weapons if has_weapons else None,
                                     materials)
    catalog = {m["key"]: m["icon"] for m in meta.material_catalog("en")}
    icons = [a["icon"] for a in arts] + [i for i in ((meta.weapon_info(w["weapon_id"]) or {}).get("icon")
                                                     for w in weapons) if i]
    icons += [catalog[k] for k in materials or {} if catalog.get(k)]
    task = asyncio.create_task(request.app.state.images.prefetch(icons))
    request.app.state.background.add(task)
    task.add_done_callback(request.app.state.background.discard)
    return redirect(target, ok="good_imported", arts=str(len(arts)), weapons=str(len(weapons)),
                    materials=str(len(materials or {})),
                    left=str(len(skipped_arts) + len(skipped_weapons) + len(skipped_materials)))


@router.post("/p/{uid}/good/delete")
async def good_delete(request: Request, uid: str, back: str = Form("artifacts")) -> RedirectResponse:
    profile = profile_or_404(request, uid)
    archive_of(request).delete_good(profile["id"])
    return redirect(f"/p/{uid}/{back if back in GOOD_PAGES else 'artifacts'}", ok="good_deleted")


@router.post("/p/{uid}/refresh")
async def refresh(request: Request, uid: str) -> RedirectResponse:
    profile_or_404(request, uid)
    return refresh_redirect(uid, await archive_of(request).refresh(uid))


@router.post("/p/{uid}/delete")
async def delete_profile(request: Request, uid: str) -> RedirectResponse:
    archive_of(request).delete_profile(uid)
    return redirect("/", ok="profile_deleted")


def _moment(stamp: str) -> datetime:
    """A stored timestamp to the second (refreshes keep microseconds, GOOD imports don't), comparable."""
    return datetime.fromisoformat(stamp).replace(microsecond=0)


def good_mismatch(good: list[dict[str, Any]], worn: list[dict[str, Any]],
                  names: dict[str, tuple[str, str]], key: str, fetched_at: str) -> dict[str, Any] | None:
    """Slots where the GOOD file puts other pieces on this character than its latest entry shows.

    None when the GOOD file is not newer than the snapshot (the snapshot is then the newer side), or when it
    shows nothing on the character (not in the file, or nothing imported): then
    there is nothing to compare with. Character data never comes from the GOOD file, so this page keeps
    showing the entry until a refresh or a HoYoLAB import brings a newer one.
    """
    keys = {g for g, (_, ck) in names.items() if ck == key}
    on_char = {a["slot"]: a for a in good
               if ("Traveler" if (a.get("location") or "").startswith("Traveler") else a.get("location")) in keys}
    if not on_char or _moment(good[0]["imported_at"]) < _moment(fetched_at):
        return None
    # Scanners often export only some rarities (5-star by default in Irminsul). A worn piece of a rarity the
    # file has none of can't be in it, so its slot being empty in the file says nothing.
    rarities = {a.get("rarity") for a in good}
    worn_by_slot = {a["slot"]: a for a in worn if a["slot"] in on_char or a.get("rarity") in rarities}
    slots = [s for s in SLOT_KEYS if (s in on_char) != (s in worn_by_slot)
             or (s in on_char and not same_artifact(on_char[s], worn_by_slot[s]))]
    return {"slots": slots, "imported_at": good[0]["imported_at"]} if slots else None


@router.get("/p/{uid}/c/{key}", response_class=HTMLResponse)
async def character_page(request: Request, uid: str, key: str, snapshot: str | None = None) -> HTMLResponse:
    archive, presenter, lang = archive_of(request), presenter_of(request), lang_of(request)
    profile = profile_or_404(request, uid)
    char = archive.get_character(profile["id"], key)
    if not char:
        raise HTTPException(404)
    snaps = archive.snapshots(profile["id"], key)
    wanted = int_param(snapshot)
    current = next((s for s in snaps if s["id"] == wanted), snaps[0]) if wanted else snaps[0]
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
    is_current = current["id"] == snaps[0]["id"] and not (this and this["traveler_active"] is False)
    good_arts = archive.good_artifacts(profile["id"]) if is_current else None
    view = presenter.detail(current["data"], lang, current["raw"], good_arts)
    if view["element_unknown"]:
        # An older entry from before the element was carried over: use the element another entry reports.
        known = element_key(None, {"picked_element": archive.known_element(profile["id"], key)})
        if known:
            view.update(element=known, element_unknown=False)
    good_differs = None
    if is_current:
        good_differs = good_mismatch(good_arts, current["data"].get("artifacts", []),
                                     presenter.good_names(archive.list_characters(profile["id"]), lang), key,
                                     current["fetched_at"])
        if good_differs:
            good_differs["slot_names"] = [translate(lang, f"slot.{s}") for s in good_differs["slots"]]
    return render(
        request, "character.html", profile=profile, char=char, key=key, traveler=traveler,
        good_differs=good_differs,
        view=view, snapshot=current, latest=current["id"] == snaps[0]["id"],
        history=history, tags=archive.list_tags(profile["id"]), char_tags=char_tags,
        note=archive.get_note(profile["id"], key),
    )


@router.post("/p/{uid}/c/{key}/tags")
async def character_tags(request: Request, uid: str, key: str) -> RedirectResponse:
    archive = archive_of(request)
    profile = profile_or_404(request, uid)
    form = await request.form()
    wanted = {int(v) for v in form.getlist("tag") if re.fullmatch(r"[0-9]+", str(v))}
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
    audit = archive.audit(profile["id"])
    for a in audit:
        a["text"] = audit_text(a, names, lang)
    return render(request, "tags.html", profile=profile, tags=archive.list_tags(profile["id"]),
                  audit=audit, names=names, section="tags")


def audit_text(row: dict, names: dict[str, str], lang: str) -> str:
    """One line of the tag history: who did what to which tag (and character)."""
    action, tag, detail = row["action"], row["tag_name"], row.get("detail") or {}
    if action in ("add", "remove"):
        return translate(lang, f"tags.action.{action}", tag=tag,
                         character=names.get(row["char_key"], "#" + str(row["char_key"])))
    if action == "delete":
        return translate(lang, "tags.action.delete", tag=tag, n=len(detail.get("members", [])))
    if action == "create" and row["source"] == "undo":
        return translate(lang, "tags.action.restore", tag=tag)  # undoing a deletion
    if action == "update":
        before, after = detail.get("before", {}), detail.get("after", {})
        parts = []
        if before.get("name") != after.get("name"):
            parts.append(translate(lang, "tags.change.name", old=before.get("name"), new=after.get("name")))
        if before.get("color") != after.get("color"):
            parts.append(translate(lang, "tags.change.color"))
        if before.get("description") != after.get("description"):
            parts.append(translate(lang, "tags.change.description"))
        return translate(lang, "tags.action.update", tag=tag, changes=", ".join(parts))
    return translate(lang, f"tags.action.{action}", tag=tag)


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
    try:
        archive_of(request).undo(profile["id"], audit_id)
    except ArchiveError as exc:
        return redirect(f"/p/{uid}/tags", err=exc.code)
    return redirect(f"/p/{uid}/tags", ok="undone")


@router.get("/p/{uid}/export/good.json")
async def good_json(request: Request, uid: str) -> Response:
    profile = profile_or_404(request, uid)
    archive = archive_of(request)
    items = archive.list_characters(profile["id"])
    free, matched = match_weapons(archive.good_weapons(profile["id"]), items)
    bag, worn_good = match_artifacts(archive.good_artifacts(profile["id"]), worn_pieces(items))
    good, _ = export_good(presenter_of(request).meta, items, free, bag,
                          {k: bool(w.get("lock")) for k, w in matched.items()}, worn_good,
                          archive.inventory(profile["id"]))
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
    return {int(v) for v in form.getlist("profile") if re.fullmatch(r"[0-9]+", str(v))}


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


def _login_page(request: Request, status: int = 200, **ctx: Any) -> HTMLResponse:
    ctx.setdefault("next", safe_next(request.query_params.get("next")))
    ctx.setdefault("user", "")
    ctx.setdefault("error", None)
    ctx.setdefault("left", None)
    ctx.setdefault("wait", None)
    wait = request.app.state.login_limiter.locked_for(client_ip(request))
    if wait and ctx["wait"] is None:
        ctx["wait"] = minutes(wait)
    response = no_store(render(request, "login.html", **ctx))
    response.status_code = status if not ctx["wait"] else 429
    return response


def client_ip(request: Request) -> str:
    return request.client.host if request.client else ""


@router.get("/login", response_model=None)
async def login_page(request: Request) -> Response:
    settings = request.app.state.settings
    if not settings.web_password or session_ok(request.cookies.get(COOKIE), settings.web_user, settings.web_password):
        return RedirectResponse(safe_next(request.query_params.get("next")), status_code=303)
    return _login_page(request)


@router.post("/login", response_model=None)
async def login(request: Request, username: str = Form(""), password: str = Form(""),
                next: str = Form("/")) -> Response:
    settings = request.app.state.settings
    target = safe_next(next)
    if not settings.web_password:
        return RedirectResponse(target, status_code=303)
    limiter = request.app.state.login_limiter
    ip = client_ip(request)
    if limiter.locked_for(ip):
        return _login_page(request, next=target, user=username)
    if credentials_ok(settings.web_user, settings.web_password, username, password):
        limiter.success(ip)
        response = RedirectResponse(target, status_code=303)
        response.set_cookie(COOKIE, make_session(settings.web_user, settings.web_password),
                            max_age=SESSION_DAYS * 86400, httponly=True, samesite="lax",
                            secure=request.url.scheme == "https")
        return response
    left = limiter.fail(ip)
    if not left:
        return _login_page(request, next=target, user=username, wait=minutes(limiter.lock))
    return _login_page(request, 401, next=target, user=username, error=True,
                       left=left if left <= WARN_AT else None, lock_minutes=minutes(limiter.lock))


@router.post("/logout")
async def logout() -> RedirectResponse:
    response = RedirectResponse("/login", status_code=303)
    response.delete_cookie(COOKIE)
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
    uids = [str(u) for u in form.getlist("uid") if re.fullmatch(r"[0-9]+", str(u))]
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
        if not re.fullmatch(r"[0-9]+", uid):
            raise HoyolabError("no_account")
        body = await hoyolab.characters(parse_cookie(text), uid)
    except HoyolabError as exc:
        return no_store(render(request, "hoyolab.html", cookie=text, accounts=None, error=exc,
                                       error_text=translate(lang_of(request), f"err.hoyolab_{exc.code}")))
    payload = json.dumps({"source": "hoyolab character/detail", "uid": uid, "data": body}, ensure_ascii=False, indent=1)
    return no_store(Response(payload, media_type="application/json", headers={
        "Content-Disposition": f'attachment; filename="hoyolab-{uid}.json"'}))
