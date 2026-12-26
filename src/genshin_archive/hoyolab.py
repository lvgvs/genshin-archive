"""Optional HoYoLAB source, through genshin.py (MIT).

HoYoLAB has no public API. genshin.py talks to the endpoints the HoYoLAB website uses, so this can stop
working when HoYoLAB changes them. It is only used when the user starts it, with a cookie they paste;
the cookie is never written to disk.
"""

from __future__ import annotations

import inspect
import re
from typing import Any

# Cookies HoYoLAB sets after login. ltuid_v2 + ltoken_v2 are enough for the battle chronicle; the
# others are kept when present because genshin.py uses them for some account lookups.
COOKIE_KEYS = ("ltuid_v2", "ltoken_v2", "ltmid_v2", "account_id_v2", "account_mid_v2", "cookie_token_v2")
REQUIRED = ("ltuid_v2", "ltoken_v2")
GENSHIN_BIZ = "hk4e_global"


class HoyolabError(Exception):
    """`code` is a locale key suffix (err.hoyolab_<code>)."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(code)
        self.code = code
        self.detail = detail


def parse_cookie(text: str) -> dict[str, str]:
    """Pick the HoYoLAB cookies out of whatever the user pasted: a `Cookie:` header, `document.cookie`
    output, or rows copied from the browser's cookie table (name, tab, value, ...)."""
    found: dict[str, str] = {}
    text = (text or "").strip()
    if text.lower().startswith("cookie:"):
        text = text[7:]
    for line in re.split(r"[\r\n]+", text):
        if "\t" in line:  # a row from the DevTools cookie table
            cells = [c.strip() for c in line.split("\t")]
            if len(cells) >= 2 and cells[0] in COOKIE_KEYS:
                found[cells[0]] = cells[1]
            continue
        for part in line.split(";"):
            name, sep, value = part.partition("=")
            name = name.strip()
            if sep and name in COOKIE_KEYS:
                found[name] = value.strip().strip('"')
    missing = [k for k in REQUIRED if not found.get(k)]
    if missing:
        raise HoyolabError("cookie_missing", ", ".join(missing))
    if not (found["ltuid_v2"].isascii() and found["ltuid_v2"].isdigit()):
        raise HoyolabError("cookie_missing", "ltuid_v2")
    return found


def _client(cookies: dict[str, str], lang: str = "en-us") -> Any:
    import genshin

    return genshin.Client(cookies, lang=lang, game=genshin.Game.GENSHIN)


def _translate(exc: Exception) -> HoyolabError:
    import aiohttp
    import genshin

    errors = genshin.errors
    if isinstance(exc, errors.InvalidCookies):
        return HoyolabError("cookie_invalid")
    if isinstance(exc, (errors.GeetestError, errors.DailyGeetestTriggered)) or getattr(exc, "retcode", None) in (
        1034, 10035, 5003, 10041
    ):
        return HoyolabError("verification")
    if isinstance(exc, errors.DataNotPublic):
        return HoyolabError("not_public")
    if isinstance(exc, (errors.TooManyRequests, errors.VisitsTooFrequently)):
        return HoyolabError("rate_limited")
    if isinstance(exc, errors.GenshinException):
        return HoyolabError("unavailable", f"{getattr(exc, 'retcode', '')} {getattr(exc, 'msg', '')}".strip())
    if isinstance(exc, (aiohttp.ClientError, TimeoutError)):
        return HoyolabError("network")
    return HoyolabError("unavailable", type(exc).__name__)


async def accounts(cookies: dict[str, str]) -> list[dict[str, Any]]:
    """Genshin accounts on this HoYoLAB login (one per server)."""
    try:
        rows = await _client(cookies).get_game_accounts()
    except Exception as exc:  # noqa: BLE001 - every failure is reported to the user as one message
        raise _translate(exc) from exc
    result = [
        {"uid": str(a.uid), "nickname": a.nickname, "level": a.level, "server": a.server_name}
        for a in rows if getattr(a, "game_biz", "") == GENSHIN_BIZ
    ]
    if not result:
        raise HoyolabError("no_account")
    return result


def _raw_kwarg(method: Any) -> dict[str, bool]:
    params = inspect.signature(method).parameters
    return {"return_raw_data": True} if "return_raw_data" in params else {"raw": True}


async def nickname(cookies: dict[str, str], uid: str) -> dict[str, Any] | None:
    """The account row for one UID, or None when it isn't on this login."""
    return next((a for a in await accounts(cookies) if a["uid"] == str(uid)), None)


async def characters(cookies: dict[str, str], uid: str) -> dict[str, Any]:
    """Raw `character/detail` for every character on the account: weapons, equipped artifacts with
    substats and upgrade counts, talents, constellations and stats."""
    client = _client(cookies)
    try:
        method = client.get_genshin_detailed_characters
        return dict(await method(int(uid), **_raw_kwarg(method)))
    except Exception as exc:  # noqa: BLE001
        raise _translate(exc) from exc
