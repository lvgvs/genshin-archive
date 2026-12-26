"""MCP server: read builds and tags, trigger a refresh, manage tags."""

from __future__ import annotations

import functools
import inspect
from collections.abc import Callable
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from . import __version__
from .artifact_search import SearchError, search
from .artifacts import match_artifacts, worn_pieces
from .enka import server_of
from .good import export_good as good_export
from .presenter import Presenter, element_key
from .service import Archive, ArchiveError
from .tokens import current_grants
from .weapons import match_weapons

INSTRUCTIONS = """\
Genshin Archive stores Genshin Impact character builds read from the player's in-game showcase
through Enka.Network. Each refresh adds a dated snapshot when a build changed; characters that
left the showcase keep their last snapshot. `last_seen` is the last refresh that found the character in
the showcase; `last_snapshot` is when its build last changed. Neither proves the build is the same today.

You can read builds, history and tags, start a refresh, and manage tags: create, rename, recolour,
describe and delete them, and add or remove characters (several in one call). You cannot edit notes or
change build data. Every tag change shows in the tag history of the web interface, where the user can undo
it. Confirm with the user before deleting a tag.
Tags are the user's groups of characters, such as favorites, characters they avoid or characters ready for a
team; a tag's description says what membership means. When the user mentions a lasting group, keep it in a tag
rather than in your own memory: offer to add the character to a tag whose name or description fits, or to create
one with a description, and change tags only after the user agrees. Never create a tag without a description.
`stats_note` in get_build says exactly what the stat values include.
The Traveler has one record per element ("Traveler (Anemo)"). Weapon and artifacts are shared between
elements; `latest_element: true` marks the element seen in the most recent Traveler snapshot.
When a name could not be resolved it appears as '#<id>' and is listed under `unresolved`;
do not guess what it is.
Every tool takes an optional `profile`: a UID or the in-game name (nickname) from list_profiles.
When this token sees one profile, leave `profile` out; don't ask the user for it. With several profiles,
ask the user which one they mean instead of guessing. Two profiles can share a name; then use the UID and,
when asking, tell them apart by Adventure Rank or characters.
Weapons and artifacts in the bag are only known from the user's last GOOD import (list_weapons source "good",
list_artifacts good_import set). That file is from the date it was imported; character snapshots can be newer.
For artifacts, decide which substats matter for the character yourself and pass them to list_artifacts as
required/useful; it filters and counts rolls but knows nothing about characters. get_build shows what a
character wears now.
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
                "signature": p.get("signature"),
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
    def list_characters(profile: str | None = None, tag: str | None = None,
                        rarity: int | None = None) -> dict[str, Any]:
        """List archived characters with level, constellation, weapon and tags. Optionally filter by tag name
        and by rarity (5 or 4)."""
        profile = profile_for(profile)
        tag_id = tag_for(profile, tag)["id"] if tag else None
        result = []
        for item in archive.list_characters(profile["id"], tag_id):
            card = presenter.card(item, "en")
            if rarity is not None and card["rarity"] != rarity:
                continue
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
        if build.get("element") is None:
            # Picked element (Manekin, Manekina) from another entry, same as the web page shows.
            build["element"] = element_key(None, {"picked_element": archive.known_element(profile["id"], key)})
        build["note"] = archive.get_note(profile["id"], key) or None
        build["profile"] = {"uid": profile["uid"], "nickname": profile["nickname"]}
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

        source "good": the whole inventory, bag included, from the user's last GOOD import (`imported_at`).
        `held_by` is the character holding the copy in that file, or null when it's in the bag. Snapshots
        newer than the file can show a character with another weapon. This is the place to look for unused
        weapons.
        source "snapshots": no GOOD import; only what archived characters hold, from each character's latest
        snapshot. A weapon moved to a character that hasn't been in the showcase since can appear on both.
        Weapons in the bag are unknown.
        """
        profile = profile_for(profile)
        chars = archive.list_characters(profile["id"])
        good = archive.good_weapons(profile["id"])
        if good:
            return {"source": "good", "imported_at": good[0]["imported_at"], "weapons": [
                {"weapon": g["name"], "id": g["id"], "rarity": g["rarity"], "type": g["type_name"], "count": g["count"],
                 "copies": [{"refinement": c["refinement"], "level": c["level"],
                             "held_by": c["holder"]["character"] if c["holder"] else None} for c in g["copies"]]}
                for g in presenter.good_weapons(good, chars, "en")]}
        items = presenter.weapons(chars, "en")
        return {"source": "snapshots", "weapons": [
            {"weapon": w["name"], "id": w["id"], "rarity": w["rarity"], "count": w["count"],
             "owners": [{"character": o["character"], "level": o["level"], "refinement": o["refinement"],
                         "in_showcase_now": o["in_showcase"], "snapshot_at": o["fetched_at"]} for o in w["owners"]]}
            for w in items
        ]}

    @mcp.tool(annotations=read_only)
    @_friendly
    def list_artifacts(profile: str | None = None, slot: str | None = None, set: str | None = None,
                       main_stat: list[str] | None = None, required: list[str] | None = None,
                       useful: list[str] | None = None, level: str = "any", where: str = "any", rarity: int = 5,
                       compare_with: str | None = None) -> dict[str, Any]:
        """Find artifacts: pieces the archived characters wear in their latest snapshot, plus the pieces of the
        user's last GOOD import that no snapshot shows (the bag). Without a GOOD import the bag is unknown.

        You decide which substats matter for the character; this tool only filters and counts.
        Stat keys as in get_build: hp atk def hp_ atk_ def_ em er cr cd (substats); main stats also heal and
        <element>_dmg, e.g. pyro_dmg.

        - slot: flower|plume|sands|goblet|circlet. set: part of the English set name.
        - main_stat: list of allowed main stats, e.g. ["hp_", "em"].
        - required: substats the piece must all have, e.g. ["cr", "cd"] (at most 4).
        - useful: substats that help but aren't required. Without `required`, a piece needs at least 2 of
          `useful` (1 if you give one).
        - level: "maxed" (fully upgraded), "not_maxed" (candidates to upgrade) or "any".
        - where: "bag" (nobody wears it, by snapshot or GOOD file), "worn" or "any".
        - rarity: 5 by default.
        - compare_with: a character name. Shows that character's current pieces and keeps only pieces that
          could beat theirs in the same slot if every remaining upgrade went into `required`/`useful`. Their
          pieces are counted on the rolls of `rarity`. For the Traveler, the element worn now is used.

        Each piece has `useful_lines` (how many substats are in required+useful, e.g. "3/4"), `useful_rolls`
        (their value counted in maximum rolls at that rarity, e.g. CD 21.0 on a 5-star = 2.7) and
        `upgrades_left` (upgrades until fully levelled). Ranked by useful_rolls; with level "not_maxed" by
        useful_lines first. At most 50 pieces are returned, with the total. Without slot, set, main_stat, required
        or useful you get a count per set, slot and main stat instead of pieces. `upgrades` (worn pieces only) is how many times
        each substat was raised after its first roll.
        Examples: best levelled sands for Hu Tao: slot="sands", main_stat=["hp_","em"], required=["cr","cd"],
        useful=["hp_","em"], level="maxed". Which piece to level for someone: required/useful, level="not_maxed",
        where="bag". Could a piece beat Xiao's goblet: slot="goblet", required=[...], level="not_maxed",
        compare_with="Xiao".
        """
        profile = profile_for(profile)
        chars = archive.list_characters(profile["id"])
        good = archive.good_artifacts(profile["id"])
        pieces = presenter.artifacts(chars, "en", good)
        compare = key = None
        if compare_with:
            key = char_for(profile, compare_with)
            # Traveler elements share gear: compare with the element in use now.
            avatar = key.split("-")[0]
            key = next((c["char_key"] for c in chars if c.get("traveler_active")
                        and c["char_key"].split("-")[0] == avatar), key)
            compare = {p["slot"]: p for p in pieces if p.get("holder") and p["holder"]["key"] == key}
        try:
            result = search(pieces, slot=slot, set_name=set, main_stat=main_stat, required=required,
                            useful=useful, level=level, where=where, rarity=rarity, compare=compare,
                            compare_key=key)
        except SearchError as exc:
            raise ArchiveError(str(exc)) from exc
        result["good_import"] = good[0]["imported_at"] if good else None
        return result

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

    def chars_for(profile: dict[str, Any], characters: list[str]) -> list[tuple[str, str]]:
        """(name as given, char_key) for every name; unknown names fail the whole call before anything changes."""
        if not characters:
            raise ArchiveError("characters_required: give at least one character")
        found: dict[str, str] = {}  # char_key -> name as first given ("hu tao" and "Hu Tao" are one character)
        missing = []
        for name in characters:
            key = archive.find_char_key(profile["id"], name)
            if not key:
                missing.append(name)
            elif key not in found:
                found[key] = name
        if missing:
            raise ArchiveError(f"character_not_found: {missing}. Nothing was changed.")
        return [(name, key) for key, name in found.items()]

    def set_tags(profile: str | None, characters: list[str], tag: str, on: bool) -> dict[str, Any]:
        profile = profile_for(profile)
        tag_id = tag_for(profile, tag)["id"]
        changed, unchanged = [], []
        for name, key in chars_for(profile, characters):
            done = archive.set_tag(profile["id"], key, tag_id, on, "mcp")
            (changed if done else unchanged).append(name)
        return {"changed": changed, "unchanged": unchanged}

    def tag_info(profile: dict[str, Any], tag_id: int) -> dict[str, Any]:
        t = archive.get_tag(profile["id"], tag_id) or {}
        members = sorted(name_of(item) for item in archive.list_characters(profile["id"], tag_id))
        return {"name": t.get("name"), "description": t.get("description"), "color": t.get("color"),
                "characters": members}

    tag_errors = {"tag_name_invalid": "tag_name_invalid: the name must be 1 to 40 characters",
                  "tag_color_invalid": "tag_color_invalid: use #rrggbb, for example #e0b04a",
                  "tag_exists": "tag_exists: another tag already has this name (case is ignored)"}

    def explained(call: Callable[[], Any]) -> Any:
        try:
            return call()
        except ArchiveError as exc:
            raise ArchiveError(tag_errors.get(exc.code, exc.code)) from exc

    @mcp.tool(annotations=tag_write)
    @_friendly
    def tag_character(characters: list[str], tag: str, profile: str | None = None) -> dict[str, Any]:
        """Add an existing tag to one or more characters. `unchanged` lists those that already had it. If a
        name isn't found, nothing changes. Each change is logged and can be undone in the web UI."""
        return set_tags(profile, characters, tag, True)

    @mcp.tool(annotations=tag_write)
    @_friendly
    def untag_character(characters: list[str], tag: str, profile: str | None = None) -> dict[str, Any]:
        """Remove a tag from one or more characters. `unchanged` lists those that didn't have it. If a name
        isn't found, nothing changes. Each change is logged and can be undone in the web UI."""
        return set_tags(profile, characters, tag, False)

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=False,
                                          open_world_hint=False))
    @_friendly
    def create_tag(name: str, color: str | None = None, description: str = "",
                   profile: str | None = None) -> dict[str, Any]:
        """Create a tag. `color` is #rrggbb; left out, the app picks the next colour of its palette. Names are
        unique per profile, ignoring case; at most 40 characters, descriptions at most 200. Logged and undoable
        in the web UI."""
        profile = profile_for(profile)
        return tag_info(profile, explained(lambda: archive.create_tag(profile["id"], name, color, description, "mcp")))

    @mcp.tool(annotations=tag_write)
    @_friendly
    def update_tag(tag: str, name: str | None = None, color: str | None = None, description: str | None = None,
                   profile: str | None = None) -> dict[str, Any]:
        """Rename a tag or change its colour (#rrggbb) or description. Only the fields you give change; an empty
        description clears it. Members stay as they are. Logged and undoable in the web UI."""
        profile = profile_for(profile)
        current = tag_for(profile, tag)
        explained(lambda: archive.update_tag(profile["id"], current["id"], current["name"] if name is None else name,
                                             current["color"] if color is None else color,
                                             current["description"] if description is None else description,
                                             "mcp"))
        return tag_info(profile, current["id"])

    @mcp.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=True, idempotent_hint=True,
                                          open_world_hint=False))
    @_friendly
    def delete_tag(tag: str, profile: str | None = None) -> dict[str, Any]:
        """Delete a tag and remove it from every character. Confirm with the user first. The user can undo it
        from the tag history in the web interface, which brings the tag back with its members."""
        profile = profile_for(profile)
        current = tag_for(profile, tag)
        deleted = tag_info(profile, current["id"])
        archive.delete_tag(profile["id"], current["id"], "mcp")
        return {"deleted": deleted}

    @mcp.tool(annotations=read_only)
    @_friendly
    def export_good(profile: str | None = None) -> dict[str, Any]:
        """Prepare a GOOD file (importable into Genshin Optimizer) of the latest builds, plus the weapons and
        artifacts of the user's last GOOD import that no snapshot shows, unequipped. Returns what the file
        holds, what was left out and why, and the path to download it from the web interface. Give the user
        the path; the file itself is too large to pass around."""
        profile = profile_for(profile)
        chars = archive.list_characters(profile["id"])
        free, matched = match_weapons(archive.good_weapons(profile["id"]), chars)
        bag, locked = match_artifacts(archive.good_artifacts(profile["id"]), worn_pieces(chars))
        good, skipped = good_export(presenter.meta, chars, free, bag,
                                    {k: bool(w.get("lock")) for k, w in matched.items()}, locked)
        return {"characters": len(good["characters"]), "weapons": len(good["weapons"]),
                "artifacts": len(good["artifacts"]), "skipped": skipped,
                "download": f"/p/{profile['uid']}/export/good.json",
                "note": "The path is on the same address as the web interface. If the web interface has a "
                        "password, the user must be signed in."}

    return mcp
