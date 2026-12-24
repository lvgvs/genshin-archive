"""Enka.Network client and showcase parser.

The parser keeps IDs, text hashes and raw level maps rather than resolved names, so that
metadata that arrives later (for example a newly released character) can still be applied
to old snapshots.
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any

import httpx

UID_RE = re.compile(r"^[0-9]{9,10}$")

# fightPropMap id -> panel key
PANEL_PROPS = {
    "2000": "hp",
    "2001": "atk",
    "2002": "def",
    "28": "em",
    "20": "crit_rate",
    "22": "crit_dmg",
    "23": "energy_recharge",
    "26": "healing",
    "30": "physical_dmg",
    "40": "pyro_dmg",
    "41": "electro_dmg",
    "42": "hydro_dmg",
    "43": "dendro_dmg",
    "44": "anemo_dmg",
    "45": "geo_dmg",
    "46": "cryo_dmg",
}

SLOTS = {
    "EQUIP_BRACER": "flower",
    "EQUIP_NECKLACE": "plume",
    "EQUIP_SHOES": "sands",
    "EQUIP_RING": "goblet",
    "EQUIP_DRESS": "circlet",
}
SLOT_ORDER = list(SLOTS.values())

ERRORS = {
    400: "invalid_uid",
    404: "uid_not_found",
    424: "maintenance",
    429: "rate_limited",
    500: "enka_error",
    503: "enka_unavailable",
}


class EnkaError(Exception):
    def __init__(self, code: str, status: int | None = None, detail: str = ""):
        super().__init__(f"{code} ({status}) {detail}".strip())
        self.code = code
        self.status = status


def valid_uid(uid: str) -> bool:
    return bool(UID_RE.match(uid or ""))


async def fetch_profile(client: httpx.AsyncClient, base: str, uid: str, user_agent: str) -> dict[str, Any]:
    if not valid_uid(uid):
        raise EnkaError("invalid_uid")
    try:
        response = await client.get(f"{base}/api/uid/{uid}", headers={"User-Agent": user_agent}, timeout=30)
    except httpx.HTTPError as exc:
        raise EnkaError("network_error", None, str(exc)) from exc
    if response.status_code != 200:
        raise EnkaError(ERRORS.get(response.status_code, "enka_error"), response.status_code)
    try:
        return response.json()
    except ValueError as exc:
        raise EnkaError("bad_response", 200) from exc


def _int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _prop(prop_map: dict[str, Any], key: str) -> int:
    entry = prop_map.get(key) or {}
    return _int(entry.get("val", entry.get("ival")))


def parse_avatar(avatar: dict[str, Any]) -> dict[str, Any]:
    prop_map = avatar.get("propMap") or {}
    fight = avatar.get("fightPropMap") or {}
    data: dict[str, Any] = {
        "avatar_id": str(avatar["avatarId"]),
        "depot": avatar.get("skillDepotId"),
        "costume_id": avatar.get("costumeId"),
        "level": _prop(prop_map, "4001"),
        "ascension": _prop(prop_map, "1002"),
        "constellation": len(avatar.get("talentIdList") or []),
        "friendship": _int((avatar.get("fetterInfo") or {}).get("expLevel"), 0),
        "skill_levels": {str(k): _int(v) for k, v in (avatar.get("skillLevelMap") or {}).items()},
        "skill_extra": {str(k): _int(v) for k, v in (avatar.get("proudSkillExtraLevelMap") or {}).items()},
        "panel": {key: round(float(fight[pid]), 4) for pid, key in PANEL_PROPS.items() if pid in fight},
        "weapon": None,
        "artifacts": [],
    }
    for equip in avatar.get("equipList") or []:
        flat = equip.get("flat") or {}
        if flat.get("itemType") == "ITEM_WEAPON":
            weapon = equip.get("weapon") or {}
            stats = flat.get("weaponStats") or []
            affix = weapon.get("affixMap") or {}
            data["weapon"] = {
                "id": equip.get("itemId"),
                "name_hash": flat.get("nameTextMapHash"),
                "icon": flat.get("icon"),
                "rarity": flat.get("rankLevel"),
                "level": _int(weapon.get("level"), 1),
                "ascension": _int(weapon.get("promoteLevel"), 0),
                "refinement": (_int(next(iter(affix.values()), 0)) + 1) if affix else 1,
                "base_atk": next((s.get("statValue") for s in stats if s.get("appendPropId") == "FIGHT_PROP_BASE_ATTACK"), None),
                "substat": next(
                    ({"prop": s.get("appendPropId"), "value": s.get("statValue")}
                     for s in stats if s.get("appendPropId") != "FIGHT_PROP_BASE_ATTACK"),
                    None,
                ),
            }
        elif flat.get("itemType") == "ITEM_RELIQUARY":
            relic = equip.get("reliquary") or {}
            main = flat.get("reliquaryMainstat") or {}
            data["artifacts"].append({
                "slot": SLOTS.get(flat.get("equipType", ""), flat.get("equipType")),
                "set_id": flat.get("setId"),
                "set_hash": flat.get("setNameTextMapHash"),
                "icon": flat.get("icon"),
                "rarity": flat.get("rankLevel"),
                "level": max(_int(relic.get("level"), 1) - 1, 0),
                "main": {"prop": main.get("mainPropId"), "value": main.get("statValue")},
                "subs": [
                    {"prop": s.get("appendPropId"), "value": s.get("statValue")}
                    for s in flat.get("reliquarySubstats") or []
                ],
                "rolls": len(relic.get("appendPropIdList") or []),
            })
    data["artifacts"].sort(key=lambda a: SLOT_ORDER.index(a["slot"]) if a["slot"] in SLOT_ORDER else 99)
    return data


TRAVELER_AVATARS = ("10000005", "10000007")


def char_key(data: dict[str, Any]) -> str:
    """Archive key of a parsed avatar. The Traveler shares one avatar ID across elements, so the
    element's skill depot is part of the key (``10000005-504``)."""
    aid = str(data["avatar_id"])
    if aid in TRAVELER_AVATARS and data.get("depot") is not None:
        return f"{aid}-{data['depot']}"
    return aid


def build_hash(data: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def player_info(payload: dict[str, Any]) -> dict[str, Any]:
    info = payload.get("playerInfo") or {}
    return {
        "nickname": info.get("nickname"),
        "level": info.get("level"),
        "world_level": info.get("worldLevel"),
        "signature": info.get("signature"),
        "showcase_ids": [str(a.get("avatarId")) for a in info.get("showAvatarInfoList") or []],
    }
