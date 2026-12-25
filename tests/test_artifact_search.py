"""Artifact search for MCP (1.3.0): filters, roll counting, ranking and the compare rule."""

from __future__ import annotations

import asyncio
import json

import pytest

from genshin_archive.artifact_search import MAX_RESULTS, SearchError, search, upgrades_left


def piece(slot="sands", main="hp_", subs=None, level=20, rarity=5, set_name="Crimson Witch", holder=None,
          good_on=None, ups=None):
    subs = subs or {"cr": 3.9, "cd": 7.8}
    view = {
        "slot": slot, "set_name": set_name, "rarity": rarity, "level": level, "main_key": main,
        "subs": [{"value": v} for v in subs.values()],
        "subs_view": [{"key": k, "upgrades": (ups or {}).get(k)} for k in subs],
        "holder": {"character": holder, "key": holder.lower()} if holder else None,
    }
    if not holder:
        view["good"] = {"location": good_on, "key": good_on.lower() if good_on else None, "imported_at": "x"}
    return view


def test_required_and_useful():
    pieces = [piece(subs={"cr": 7.8, "cd": 15.5, "atk": 19}), piece(subs={"cr": 3.9, "hp_": 5.8, "em": 23}),
              piece(subs={"cd": 7.8, "def": 23})]
    r = search(pieces, required=["cr", "cd"])
    assert r["total"] == 1 and r["artifacts"][0]["useful_rolls"] == 4.0  # 7.8/3.89 + 15.5/7.77
    r = search(pieces, useful=["cr", "cd", "hp_", "em"])
    assert r["total"] == 2  # the third piece has only one of them
    r = search(pieces, required=["cr"], useful=["em"])
    assert sorted(a["useful_lines"] for a in r["artifacts"]) == ["1/3", "2/3"]  # useful only ranks
    assert search(pieces, useful=["def"])["total"] == 1  # one useful stat: one is enough


def test_impossible_and_invalid_requests():
    with pytest.raises(SearchError, match="impossible"):
        search([], main_stat=["cr"], required=["cr"])
    with pytest.raises(SearchError, match="too_many_required"):
        search([], required=["cr", "cd", "em", "er", "atk_"])
    with pytest.raises(SearchError, match="invalid_required"):
        search([], required=["crit"])
    with pytest.raises(SearchError, match="compare_with needs"):
        search([], compare={})


def test_level_rarity_and_upgrades_left():
    pieces = [piece(level=20), piece(level=8), piece(level=0, rarity=4), piece(level=16, rarity=4)]
    assert search(pieces, required=["cr"], level="maxed")["total"] == 1
    assert search(pieces, required=["cr"], level="not_maxed")["total"] == 1  # 5-star only by default
    four = search(pieces, required=["cr"], rarity=4, level="maxed")
    assert four["total"] == 1 and four["artifacts"][0]["upgrades_left"] == 0
    assert [upgrades_left(p) for p in pieces] == [0, 3, 4, 0]
    # 4-star rolls are counted against 4-star maximums
    assert search([piece(rarity=4, subs={"cr": 3.11})], required=["cr"], rarity=4)["artifacts"][0]["useful_rolls"] == 1.0


def test_candidates_rank_by_useful_lines_first():
    pieces = [piece(level=0, subs={"cr": 3.9, "cd": 7.8, "atk": 19, "def": 23}, set_name="A"),
              piece(level=0, subs={"cr": 2.7, "cd": 5.4, "hp_": 4.1, "em": 16}, set_name="B")]
    r = search(pieces, required=["cr", "cd"], useful=["hp_", "em"], level="not_maxed")
    assert [a["set"] for a in r["artifacts"]] == ["B", "A"]  # 4/4 useful lines beat higher crit
    r = search(pieces, required=["cr", "cd"], useful=["hp_", "em"], level="any")
    assert r["artifacts"][0]["set"] == "B"  # B also has more useful rolls in total


def test_where_counts_good_file_location_as_worn():
    pieces = [piece(holder="Hu Tao"), piece(good_on="Bennett"), piece()]
    assert search(pieces, required=["cr"], where="bag")["total"] == 1
    worn = search(pieces, required=["cr"], where="worn")["artifacts"]
    assert sorted((a["worn_by"], a["worn_by_source"]) for a in worn) == [("Bennett", "good_file"),
                                                                       ("Hu Tao", "snapshot")]


def test_compare_keeps_only_pieces_that_can_pass():
    xiao = piece(slot="goblet", main="anemo_dmg", holder="Xiao", subs={"cr": 7.8, "cd": 23.3, "atk_": 5.8})
    hopeless = piece(slot="goblet", main="anemo_dmg", level=16, subs={"cr": 3.9, "def": 23, "hp": 299})
    candidate = piece(slot="goblet", main="anemo_dmg", level=0, subs={"cr": 3.9, "cd": 7.8, "atk_": 5.8})
    other_slot = piece(slot="plume", main="atk", level=0, subs={"cr": 2.7, "em": 16})
    r = search([xiao, hopeless, candidate, other_slot], required=["cr"], useful=["cd", "atk_"],
               compare={"goblet": xiao}, compare_key="xiao")
    # Xiao: 2 + 3 + 1 = 6 rolls. hopeless: 1 + 1 upgrade = 2. candidate: 3 + 5 = 8. Xiao has no plume.
    assert r["compared_with"]["goblet"]["useful_rolls"] == 6.0
    assert sorted(a["slot"] for a in r["artifacts"]) == ["goblet", "plume"]
    assert all(a["worn_by"] != "Xiao" for a in r["artifacts"])


def test_summary_without_filters_and_cap():
    pieces = [piece(set_name="A", slot="flower", main="hp")] * 3 + [piece(set_name="B")]
    r = search(pieces)
    assert "artifacts" not in r and r["summary"] == {"A": {"flower": {"hp": 3}}, "B": {"sands": {"hp_": 1}}}
    many = [piece(subs={"cr": 0.1 * i, "cd": 7.8}) for i in range(1, 80)]
    r = search(many, required=["cr"])
    assert r["total"] == 79 and r["shown"] == MAX_RESULTS == len(r["artifacts"]) and "best 50" in r["note"]
    assert r["artifacts"][0]["subs"]["cr"] == 7.9  # best first


def test_mcp_list_artifacts_end_to_end(settings, transport):
    """GOOD bag pieces and Hu Tao's worn pieces through the MCP tool, with compare_with."""
    from mcp import Client

    from genshin_archive.mcp_server import create_mcp
    from genshin_archive.tokens import current_grants

    from .test_weapons import client, good_file, upload

    app, tc, archive, pid = client(settings, transport)
    good = good_file([])
    base = {"setKey": "GladiatorsFinale", "slotKey": "sands", "rarity": 5, "mainStatKey": "hp_", "lock": False}
    good["artifacts"] = [
        dict(base, level=0, location="", substats=[{"key": "critRate_", "value": 3.9}, {"key": "critDMG_", "value": 7.8},
                                                   {"key": "eleMas", "value": 23}, {"key": "hp_", "value": 5.8}]),
        dict(base, level=0, location="Bennett", substats=[{"key": "critRate_", "value": 3.1},
                                                          {"key": "critDMG_", "value": 6.2}]),
        dict(base, level=20, location="", substats=[{"key": "def", "value": 60}, {"key": "atk", "value": 50}]),
    ]
    upload(tc, good, back="artifacts")
    mcp = create_mcp(archive, app.state.presenter)
    current_grants.set(frozenset({pid}))

    async def call(**args):
        async with Client(mcp) as c:
            res = await c.call_tool("list_artifacts", args)
            return res.is_error, (res.content[0].text if res.is_error else json.loads(res.content[0].text))

    _, overview = asyncio.run(call())
    assert "summary" in overview and overview["good_import"]
    _, bag = asyncio.run(call(slot="sands", required=["cr", "cd"], level="not_maxed", where="bag"))
    assert bag["total"] == 1 and bag["artifacts"][0]["useful_lines"] == "2/4" and bag["artifacts"][0]["worn_by"] is None
    _, worn = asyncio.run(call(slot="sands", required=["cr", "cd"], where="worn"))
    assert {"Bennett"} <= {a["worn_by"] for a in worn["artifacts"]}
    _, cmp = asyncio.run(call(required=["cr", "cd"], useful=["em", "hp_"], compare_with="Hu Tao"))
    assert cmp["compared_with"] and all(a["worn_by"] != "Hu Tao" for a in cmp["artifacts"])
    err, text = asyncio.run(call(main_stat=["cr"], required=["cr"]))
    assert err and "impossible" in text
    tc.__exit__(None, None, None)


def test_character_page_says_when_good_file_differs(settings, transport):
    """The GOOD file never changes character data; the character page says so when they disagree."""
    from .test_weapons import UID, client, upload

    app, tc, archive, pid = client(settings, transport)
    exported = json.loads(tc.get(f"/p/{UID}/export/good.json").text)
    exported["weapons"] = []
    upload(tc, exported, back="artifacts")
    page = tc.get(f"/p/{UID}/c/10000046").text
    assert "different artifacts" not in page  # the GOOD file matches the latest entry

    sands = next(a for a in exported["artifacts"] if a["location"] == "HuTao" and a["slotKey"] == "sands")
    sands["substats"][0]["value"] = round(sands["substats"][0]["value"] + 5, 1)
    upload(tc, exported, back="artifacts")
    page = tc.get(f"/p/{UID}/c/10000046").text
    assert "Your GOOD file shows different artifacts on this character" in page and "Slots: Sands of Eon." in page
    assert f'href="/p/{UID}/artifacts?char=10000046&rarity=all"' in page
    tc.cookies.set("lang", "tr")
    assert "GOOD dosyan bu karakterde farklı artifactlar gösteriyor" in tc.get(f"/p/{UID}/c/10000046").text

    # The Artifacts page filtered by character shows both: the entry's sands and the GOOD file's sands.
    listed = tc.get(f"/p/{UID}/artifacts?char=10000046&slot=sands").text
    assert listed.count('class="artifact ') == 2
    assert 'name="char"' in listed and 'value="10000046" selected' in listed
    assert tc.get(f"/p/{UID}/artifacts?char=nobody").status_code == 200
    tc.__exit__(None, None, None)


def art(slot, rarity=5, value=3.9, location="Qiqi", imported_at="2026-12-25T10:00:00+00:00"):
    return {"slot": slot, "set_id": 1, "rarity": rarity, "level": 20, "main": {"prop": "FIGHT_PROP_HP", "value": 4780},
            "subs": [{"prop": "FIGHT_PROP_CRITICAL", "value": value}], "location": location, "imported_at": imported_at}


QIQI = {"Qiqi": ("Qiqi", "10000035")}
OLDER = "2026-12-24T10:00:00+00:00"


def test_good_mismatch_ignores_rarities_the_file_does_not_have():
    """Irminsul exports 5-star pieces by default: a worn 4-star piece missing from the file isn't a change."""
    from genshin_archive.web import good_mismatch

    worn = [art("flower"), art("plume", rarity=4)]
    assert good_mismatch([art("flower")], worn, QIQI, "10000035", OLDER) is None
    # A 5-star piece in the file where the character wore a 4-star one is still a change.
    assert good_mismatch([art("flower"), art("plume")], worn, QIQI, "10000035", OLDER)["slots"] == ["plume"]
    # Once the file has 4-star pieces too, a missing 4-star piece counts.
    other = art("sands", rarity=4, location="")
    assert good_mismatch([art("flower"), other], worn, QIQI, "10000035", OLDER)["slots"] == ["plume"]


def test_good_mismatch_only_when_the_file_is_newer():
    """A snapshot newer than the GOOD file is the up-to-date side: no notice telling the user to refresh."""
    from genshin_archive.web import good_mismatch

    worn = [art("flower")]
    good = [art("flower", value=7.8)]
    assert good_mismatch(good, worn, QIQI, "10000035", OLDER)["slots"] == ["flower"]
    assert good_mismatch(good, worn, QIQI, "10000035", "2026-12-26T10:00:00+00:00") is None


def test_compare_counts_both_pieces_on_one_rarity():
    """A 4-star piece with less CD must not look better than a 5-star one because 4-star rolls are smaller."""
    four = piece(slot="plume", main="atk", rarity=4, level=16, holder="Qiqi", subs={"cd": 43.5})
    five = piece(slot="plume", main="atk", rarity=5, level=20, subs={"cd": 46.6})
    r = search([four, five], required=["cd"], compare={"plume": four}, compare_key="qiqi")
    assert r["total"] == 1 and r["compared_with"]["plume"]["useful_rolls"] == 5.6  # 43.5 / 7.77
    worse = piece(slot="plume", main="atk", rarity=4, level=16, subs={"cd": 43.5})
    r = search([worse], required=["cd"], rarity=4, compare={"plume": five})
    assert r["total"] == 0  # 43.5 CD can't pass 46.6 CD


def test_summary_hint_mentions_applied_filters():
    r = search([piece(), piece(level=0)], where="bag", level="not_maxed")
    assert r["total"] == 1 and "where, level and rarity are applied" in r["hint"]


def test_artifacts_page_rarity_filter_and_good_only_characters(settings, transport):
    """5-star by default, 4-star or all on request; a GOOD character missing from the archive counts as worn."""
    from .test_weapons import UID, client, good_file, upload

    app, tc, archive, pid = client(settings, transport)
    good = good_file([])
    base = {"setKey": "GladiatorsFinale", "slotKey": "sands", "mainStatKey": "hp_", "lock": False, "level": 0,
            "substats": [{"key": "critRate_", "value": 3.1}]}
    good["artifacts"] = [dict(base, rarity=4, location=""), dict(base, rarity=5, location="Bennett")]
    upload(tc, good, back="artifacts")

    def count(q):
        return tc.get(f"/p/{UID}/artifacts?slot=sands&{q}").text.count('class="artifact ')

    every = count("rarity=all")
    assert count("") == every - 1 and count("rarity=4") == 1
    assert count("rarity=bogus") == every - 1  # falls back to 5-star
    page = tc.get(f"/p/{UID}/artifacts?rarity=4").text
    assert 'value="4" selected' in page and "4★ only" in page and "rarity=4" in page
    # Bennett isn't in the archive: still worn, and offered in the character filter.
    assert count("where=bag") == 0
    page = tc.get(f"/p/{UID}/artifacts").text
    assert 'value="good:Bennett"' in page
    assert count("char=good:Bennett") == 1
    tc.__exit__(None, None, None)
