"""Interface translations. Game names come from the metadata sources, not from here."""

from __future__ import annotations

import json
from functools import lru_cache
from importlib import resources

LANGS = ("en", "tr")
DEFAULT_LANG = "en"


@lru_cache
def catalog(lang: str) -> dict[str, str]:
    text = resources.files("genshin_archive").joinpath(f"locales/{lang}.json").read_text(encoding="utf-8")
    return json.loads(text)


def translate(lang: str, key: str, **kwargs: object) -> str:
    text = catalog(lang).get(key) or catalog(DEFAULT_LANG).get(key) or key
    if kwargs:
        try:
            return text.format(**kwargs)
        except (KeyError, IndexError, ValueError):
            return text
    return text


def pick_lang(cookie: str | None, accept_language: str | None) -> str:
    if cookie in LANGS:
        return cookie  # type: ignore[return-value]
    for part in (accept_language or "").split(","):
        code = part.split(";")[0].strip().lower()[:2]
        if code in LANGS:
            return code
    return DEFAULT_LANG
