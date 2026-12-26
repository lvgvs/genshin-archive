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

UID_RE = re.compile(r"^[0-9]{9,10}\Z")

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


# Server from the digits before the last eight, the same rule genshin.py uses (utility/uid.py).
SERVERS = {"1": "cn", "2": "cn", "3": "cn", "5": "cn_bilibili", "6": "america", "7": "europe", "8": "asia",
           "18": "asia", "9": "tw_hk_mo"}


def server_of(uid: str | int | None) -> str | None:
    """Server key of a UID ("europe"), or None when the prefix isn't a known server."""
    text = str(uid or "")
    return SERVERS.get(text[:-8]) if len(text) > 8 else None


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
        "profile_picture": (info.get("profilePicture") or {}).get("id"),
        "showcase_ids": [str(a.get("avatarId")) for a in info.get("showAvatarInfoList") or []],
    }


# appendPropIdList entries are <depot><prop><tier>, e.g. 501243 = 5-star depot, EM (24), tier 3 of 4.
AFFIX_PROPS = {2: "FIGHT_PROP_HP", 3: "FIGHT_PROP_HP_PERCENT", 5: "FIGHT_PROP_ATTACK", 6: "FIGHT_PROP_ATTACK_PERCENT",
               8: "FIGHT_PROP_DEFENSE", 9: "FIGHT_PROP_DEFENSE_PERCENT", 20: "FIGHT_PROP_CRITICAL",
               22: "FIGHT_PROP_CRITICAL_HURT", 23: "FIGHT_PROP_CHARGE_EFFICIENCY", 24: "FIGHT_PROP_ELEMENT_MASTERY"}


def substat_upgrades(raw: dict[str, Any] | None) -> dict[str, list[int | None]]:
    """Per artifact slot, how many times each substat was upgraded (0 = only its first roll), in the
    order of the substats. Read from the raw roll list, so it works for every stored snapshot.
    A substat whose rolls can't be told apart gets None. HoYoLAB snapshots carry the count directly."""
    from .hoyolab_convert import is_hoyolab
    from .hoyolab_convert import substat_upgrades as hoyolab_upgrades

    if is_hoyolab(raw):
        return hoyolab_upgrades(raw)  # type: ignore[arg-type]
    out: dict[str, list[int | None]] = {}
    for equip in (raw or {}).get("equipList") or []:
        relic, flat = equip.get("reliquary"), equip.get("flat") or {}
        if not relic:
            continue
        counts: dict[str, int] = {}
        for affix in relic.get("appendPropIdList") or []:
            prop = AFFIX_PROPS.get(_int(affix, 0) // 10 % 100)
            if prop:
                counts[prop] = counts.get(prop, 0) + 1
        out[SLOTS.get(flat.get("equipType", ""), flat.get("equipType"))] = [
            counts[s.get("appendPropId")] - 1 if counts.get(s.get("appendPropId")) else None
            for s in flat.get("reliquarySubstats") or []
        ]
    return out
