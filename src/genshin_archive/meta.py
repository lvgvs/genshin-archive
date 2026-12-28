"""Game metadata: names, elements and icon names.

Sources, in lookup order:
1. EnkaNetwork/API-docs store (characters.json, loc.json)
2. Project Amber / gi.yatta.moe (avatar, weapon, reliquary lists), which usually has new content first

Nothing is guessed. When neither source knows an ID, lookups return None and the caller
marks the item as unresolved. Files are cached on disk and refreshed when older than
``meta_max_age_hours``.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from .config import Settings
from .good_keys import GoodKeys, parse_go_keys

log = logging.getLogger(__name__)

LANGS = ("en", "tr")
YATTA_KINDS = ("avatar", "weapon", "reliquary", "material")
# Item types whose tiers craft 3 to 1 (Project Amber's names); their recipes are read once and kept.
CRAFT_TYPES = ("characterandWeaponEnhancementMaterial", "characterTalentMaterial", "weaponAscensionMaterial",
               "characterAscensionMaterial")
STATIC = Path(__file__).parent / "data" / "static.json"
# Not in Project Amber's material list. Names: Fandom item pages (English) and the game (Turkish).
FIXED_ITEMS = (
    {"id": "105002", "key": "SanctifyingUnction", "rarity": 3, "name": {"en": "Sanctifying Unction", "tr": "Kutsal Yağ"}},
    {"id": "105004", "key": "SanctifyingEssence", "rarity": 4, "name": {"en": "Sanctifying Essence", "tr": "Kutsal Öz"}},
    {"id": "104300", "key": "MasterlessStellaFortuna", "rarity": 5,
     "name": {"en": "Masterless Stella Fortuna", "tr": "Sahipsiz Yaşam Yıldızı"}},
)
MORA_ICON = "UI_ItemIcon_202"


def load_static() -> dict[str, Any]:
    return json.loads(STATIC.read_text(encoding="utf-8"))
RARITY = {"QUALITY_ORANGE": 5, "QUALITY_ORANGE_SP": 5, "QUALITY_PURPLE": 4}
TRAVELER_IDS = {"10000005", "10000007"}
TRAVELER_ICONS = ["UI_AvatarIcon_PlayerBoy", "UI_AvatarIcon_PlayerGirl"]  # Aether, Lumine


@dataclass(frozen=True)
class CharInfo:
    meta_key: str | None
    element: str | None
    rarity: int | None
    weapon_type: str | None
    side_icon: str | None
    icon: str | None
    splash: str | None
    skill_order: list[int]
    proud_map: dict[str, int]
    name_hash: str | None


@dataclass(frozen=True)
class Name:
    text: str | None
    source: str | None  # "enka", "yatta" or None when unresolved

    @property
    def resolved(self) -> bool:
        return self.text is not None


def _icons_from_side(side: str | None) -> tuple[str | None, str | None]:
    if not side or "_Side_" not in side:
        return None, None
    suffix = side.split("_Side_", 1)[1]
    return f"UI_AvatarIcon_{suffix}", f"UI_Gacha_AvatarImg_{suffix}"


def craft_source(item_id: str, recipe: Any, items: dict[str, Any]) -> str | None:
    """The lower tier an item is crafted from: a recipe with one ingredient, three of it, one rank lower and
    of the same type. Conversions between elements (one gem plus Dust of Azoth) don't count."""
    me = items.get(str(item_id)) or {}
    for ingredients in (recipe or {}).values():
        if not isinstance(ingredients, dict) or len(ingredients) != 1:
            continue
        (src, info), = ingredients.items()
        other = items.get(str(src)) or {}
        if ((info or {}).get("count") == 3 and other.get("type") == me.get("type")
                and (other.get("rank") or 0) + 1 == (me.get("rank") or 0)):
            return str(src)
    return None


def _items(raw: Any) -> dict[str, int]:
    return {str(k): int(v) for k, v in (raw or {}).items()}


def parse_costs(kind: str, data: dict[str, Any]) -> dict[str, Any]:
    """The parts of a Project Amber character or weapon page the cost calculator needs."""
    promote = [{"phase": int(p.get("promoteLevel") or 0), "cap": int(p.get("unlockMaxLevel") or 0),
                "items": _items(p.get("costItems")), "mora": int(p.get("coinCost") or 0)}
               for p in (data.get("upgrade") or {}).get("promote") or []]
    info: dict[str, Any] = {"rarity": data.get("rank"), "promote": sorted(promote, key=lambda p: p["phase"])}
    if kind == "avatar":
        talents = []
        for key in sorted((data.get("talent") or {}), key=lambda k: int(k) if str(k).isdigit() else 99):
            levels = (data["talent"][key] or {}).get("promote") or {}
            if not any((v or {}).get("costItems") for v in levels.values()):
                continue
            talents.append({str(lv): {"items": _items((v or {}).get("costItems")), "mora": int((v or {}).get("coinCost") or 0)}
                            for lv, v in levels.items() if (v or {}).get("costItems")})
        info["talents"] = talents[:3]
    return info


class MetaStore:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.dir: Path = settings.meta_dir
        self.dir.mkdir(parents=True, exist_ok=True)
        self.characters: dict[str, Any] = {}
        self.loc: dict[str, dict[str, str]] = {}
        self.yatta: dict[tuple[str, str], dict[str, Any]] = {}
        self.state: dict[str, Any] = {}
        self.load()

    # ---------------------------------------------------------------- files

    def _read(self, name: str) -> Any:
        path = self.dir / name
        if not path.exists():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            log.warning("could not read %s", path)
            return None

    def _write(self, name: str, data: Any) -> None:
        path = self.dir / name
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)

    def load(self) -> None:
        self.characters = self._read("characters.json") or {}
        self.pfps = self._read("pfps.json") or {}
        self.loc = self._read("loc.json") or {}
        for lang in LANGS:
            for kind in YATTA_KINDS:
                self.yatta[(lang, kind)] = self._read(f"yatta_{lang}_{kind}.json") or {}
        self.weapon_types = {lang: self._read(f"yatta_{lang}_weapon_types.json") or {} for lang in LANGS}
        self.material_types = {lang: self._read(f"yatta_{lang}_material_types.json") or {} for lang in LANGS}
        self.state = self._read("state.json") or {}
        self.good_keys = GoodKeys(self._read("good_keys.json"))
        self.upgrade_items = self._read("yatta_static_upgrade.json") or {}
        self.recipes: dict[str, str | None] = self._read("yatta_recipes.json") or {}
        self.costs: dict[str, Any] = self._read("yatta_costs.json") or {}
        self._materials: dict[str, list[dict[str, Any]]] = {}

    def is_stale(self) -> bool:
        fetched = self.state.get("fetched_at")
        if not fetched or not self.characters:
            return True
        if self.yatta.get(("en", "weapon")) and not all(self.weapon_types.values()):
            return True  # files from before weapon types were saved: fetch once more
        if not self.yatta.get(("en", "material")) or not self.upgrade_items:
            return True  # files from before 3.0.0 had no materials: fetch once more
        if not self.pfps and not self.state.get("pfps_tried"):
            return True  # files from before profile pictures were read (1.2.0): fetch once more
        return time.time() - fetched > self.settings.meta_max_age_hours * 3600

    def status(self) -> dict[str, Any]:
        return {
            "fetched_at": self.state.get("fetched_at"),
            "errors": self.state.get("errors", []),
            "characters": len(self.characters),
            "loc_languages": sorted(self.loc),
            "yatta_avatars": len(self.yatta.get(("en", "avatar"), {})),
            "yatta_weapons": len(self.yatta.get(("en", "weapon"), {})),
            "yatta_sets": len(self.yatta.get(("en", "reliquary"), {})),
            "good_characters": len(self.good_keys.characters),
            "good_weapons": len(self.good_keys.weapons),
            "good_sets": len(self.good_keys.sets),
        }

    async def refresh(self, client: httpx.AsyncClient, force: bool = False) -> dict[str, Any]:
        """Download all metadata files. A failed source keeps its previous file."""
        if not force and not self.is_stale():
            return self.status()
        errors: list[str] = []
        headers = {"User-Agent": self.settings.user_agent}

        async def get_json(url: str) -> Any:
            response = await client.get(url, headers=headers, timeout=60)
            response.raise_for_status()
            return response.json()

        store = self.settings.enka_store
        try:
            self._write("characters.json", await get_json(f"{store}/characters.json"))
        except (httpx.HTTPError, ValueError) as exc:
            errors.append(f"enka characters.json: {exc}")
        try:
            self._write("pfps.json", await get_json(f"{store}/pfps.json"))
        except (httpx.HTTPError, ValueError) as exc:
            errors.append(f"enka pfps.json: {exc}")
        try:
            loc = await get_json(f"{store}/loc.json")
            self._write("loc.json", {lang: loc.get(lang, {}) for lang in LANGS})
        except (httpx.HTTPError, ValueError) as exc:
            errors.append(f"enka loc.json: {exc}")
        for lang in LANGS:
            for kind in YATTA_KINDS:
                url = f"{self.settings.yatta_base}/api/v2/{lang}/{kind}"
                try:
                    body = (await get_json(url)).get("data", {})
                    self._write(f"yatta_{lang}_{kind}.json", body.get("items", {}))
                    if kind in ("weapon", "material") and isinstance(body.get("types"), dict):
                        self._write(f"yatta_{lang}_{kind}_types.json", body["types"])
                except (httpx.HTTPError, ValueError, AttributeError) as exc:
                    errors.append(f"yatta {lang}/{kind}: {exc}")
        try:
            curve = (await get_json(f"{self.settings.yatta_base}/api/v2/static/reliquaryCurve")).get("data")
            if isinstance(curve, dict) and curve.get("ranked"):
                self._write("yatta_reliquary_curve.json", curve)
        except (httpx.HTTPError, ValueError, AttributeError) as exc:
            errors.append(f"yatta reliquary curve: {exc}")
        try:
            body = (await get_json(f"{self.settings.yatta_base}/api/v2/static/upgrade")).get("data")
            if isinstance(body, dict) and body.get("avatar"):
                self._write("yatta_static_upgrade.json", body)
        except (httpx.HTTPError, ValueError, AttributeError) as exc:
            errors.append(f"yatta upgrade items: {exc}")
        errors += await self._refresh_recipes(get_json)
        try:
            texts = []
            for name in ("character", "weapon", "artifact"):
                response = await client.get(f"{self.settings.go_consts}/{name}.ts", headers=headers, timeout=60)
                response.raise_for_status()
                texts.append(response.text)
            keys = parse_go_keys(*texts)
            if keys:
                self._write("good_keys.json", keys)
            else:
                errors.append("genshin optimizer keys: unexpected file layout")
        except httpx.HTTPError as exc:
            errors.append(f"genshin optimizer keys: {exc}")
        # pfps_tried: this refresh asked for pfps.json, so a missing file (404, offline) doesn't keep the lists
        # stale forever; only installs upgraded from before 1.2.0 refetch once.
        self._write("state.json", {"fetched_at": time.time(), "errors": errors, "pfps_tried": True})
        self.load()
        return self.status()

    async def _refresh_recipes(self, get_json) -> list[str]:
        """Which lower tier each craftable item is made from (3 to 1). One request per new item, kept on disk."""
        items = self._read("yatta_en_material.json") or {}
        recipes = self._read("yatta_recipes.json") or {}
        todo = [k for k, v in items.items() if v.get("type") in CRAFT_TYPES and (v.get("rank") or 0) >= 2
                and k not in recipes]
        sem = asyncio.Semaphore(4)
        failed = 0

        async def one(item_id: str) -> None:
            nonlocal failed
            async with sem:
                try:
                    data = (await get_json(f"{self.settings.yatta_base}/api/v2/en/material/{item_id}")).get("data") or {}
                except (httpx.HTTPError, ValueError, AttributeError):
                    failed += 1
                    return
            recipes[item_id] = craft_source(item_id, data.get("recipe"), items)

        await asyncio.gather(*(one(k) for k in todo))
        self._write("yatta_recipes.json", recipes)
        return [f"yatta recipes: {failed} items failed"] if failed else []

    async def cost_info(self, client: httpx.AsyncClient, kind: str, yatta_id: str) -> dict[str, Any] | None:
        """Ascension, talent and refinement costs of one character or weapon, from Project Amber, kept on disk."""
        key = f"{kind}:{yatta_id}"
        if key in self.costs:
            return self.costs[key]
        try:
            r = await client.get(f"{self.settings.yatta_base}/api/v2/en/{kind}/{yatta_id}",
                                 headers={"User-Agent": self.settings.user_agent}, timeout=60)
            r.raise_for_status()
            data = r.json().get("data") or {}
            info = parse_costs(kind, data)
        except (httpx.HTTPError, ValueError, AttributeError, KeyError, TypeError):
            return None
        self.costs[key] = info
        self._write("yatta_costs.json", self.costs)
        return info

    def avatar_yatta_id(self, avatar_id: str, depot: int | None) -> str:
        """Project Amber lists each Traveler element on its own: 10000005-anemo."""
        if str(avatar_id) in TRAVELER_IDS:
            from .presenter import element_key

            element = element_key(self.character(avatar_id, depot).element)
            if element:
                return f"{avatar_id}-{element}"
        return str(avatar_id)

    # ----------------------------------------------------------- materials

    def material_catalog(self, lang: str) -> list[dict[str, Any]]:
        """Every material the app can name: Project Amber's list, the bundled fish and bait table and the
        fixed items. Each has its GOOD key."""
        if lang in self._materials:
            return self._materials[lang]
        from .good import good_key

        local = self.yatta.get((lang, "material"), {})
        result: dict[str, dict[str, Any]] = {}
        for mid, m in self.yatta.get(("en", "material"), {}).items():
            if not m.get("name"):
                continue
            key = good_key(m["name"])
            result.setdefault(key, {"id": str(mid), "key": key, "name": (local.get(str(mid)) or {}).get("name") or m["name"],
                                    "type": m.get("type"), "rarity": m.get("rank"), "icon": m.get("icon")})
        static = load_static()
        extra = [dict(i, type=i["kind"]) for i in static["items"]] + [dict(i, type="fixed") for i in FIXED_ITEMS]
        for item in extra:
            result.setdefault(item["key"], {"id": item["id"], "key": item["key"], "name": item["name"][lang],
                                            "type": item["type"], "rarity": item["rarity"],
                                            "icon": item.get("icon") or f"UI_ItemIcon_{item['id']}"})
        self._materials[lang] = list(result.values())
        return self._materials[lang]

    def material_by_id(self, lang: str) -> dict[str, dict[str, Any]]:
        return {m["id"]: m for m in self.material_catalog(lang)}

    def material_families(self) -> list[list[str]]:
        """Tiers that craft 3 to 1, lowest first, as item IDs."""
        made_from = {k: v for k, v in self.recipes.items() if v}
        lower = set(made_from.values())
        families = []
        for top in made_from:
            if top in lower:
                continue
            chain = [top]
            while chain[-1] in made_from:
                chain.append(made_from[chain[-1]])
            families.append(chain[::-1])
        return sorted(families, key=lambda f: int(f[0]) if f[0].isdigit() else 0)

    def used_by(self, kind: str) -> dict[str, list[str]]:
        """Item ID -> character (or weapon) IDs that use it, from Project Amber's upgrade list."""
        result: dict[str, list[str]] = {}
        for owner, entry in (self.upgrade_items.get(kind) or {}).items():
            for item in entry.get("items") or {}:
                result.setdefault(str(item), []).append(str(owner))
        return result

    def items_of(self, kind: str, yatta_id: str) -> list[str]:
        return [str(i) for i in ((self.upgrade_items.get(kind) or {}).get(str(yatta_id)) or {}).get("items") or {}]

    async def promote_info(self, client: httpx.AsyncClient, avatar_id: str) -> tuple[dict[str, Any] | None,
                                                                                     dict[str, Any]]:
        """Base HP growth of one character and the level curves, from Project Amber, cached on disk.
        Only needed to tell the ascension phase of a HoYoLAB character standing at a level cap."""
        headers = {"User-Agent": self.settings.user_agent}
        curve = self._read("yatta_avatar_curve.json") or {}
        if not curve:
            try:
                r = await client.get(f"{self.settings.yatta_base}/api/v2/static/avatarCurve", headers=headers,
                                     timeout=60)
                r.raise_for_status()
                curve = r.json().get("data") or {}
                if curve:
                    self._write("yatta_avatar_curve.json", curve)
            except (httpx.HTTPError, ValueError, AttributeError):
                curve = {}
        cache = self._read("yatta_promote.json") or {}
        if avatar_id not in cache:
            try:
                r = await client.get(f"{self.settings.yatta_base}/api/v2/en/avatar/{avatar_id}", headers=headers,
                                     timeout=60)
                r.raise_for_status()
                up = (r.json().get("data") or {}).get("upgrade") or {}
                hp = next(p for p in up["prop"] if p["propType"] == "FIGHT_PROP_BASE_HP")
                cache[avatar_id] = {
                    "init": hp["initValue"], "curve": hp["type"],
                    "adds": {str(p["promoteLevel"]): (p.get("addProps") or {}).get("FIGHT_PROP_BASE_HP", 0)
                             for p in up["promote"]},
                }
                self._write("yatta_promote.json", cache)
            except (httpx.HTTPError, ValueError, AttributeError, KeyError, TypeError, StopIteration):
                return None, curve
        return cache.get(avatar_id), curve

    def set_ids_by_good_key(self) -> dict[str, int]:
        """GOOD set key ("GladiatorsFinale") -> set ID, from Project Amber's English set names."""
        from .good import good_key

        return {good_key(v["name"]): int(k) for k, v in self.yatta.get(("en", "reliquary"), {}).items()
                if v.get("name") and str(k).isdigit()}

    def weapon_ids_by_good_key(self) -> dict[str, str]:
        """GOOD weapon key ("StaffOfHoma") -> weapon ID, from Project Amber's English weapon names."""
        from .good import good_key

        return {good_key(v["name"]): str(k) for k, v in self.yatta.get(("en", "weapon"), {}).items()
                if v.get("name") and not v.get("isWeaponSkin") and str(k).isdigit()}

    def reliquary_curve(self) -> dict[str, Any]:
        return self._read("yatta_reliquary_curve.json") or {}

    def set_icon_names(self) -> list[str]:
        """Icon of every slot of every artifact set, e.g. UI_RelicIcon_15006_1 .. _5."""
        names = []
        for v in self.yatta.get(("en", "reliquary"), {}).values():
            icon = v.get("icon") or ""
            if icon.startswith("UI_RelicIcon_") and "_" in icon[len("UI_RelicIcon_"):]:
                base = icon.rsplit("_", 1)[0]
                names += [f"{base}_{n}" for n in range(1, 6)]
        return names

    def traveler_depot(self, avatar_id: str, skill_ids: list[Any]) -> int | None:
        """The Traveler element whose talents are all in `skill_ids`; None unless exactly one fits."""
        ids = {int(s) for s in skill_ids if s is not None}
        hits = [int(k.split("-")[1]) for k, v in self.characters.items()
                if k.startswith(f"{avatar_id}-") and v.get("SkillOrder") and set(v["SkillOrder"]) <= ids]
        return hits[0] if len(hits) == 1 else None

    # -------------------------------------------------------------- lookups

    def _loc(self, lang: str, text_hash: Any) -> str | None:
        if text_hash in (None, ""):
            return None
        return self.loc.get(lang, {}).get(str(text_hash)) or None

    def profile_icon(self, picture_id: Any) -> str | None:
        """Icon name of a profile picture ID ("UI_AvatarIcon_Venti_Circle"), from Enka's pfps.json."""
        entry = self.pfps.get(str(picture_id)) or {}
        # Enka's store has "iconPath": "UI_AvatarIcon_Venti_Circle"; the API-docs copy "/ui/....png".
        path = str(entry.get("iconPath") or entry.get("IconPath") or "")
        name = path.rsplit("/", 1)[-1].removesuffix(".png")
        return name if name.startswith("UI_") else None

    def _yatta(self, lang: str, kind: str, item_id: Any) -> dict[str, Any] | None:
        return self.yatta.get((lang, kind), {}).get(str(item_id))

    def character(self, avatar_id: str, depot: int | None = None, costume_id: int | None = None) -> CharInfo:
        meta_key = None
        if depot is not None and f"{avatar_id}-{depot}" in self.characters:
            meta_key = f"{avatar_id}-{depot}"
        elif avatar_id in self.characters:
            meta_key = avatar_id
        if meta_key and not self.characters[meta_key].get("SideIconName"):
            # Enka lists some characters with an empty entry (Manekin and Manekina); Project Amber has them.
            meta_key = None
        if meta_key:
            c = self.characters[meta_key]
            side = c.get("SideIconName")
            icon, splash = _icons_from_side(side)
            costume = (c.get("Costumes") or {}).get(str(costume_id)) if costume_id else None
            if costume:
                side = costume.get("sideIconName") or side
                icon = costume.get("icon") or icon
                splash = costume.get("art") or splash
            return CharInfo(
                meta_key=meta_key,
                element=c.get("Element"),
                rarity=RARITY.get(c.get("QualityType", "")),
                weapon_type=c.get("WeaponType"),
                side_icon=side,
                icon=icon,
                splash=splash,
                skill_order=[int(x) for x in c.get("SkillOrder", [])],
                proud_map={str(k): int(v) for k, v in (c.get("ProudMap") or {}).items()},
                name_hash=str(c["NameTextMapHash"]) if c.get("NameTextMapHash") else None,
            )
        y = self._yatta("en", "avatar", avatar_id)
        if y:
            icon = y.get("icon")
            suffix = icon.split("UI_AvatarIcon_", 1)[1] if icon and icon.startswith("UI_AvatarIcon_") else None
            return CharInfo(
                meta_key=None,
                element=y.get("element"),
                rarity=y.get("rank"),
                weapon_type=y.get("weaponType"),
                side_icon=f"UI_AvatarIcon_Side_{suffix}" if suffix else None,
                icon=icon,
                splash=f"UI_Gacha_AvatarImg_{suffix}" if suffix else None,
                skill_order=[],
                proud_map={},
                name_hash=None,
            )
        return CharInfo(None, None, None, None, None, None, None, [], {}, None)

    def char_name(self, avatar_id: str, depot: int | None, lang: str) -> Name:
        info = self.character(avatar_id, depot)
        text = self._loc(lang, info.name_hash)
        if text:
            return Name(text, "enka")
        y = self._yatta(lang, "avatar", avatar_id)
        if y and y.get("name"):
            return Name(y["name"], "yatta")
        return Name(None, None)

    def display_name(self, avatar_id: str, depot: int | None, lang: str) -> Name:
        """Character name as shown in the archive: the Traveler gets its element, "Traveler (Anemo)"."""
        name = self.char_name(avatar_id, depot, lang)
        if name.text and str(avatar_id) in TRAVELER_IDS:
            from .i18n import translate
            from .presenter import element_key

            element = element_key(self.character(avatar_id, depot).element)
            if element:
                return Name(f"{name.text} ({translate(lang, 'el.' + element)})", name.source)
        return name

    def weapon_name(self, item_id: Any, name_hash: Any, lang: str) -> Name:
        text = self._loc(lang, name_hash)
        if text:
            return Name(text, "enka")
        y = self._yatta(lang, "weapon", item_id)
        if y and y.get("name"):
            return Name(y["name"], "yatta")
        return Name(None, None)

    def weapon_catalog(self, lang: str) -> list[dict[str, Any]]:
        """Every weapon Project Amber lists, weapon skins left out, in the given language."""
        local = self.yatta.get((lang, "weapon"), {})
        result = []
        for wid, w in self.yatta.get(("en", "weapon"), {}).items():
            if w.get("isWeaponSkin") or not w.get("name"):
                continue
            result.append({
                "id": str(wid),
                "name": (local.get(str(wid)) or {}).get("name") or w["name"],
                "rarity": w.get("rank"),
                "type": w.get("type"),
                "icon": w.get("icon"),
            })
        return result

    def weapon_info(self, weapon_id: Any) -> dict[str, Any] | None:
        w = self._yatta("en", "weapon", weapon_id)
        if not w or w.get("isWeaponSkin"):
            return None
        return {"id": str(weapon_id), "rarity": w.get("rank"), "type": w.get("type"), "icon": w.get("icon")}

    def weapon_type_name(self, weapon_type: str | None, lang: str) -> str | None:
        """Official name from Project Amber; the interface's own label until that list is downloaded."""
        if not weapon_type:
            return None
        name = self.weapon_types.get(lang, {}).get(weapon_type)
        if name:
            return name
        from .i18n import catalog
        return catalog(lang).get(f"wtype.{weapon_type}") or None

    def set_name(self, set_id: Any, set_hash: Any, lang: str) -> Name:
        text = self._loc(lang, set_hash)
        if text:
            return Name(text, "enka")
        y = self._yatta(lang, "reliquary", set_id)
        if y and y.get("name"):
            return Name(y["name"], "yatta")
        return Name(None, None)
