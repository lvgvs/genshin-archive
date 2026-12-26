"""English and Turkish must stay in step: same interface keys, same placeholders, same README layout."""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCALES = ROOT / "src" / "genshin_archive" / "locales"
PLACEHOLDER = re.compile(r"\{(\w+)\}")


def load(lang: str) -> dict[str, str]:
    return json.loads((LOCALES / f"{lang}.json").read_text(encoding="utf-8"))


def test_locales_have_same_keys():
    en, tr = load("en"), load("tr")
    assert set(en) == set(tr), f"missing in tr: {set(en) - set(tr)}, missing in en: {set(tr) - set(en)}"


def test_locales_have_same_placeholders():
    en, tr = load("en"), load("tr")
    bad = [k for k in en if sorted(PLACEHOLDER.findall(en[k])) != sorted(PLACEHOLDER.findall(tr[k]))]
    assert not bad


def test_locales_have_no_empty_strings():
    for lang in ("en", "tr"):
        assert all(v.strip() for v in load(lang).values()), lang


def test_template_keys_exist():
    en = load("en")
    used = set()
    for path in (ROOT / "src" / "genshin_archive" / "templates").glob("*.html"):
        used |= set(re.findall(r"t\('([a-z_]+\.[a-z_.]+)'", path.read_text(encoding="utf-8")))
    assert not {k for k in used if not k.endswith(".") and k not in en}


def readme_shape(text: str) -> dict[str, object]:
    code = re.findall(r"```.*?```", text, re.S)
    return {
        "headings": [len(m) for m in re.findall(r"^(#+) ", text, re.M)],
        "table_rows": len(re.findall(r"^\|", text, re.M)),
        "list_items": len(re.findall(r"^(?:- |\d+\. )", text, re.M)),
        "callouts": re.findall(r"^> \[!(\w+)\]", text, re.M),
        "code_blocks": code,
        "links": sorted(readme_link(u) for u in re.findall(r"\]\((https?://[^)]+)\)", text)),
    }


def readme_link(url: str) -> str:
    """A README link may point to the same page in its own language: .../README.tr.md#kurulum in the
    Turkish file matches ...#setup in the English one."""
    return re.sub(r"(/blob/[^/]+/README(\.tr)?\.md)?(#.*)?$", "", url)


def test_readmes_match():
    en = readme_shape((ROOT / "README.md").read_text(encoding="utf-8"))
    tr = readme_shape((ROOT / "README.tr.md").read_text(encoding="utf-8"))
    assert en == tr


def test_every_server_has_a_name():
    from genshin_archive.enka import SERVERS, server_of
    from genshin_archive.mcp_server import SERVER_NAMES

    for lang in ("en", "tr"):
        names = load(lang)
        assert all(f"server.{key}" in names for key in set(SERVERS.values()))
    assert set(SERVER_NAMES) == set(SERVERS.values())
    assert server_of("700000001") == "europe" and server_of("1800000001") == "asia" and server_of("600000001") == "america"
    assert server_of("400000001") is None and server_of("") is None
