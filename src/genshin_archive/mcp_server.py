"""MCP server: read builds and tags, trigger a refresh, add or remove existing tags."""

from __future__ import annotations

import functools
import inspect
from collections.abc import Callable
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from . import __version__
from .artifacts import unmatched, worn_pieces
from .enka import server_of
from .good import export_good as good_export
from .presenter import Presenter
from .service import Archive, ArchiveError
from .tokens import current_grants
from .weapons import WeaponInventory, holders_from

INSTRUCTIONS = """\
Genshin Archive stores Genshin Impact character builds read from the player's in-game showcase
through Enka.Network. Each refresh adds a dated snapshot when a build changed; characters that
left the showcase keep their last snapshot. `last_seen` is the last refresh that found the character in
the showcase; `last_snapshot` is when its build last changed. Neither proves the build is the same today.

You can read builds, history and tags, start a refresh, and add or remove EXISTING tags.
You cannot create, rename or delete tags, edit notes, or change build data.
`stats_note` in get_build says exactly what the stat values include.
The Traveler has one record per element ("Traveler (Anemo)"). Weapon and artifacts are shared between
elements; `latest_element: true` marks the element seen in the most recent Traveler snapshot.
When a name could not be resolved it appears as '#<id>' and is listed under `unresolved`;
do not guess what it is.
Every tool takes an optional `profile`: a UID or the in-game name (nickname) from list_profiles.
When this token sees one profile, leave `profile` out; don't ask the user for it. With several profiles,
ask the user which one they mean instead of guessing. Two profiles can share a name; then use the UID and,
when asking, tell them apart by Adventure Rank or characters.
Weapons: a profile can keep a weapon inventory by hand (list_weapons mode "manual"). Then list_characters
and get_build carry `weapon_inventory`: "matched" (with the inventory copy's refinement and level, which can
be ahead of an old snapshot), "unmatched" (the user hasn't said which copy it is yet) or "not_held_anymore"
(the user said the character no longer holds the weapon shown in its snapshot; don't assume it does).
"""


def _friendly(fn: Callable[..., Any]) -> Callable[..., Any]:
    """Turn expected ArchiveErrors into ToolErrors so the client sees the reason."""
    if inspect.iscoroutinefunction(fn):
        @functools.wraps(fn)
        async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
            try:
                return await fn(*args, **kwargs)
            except ArchiveError as exc:
                raise ToolError(exc.code) from exc
        return async_wrapper

    @functools.wraps(fn)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        try:
            return fn(*args, **kwargs)
        except ArchiveError as exc:
            raise ToolError(exc.code) from exc
    return wrapper


# English server names; derived from the UID prefix.
SERVER_NAMES = {"america": "America", "europe": "Europe", "asia": "Asia", "tw_hk_mo": "TW, HK, MO",
                "cn": "China", "cn_bilibili": "China (Bilibili)"}


def create_mcp(archive: Archive, presenter: Presenter) -> MCPServer:
    mcp = MCPServer("genshin-archive", version=__version__, instructions=INSTRUCTIONS)
    inventory = WeaponInventory(archive.db)
    read_only = ToolAnnotations(read_only_hint=True, open_world_hint=False)
    tag_write = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=True,
                                open_world_hint=False)

    def allowed() -> list[dict[str, Any]]:
        grants = current_grants.get()
        if grants is None:
            raise ArchiveError("unauthorized")
        return [p for p in archive.list_profiles() if p["id"] in grants]

    def describe(profiles: list[dict[str, Any]]) -> str:
        """`uid (name, AR 60, 12 characters)` per profile, enough to ask the user which one they mean."""
        parts = []
        for p in profiles:
            facts = [p["nickname"] or "no name yet"]
            if p.get("level"):
                facts.append(f"AR {p['level']}")
            facts.append(f"{p['char_count']} character{'' if p['char_count'] == 1 else 's'}")
            parts.append(f"{p['uid']} ({', '.join(facts)})")
        return "; ".join(parts)

    def profile_for(profile: str | None) -> dict[str, Any]:
        """Pick a profile this token may use, by UID or in-game name (case-insensitive)."""
        profiles = allowed()
        if not profiles:
            raise ArchiveError("no_profiles: this token has no profiles. The user can grant some in Settings > MCP access.")
        if profile and profile.strip():
            q = profile.strip()
            by_uid = [p for p in profiles if p["uid"] == q]
            by_name = [p for p in profiles if (p["nickname"] or "").casefold() == q.casefold()]
            found = by_uid or by_name
            if len(found) == 1:
                return found[0]
            if len(found) > 1:
                raise ArchiveError(f"profile_ambiguous: several profiles are named {q!r}: {describe(found)}. Use the UID.")
            raise ArchiveError(f"profile_not_found: {q}. Profiles this token can use: {describe(profiles)}")
        if len(profiles) == 1:
            return profiles[0]
        raise ArchiveError(f"profile_required: ask the user which profile they mean. Profiles: {describe(profiles)}")

    def char_for(profile: dict[str, Any], character: str) -> str:
        key = archive.find_char_key(profile["id"], character)
        if not key:
            raise ArchiveError(f"character_not_found: {character}")
        return key

    def tag_for(profile: dict[str, Any], tag: str) -> dict[str, Any]:
        found = archive.find_tag(profile["id"], tag)
        if not found:
            names = [t["name"] for t in archive.list_tags(profile["id"])]
            raise ArchiveError(f"tag_not_found: {tag}. Existing tags: {names}")
        return found

    def name_of(item: dict[str, Any]) -> str:
        return presenter.char_name(item["data"], "en")[0]

    @mcp.tool(annotations=read_only)
    @_friendly
    def list_profiles() -> dict[str, Any]:
        """List the game profiles this token can use: UID and in-game name (nickname).

        `profile_required` is false when there is only one: then leave `profile` out of every tool call.
        """
        visible = allowed()
        return {"profile_required": len(visible) > 1, "profiles": [
            {
                "uid": p["uid"],
                "nickname": p["nickname"],
                "server": SERVER_NAMES.get(server_of(p["uid"]) or ""),
                "adventure_rank": p["level"],
                "world_level": p["world_level"],
                "characters": p["char_count"],
                "last_refresh": p["last_fetch_at"],
                "refresh_available_in_seconds": archive.cooldown_seconds(p),
                "auto_refresh": bool(p.get("auto_refresh")),
                "auto_refresh_minutes": archive.auto_minutes(p) if p.get("auto_refresh") else None,
            }
            for p in visible
        ]}

    @mcp.tool(annotations=read_only)
    @_friendly
    def list_characters(profile: str | None = None, tag: str | None = None) -> dict[str, Any]:
        """List archived characters with level, constellation, weapon and tags. Optionally filter by tag name."""
        profile = profile_for(profile)
        tag_id = tag_for(profile, tag)["id"] if tag else None
        result = []
        status = inventory.status(profile["id"], holders_from(archive.list_characters(profile["id"])))
        for item in archive.list_characters(profile["id"], tag_id):
            card = presenter.card(item, "en")
            weapon = item["data"].get("weapon") or {}
            wname = presenter.meta.weapon_name(weapon.get("id"), weapon.get("name_hash"), "en").text if weapon else None
            extra = {"latest_element": item["traveler_active"]} if item["traveler_active"] is not None else {}
            result.append({
                "character": card["name"],
                "key": card["key"],
                "element": card["element"],
                "rarity": card["rarity"],
                "level": card["level"],
                "constellation": card["constellation"],
                "weapon": wname or (f"#{weapon.get('id')}" if weapon else None),
                "refinement": card["refinement"],
                "crit_value": card["cv"],
                "in_showcase_now": card["in_showcase"],
                "last_seen": card["last_seen"],
                "last_snapshot": card["fetched_at"],
                "tags": [t["name"] for t in card["tags"]],
                **extra,
                **({"weapon_inventory": status[item["char_key"]]} if item["char_key"] in status else {}),
            })
        return {"profile": {"uid": profile["uid"], "nickname": profile["nickname"]},
                "characters": sorted(result, key=lambda r: r["character"])}

    @mcp.tool(annotations=read_only)
    @_friendly
    def get_build(character: str, profile: str | None = None, snapshot_id: int | None = None) -> dict[str, Any]:
        """Full build of one character: talents, weapon, panel stats, artifacts with substats, set bonuses.
        Each substat has `upgrades`: how many times it rolled on enhancement (0 = only its first roll).

        `character` is the English name (e.g. "Hu Tao") or the key from list_characters.
        Without `snapshot_id` the latest snapshot is returned.
        """
        profile = profile_for(profile)
        key = char_for(profile, character)
        snaps = archive.snapshots(profile["id"], key)
        snap = snaps[0] if snapshot_id is None else next((s for s in snaps if s["id"] == snapshot_id), None)
        if not snap:
            raise ArchiveError(f"snapshot_not_found: {snapshot_id}")
        item = next(c for c in archive.list_characters(profile["id"]) if c["char_key"] == key)
        build = presenter.build_dict(snap["data"], snap["id"], snap["fetched_at"], snap["raw"], item["traveler_active"],
                                     item["last_seen"])
        build["tags"] = [t["name"] for t in item["tags"]]
        build["note"] = archive.get_note(profile["id"], key) or None
        build["profile"] = {"uid": profile["uid"], "nickname": profile["nickname"]}
        if snapshot_id is None or snap["id"] == snaps[0]["id"]:
            status = inventory.status(profile["id"], holders_from(archive.list_characters(profile["id"])))
            if key in status:
                build["weapon_inventory"] = status[key]
        return build

    @mcp.tool(annotations=read_only)
    @_friendly
    def get_build_history(character: str, profile: str | None = None) -> dict[str, Any]:
        """All snapshots of one character, newest first, with what changed compared to the previous one."""
        profile = profile_for(profile)
        key = char_for(profile, character)
        snaps = archive.snapshots(profile["id"], key)
        out = []
        for i, snap in enumerate(snaps):
            prev = snaps[i + 1] if i + 1 < len(snaps) else None
            out.append({
                "snapshot_id": snap["id"],
                "fetched_at": snap["fetched_at"],
                "changes": presenter.diff(prev["data"], snap["data"]) if prev else "first snapshot",
            })
        return {"character": character, "snapshots": out}

    @mcp.tool(annotations=read_only)
    @_friendly
    def list_weapons(profile: str | None = None) -> dict[str, Any]:
        """The user's weapons.

        mode "manual": the user keeps their weapon inventory by hand. `copies` lists every copy with
        refinement and level; `held_by` is the character holding it in their latest snapshot, or null when
        it's free (in the bag). A held copy's values are never lower than the snapshot's; they can be higher
        when the snapshot is older than what the user entered (see snapshot_refinement/snapshot_level).
        `unlinked` are weapons seen on characters that the user hasn't matched to a
        copy yet. `not_held_anymore` are characters whose snapshot shows a weapon the user says they no longer
        hold. This is the place to look for unused weapons.
        mode "auto": no inventory; `weapons` lists only what archived characters hold, from each character's
        latest snapshot. A weapon moved to a character that hasn't been in the showcase since can appear on
        both. Weapons in the bag are unknown.
        """
        profile = profile_for(profile)
        chars = archive.list_characters(profile["id"])
        if inventory.mode(profile["id"]) == "manual":
            holders = holders_from(chars)
            pending = presenter.pending(inventory.sync(profile["id"], holders), "en")
            groups = presenter.inventory(inventory.copies(profile["id"]), holders, "en")
            return {
                "mode": "manual",
                "copies": [
                    {"weapon": g["name"], "id": g["id"], "rarity": g["rarity"], "type": g["type_name"],
                     "refinement": c["refinement"], "level": c["level"],
                     "held_by": {"character": c["holder"]["character"], "snapshot_at": c["holder"]["fetched_at"],
                                 "snapshot_refinement": c["holder"]["refinement"],
                                 "snapshot_level": c["holder"]["level"]}
                     if c["holder"] else None}
                    for g in groups for c in g["copies"]
                ],
                "unlinked": [{"character": p["character"], "weapon": p["name"], "refinement": p["refinement"],
                              "level": p["level"], "snapshot_at": p["fetched_at"]} for p in pending],
                "not_held_anymore": [{"character": d["character"], "weapon": d["name"], "snapshot_at": d["fetched_at"]}
                                     for d in presenter.pending(inventory.dismissed(profile["id"], holders), "en")],
            }
        items = presenter.weapons(chars, "en")
        return {"mode": "auto", "weapons": [
            {"weapon": w["name"], "id": w["id"], "rarity": w["rarity"], "count": w["count"],
             "owners": [{"character": o["character"], "level": o["level"], "refinement": o["refinement"],
                         "in_showcase_now": o["in_showcase"], "snapshot_at": o["fetched_at"]} for o in w["owners"]]}
            for w in items
        ]}

    @mcp.tool(annotations=read_only)
    @_friendly
    def list_artifacts(profile: str | None = None, slot: str | None = None, set: str | None = None,
                       main_stat: str | None = None) -> dict[str, Any]:
        """Artifacts the archived characters wear in their latest snapshot, each with who wears it (`worn_by`).
        If the user imported a GOOD file, its pieces that no snapshot shows follow with `worn_by` null and
        `from_good_import` (import date, and the character the GOOD file put it on, if any). Without a GOOD
        import the bag is unknown: Enka and HoYoLAB only show equipped pieces.

        Filters (all optional): slot = flower|plume|sands|goblet|circlet; set = set name (English, any part,
        case-insensitive); main_stat = stat key as in get_build (e.g. "cr", "atk_", "pyro_dmg").
        `upgrades` on a substat is how many times it was raised after its first roll.
        """
        profile = profile_for(profile)
        chars = archive.list_characters(profile["id"])
        out = []
        for a in presenter.artifacts(chars, "en", archive.good_artifacts(profile["id"])):
            if slot and a["slot"] != slot.strip().lower():
                continue
            if set and set.strip().casefold() not in a["set_name"].casefold():
                continue
            if main_stat and a["main_key"] != main_stat.strip():
                continue
            out.append({
                "slot": a["slot"], "set": a["set_name"], "rarity": a.get("rarity"), "level": a.get("level"),
                "main": {"stat": a["main_key"], "value": a["main"]["value"]},
                "subs": [{"stat": s["key"], "value": sub["value"],
                          **({"upgrades": s["upgrades"]} if s["upgrades"] is not None else {})}
                         for s, sub in zip(a["subs_view"], a.get("subs", []), strict=False)],
                "crit_value": a["cv"],
                **({"worn_by": a["holder"]["character"], "character_key": a["holder"]["key"],
                    "snapshot_at": a["holder"]["fetched_at"]} if a["holder"] else
                   {"worn_by": None, "from_good_import": {"imported_at": a["good"]["imported_at"],
                                                          "location_in_file": a["good"]["location"]}}),
            })
        return {"count": len(out), "good_import": bool(archive.good_artifacts(profile["id"])), "artifacts": out}

    @mcp.tool(annotations=read_only)
    @_friendly
    def list_tags(profile: str | None = None) -> dict[str, Any]:
        """List the user's tags (groups) and which characters are in each."""
        profile = profile_for(profile)
        chars = archive.list_characters(profile["id"])
        members: dict[int, list[str]] = {}
        for item in chars:
            for t in item["tags"]:
                members.setdefault(t["id"], []).append(name_of(item))
        return {"tags": [
            {"name": t["name"], "description": t["description"], "color": t["color"],
             "characters": sorted(members.get(t["id"], []))}
            for t in archive.list_tags(profile["id"])
        ]}

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=True))
    @_friendly
    async def refresh_profile(profile: str | None = None) -> dict[str, Any]:
        """Ask the app to fetch the current showcase from Enka. The app stores the data; you only trigger it."""
        profile = profile_for(profile)
        result = await archive.refresh(profile["uid"])
        names = {item["char_key"]: name_of(item) for item in archive.list_characters(profile["id"])}
        for field in ("new_snapshots", "unchanged"):
            if field in result:
                result[field] = [names.get(k, k) for k in result[field]]
        return result

    @mcp.tool(annotations=tag_write)
    @_friendly
    def tag_character(character: str, tag: str, profile: str | None = None) -> dict[str, Any]:
        """Add an existing tag to a character. The change is logged and can be undone in the web UI."""
        profile = profile_for(profile)
        changed = archive.set_tag(profile["id"], char_for(profile, character), tag_for(profile, tag)["id"], True, "mcp")
        return {"changed": changed}

    @mcp.tool(annotations=tag_write)
    @_friendly
    def untag_character(character: str, tag: str, profile: str | None = None) -> dict[str, Any]:
        """Remove a tag from a character. The change is logged and can be undone in the web UI."""
        profile = profile_for(profile)
        changed = archive.set_tag(profile["id"], char_for(profile, character), tag_for(profile, tag)["id"], False,
                                  "mcp")
        return {"changed": changed}

    @mcp.tool(annotations=read_only)
    @_friendly
    def export_good(profile: str | None = None) -> dict[str, Any]:
        """Export the latest builds in GOOD format (importable into Genshin Optimizer). Artifacts from the
        user's last GOOD import that no snapshot shows are included unequipped."""
        profile = profile_for(profile)
        chars = archive.list_characters(profile["id"])
        free: list[dict[str, Any]] = []
        held: dict[str, dict[str, Any]] = {}
        if inventory.mode(profile["id"]) == "manual":
            inventory.sync(profile["id"], holders_from(chars))
            copies = inventory.copies(profile["id"])
            free = [c for c in copies if not c["char_key"]]
            held = {c["char_key"]: c for c in copies if c["char_key"]}
        bag = unmatched(archive.good_artifacts(profile["id"]), worn_pieces(chars))
        good, skipped = good_export(presenter.meta, chars, free, held, bag)
        return {"good": good, "skipped": skipped}

    return mcp
