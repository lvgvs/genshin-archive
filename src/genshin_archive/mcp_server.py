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
from .good import export_good as good_export
from .presenter import Presenter
from .service import Archive, ArchiveError

INSTRUCTIONS = """\
Genshin Archive stores Genshin Impact character builds read from the player's in-game showcase
through Enka.Network. Each refresh adds a dated snapshot when a build changed; characters that
left the showcase keep their last snapshot, so `last_snapshot` can be old.

You can read builds, history and tags, start a refresh, and add or remove EXISTING tags.
You cannot create, rename or delete tags, edit notes, or change build data.
Stats are the in-game panel values; percent stats (cr, cd, er, dmg, heal) are percents.
When a name could not be resolved it appears as '#<id>' and is listed under `unresolved`;
do not guess what it is.
`uid` can be omitted when the archive has exactly one profile.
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


def create_mcp(archive: Archive, presenter: Presenter) -> MCPServer:
    mcp = MCPServer("genshin-archive", version=__version__, instructions=INSTRUCTIONS)
    read_only = ToolAnnotations(read_only_hint=True, open_world_hint=False)
    tag_write = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=True,
                                open_world_hint=False)

    def profile_for(uid: str | None) -> dict[str, Any]:
        if uid:
            return archive.require_profile(uid.strip())
        profiles = archive.list_profiles()
        if len(profiles) == 1:
            return profiles[0]
        raise ArchiveError("uid_required" if profiles else "no_profiles")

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
        """List the stored game profiles (UIDs)."""
        return {"profiles": [
            {
                "uid": p["uid"],
                "nickname": p["nickname"],
                "adventure_rank": p["level"],
                "world_level": p["world_level"],
                "characters": p["char_count"],
                "last_refresh": p["last_fetch_at"],
                "refresh_available_in_seconds": archive.cooldown_seconds(p),
            }
            for p in archive.list_profiles()
        ]}

    @mcp.tool(annotations=read_only)
    @_friendly
    def list_characters(uid: str | None = None, tag: str | None = None) -> dict[str, Any]:
        """List archived characters with level, constellation, weapon and tags. Optionally filter by tag name."""
        profile = profile_for(uid)
        tag_id = tag_for(profile, tag)["id"] if tag else None
        result = []
        for item in archive.list_characters(profile["id"], tag_id):
            card = presenter.card(item, "en")
            weapon = item["data"].get("weapon") or {}
            wname = presenter.meta.weapon_name(weapon.get("id"), weapon.get("name_hash"), "en").text if weapon else None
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
                "last_snapshot": card["fetched_at"],
                "tags": [t["name"] for t in card["tags"]],
            })
        return {"characters": sorted(result, key=lambda r: r["character"])}

    @mcp.tool(annotations=read_only)
    @_friendly
    def get_build(character: str, uid: str | None = None, snapshot_id: int | None = None) -> dict[str, Any]:
        """Full build of one character: talents, weapon, panel stats, artifacts with substats, set bonuses.

        `character` is the English name (e.g. "Hu Tao") or the key from list_characters.
        Without `snapshot_id` the latest snapshot is returned.
        """
        profile = profile_for(uid)
        key = char_for(profile, character)
        snaps = archive.snapshots(profile["id"], key)
        snap = snaps[0] if snapshot_id is None else next((s for s in snaps if s["id"] == snapshot_id), None)
        if not snap:
            raise ArchiveError(f"snapshot_not_found: {snapshot_id}")
        build = presenter.build_dict(snap["data"], snap["id"], snap["fetched_at"], snap["raw"])
        build["tags"] = [t["name"] for t in next(
            (c["tags"] for c in archive.list_characters(profile["id"]) if c["char_key"] == key), [])]
        build["note"] = archive.get_note(profile["id"], key) or None
        return build

    @mcp.tool(annotations=read_only)
    @_friendly
    def get_build_history(character: str, uid: str | None = None) -> dict[str, Any]:
        """All snapshots of one character, newest first, with what changed compared to the previous one."""
        profile = profile_for(uid)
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
    def list_tags(uid: str | None = None) -> dict[str, Any]:
        """List the user's tags (groups) and which characters are in each."""
        profile = profile_for(uid)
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
    async def refresh_profile(uid: str | None = None) -> dict[str, Any]:
        """Ask the app to fetch the current showcase from Enka. The app stores the data; you only trigger it."""
        profile = profile_for(uid)
        result = await archive.refresh(profile["uid"])
        names = {item["char_key"]: name_of(item) for item in archive.list_characters(profile["id"])}
        for field in ("new_snapshots", "unchanged"):
            if field in result:
                result[field] = [names.get(k, k) for k in result[field]]
        return result

    @mcp.tool(annotations=tag_write)
    @_friendly
    def tag_character(character: str, tag: str, uid: str | None = None) -> dict[str, Any]:
        """Add an existing tag to a character. The change is logged and can be undone in the web UI."""
        profile = profile_for(uid)
        changed = archive.set_tag(profile["id"], char_for(profile, character), tag_for(profile, tag)["id"], True, "mcp")
        return {"changed": changed}

    @mcp.tool(annotations=tag_write)
    @_friendly
    def untag_character(character: str, tag: str, uid: str | None = None) -> dict[str, Any]:
        """Remove a tag from a character. The change is logged and can be undone in the web UI."""
        profile = profile_for(uid)
        changed = archive.set_tag(profile["id"], char_for(profile, character), tag_for(profile, tag)["id"], False,
                                  "mcp")
        return {"changed": changed}

    @mcp.tool(annotations=read_only)
    @_friendly
    def export_good(uid: str | None = None) -> dict[str, Any]:
        """Export the latest builds in GOOD format (importable into Genshin Optimizer)."""
        profile = profile_for(uid)
        good, skipped = good_export(presenter.meta, archive.list_characters(profile["id"]))
        return {"good": good, "skipped": skipped}

    return mcp
