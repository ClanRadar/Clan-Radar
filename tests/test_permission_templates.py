"""Permission templates with exceptions per login, picked trips and driving reports of their own (Settings -> Advanced,
#216). Everything is checked in Home Assistant, through the same commands the card sends."""

from __future__ import annotations

import json
import re
from pathlib import Path

from custom_components.clan_radar import access
from custom_components.clan_radar.const import DOMAIN, STORAGE_KEY

from .test_access import _call, _client, _person, family  # noqa: F401 - family is the fixture

ALL = {"see": "all", "history": "all", "live": True}
SELF = {"see": [], "history": "own", "live": False}


async def _save(ws, name, perms, template=None):
    r = await _call(ws, type="clan_radar/access/template_save", name=name, perms=perms, template=template)
    assert r["success"], r
    return next(t["id"] for t in r["result"]["templates"] if t["name"] == " ".join(name.split()))


async def _put(ws, user, template, own=(), perms=None):
    r = await _call(ws, type="clan_radar/access/set_advanced", user_id=user.id, template=template, own=list(own),
                    perms=perms or SELF)
    assert r["success"], r
    return next(u for u in r["result"]["logins"] if u["id"] == user.id)


async def _may(ws, mids):
    """What this login really gets: who is on its map, whose trips and whose driving report."""
    seen = {m["id"] for m in (await _call(ws, type="clan_radar/members"))["result"]["members"]}
    trips, driving = set(), set()
    for mid in mids:
        r = await _call(ws, type="clan_radar/track", member=mid, start=0)
        c = await _call(ws, type="clan_radar/checkins", member=mid, start=0)
        assert r["success"] == c["success"], mid  # check-ins say where someone was too
        if r["success"]:
            trips.add(mid)
        else:
            assert r["error"]["code"] == "unauthorized"
        r = await _call(ws, type="clan_radar/driving_report", member=mid)
        if r["success"]:
            driving.add(mid)
        else:
            assert r["error"]["code"] == "unauthorized"
    return seen, trips, driving


# The table from the request, with made-up names: who each one sees on the map, whose trips, whose driving reports.
TABLE = {
    "ada": ("ada ben cleo dov eve finn gia hana",) * 3,
    "ben": ("ada ben cleo dov finn gia", "ada ben cleo dov gia", "ada ben cleo dov gia"),
    "cleo": ("ada ben cleo dov gia",) * 3,
    "dov": ("ada ben cleo dov gia", "ada ben cleo dov", "ada ben cleo dov"),
    "eve": ("ada hana",) * 3,
    "finn": ("ben finn gia", "finn gia", "finn gia"),
    "gia": ("ben cleo finn gia", "gia", "gia"),
    "hana": ("ada eve", "eve", ""),
}


async def test_the_whole_table_from_the_request(hass, hass_ws_client, hass_admin_user, family):  # noqa: F811
    fl, _kid = family
    admin = await _client(hass, hass_ws_client, hass_admin_user)
    users = {}
    for slug in TABLE:
        await fl.async_add_member(slug.title())
        users[slug] = await hass.auth.async_create_user(slug.title(), group_ids=["system-users"])
        _person(hass, slug, users[slug])
    for slug, cols in TABLE.items():
        see, trips, driving = ([f"person.{x}" for x in c.split()] for c in cols)
        await _put(admin, users[slug], None, perms={"see": see, "history": trips, "driving": driving or "none", "live": False})
    for slug, cols in TABLE.items():
        see, trips, driving = (set(c.split()) for c in cols)
        got = await _may(await _client(hass, hass_ws_client, users[slug]), TABLE)
        # A login always sees itself, and its own trips; the table left two people off their own map.
        assert got == (see | {slug}, trips | {slug}, driving | ({slug} if driving else set())), slug


async def test_a_template_changes_everyone_on_it_but_their_exceptions(hass, hass_ws_client, hass_admin_user, family):  # noqa: F811
    fl, kid = family
    dad = await hass.auth.async_create_user("Dad", group_ids=["system-users"])
    _person(hass, "dad", dad)
    admin = await _client(hass, hass_ws_client, hass_admin_user)
    tid = await _save(admin, "Friends", {"see": ["person.mom"], "history": "own", "live": False})
    row = await _put(admin, kid, tid)
    assert (row["template"], row["own"], row["advanced"]) == (tid, [], True)
    # Dad follows it too, but has his own map: he also sees the kid.
    row = await _put(admin, dad, tid, own=["see"], perms={"see": ["person.kid", "person.mom"], "history": "all", "live": True})
    assert row["own"] == ["see"]
    assert row["perms"]["history"] == "own" and row["perms"]["live"] is False  # only the exception is taken from the form
    kws, dws = await _client(hass, hass_ws_client, kid), await _client(hass, hass_ws_client, dad)
    mids = ("mom", "dad", "kid")
    assert await _may(kws, mids) == ({"mom", "kid"}, {"kid"}, {"kid"})
    assert await _may(dws, mids) == ({"mom", "dad", "kid"}, {"dad"}, {"dad"})
    # One change to the template: both get the trips at once, only the kid loses mom from the map.
    await _save(admin, "Close friends", {"see": ["person.dad"], "history": "all", "driving": "none", "live": True}, tid)
    assert await _may(kws, mids) == ({"dad", "kid"}, {"dad", "kid"}, set())
    assert await _may(dws, mids) == ({"mom", "dad", "kid"}, {"mom", "dad", "kid"}, set())
    assert (await _call(kws, type="clan_radar/watch", member="dad"))["success"]
    assert not (await _call(kws, type="clan_radar/watch", member="mom"))["success"]
    # Taking the exception away: he follows the template again, all of it.
    row = await _put(admin, dad, tid)
    assert row["own"] == [] and await _may(dws, mids) == ({"dad"}, {"dad"}, set())
    # A login never hears about templates, only what it may do.
    me = (await _call(kws, type="clan_radar/members"))["result"]["me"]
    assert set(me) == {"see", "history", "driving", "live", "other_homes"}
    assert "templates" not in str(await _call(kws, type="clan_radar/members"))


async def test_every_part_can_be_an_exception_and_only_that_part(hass, hass_ws_client, hass_admin_user, family):  # noqa: F811
    fl, kid = family
    admin = await _client(hass, hass_ws_client, hass_admin_user)
    base = {"see": "all", "history": "all", "driving": "own", "live": True, "other_homes": True}
    mine = {"see": ["person.mom"], "history": "none", "live": False, "other_homes": False}  # driving: same as trips
    tid = await _save(admin, "T", base)
    for part in access.PARTS:
        got = (await _put(admin, kid, tid, own=[part], perms=mine))["perms"]
        want = dict(base)
        if part == "driving":
            del want["driving"]
        else:
            want[part] = mine[part]
        if part == "history":
            want["other_homes"] = False
        assert got == want, part
    # Saved again with the same exceptions after the template changed: still the same exceptions.
    await _put(admin, kid, tid, own=["driving"], perms=mine)
    await _save(admin, "T", {**base, "history": "none", "driving": "all"}, tid)
    assert access.perms_for(fl, kid) == {"see": "all", "history": "none", "live": True, "other_homes": False}


async def test_deleting_a_template_never_shows_more(hass, hass_ws_client, hass_admin_user, family):  # noqa: F811
    fl, kid = family
    admin = await _client(hass, hass_ws_client, hass_admin_user)
    tid = await _save(admin, "Friends", {"see": ["person.mom"], "history": ["person.mom"], "driving": "none", "live": False})
    await _put(admin, kid, tid)
    before = access.perms_for(fl, kid)
    ws = await _client(hass, hass_ws_client, kid)
    r = await _call(admin, type="clan_radar/access/template_delete", template=tid)
    assert r["success"] and r["result"]["templates"] == []
    assert access.perms_for(fl, kid) == before
    assert await _may(ws, ("mom", "dad", "kid")) == ({"mom", "kid"}, {"mom", "kid"}, set())
    row = next(u for u in r["result"]["logins"] if u["id"] == kid.id)
    assert row["template"] is None and row["own"] == [] and row["advanced"] is True  # still picked trips: Advanced shows them
    assert "template" not in fl.data["access"][kid.id]
    r = await _call(admin, type="clan_radar/access/template_delete", template=tid)
    assert r["error"]["code"] == "not_found"
    # A form still open on the deleted template can't bring it back or change anyone.
    r = await _call(admin, type="clan_radar/access/template_save", template=tid, name="Friends", perms=ALL)
    assert r["error"]["code"] == "not_found"
    r = await _call(admin, type="clan_radar/access/set_advanced", user_id=kid.id, template=tid, own=[], perms=ALL)
    assert r["error"]["code"] == "not_found"
    assert access.perms_for(fl, kid) == before


async def test_the_plain_form_cant_undo_what_advanced_set(hass, hass_ws_client, hass_admin_user, family):  # noqa: F811
    """An older page, or the plain Permissions form, doesn't know any of this. Saving it would show driving reports or
    trips the admin had turned off."""
    fl, kid = family
    admin = await _client(hass, hass_ws_client, hass_admin_user)
    tid = await _save(admin, "Family", ALL)
    plain = {"type": "clan_radar/access/set", "user_id": kid.id, "see": "all", "history": "all", "live": True}
    for template, own, perms in (
        (tid, [], SELF),
        (None, [], {**SELF, "driving": "none"}),
        (None, [], {**SELF, "history": ["person.mom"]}),
    ):
        await _put(admin, kid, template, own, perms)
        before = access.perms_for(fl, kid)
        r = await _call(admin, **plain)
        assert not r["success"] and r["error"]["code"] == "advanced" and "Settings, Advanced" in r["error"]["message"]
        assert access.perms_for(fl, kid) == before
    # Back to plain choices in Advanced: the plain form works again.
    assert (await _put(admin, kid, None, perms=SELF))["advanced"] is False
    assert (await _call(admin, **plain))["success"]
    assert fl.data["access"][kid.id] == {"see": "all", "history": "all", "live": True, "other_homes": False}


async def test_only_admins(hass, hass_ws_client, hass_admin_user, family):  # noqa: F811
    fl, kid = family
    admin = await _client(hass, hass_ws_client, hass_admin_user)
    tid = await _save(admin, "Friends", SELF)
    await _put(admin, kid, tid)
    data = repr((fl.data["access"], fl.data[access.TEMPLATES]))
    ws = await _client(hass, hass_ws_client, kid)
    for msg in (
        {"type": "clan_radar/access/list"},
        {"type": "clan_radar/access/template_save", "name": "Mine", "perms": ALL},
        {"type": "clan_radar/access/template_save", "template": tid, "name": "Friends", "perms": ALL},
        {"type": "clan_radar/access/template_delete", "template": tid},
        {"type": "clan_radar/access/set_advanced", "user_id": kid.id, "template": None, "own": [], "perms": ALL},
    ):
        r = await _call(ws, **msg)
        assert not r["success"] and r["error"]["code"] == "unauthorized", msg
    assert repr((fl.data["access"], fl.data[access.TEMPLATES])) == data


async def test_what_cant_be_saved_changes_nothing(hass, hass_ws_client, hass_admin_user, family):  # noqa: F811
    fl, kid = family
    admin = await _client(hass, hass_ws_client, hass_admin_user)
    tid = await _save(admin, "  Family   friends ", SELF.copy())
    assert fl.data[access.TEMPLATES][tid]["name"] == "Family friends"
    data = repr((fl.data["access"], fl.data[access.TEMPLATES]))
    save = {"type": "clan_radar/access/template_save"}
    put = {"type": "clan_radar/access/set_advanced", "user_id": kid.id, "template": None, "own": []}
    for msg, code in (
        ({**save, "name": "   ", "perms": SELF}, "no_name"),
        ({**save, "name": "FAMILY friends", "perms": SELF}, "name_taken"),
        ({**save, "name": "X", "perms": {**SELF, "see": ["person.mom", "light.kitchen"]}}, "bad_person"),
        ({**save, "name": "X", "perms": {**SELF, "history": ["person.mom\n"]}}, "bad_person"),
        ({**save, "name": "X", "perms": {**SELF, "history": "everything"}}, "invalid_format"),
        ({**save, "name": "X", "perms": {**SELF, "driving": "everything"}}, "invalid_format"),
        ({**save, "name": "X", "perms": {"see": "all"}}, "invalid_format"),
        ({**save, "name": "X", "perms": {**SELF, "admin": True}}, "invalid_format"),
        ({**save, "name": "X", "perms": {**SELF, "see": ["person.a"] * 501}}, "invalid_format"),
        ({**put, "own": ["role"], "perms": SELF}, "invalid_format"),
        ({**put, "user_id": "nobody", "perms": SELF}, "no_login"),
    ):
        r = await _call(admin, **msg)
        assert not r["success"] and r["error"]["code"] == code, (msg, r)
    assert repr((fl.data["access"], fl.data[access.TEMPLATES])) == data
    # Its own name again, in other capitals, is fine.
    assert await _save(admin, "Family Friends", SELF, tid) == tid
    for i in range(access.MAX_TEMPLATES - 1):
        await _save(admin, f"T{i}", SELF)
    r = await _call(admin, **save, name="One more", perms=SELF)
    assert r["error"]["code"] == "too_many" and len(fl.data[access.TEMPLATES]) == access.MAX_TEMPLATES
    assert await _save(admin, "T0 again", SELF, next(k for k, t in fl.data[access.TEMPLATES].items() if t["name"] == "T0"))


async def test_trips_need_the_map_too(hass, hass_ws_client, hass_admin_user, family):  # noqa: F811
    """Someone taken off a login's map is gone from its trips and driving reports as well, also when still ticked there."""
    fl, kid = family
    admin = await _client(hass, hass_ws_client, hass_admin_user)
    perms = {"see": ["person.dad"], "history": ["person.mom", "person.dad"], "driving": ["person.mom"], "live": True}
    row = await _put(admin, kid, None, perms=perms)
    assert row["perms"]["history"] == ["person.dad"] and row["perms"]["driving"] == []
    ws = await _client(hass, hass_ws_client, kid)
    want = ({"dad", "kid"}, {"dad", "kid"}, {"kid"})
    assert await _may(ws, ("mom", "dad", "kid")) == want
    # Also when it's in the store like that.
    fl.data["access"][kid.id] = dict(perms)
    assert await _may(ws, ("mom", "dad", "kid")) == want


async def test_a_pick_that_was_taken_off_doesnt_come_back_by_itself(hass, hass_ws_client, hass_admin_user, family):  # noqa: F811
    """An exception's trips go when the template takes that person off the map, and stay gone when they're put back."""
    _fl, kid = family
    admin = await _client(hass, hass_ws_client, hass_admin_user)
    both = {"see": ["person.mom", "person.dad"], "history": "own", "live": False}
    tid = await _save(admin, "Friends", both)
    await _put(admin, kid, tid, own=["history"], perms={**both, "history": ["person.mom", "device_tracker.clan_radar_dad"]})
    ws = await _client(hass, hass_ws_client, kid)
    everyone = {"mom", "dad", "kid"}
    assert await _may(ws, everyone) == (everyone, everyone, everyone)  # Dad picked by his tracker, on the map by his person
    await _save(admin, "Friends", {**both, "see": ["person.mom"]}, tid)
    assert await _may(ws, everyone) == ({"mom", "kid"},) * 3
    await _save(admin, "Friends", both, tid)
    assert await _may(ws, everyone) == (everyone, {"mom", "kid"}, {"mom", "kid"})


async def test_a_driving_report_without_trips_hides_the_way(hass, hass_ws_client, hass_admin_user, family):  # noqa: F811
    """Where someone braked or sped is part of the way they took: only for logins that may see the trips."""
    fl, kid = family

    async def report(mid, weeks):
        event = {"kind": "hard_brake", "tst": 1, "end": 2, "seconds": 1, "mph": 30, "peak_mph": 30, "lat": 41.0, "lon": -102.0}
        return {"member": mid, "weeks": [{"drives": [], "events": [event]}]}

    fl.async_driving_report = report
    admin = await _client(hass, hass_ws_client, hass_admin_user)
    ws = await _client(hass, hass_ws_client, kid)
    for trips, lat in (("own", None), (["person.dad"], 41.0), ("all", 41.0), ("none", None)):
        await _put(admin, kid, None, perms={"see": "all", "history": trips, "driving": "all", "live": False})
        r = await _call(ws, type="clan_radar/driving_report", member="dad")
        event = r["result"]["weeks"][0]["events"][0]
        assert event["lat"] == lat and (event["lon"] is None) == (lat is None) and event["mph"] == 30, trips
    r = await _call(admin, type="clan_radar/driving_report", member="dad")
    assert r["result"]["weeks"][0]["events"][0]["lat"] == 41.0


async def test_people_are_found_however_they_are_set_up(hass, hass_ws_client, hass_admin_user, family):  # noqa: F811
    """Picked by their tracker, by a person their phone is on, or by a person only linked in Clan Radar."""
    fl, kid = family
    hass.states.async_set("person.ben", "home", {"friendly_name": "Ben", "device_trackers": []})
    await fl.async_add_member("Ben", person="person.ben")
    await fl.async_add_member("Grandpa")
    admin = await _client(hass, hass_ws_client, hass_admin_user)
    picked = ["person.ben", "device_tracker.clan_radar_grandpa", "person.mom"]
    await _put(admin, kid, None, perms={"see": picked, "history": picked, "driving": picked, "live": False})
    want = {"ben", "grandpa", "mom", "kid"}
    ws = await _client(hass, hass_ws_client, kid)
    assert await _may(ws, ("mom", "dad", "kid", "ben", "grandpa")) == (want, want, want)
    # A login linked only in Clan Radar still has its own trips on a template that gives nothing else.
    ben = await hass.auth.async_create_user("Ben", group_ids=["system-users"])
    hass.states.async_set("person.ben", "home", {"user_id": ben.id, "friendly_name": "Ben", "device_trackers": []})
    await _put(admin, ben, await _save(admin, "Only me", {**SELF, "history": []}))
    bws = await _client(hass, hass_ws_client, ben)
    assert await _may(bws, ("mom", "ben")) == ({"ben"}, {"ben"}, {"ben"})


async def test_a_wall_display_can_use_a_template(hass, hass_ws_client, hass_admin_user, family):  # noqa: F811
    _fl, _kid = family
    admin = await _client(hass, hass_ws_client, hass_admin_user)
    wall = await hass.auth.async_create_user("Kitchen", group_ids=["system-users"])
    await _put(admin, wall, await _save(admin, "Screens", {"see": ["person.dad"], "history": "all", "driving": "none", "live": False}))
    ws = await _client(hass, hass_ws_client, wall)
    assert await _may(ws, ("mom", "dad", "kid")) == ({"dad"}, {"dad"}, set())


async def test_someone_removed_is_gone_from_every_list(hass, hass_ws_client, hass_admin_user, family):  # noqa: F811
    """So a new person with the same name isn't shown to anyone the admin didn't pick."""
    fl, kid = family
    hass.states.async_remove("person.dad")
    trk = "device_tracker.clan_radar_dad"
    picked = {"see": [trk, "person.mom"], "history": [trk, "person.mom"], "driving": [trk], "live": False}
    admin = await _client(hass, hass_ws_client, hass_admin_user)
    tid = await _save(admin, "Friends", picked)
    await _put(admin, kid, tid, own=["history"], perms=picked)
    await fl.async_remove_member("dad", delete_history=True)
    want = {"see": ["person.mom"], "history": ["person.mom"], "driving": [], "live": False, "other_homes": False}
    assert fl.data[access.TEMPLATES][tid]["perms"] == want
    assert access.perms_for(fl, kid) == want
    await fl.async_add_member("Dad")
    assert not access.can_see(fl, kid, "dad")
    await _save(admin, "Friends", {**want}, tid)  # and the template can't bring them back
    assert not access.can_see(fl, kid, "dad")


async def test_admins_are_never_limited_and_come_back_to_their_template(hass, hass_ws_client, hass_admin_user, family):  # noqa: F811
    fl, kid = family
    admin = await _client(hass, hass_ws_client, hass_admin_user)
    tid = await _save(admin, "Friends", SELF)
    await _put(admin, kid, tid)
    assert (await _call(admin, type="clan_radar/role", member="kid", role="admin"))["success"]
    ws = await _client(hass, hass_ws_client, kid)
    assert (await _may(ws, ("mom", "dad", "kid")))[2] == {"mom", "dad", "kid"}
    # Not an admin any more: what the admin had chosen for them counts again, not everything.
    assert (await _call(admin, type="clan_radar/role", member="kid", role="adult"))["success"]
    assert await _may(ws, ("mom", "dad", "kid")) == ({"kid"}, {"kid"}, {"kid"})


async def test_nothing_changes_until_someone_uses_advanced(hass, hass_ws_client, hass_admin_user, family):  # noqa: F811
    fl, kid = family
    before = {"see": "all", "history": "all", "live": True, "other_homes": False}
    fl.data["access"][kid.id] = dict(before)
    admin = await _client(hass, hass_ws_client, hass_admin_user)
    r = (await _call(admin, type="clan_radar/access/list"))["result"]
    row = next(u for u in r["logins"] if u["id"] == kid.id)
    assert r["templates"] == [] and row["perms"] == before and row["advanced"] is False
    assert access.TEMPLATES not in fl.data and fl.data["access"][kid.id] == before
    # Making a template touches nobody.
    await _save(admin, "Friends", SELF)
    assert fl.data["access"][kid.id] == before and access.perms_for(fl, kid) == before


async def test_a_restart_keeps_templates_and_exceptions(hass, hass_ws_client, hass_admin_user, family, hass_storage):  # noqa: F811
    fl, kid = family
    admin = await _client(hass, hass_ws_client, hass_admin_user)
    tid = await _save(admin, "Friends", {"see": ["person.mom"], "history": "own", "driving": "none", "live": False})
    await _put(admin, kid, tid, own=["live"], perms={**SELF, "live": True})
    want = access.perms_for(fl, kid)
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    fl = hass.data[DOMAIN]
    assert access.perms_for(fl, kid) == want == {
        "see": ["person.mom"], "history": "own", "driving": "none", "live": True, "other_homes": False}
    admin = await _client(hass, hass_ws_client, hass_admin_user)
    await _save(admin, "Friends", {**SELF, "history": "none"}, tid)
    assert access.perms_for(fl, kid) == {"see": [], "history": "none", "live": True, "other_homes": False}
    assert hass_storage[STORAGE_KEY]["data"][access.TEMPLATES][tid]["name"] == "Friends"


async def test_the_version_before_reads_it_without_showing_more(hass, hass_ws_client, hass_admin_user, family):  # noqa: F811
    """Someone going back to 0.9.9b27: it knows see, "all"/"own"/"none" trips, live and other homes, nothing else."""
    fl, kid = family
    admin = await _client(hass, hass_ws_client, hass_admin_user)
    tid = await _save(admin, "Friends", {"see": ["person.mom"], "history": ["person.mom"], "live": False})
    await _put(admin, kid, tid)
    stored = fl.data["access"][kid.id]
    assert stored["see"] == ["person.mom"] and stored["live"] is False and stored["other_homes"] is False
    assert stored["history"] not in ("all", "own", "none")  # that version then goes by "own": less, never more


def test_odd_things_in_the_store_never_open_anything():
    closed = {"see": [], "history": "none", "live": False}
    assert access.clean({**closed, "driving": "everyone"})["driving"] == "none"
    assert access.clean({**closed, "driving": True})["driving"] == "none"
    assert access.clean({**closed, "driving": {"a": 1}})["driving"] == "none"
    assert access.clean({**closed, "history": {"a": 1}})["history"] == "own"
    assert access.clean({**closed, "history": [1, None, "", "person.mom", "person.mom"]})["history"] == ["person.mom"]
    assert "driving" not in access.clean({**closed, "driving": None})
    assert access.clean({**closed, "history": ["person.mom"], "other_homes": True})["other_homes"] is False
    assert "driving" not in access.clean(None)


def test_texts_are_in_every_language():
    """The permission list and its warning go through the translation files, in all 13 languages."""
    root = Path(__file__).parents[1] / "custom_components/clan_radar/frontend"
    src = (root / "clan-radar.js").read_text(encoding="utf-8")
    card = src[src.index("/* ---------- permission list"):src.index("async _advDelete")]
    keys = {a or b for a, b in re.findall(r"""tr\((?:'((?:[^'\\]|\\.)*)'|"([^"]*)")""", card)}
    keys |= {"Open permission list", "To change them, go to Settings \u2192 Advanced \u2192 Permission list.",
             "{name}'s permissions are set in the permission list: {summary}.", "no driving reports", "all driving reports"}
    keys |= {k for pair in re.findall(r"tn\([^,]+, '([^']*)', '([^']*)'", card) for k in pair}
    assert len(keys) > 60 and "Experimental features" in keys
    files = list((root / "i18n").glob("*.json"))
    assert len(files) == 13
    for f in files:
        have = json.loads(f.read_text(encoding="utf-8"))
        for k in keys:
            assert have.get(k), (f.stem, k)
            assert set(re.findall(r"\{\w+\}", have[k])) == set(re.findall(r"\{\w+\}", k)), (f.stem, k)
