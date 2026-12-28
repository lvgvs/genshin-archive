"""Upgrade plans for the calculator page and MCP: a character and/or a weapon from their current (or starting)
state to a target, with every item's owned / required / missing count from the GOOD material scan."""

from __future__ import annotations

import re
from typing import Any

from .enka import TRAVELER_AVATARS
from .i18n import translate
from .materials import TYPE_ORDER, section_of, shortfall, type_group
from .meta import MORA_ICON, MetaStore
from .presenter import MANNEQUIN_IDS, Presenter, element_key, talents
from .upgrade import CostError, calculate, targets

TRAVELER_ELEMENTS = ("anemo", "geo", "electro", "dendro", "hydro", "pyro", "cryo")


def free_upgrades(avatar_id: str) -> bool:
    """Manekin and Manekina cost nothing to level, ascend or raise talents: the game does it for free."""
    return str(avatar_id).split("-")[0] in MANNEQUIN_IDS


class PlanError(ValueError):
    """A character, weapon or target the plan can't use; the message says which."""


def _norm(s: str) -> str:
    return re.sub(r"[\W_]+", "", (s or "").casefold())


def find_avatar(meta: MetaStore, query: str) -> str | None:
    """Project Amber character ID by English or Turkish name or ID: "Hu Tao" -> "10000046",
    "Traveler (Anemo)" -> "10000005-anemo"."""
    q = _norm(query)
    for lang in ("en", "tr"):
        for aid, a in meta.yatta.get((lang, "avatar"), {}).items():
            names = [a.get("name") or ""]
            if "-" in str(aid):
                names.append(f"{a.get('name')}{aid.split('-', 1)[1]}")
            if str(aid) == query.strip() or any(_norm(n) == q for n in names if n):
                return str(aid)
    return None


def find_weapon(meta: MetaStore, query: str) -> str | None:
    q = _norm(query)
    for lang in ("en", "tr"):
        for w in meta.weapon_catalog(lang):
            if w["id"] == query.strip() or _norm(w["name"]) == q:
                return w["id"]
    return None


def avatar_catalog(meta: MetaStore, lang: str) -> list[dict[str, Any]]:
    """Every character Project Amber lists, for the calculator's picker."""
    local = meta.yatta.get((lang, "avatar"), {})
    out = []
    for aid, a in meta.yatta.get(("en", "avatar"), {}).items():
        # One Traveler entry for every element and gender; Manekin and Manekina level up for free.
        if not a.get("name") or str(aid).startswith(TRAVELER_AVATARS) or free_upgrades(aid):
            continue
        name = (local.get(str(aid)) or {}).get("name") or a["name"]
        out.append({"id": str(aid), "name": name, "rarity": a.get("rank"), "icon": a.get("icon"),
                    "element": element_key(a.get("element")), "special": False})
    out.append({"id": "traveler", "name": translate(lang, "calc.traveler"), "rarity": 5,
                "icon": "UI_AvatarIcon_PlayerGirl", "icons": ["UI_AvatarIcon_PlayerBoy", "UI_AvatarIcon_PlayerGirl"],
                "element": None, "special": False})
    return sorted(out, key=lambda a: a["name"].casefold())


class Planner:
    def __init__(self, archive: Any, presenter: Presenter):
        self.archive = archive
        self.presenter = presenter
        self.meta = presenter.meta

    async def _info(self, kind: str, yatta_id: str) -> dict[str, Any]:
        info = await self.meta.cost_info(self.archive.client, kind, yatta_id)
        if not info or not info.get("promote"):
            raise PlanError(f"costs_unavailable: Project Amber has no upgrade costs for {kind} {yatta_id} yet")
        return info

    def owned_character(self, profile_id: int, char_key: str) -> dict[str, Any] | None:
        return next((c for c in self.archive.list_characters(profile_id) if c["char_key"] == char_key), None)

    async def character_state(self, profile_id: int, *, char_key: str | None = None,
                              avatar: str | None = None) -> dict[str, Any]:
        """Where a character starts: its latest snapshot when archived, else level 1 with talents at 1."""
        item = self.owned_character(profile_id, char_key) if char_key else None
        if char_key and not item:
            raise PlanError(f"character_not_found: {char_key}")
        if item:
            data = item["data"]
            yatta_id = self.meta.avatar_yatta_id(data["avatar_id"], data.get("depot"))
            info = self.meta.character(data["avatar_id"], data.get("depot"))
            base = [t["base"] for t in talents(data, info.skill_order, info.proud_map)] or [1, 1, 1]
            level = int(data.get("level") or 1)
            phase = data.get("ascension")
            if phase is None:
                phase = next((p for p, cap in enumerate((20, 40, 50, 60, 70, 80, 90)) if cap >= min(level, 90)), 6)
            name = self.presenter.char_name(data, "en")[0]
            state = {"owned": True, "char_key": char_key, "yatta_id": yatta_id, "level": level, "phase": int(phase),
                     "talents": (base + [1, 1, 1])[:3], "weapon": data.get("weapon"), "name_en": name,
                     "avatar_id": data["avatar_id"], "depot": data.get("depot")}
        else:
            if not avatar:
                raise PlanError("character_required")
            state = {"owned": False, "char_key": None, "yatta_id": avatar, "level": 1, "phase": 0,
                     "talents": [1, 1, 1], "weapon": None, "name_en": None}
        state["info"] = await self._info("avatar", state["yatta_id"])
        state["rarity"] = state["info"].get("rarity")
        return state

    def travelers(self, profile_id: int) -> list[dict[str, Any]]:
        return [c for c in self.archive.list_characters(profile_id) if str(c["data"]["avatar_id"]) in TRAVELER_AVATARS]

    async def traveler_state(self, profile_id: int, element: str) -> dict[str, Any]:
        """The Traveler with one element. Level, ascension and weapon are shared by every element in game, so
        they come from the newest Traveler entry; talents only from that element's own entry. Without one, the
        talents start at 1 and `talents_known` is False."""
        if element not in TRAVELER_ELEMENTS:
            raise PlanError(f"character_not_found: Traveler ({element})")
        items = self.travelers(profile_id)
        if not items:
            state = await self.character_state(profile_id, avatar=f"{TRAVELER_AVATARS[1]}-{element}")
            return {**state, "traveler": True, "talents_known": False}
        newest = max(items, key=lambda c: c["fetched_at"])
        aid = str(newest["data"]["avatar_id"])
        own = next((c for c in items if self.meta.avatar_yatta_id(aid, c["data"].get("depot")) == f"{aid}-{element}"),
                   None)
        base = await self.character_state(profile_id, char_key=newest["char_key"])
        active = next((c for c in items if c.get("traveler_active")), newest)
        talents_now = (await self.character_state(profile_id, char_key=own["char_key"]))["talents"] if own else [1, 1, 1]
        state = {**base, "char_key": own["char_key"] if own else None, "yatta_id": f"{aid}-{element}",
                 "talents": talents_now, "talents_known": own is not None, "weapon": active["data"].get("weapon"),
                 "traveler": True}
        state["info"] = await self._info("avatar", state["yatta_id"])
        return state

    async def weapon_state(self, weapon_id: str, level: int | None = None, phase: int | None = None) -> dict[str, Any]:
        info = await self._info("weapon", weapon_id)
        rarity = info.get("rarity") or (self.meta.weapon_info(weapon_id) or {}).get("rarity") or 5
        return {"id": weapon_id, "level": int(level or 1), "phase": int(phase or 0), "rarity": rarity, "info": info}

    def options(self, state: dict[str, Any], kind: str) -> list[dict[str, Any]]:
        return targets(state["info"], kind, state["level"], state["phase"])

    def cost(self, state: dict[str, Any], kind: str, target_level: int | None, target_phase: int | None = None,
             target_talents: list[int] | None = None) -> dict[str, Any]:
        try:
            return calculate(kind, state["info"], level=state["level"], phase=state["phase"],
                             target_level=target_level or state["level"], target_phase=target_phase,
                             rarity=state.get("rarity") or 5, talents=state.get("talents"),
                             target_talents=target_talents)
        except CostError as exc:
            raise PlanError(f"invalid_target: {exc}. Targets can't be lower than the current state; above 90 only "
                            "95 and 100 exist; talents go up to 10.") from exc

    def rows(self, profile_id: int, parts: list[dict[str, Any]], lang: str) -> dict[str, Any]:
        """Merge costs into owned / required / missing rows. Lower tiers are crafted up 3 to 1 where that
        family has a recipe; each item is counted once."""
        need: dict[str, int] = {}
        mora = 0
        for part in parts:
            mora += part["mora"]
            for item, n in part["items"].items():
                need[item] = need.get(item, 0) + n
        catalog = self.meta.material_by_id(lang)
        inventory = self.archive.inventory(profile_id)
        owned = {mid: inventory.get(m["key"], 0) for mid, m in catalog.items()}
        info = self.archive.inventory_info(profile_id)
        result = shortfall(need, owned, self.meta.material_families())
        order = {t: n for n, t in enumerate(TYPE_ORDER)}
        rows = []
        for mid, row in result.items():
            item = catalog.get(mid) or {"id": mid, "key": None, "name": f"#{mid}", "icon": None, "rarity": None,
                                        "type": None}
            rows.append({"id": mid, "key": item["key"], "name": item["name"], "icon": item["icon"],
                         "rarity": item["rarity"], "type": type_group(item), "section": section_of(item), **row,
                         # GOOD files carry no Masterless Stella Fortuna; its count is unknown, not zero.
                         "known": bool(info["uploaded_at"]) and (item["key"] in inventory
                                                                 or item["key"] != "MasterlessStellaFortuna")})
        rows.sort(key=lambda r: (order.get(r["type"], 99), r["rarity"] or 0, r["id"]))
        return {"rows": rows, "mora": mora, "mora_icon": MORA_ICON, "inventory_at": info["uploaded_at"],
                "short": sum(1 for r in rows if r["known"] and r["missing"]),
                "unknown": sum(1 for r in rows if not r["known"])}
