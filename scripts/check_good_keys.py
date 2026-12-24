"""Check that GOOD export keys still match Genshin Optimizer.

Builds the export key for every character, weapon and artifact set name in Enka's and Project Amber's
English lists and compares it with Genshin Optimizer's key lists.

- MISMATCH: GO has the item under a different spelling (same letters, different key). The export would
  leave that item out. Fix it with an entry in KEY_OVERRIDES in src/genshin_archive/good.py.
- unknown: GO doesn't have the item yet (new release, trial character). Exports skip it until GO adds it.

Exits with status 1 when there is a mismatch. Run: python scripts/check_good_keys.py
"""

from __future__ import annotations

import re
import sys

import httpx

from genshin_archive.config import Settings
from genshin_archive.good import good_key
from genshin_archive.good_keys import parse_go_keys

UA = {"User-Agent": "genshin-archive-key-check"}


def get(client: httpx.Client, url: str) -> httpx.Response:
    response = client.get(url, headers=UA, timeout=60)
    response.raise_for_status()
    return response


def compare(label: str, names: set[str], known: set[str]) -> int:
    lower = {re.sub(r"[^0-9a-z]", "", k.lower()): k for k in known}
    mismatches, unknown = [], []
    for name in sorted(names):
        key = good_key(name)
        if key in known:
            continue
        other = lower.get(re.sub(r"[^0-9a-z]", "", name.lower()))
        (mismatches if other else unknown).append(f"{name!r} -> {key} (GO: {other})" if other else f"{name!r} -> {key}")
    print(f"{label}: {len(names)} names, {len(mismatches)} mismatches, {len(unknown)} unknown to GO")
    for line in mismatches:
        print("  MISMATCH", line)
    for line in unknown:
        print("  unknown ", line)
    return len(mismatches)


def main() -> int:
    s = Settings(data_dir=__import__("pathlib").Path("."))
    with httpx.Client(follow_redirects=True) as client:
        keys = parse_go_keys(*(get(client, f"{s.go_consts}/{n}.ts").text for n in ("character", "weapon", "artifact")))
        if not keys:
            print("Genshin Optimizer key files changed layout; update genshin_archive/good_keys.py")
            return 1
        chars = get(client, f"{s.enka_store}/characters.json").json()
        loc = get(client, f"{s.enka_store}/loc.json").json().get("en", {})
        yatta = {kind: get(client, f"{s.yatta_base}/api/v2/en/{kind}").json()["data"]["items"]
                 for kind in ("avatar", "weapon", "reliquary")}

    char_names = {loc.get(str(c.get("NameTextMapHash"))) for k, c in chars.items() if "-" not in k}
    char_names |= {v.get("name") for v in yatta["avatar"].values()}
    char_names = {n for n in char_names if n and n != "Traveler"}
    weapon_names = {v["name"] for v in yatta["weapon"].values() if v.get("name") and (v.get("rank") or 0) >= 3}
    set_names = {v["name"] for v in yatta["reliquary"].values() if v.get("name")}

    bad = compare("characters", char_names, set(keys["characters"]))
    bad += compare("weapons (3-5 star)", weapon_names, set(keys["weapons"]))
    bad += compare("artifact sets", set_names, set(keys["sets"]))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
