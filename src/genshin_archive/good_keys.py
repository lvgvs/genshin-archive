"""Genshin Optimizer's own key lists, used to keep GOOD exports importable.

GO validates an import against these lists. An unknown character or weapon key fails validation and an
unknown artifact set is silently turned into the first set in the list, so the export must only contain
keys GO knows. The lists are read from GO's source (libs/gi/consts) on the same metadata schedule.
"""

from __future__ import annotations

import re
from typing import Any

GO_CONSTS = "https://raw.githubusercontent.com/frzyc/genshin-optimizer/master/libs/gi/consts/src"
WEAPON_ARRAYS = ("allWeaponSwordKeys", "allWeaponClaymoreKeys", "allWeaponPolearmKeys", "allWeaponBowKeys",
                 "allWeaponCatalystKeys")
# Smallest sizes that still look like a real list; anything below means the source changed shape.
MINIMUM = {"characters": 100, "weapons": 150, "sets": 40, "stats": 15}


def ts_array(source: str, name: str) -> list[str]:
    """String items of `export const <name> = [ ... ]` in a TypeScript file."""
    match = re.search(rf"export const {name}\b[^=]*=\s*\[(.*?)\]", source, re.S)
    if not match:
        return []
    return re.findall(r"'([^'\n]+)'", match.group(1))


def parse_go_keys(character_ts: str, weapon_ts: str, artifact_ts: str) -> dict[str, list[str]] | None:
    keys = {
        "characters": ts_array(character_ts, "nonTravelerCharacterKeys") + ts_array(character_ts, "allTravelerKeys"),
        "weapons": [k for name in WEAPON_ARRAYS for k in ts_array(weapon_ts, name)],
        "sets": ts_array(artifact_ts, "allArtifactSetKeys"),
        "stats": sorted(set(ts_array(artifact_ts, "allMainStatKeys")) | set(ts_array(artifact_ts, "allSubstatKeys"))),
    }
    if any(len(keys[k]) < n for k, n in MINIMUM.items()):
        return None
    return keys


class GoodKeys:
    """Lookup over the stored lists; ``known`` is False when no list could be loaded."""

    def __init__(self, data: dict[str, Any] | None):
        data = data or {}
        self.characters = set(data.get("characters", []))
        self.weapons = set(data.get("weapons", []))
        self.sets = set(data.get("sets", []))
        self.stats = set(data.get("stats", []))
        self.known = bool(self.characters and self.weapons and self.sets)
