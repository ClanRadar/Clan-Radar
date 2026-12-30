"""The people a phone's own OwnTracks map gets: only who its person's login may see in Clan Radar's Permissions."""

from __future__ import annotations

import json
import re
import time

import pytest

from custom_components.clan_radar import access
from custom_components.clan_radar.const import DOMAIN
from custom_components.clan_radar.crypto import decrypt_payload, encrypt_payload, new_key

from .test_access import TRK, _setup
from .test_any_place import CARD
from .test_clans import ANN, _link_other_home, _sync, home as clan_home  # noqa: F401 - a fixture
from .test_days_off import I18N
from .test_permission_templates import _put, _save

IOS, ANDROID = "OwnTracks/27.1.2 CFNetwork/3900 Darwin/27.1.0", "Owntracks-Android/gms/420600000"
EVERYONE = {"mom", "dad", "kid", "gran"}


class _Req:
    def __init__(self, body, ua):
        self._body, self.headers = body, {"User-Agent": ua}

    async def json(self):
        return self._body


async def _post(fl, mid, body, ua=IOS):
    r = await fl._handle_location_hook(fl.hass, fl.members[mid]["webhook_id"], _Req(body, ua))
    return json.loads(r.text)  # always JSON, or phones think Clan Radar is down


def _point(ago=0):
    return {"_type": "location", "lat": 41.1, "lon": -102.1, "tst": int(time.time()) - ago, "acc": 5}


def _people(reply):
    """Who is in a reply, by where they are and by name: both must say the same."""
    spots = {m["topic"].split("/")[1] for m in reply if m["_type"] == "location"}
    names = {m["name"].lower() for m in reply if m["_type"] == "card"}
    assert spots == names
    return spots


async def _gets(fl, mid, **kw):
    return _people(await _post(fl, mid, _point(), **kw))


def _limit(fl, user, *see):
    fl.data["access"][user.id] = {"see": list(see), "history": "own", "live": False}


def _set_person(hass, slug, user=None, trackers=None, **attrs):
    attrs["device_trackers"] = [TRK.format(slug)] if trackers is None else trackers
    if user is not None:
        attrs["user_id"] = user.id
    hass.states.async_set(f"person.{slug}", "home", attrs)


@pytest.fixture
async def home(hass, hass_admin_user):
    """Mom is an admin, Kid has a login of their own, Dad and Gran only have a phone."""
    fl = await _setup(hass)
    await fl.async_add_member("Gran")
    kid = await hass.auth.async_create_user("Kid", group_ids=["system-users"])
    _set_person(hass, "mom", hass_admin_user)
    _set_person(hass, "dad")
    _set_person(hass, "kid", kid)
    now = int(time.time())
    for i, mid in enumerate(sorted(EVERYONE)):
        fl.last[mid] = {"tst": now - 60, "lat": 41.0 + i, "lon": -102.0, "acc": 5, "vel": 0, "batt": 50}
    return fl, kid


async def test_a_limited_login_gets_only_the_people_picked(hass, home):
    fl, kid = home
    _limit(fl, kid, "person.mom")
    assert await _gets(fl, "kid") == {"mom"}
    _limit(fl, kid, TRK.format("gran"))  # someone who's on the map as a tracker, without a person
    assert await _gets(fl, "kid") == {"gran"}


async def test_changes_count_from_the_next_message(hass, home):
    fl, kid = home
    assert await _gets(fl, "kid") == EVERYONE - {"kid"}  # a login nobody limited
    _limit(fl, kid, "person.mom", "person.dad")
    assert await _gets(fl, "kid") == {"mom", "dad"}
    _limit(fl, kid, "person.dad")
    assert await _gets(fl, "kid") == {"dad"}
    fl.data["access"][kid.id] = dict(access.NEW_LOGIN)
    assert await _gets(fl, "kid") == EVERYONE - {"kid"}


async def test_an_admin_and_an_unlimited_login_get_everyone(hass, home):
    fl, _kid = home
    assert await _gets(fl, "mom") == EVERYONE - {"mom"}
    assert await _gets(fl, "kid") == EVERYONE - {"kid"}


async def test_late_and_batched_points_get_no_more(hass, home):
    fl, kid = home
    _limit(fl, kid, "person.mom")
    assert _people(await _post(fl, "kid", _point(ago=6 * 3600))) == {"mom"}
    assert _people(await _post(fl, "kid", [_point(ago=s) for s in (900, 600, 300)])) == {"mom"}
    for body in ({"_type": "status", "iOS": {}}, {"_type": "waypoints", "waypoints": []}, {}, []):
        assert _people(await _post(fl, "kid", body)) <= {"mom"}


@pytest.mark.parametrize("ua", [IOS, ANDROID])
@pytest.mark.parametrize("encrypted", [False, True])
async def test_nobody_to_send_is_still_an_answer(hass, home, ua, encrypted):
    fl, kid = home
    _limit(fl, kid)
    m, body = fl.members["kid"], _point()
    if encrypted:
        m["enc_key"] = new_key()
        body = {"_type": "encrypted", "data": encrypt_payload(m["enc_key"], json.dumps(body))}
    reply = await _post(fl, "kid", body, ua)
    if isinstance(reply, dict):
        assert encrypted and reply["_type"] == "encrypted"
        reply = json.loads(decrypt_payload(m["enc_key"], reply["data"]))
    assert isinstance(reply, list) and _people(reply) == set()


async def test_the_phones_own_messages_still_get_through(hass, home):
    fl, kid = home
    _limit(fl, kid)
    fl.watch("kid")
    reply = await _post(fl, "kid", _point())
    assert "reportLocation" in {m.get("action") for m in reply} and _people(reply) == set()


# ---------- every way a phone can belong to a login ----------
async def test_linked_only_in_clan_radar(hass, home):
    """A person written in Home Assistant's files: Clan Radar can't put the phone on them."""
    fl, _kid = home
    ben = await hass.auth.async_create_user("Ben", group_ids=["system-users"])
    _set_person(hass, "ben", ben, trackers=[])
    fl.members["gran"]["person"] = "person.ben"
    _limit(fl, ben, "person.kid")
    assert await _gets(fl, "gran") == {"kid"}


async def test_the_linked_person_decides_and_not_who_else_has_the_tracker(hass, home):
    fl, kid = home
    fl.members["kid"]["person"] = "person.kid"
    _set_person(hass, "mom", (await _admin(hass)), trackers=[TRK.format("mom"), TRK.format("kid")])
    _limit(fl, kid, "person.dad")
    assert await _gets(fl, "kid") == {"dad"}


async def _admin(hass):
    return next(u for u in await hass.auth.async_get_users() if u.is_admin and not u.system_generated)


async def test_linked_to_a_person_without_a_login(hass, home):
    """The login is on another person who has the phone."""
    fl, kid = home
    _set_person(hass, "tablet", trackers=[])
    fl.members["kid"]["person"] = "person.tablet"
    _limit(fl, kid, "person.mom")
    assert await _gets(fl, "kid") == {"mom"}


async def test_a_phone_two_logins_share_gets_who_both_may_see(hass, home):
    fl, kid = home
    sis = await hass.auth.async_create_user("Sis", group_ids=["system-users"])
    _set_person(hass, "sis", sis, trackers=[TRK.format("kid")])
    _limit(fl, kid, "person.mom", "person.dad")
    _limit(fl, sis, "person.dad", TRK.format("gran"))
    assert await _gets(fl, "kid") == {"dad"}


async def test_two_people_with_one_login_see_each_other(hass, home):
    fl, kid = home
    _set_person(hass, "dad", kid)
    _limit(fl, kid, TRK.format("gran"))
    assert await _gets(fl, "dad") == {"kid", "gran"}
    assert await _gets(fl, "kid") == {"dad", "gran"}


# ---------- no login, or not any more ----------
async def test_a_phone_that_never_had_a_login_gets_everyone(hass, home):
    """Grandparents and kids with only OwnTracks: nobody limited them, and there's no login to limit."""
    fl, kid = home
    _limit(fl, kid, "person.mom")
    assert await _gets(fl, "gran") == EVERYONE - {"gran"}  # no person at all
    assert await _gets(fl, "dad") == EVERYONE - {"dad"}    # a person without a login
    fl.members["dad"]["person"] = "person.dad"
    assert await _gets(fl, "dad") == EVERYONE - {"dad"}
    phones = await access.async_list_phones(fl)
    assert phones == [{"id": "dad", "name": "Dad", "why": "no_login"}, {"id": "gran", "name": "Gran", "why": "no_login"}]


async def test_a_login_thats_switched_off_gets_nobody(hass, home):
    fl, kid = home
    await hass.auth.async_update_user(kid, is_active=False)
    assert await _gets(fl, "kid") == set()
    await hass.auth.async_update_user(kid, is_active=True)
    assert await _gets(fl, "kid") == EVERYONE - {"kid"}


@pytest.mark.parametrize("linked", [False, True])
@pytest.mark.parametrize("left_on_person", [False, True])
async def test_a_deleted_login_doesnt_count_as_never_had_one(hass, home, linked, left_on_person):
    """Home Assistant takes a deleted login off its person, but one from configuration.yaml keeps it."""
    fl, kid = home
    if linked:
        fl.members["kid"]["person"] = "person.kid"
    _limit(fl, kid, "person.mom")
    assert await _gets(fl, "kid") == {"mom"}
    await hass.auth.async_remove_user(kid)
    _set_person(hass, "kid", kid if left_on_person else None)
    assert await _gets(fl, "kid") == set()
    assert {"id": "kid", "name": "Kid", "why": "login_off"} in await access.async_list_phones(fl)
    # A new login brings the phone back, by the new login's own permissions.
    again = await hass.auth.async_create_user("Kid", group_ids=["system-users"])
    _set_person(hass, "kid", again)
    _limit(fl, again, "person.dad")
    assert await _gets(fl, "kid") == {"dad"}


async def test_picking_another_person_forgets_the_old_login(hass, home):
    fl, kid = home
    fl.members["kid"]["person"] = "person.kid"
    await _gets(fl, "kid")
    _set_person(hass, "kid", None)
    await hass.auth.async_remove_user(kid)
    _set_person(hass, "nan", trackers=[])
    await fl.async_update_member("kid", name="Kid", person="person.kid")  # only saved again: nothing changed
    assert await _gets(fl, "kid") == set()
    await fl.async_update_member("kid", person="person.nan")
    assert await _gets(fl, "kid") == EVERYONE - {"kid"}


async def test_a_person_that_is_gone_or_not_there_yet(hass, home):
    """While Home Assistant starts, or after the person was deleted: not a reason to send everyone."""
    fl, kid = home
    fl.members["gran"]["person"] = "person.gran"
    assert await _gets(fl, "gran") == set()
    hass.states.async_set("person.gran", "unavailable", {"restored": True})
    assert await _gets(fl, "gran") == set()
    # A phone whose login is known keeps going by it.
    fl.members["kid"]["person"] = "person.kid"
    _limit(fl, kid, "person.mom")
    assert await _gets(fl, "kid") == {"mom"}
    hass.states.async_remove("person.kid")
    assert await _gets(fl, "kid") == {"mom"}


async def test_the_login_is_remembered_over_a_restart(hass, home, hass_storage):
    fl, kid = home
    _limit(fl, kid, "person.mom")
    await _gets(fl, "kid")
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    fl = hass.data[DOMAIN]
    assert fl.members["kid"]["logins"] == [kid.id]
    now = int(time.time())
    for mid in EVERYONE:
        fl.last[mid] = {"tst": now, "lat": 41.0, "lon": -102.0}
    assert await _gets(fl, "kid") == {"mom"}


# ---------- people who come and go ----------
async def test_someone_removed_and_added_again_is_not_seen(hass, home):
    fl, kid = home
    _limit(fl, kid, "person.mom", "person.dad")
    await fl.async_remove_member("dad", True)
    assert await _gets(fl, "kid") == {"mom"}
    assert fl.data["access"][kid.id]["see"] == ["person.mom"]


async def test_an_id_in_the_list_that_no_longer_exists_does_nothing(hass, home):
    fl, kid = home
    _limit(fl, kid, "person.long_gone", "device_tracker.clan_radar_long_gone")
    assert await _gets(fl, "kid") == set()


async def test_permissions_lists_phones_without_a_login(hass, hass_ws_client, home):
    fl, kid = home
    ws = await hass_ws_client(hass)
    await ws.send_json({"id": 1, "type": "clan_radar/access/list"})
    r = await ws.receive_json()
    assert [(p["id"], p["why"]) for p in r["result"]["phones"]] == [("dad", "no_login"), ("gran", "no_login")]
    fl.members["gran"]["source"] = "device_tracker.other"
    fl.members["gran"]["source_kind"] = "app"  # no OwnTracks there to limit
    await ws.send_json({"id": 2, "type": "clan_radar/access/list"})
    assert [p["id"] for p in (await ws.receive_json())["result"]["phones"]] == ["dad"]


def test_the_new_texts_are_in_every_language():
    texts = set()
    for start in ("_otStaysHtml(kind", "_noLoginWhy(why", "_noLoginHow("):
        at = CARD.index("\n    " + start)
        code = CARD[at:CARD.index("\n    }\n", at)]
        texts |= {a or b for a, b in re.findall(r"""tr\((?:'((?:[^'\\]|\\.)*)'|"((?:[^"\\]|\\.)*)")""", code)}
    assert len(texts) == 7
    for f in sorted(I18N.glob("*.json")):
        words = json.loads(f.read_text(encoding="utf-8"))
        for text in texts | {"Phones without a login"}:
            assert words.get(text, "").strip(), (f.stem, text)
            assert re.findall(r"</?b>", words[text]) == re.findall(r"</?b>", text), (f.stem, text)


# ---------- roles, permission templates and clans ----------
async def test_a_role_counts_more_than_home_assistants_own_setting(hass, home, hass_admin_user):
    fl, kid = home
    _limit(fl, kid, "person.mom")
    _limit(fl, hass_admin_user, "person.dad")
    assert (await _gets(fl, "kid"), await _gets(fl, "mom")) == ({"mom"}, EVERYONE - {"mom"})
    fl.members["kid"]["role"], fl.members["mom"]["role"] = "admin", "adult"
    assert (await _gets(fl, "kid"), await _gets(fl, "mom")) == (EVERYONE - {"kid"}, {"dad"})
    fl.members["kid"]["role"] = "kid"
    assert await _gets(fl, "kid") == {"mom"}


async def test_a_changed_template_counts_from_the_next_message(hass, hass_ws_client, home):
    fl, kid = home
    ws = await hass_ws_client(hass)
    tid = await _save(ws, "Friends", {"see": ["person.mom"], "history": "own", "live": False})
    await _put(ws, kid, tid)
    assert await _gets(fl, "kid") == {"mom"}
    await _save(ws, "Friends", {"see": ["person.dad"], "history": "own", "live": False}, tid)
    assert await _gets(fl, "kid") == {"dad"}
    # An exception for this login counts more than the template.
    await _put(ws, kid, tid, own=["see"], perms={"see": ["person.mom", "person.dad"], "history": "own", "live": False})
    assert await _gets(fl, "kid") == {"mom", "dad"}


async def test_people_from_another_home_never_come_along(hass, hass_client_no_auth, clan_home):  # noqa: F811
    fl, mom, dad, kid, _sent = clan_home
    cid = await fl.clans.async_create(mom, "Cousins", None)
    client, _lid, path = await _link_other_home(hass, hass_client_no_auth, fl, cid, mom)
    assert await _sync(client, path, 1, [{"rid": ANN, "name": "Ann"}]) == 200
    fl.last["mom"] = {"tst": int(time.time()), "lat": 41.0, "lon": -102.0}
    assert await _gets(fl, "kid") == {"mom"} and await _gets(fl, "grandpa") == {"kid", "mom"}
