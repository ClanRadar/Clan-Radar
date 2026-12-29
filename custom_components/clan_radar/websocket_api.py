"""Websocket commands used by the Clan Radar map card."""

from __future__ import annotations

import time
from functools import wraps
from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import Unauthorized
from homeassistant.helpers.dispatcher import async_dispatcher_send

from . import access, checkin, days_off, driving, forward, geocoder, home_updates, one_time, spots, valhalla, walks
from .addresses import NotReachable
from .const import (
    CONF_PRIVATE_MODE, CONF_SPEEDING_MPH, DOMAIN, INVITE_HOURS, SIGNAL_MEMBER_UPDATED, SOURCE_FINDMY, SOURCE_OWNTRACKS,
    TRAVEL_MAX_HOURS, WATCH_DEFAULT_MINUTES,
)


def _fl(hass: HomeAssistant):
    return hass.data.get(DOMAIN)


@callback
def async_register_websocket(hass: HomeAssistant) -> None:
    for cmd in (
        ws_members, ws_track, ws_driving, ws_add, ws_update, ws_remove, ws_invite, ws_revoke, ws_watch,
        ws_access_list, ws_access_set, ws_access_set_advanced, ws_access_template_save, ws_access_template_delete, ws_hidden_set, ws_color_set, ws_things_set, ws_sources, ws_set_source, ws_set_app_backup, ws_findmy_link, ws_findmy_stop,
        ws_settings_set, ws_home_updates_set, ws_walks_set, ws_places_set, ws_address_set, ws_geocode, ws_roads_match, ws_roads_home, ws_roads_route,
        ws_home_set, ws_travel_set, ws_travel_end, ws_checkin, ws_checkins, ws_checkin_subs, ws_clans, ws_picture,
        ws_roles, ws_role_set, ws_forward_get, ws_forward_set, ws_forward_remove, ws_forward_retry,
        ws_days_off_set, ws_days_off_remove, ws_one_time_set, ws_one_time_phones, ws_one_time_remove,
    ):
        websocket_api.async_register_command(hass, cmd)


def _not_ready(connection, msg) -> None:
    connection.send_error(msg["id"], "not_ready", "Clan Radar is not set up")


def require_cr_admin(func):
    """Like Home Assistant's require_admin, but for a Clan Radar admin: their person's role is Admin (access.is_admin)."""

    @wraps(func)
    def with_admin(hass: HomeAssistant, connection, msg: dict[str, Any]):
        if not access.is_admin(_fl(hass), connection.user):
            raise Unauthorized
        return func(hass, connection, msg)

    return with_admin


def _my_role(fl, user) -> str | None:
    """The role of this login's own person, for the card; None for a login with no person in Clan Radar."""
    own = checkin.owned_members(fl, user) if user else []
    roles = [access.role_of(fl, mid, user) for mid in own]
    return "admin" if "admin" in roles else (roles[0] if roles else None)


def _not_allowed(connection, msg) -> None:
    connection.send_error(msg["id"], websocket_api.ERR_UNAUTHORIZED, "Your login isn't allowed to do that")


def _fixes_for(fl, user, see) -> list[dict[str, Any]]:
    """Corrected addresses. Where they are says where someone has been, so a login that can't see everyone only gets
    the ones next to a person it can see."""
    fixes = fl.data.get("address_fixes", [])
    if access.is_admin(fl, user) or see == "all":
        return fixes
    # Next to where they're shown (#153), as the card looks addresses up there.
    here = [p for mid in fl.last if mid in fl.members and access.can_see(fl, user, mid) and (p := fl.pin(mid))]
    return [f for f in fixes if any(spots.nearest([f], p["lat"], p["lon"], spots.NEAR_M) for p in here)]


def _colors_for(fl, user, see) -> dict[str, str]:
    """Picked colors, only for the people and things this login can see: an entity id gives away a name."""
    things = {t.get("entity_id") for t in fl.data.get("things", [])}

    def shown(eid: str) -> bool:
        if access.is_admin(fl, user) or see == "all" or eid in see or eid in things:
            return True
        st = fl.hass.states.get(eid)
        return bool(user and st and st.attributes.get("user_id") == user.id)

    return {e: c for e, c in fl.data.get("colors", {}).items() if shown(e)}


@websocket_api.websocket_command({vol.Required("type"): "clan_radar/members", vol.Optional("page"): str})
@callback
def ws_members(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    fl = _fl(hass)
    if fl is None:
        return _not_ready(connection, msg)
    user = connection.user
    if msg.get("page") and access.is_admin(fl, user):
        # Where the card is, so a tapped notification (crash alert, Find My, OwnTracks stopped) opens it.
        hass.async_create_task(fl.async_set_card_page(msg["page"]))
    from . import CARD_VERSION  # noqa: PLC0415 - this module is loaded by the package itself

    perms = access.perms_for(fl, user)
    see = perms["see"]
    connection.send_result(msg["id"], {
        "card": CARD_VERSION,  # the card refreshes itself when the page it's on is older
        "members": [fl.member_info(mid) for mid in fl.members if access.can_see(fl, user, mid)],
        "now": int(time.time()),
        "admin": access.is_admin(fl, user),
        "role": _my_role(fl, user),
        "me": perms,
        "hidden": sorted(fl.data.get("hidden", [])),
        "things": fl.data.get("things", []),
        "source_names": fl.source_names(),
        "colors": _colors_for(fl, user, see),
        "places": fl.data.get("places", {}),
        "address_fixes": _fixes_for(fl, user, see),
        "settings": {"speeding_mph": fl.speeding_mph},
        "private_mode": fl.private_mode,
        "home_updates": fl.home_updates_info() if access.is_admin(fl, user) else None,
        "walks": fl.walks_info() if access.is_admin(fl, user) else None,
        # Location forwarding (forward.py): which servers are on, for admins, and for everyone whether their own
        # locations are passed on. Addresses, logins and keys are never here.
        "forward": {**fl.forward.card_info(), "down": fl.forward.down_now()} if access.is_admin(fl, user) else None,
        "forward_me": fl.forward.passed_on(checkin.owned_members(fl, user)),
        "own_roads": bool(fl.valhalla_urls),
        "own_geocoder": bool(fl.geocoder_url),  # the address itself stays here: it can hold a key
        "down": fl.down_now() if access.is_admin(fl, user) else [],
        "person_homes": {p: fl.home_info(p) for p in fl.data.get("person_homes", {}) if (st := fl.hass.states.get(p)) and user and (access.is_admin(fl, user) or user.id == st.attributes.get("user_id") or see == "all" or p in see)},
        "my_phones": fl.notify_services_for(connection.user.id if connection.user else None),
        # Whose phones an admin can send an alert to, besides their own (#140).
        "family_phones": checkin.family_phones(fl, user.id) if access.is_admin(fl, user) else [],
        **_checkin_info(fl, user),
        **(fl.clans.card_info(user) if fl.clans else {"clans": [], "clan_pick": [], "clan_states": []}),
        # Only for whoever sets up alerts, and None for the rest.
        "days_off": days_off.info(fl) if access.is_admin(fl, user) else None,
        "one_time": fl.one_time.info() if access.is_admin(fl, user) and fl.one_time else None,
    })


def _checkin_info(fl, user) -> dict[str, Any]:
    """What the card needs for check-ins: who this login can check in, its "Get check-ins" choice and
    phones, and the newest check-in of each person whose history it may see (to know when to refresh)."""
    uid = user.id if user else None
    return {
        "checkin_members": checkin.owned_members(fl, user),
        "checkin_sub": fl.data.get("checkin_subs", {}).get(uid) if uid else None,
        "checkin_phones": checkin.owned_phones(fl, uid),
        "checkin_last": {
            mid: cid for mid, cid in fl.checkin_last.items()
            if mid in fl.members and access.can_history(fl, user, mid)
        },
    }


def _refused(connection, msg, err: checkin.Refused | days_off.Refused | one_time.Refused) -> None:
    connection.send_error(msg["id"], err.code, str(err))


def _active(connection) -> bool:
    return connection.user is not None and connection.user.is_active


@websocket_api.websocket_command({
    vol.Required("type"): "clan_radar/checkin",
    vol.Optional("member"): str,
    vol.Optional("place"): vol.Any(None, str),
})
@websocket_api.async_response
async def ws_checkin(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    fl = _fl(hass)
    if fl is None:
        return _not_ready(connection, msg)
    if not _active(connection):
        return _not_allowed(connection, msg)
    try:
        result = await checkin.async_check_in(fl, connection.user, msg.get("member"), msg.get("place"))
    except checkin.Refused as err:
        return _refused(connection, msg, err)
    connection.send_result(msg["id"], result)


@websocket_api.websocket_command({
    vol.Required("type"): "clan_radar/checkins",
    vol.Required("member"): str,
    vol.Required("start"): vol.Coerce(int),
    vol.Optional("end"): vol.Coerce(int),
    vol.Optional("after"): vol.All([vol.Coerce(int)], vol.Length(min=2, max=2)),
})
@websocket_api.async_response
async def ws_checkins(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """A person's check-ins, oldest first, a page at a time (same permission as their trips)."""
    fl = _fl(hass)
    if fl is None or msg["member"] not in fl.members:
        return connection.send_error(msg["id"], "not_found", "Unknown member")
    if not _active(connection) or not access.can_history(fl, connection.user, msg["member"]):
        return _not_allowed(connection, msg)
    end = msg.get("end") or int(time.time()) + 60
    after = tuple(msg["after"]) if msg.get("after") else None
    rows = await hass.async_add_executor_job(
        fl.db.checkins_page, msg["member"], msg["start"], end, after, checkin.PAGE + 1
    )
    more = len(rows) > checkin.PAGE
    rows = rows[:checkin.PAGE]
    connection.send_result(msg["id"], {
        "items": rows,
        "next": [rows[-1]["tst"], rows[-1]["id"]] if more else None,
    })


@websocket_api.websocket_command({
    vol.Required("type"): "clan_radar/checkin_subs",
    vol.Required("phones"): [str],
    vol.Optional("page", default=""): str,
})
@websocket_api.async_response
async def ws_checkin_subs(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Turn "Get check-ins" on for some of this login's phones, or off with an empty list."""
    fl = _fl(hass)
    if fl is None:
        return _not_ready(connection, msg)
    if not _active(connection):
        return _not_allowed(connection, msg)
    try:
        sub = await checkin.async_set_subscription(fl, connection.user, msg["phones"], msg["page"])
    except checkin.Refused as err:
        return _refused(connection, msg, err)
    connection.send_result(msg["id"], sub)


@websocket_api.websocket_command({
    vol.Required("type"): "clan_radar/track",
    vol.Required("member"): str,
    vol.Required("start"): vol.Coerce(int),
    vol.Optional("end"): vol.Coerce(int),
})
@websocket_api.async_response
async def ws_track(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    fl = _fl(hass)
    if not _history_ok(fl, connection, msg):
        return
    end = msg.get("end") or int(time.time()) + 60
    rows = await hass.async_add_executor_job(fl.db.track, msg["member"], msg["start"], end, TRACK_PAGE + 1)
    more = len(rows) > TRACK_PAGE
    rows = rows[:TRACK_PAGE]
    connection.send_result(msg["id"], {
        "fields": ["tst", "lat", "lon", "acc", "vel", "alt", "cog", "batt", "bs", "conn", "trig", "received", "backfilled"],
        "points": rows,
        # A long range comes in pages, oldest first: ask again from next_start for the rest (#68).
        "more": more,
        "next_start": int(rows[-1][0]) + 1 if more else None,
    })


@websocket_api.websocket_command({
    vol.Required("type"): "clan_radar/geocode",
    vol.Optional("lat"): vol.All(vol.Coerce(float), vol.Range(-90, 90)),
    vol.Optional("lon"): vol.All(vol.Coerce(float), vol.Range(-180, 180)),
    vol.Optional("q"): vol.All(str, vol.Length(min=1, max=200)),
})
@websocket_api.async_response
async def ws_geocode(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """The address at a spot: from the family's own server when an admin set one (geocoder.py), otherwise from the
    neighbourhood maps kept at home (addresses.py)."""
    fl = _fl(hass)
    if fl is None:
        return _not_ready(connection, msg)
    if not (base := fl.geocoder_url):
        if "lat" not in msg or "lon" not in msg:
            return connection.send_error(msg["id"], "not_set", "No address server is set")
        try:
            found = await fl.addresses.find(msg["lat"], msg["lon"], hass.config.country, download=not fl.private_mode)
        except NotReachable:
            return connection.send_error(msg["id"], "not_here", "That neighbourhood isn't downloaded yet")
        return connection.send_result(msg["id"], {"address": found})
    if "q" not in msg and not ("lat" in msg and "lon" in msg):
        return connection.send_error(msg["id"], websocket_api.ERR_INVALID_FORMAT, "Send lat and lon, or q")
    try:
        if "q" in msg:
            result: Any = await geocoder.search(hass, base, msg["q"], hass.config.country, fl.geocoder_backend)
        else:
            result = await geocoder.reverse(hass, base, msg["lat"], msg["lon"], fl.geocoder_backend)
    except geocoder.GeocoderDown as err:
        fl.note_down("geocoder")
        return connection.send_error(msg["id"], "geocoder_down", str(err))
    except geocoder.GeocoderError as err:
        fl.note_up("geocoder")
        return connection.send_error(msg["id"], "geocoder", str(err))
    fl.note_up("geocoder")
    connection.send_result(msg["id"], {"result": result})


_LAT, _LON = vol.All(vol.Coerce(float), vol.Range(-90, 90)), vol.All(vol.Coerce(float), vol.Range(-180, 180))


@websocket_api.websocket_command({
    vol.Required("type"): "clan_radar/roads/match",
    vol.Required("points"): vol.All([vol.ExactSequence([_LAT, _LON])], vol.Length(min=2, max=20000)),
    vol.Optional("foot", default=False): bool,
})
@websocket_api.async_response
async def ws_roads_match(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Draw a trip along the roads with the family's own road server. Never asks a public one."""
    fl = _fl(hass)
    if fl is None:
        return _not_ready(connection, msg)
    if not (urls := fl.valhalla_urls):
        return connection.send_error(msg["id"], "not_set", "No road server is set")
    try:
        got = await valhalla.match(hass, urls, [(a, b) for a, b in msg["points"]], msg["foot"])
    except valhalla.ValhallaDown:
        fl.note_down("roads")
        return connection.send_error(msg["id"], "roads", "The road server couldn't be reached")
    fl.note_up("roads")
    connection.send_result(msg["id"], got)


@websocket_api.websocket_command({
    vol.Required("type"): "clan_radar/roads/home", vol.Required("lat"): _LAT, vol.Required("lon"): _LON,
    vol.Optional("zone"): str,  # their own Home (#116), else zone.home
})
@websocket_api.async_response
async def ws_roads_home(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """The drive home from a spot, for someone located by another tracker. Own road server only."""
    fl = _fl(hass)
    zone = msg.get("zone") or "zone.home"
    home = hass.states.get(zone) if zone.startswith("zone.") else None
    if fl is None:
        return _not_ready(connection, msg)
    if not fl.valhalla_urls or home is None or home.attributes.get("latitude") is None:
        return connection.send_error(msg["id"], "not_set", "No road server or home is set")
    end = (home.attributes["latitude"], home.attributes["longitude"])
    try:
        got = await valhalla.drive(hass, fl.valhalla_urls, (msg["lat"], msg["lon"]), end)
    except valhalla.ValhallaDown:
        fl.note_down("roads")
        return connection.send_error(msg["id"], "roads", "The road server couldn't be reached")
    fl.note_up("roads")
    connection.send_result(msg["id"], got)


@websocket_api.websocket_command({
    vol.Required("type"): "clan_radar/roads/route",
    vol.Required("lat"): _LAT, vol.Required("lon"): _LON, vol.Required("to_lat"): _LAT, vol.Required("to_lon"): _LON,
})
@websocket_api.async_response
async def ws_roads_route(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """The drive from one spot to another: how far someone is from whoever's looking. Own road server only."""
    fl = _fl(hass)
    if fl is None:
        return _not_ready(connection, msg)
    if not fl.valhalla_urls:
        return connection.send_error(msg["id"], "not_set", "No road server is set")
    try:
        got = await valhalla.drive(hass, fl.valhalla_urls, (msg["lat"], msg["lon"]), (msg["to_lat"], msg["to_lon"]))
    except valhalla.ValhallaDown:
        fl.note_down("roads")
        return connection.send_error(msg["id"], "roads", "The road server couldn't be reached")
    fl.note_up("roads")
    connection.send_result(msg["id"], got)


TRACK_PAGE = 20000  # points per page of clan_radar/track


def _history_ok(fl, connection, msg, may: str = "can_history") -> bool:
    """Someone of this home the login may see the trips of, or someone from another home in a clan with them.
    may "can_driving": the same for their driving report."""
    mid = msg["member"]
    if fl is not None and fl.clans and fl.clans.is_remote(mid):
        if getattr(fl.clans, may)(connection.user, mid):
            return True
        _not_allowed(connection, msg)
        return False
    if fl is None or mid not in fl.members:
        connection.send_error(msg["id"], "not_found", "Unknown member")
        return False
    if not getattr(access, may)(fl, connection.user, mid):
        _not_allowed(connection, msg)
        return False
    return True


CLAN_ACTIONS = ("create", "rename", "add", "approve", "remove", "remove_remote", "end_link", "delete", "invite",
                "cancel_invites", "join", "home_name", "app_on", "app_off", "app_invite", "app_cancel",
                "app_remove", "app_trips", "cloud_link_start", "cloud_link_poll", "cloud_link_confirm",
                "cloud_link_cancel", "cloud_link_remove", "cloud_share", "cloud_sync")
_ID = vol.All(str, vol.Length(min=1, max=80))


@websocket_api.websocket_command({
    vol.Required("type"): "clan_radar/clans",
    vol.Required("action"): vol.In(CLAN_ACTIONS),
    vol.Optional("clan"): _ID,
    vol.Optional("member"): vol.Any(_ID, None),
    vol.Optional("person"): _ID,
    vol.Optional("account"): vol.All(str, vol.Length(min=1, max=200)),
    vol.Optional("members"): vol.All(list, [vol.All(str, vol.Length(min=1, max=80))]),
    vol.Optional("allowed"): bool,
    vol.Optional("link"): vol.All(str, vol.Length(min=1, max=1000)),
    vol.Optional("name"): vol.All(str, vol.Length(min=0, max=200)),
})
@websocket_api.async_response
async def ws_clans(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Everything the card changes about clans (clans.py checks who may do what)."""
    from .clans import Refused  # noqa: PLC0415

    fl = _fl(hass)
    if fl is None or not fl.clans:
        return _not_ready(connection, msg)
    if not _active(connection):
        return _not_allowed(connection, msg)
    c, user, act = fl.clans, connection.user, msg["action"]

    def need(key: str) -> Any:
        if not msg.get(key):
            raise Refused("missing")
        return msg[key]

    try:
        result: Any = None
        if act == "create":
            # No member: whoever makes it. member None: an admin starting it with nobody yet.
            result = {"clan": await c.async_create(user, need("name"), msg.get("member"), nobody="member" in msg and msg["member"] is None)}
        elif act == "rename":
            await c.async_rename(user, need("clan"), need("name"))
        elif act in ("add", "approve", "remove"):
            await getattr(c, f"async_{act}")(user, need("clan"), need("member"))
        elif act == "remove_remote":
            await c.async_remove_remote(user, need("person"))
        elif act == "end_link":
            await c.async_end_link(user, need("clan"), need("link"))
        elif act == "delete":
            await c.async_delete(user, need("clan"))
        elif act == "invite":
            result = await c.async_invite(user, need("clan"))
        elif act == "cancel_invites":
            await c.async_cancel_invites(user, need("clan"))
        elif act == "join":
            result = {"clan": await c.async_join(user, need("link"), msg.get("member"))}
        elif act == "home_name":
            await c.async_home_name(user, msg.get("name", ""))
        elif act.startswith("app_"):
            app = getattr(fl, "app_clans", None)
            if app is None:
                raise Refused("app_off")
            if act == "app_on":
                await app.async_turn_on(user, need("clan"))
            elif act == "app_off":
                await app.async_turn_off(user, msg.get("clan", ""))
            elif act == "app_invite":
                result = await app.async_app_invite(user, need("clan"))
            elif act == "app_cancel":
                await app.async_app_cancel(user, need("clan"))
            elif act == "app_remove":
                await app.async_app_remove(user, need("clan"), need("account"))
            elif act == "app_trips":
                if "allowed" not in msg:
                    raise Refused("missing")
                await app.async_app_trips(user, need("clan"), need("account"), bool(msg["allowed"]))
        elif act.startswith("cloud_"):
            cloud = getattr(fl, "cloud_clans", None)
            if cloud is None:
                raise Refused("app_off")
            if act == "cloud_link_start":
                result = await cloud.async_link_start(user)
            elif act == "cloud_link_poll":
                result = await cloud.async_link_poll(user)
            elif act == "cloud_link_confirm":
                await cloud.async_link_confirm(user)
            elif act == "cloud_link_cancel":
                await cloud.async_link_cancel(user)
            elif act == "cloud_link_remove":
                await cloud.async_link_remove(user)
            elif act == "cloud_share":
                await cloud.async_share(user, need("clan"), msg.get("members") if "members" in msg else [])
            elif act == "cloud_sync":
                await cloud.async_sync(user)
    except Refused as err:
        return connection.send_error(msg["id"], err.code, err.code)
    connection.send_result(msg["id"], {"ok": True, **(result or {}), **c.card_info(user)})


@websocket_api.websocket_command({
    vol.Required("type"): "clan_radar/driving_report",
    vol.Required("member"): str,
    vol.Optional("weeks", default=4): vol.All(vol.Coerce(int), vol.Range(1, 12)),
})
@websocket_api.async_response
async def ws_driving(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Weekly driving report: totals, drives and events per week (see driving.py).

    Built from location history, so it follows the same permission as the trip history, unless an admin chose
    something else for driving reports in Advanced.
    """
    fl = _fl(hass)
    if not _history_ok(fl, connection, msg, "can_driving"):
        return
    report = await fl.async_driving_report(msg["member"], msg["weeks"])
    if not (fl.clans and fl.clans.is_remote(msg["member"])) and not access.can_history(fl, connection.user, msg["member"]):
        # A driving report without the trips: what happened on a drive and when, but not where along the way.
        for week in report["weeks"]:
            week["events"] = [{**e, "lat": None, "lon": None} for e in week["events"]]
    connection.send_result(msg["id"], report)


@websocket_api.websocket_command({
    vol.Required("type"): "clan_radar/add",
    vol.Required("name"): vol.All(str, vol.Length(min=1, max=60)),
    vol.Optional("kid", default=False): bool,
    vol.Optional("person"): vol.Any(str, None),
    vol.Optional("hours", default=INVITE_HOURS): vol.All(vol.Coerce(int), vol.Range(1, 168)),
    vol.Optional("source", default=SOURCE_OWNTRACKS): str,
    vol.Optional("findmy_backup", default=False): bool,
})
@require_cr_admin
@websocket_api.async_response
async def ws_add(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    fl = _fl(hass)
    if fl is None:
        return _not_ready(connection, msg)
    src = msg["source"]
    m = await fl.async_add_member(msg["name"], msg["kid"], msg.get("person"))
    if src == SOURCE_OWNTRACKS:
        inv = await fl.async_create_invite(m["id"], msg["hours"], findmy_backup=msg["findmy_backup"])
        return connection.send_result(msg["id"], {"member": fl.member_info(m["id"]), "invite": inv})
    if src == SOURCE_FINDMY:
        # Find My only: their setup link is just the Apple sign-in, done by them.
        link = await fl.findmy.async_create_link(m["id"], "only", msg["hours"])
        await fl.async_set_source(m["id"], SOURCE_FINDMY)
        return connection.send_result(msg["id"], {"member": fl.member_info(m["id"]), "invite": link})
    # Located by a tracker Home Assistant already has: no OwnTracks setup link.
    cand = {c["id"]: c for c in fl.source_candidates(m["id"])}
    if src not in cand or cand[src].get("in_use_by"):
        await fl.async_remove_member(m["id"])
        return connection.send_error(
            msg["id"], "bad_source",
            "That tracker isn't one of this person's, or it already locates someone else",
        )
    await fl.async_set_source(m["id"], src)
    connection.send_result(msg["id"], {"member": fl.member_info(m["id"]), "invite": None})


@websocket_api.websocket_command({
    vol.Required("type"): "clan_radar/update",
    vol.Required("member"): str,
    vol.Optional("name"): str,
    vol.Optional("kid"): bool,
    vol.Optional("person"): vol.Any(str, None),
})
@require_cr_admin
@websocket_api.async_response
async def ws_update(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    fl = _fl(hass)
    if fl is None or msg["member"] not in fl.members:
        return connection.send_error(msg["id"], "not_found", "Unknown member")
    await fl.async_update_member(msg["member"], name=msg.get("name"), kid=msg.get("kid"), person=msg.get("person"))
    connection.send_result(msg["id"], fl.member_info(msg["member"]))


@websocket_api.websocket_command({
    vol.Required("type"): "clan_radar/remove",
    vol.Required("member"): str,
    vol.Optional("delete_history", default=True): bool,
})
@require_cr_admin
@websocket_api.async_response
async def ws_remove(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    fl = _fl(hass)
    if fl is None or msg["member"] not in fl.members:
        return connection.send_error(msg["id"], "not_found", "Unknown member")
    await fl.async_remove_member(msg["member"], msg["delete_history"], hide_person=True)
    connection.send_result(msg["id"], {"removed": msg["member"], "hidden": fl.data.get("hidden", [])})


@websocket_api.websocket_command({
    vol.Required("type"): "clan_radar/invite",
    vol.Required("member"): str,
    vol.Optional("hours", default=INVITE_HOURS): vol.All(vol.Coerce(int), vol.Range(1, 168)),
})
@require_cr_admin
@websocket_api.async_response
async def ws_invite(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    fl = _fl(hass)
    if fl is None or msg["member"] not in fl.members:
        return connection.send_error(msg["id"], "not_found", "Unknown member")
    connection.send_result(msg["id"], await fl.async_create_invite(msg["member"], msg["hours"]))


@websocket_api.websocket_command({vol.Required("type"): "clan_radar/revoke", vol.Required("member"): str})
@require_cr_admin
@websocket_api.async_response
async def ws_revoke(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    fl = _fl(hass)
    if fl is None or msg["member"] not in fl.members:
        return connection.send_error(msg["id"], "not_found", "Unknown member")
    await fl.async_revoke_invites(msg["member"])
    connection.send_result(msg["id"], {"revoked": msg["member"]})


@websocket_api.websocket_command({
    vol.Required("type"): "clan_radar/watch",
    vol.Required("member"): str,
    vol.Optional("minutes", default=WATCH_DEFAULT_MINUTES): vol.All(vol.Coerce(int), vol.Range(1, 240)),
})
@callback
def ws_watch(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    fl = _fl(hass)
    if fl is None or msg["member"] not in fl.members:
        return connection.send_error(msg["id"], "not_found", "Unknown member")
    if not access.can_watch(fl, connection.user, msg["member"]):
        return _not_allowed(connection, msg)
    fl.watch(msg["member"], msg["minutes"])
    connection.send_result(msg["id"], fl.member_info(msg["member"]))


@websocket_api.websocket_command({vol.Required("type"): "clan_radar/access/list"})
@require_cr_admin
@websocket_api.async_response
async def ws_access_list(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    fl = _fl(hass)
    if fl is None:
        return _not_ready(connection, msg)
    connection.send_result(msg["id"], await _access_lists(fl))


async def _access_lists(fl) -> dict[str, Any]:
    return {"logins": await access.async_list_logins(fl), "templates": access.list_templates(fl)}


async def _roles(fl) -> dict[str, str]:
    """Everyone's role, also the ones still going by what they were before roles (their login's admin setting)."""
    out = {}
    for mid in fl.members:
        uid = checkin.owner_user_id(fl, mid)
        owner = await fl.hass.auth.async_get_user(uid) if uid else None
        out[mid] = access.role_of(fl, mid, owner)
    return out


@websocket_api.websocket_command({vol.Required("type"): "clan_radar/roles"})
@require_cr_admin
@websocket_api.async_response
async def ws_roles(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    fl = _fl(hass)
    connection.send_result(msg["id"], {"roles": await _roles(fl)})


@websocket_api.websocket_command({
    vol.Required("type"): "clan_radar/role",
    vol.Required("member"): str,
    vol.Required("role"): vol.In(access.ROLES),
})
@require_cr_admin
@websocket_api.async_response
async def ws_role_set(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """An admin sets someone's role. The home always keeps an admin: the last one can't be made an Adult or a Kid."""
    fl = _fl(hass)
    mid, role = msg["member"], msg["role"]
    m = fl.members.get(mid)
    if m is None:
        return connection.send_error(msg["id"], "not_found", "Unknown member")
    uid = checkin.owner_user_id(fl, mid)
    owner = await hass.auth.async_get_user(uid) if uid else None
    before = access.role_of(fl, mid, owner)
    old = m.get("role")
    m["role"] = role
    users = [u for u in await hass.auth.async_get_users() if u.is_active and not u.system_generated]
    if not any(access.is_admin(fl, u) for u in users):
        if old is None:
            m.pop("role", None)
        else:
            m["role"] = old
        return connection.send_error(msg["id"], "last_admin", "The home needs at least one admin")
    m["kid"] = role == "kid"
    if before == "admin" and role != "admin" and owner is not None:
        # They could do everything until now: they keep seeing what they saw, until an admin changes their Permissions.
        fl.data.setdefault("access", {}).setdefault(owner.id, dict(access.FULL))
    await fl.async_save()
    async_dispatcher_send(hass, SIGNAL_MEMBER_UPDATED.format(mid))
    connection.send_result(msg["id"], {"roles": await _roles(fl)})


@websocket_api.websocket_command({
    vol.Required("type"): "clan_radar/access/set",
    vol.Required("user_id"): str,
    vol.Required("see"): vol.Any("all", [str]),
    vol.Required("history"): vol.In(access.HISTORY_CHOICES),
    vol.Required("live"): bool,
    vol.Optional("other_homes"): bool,
})
@require_cr_admin
@websocket_api.async_response
async def ws_access_set(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    fl = _fl(hass)
    if fl is None:
        return _not_ready(connection, msg)
    user = await hass.auth.async_get_user(msg["user_id"])
    if user is None or user.system_generated:
        return connection.send_error(msg["id"], "not_found", "Unknown login")
    if access.is_advanced(fl.data.get("access", {}).get(user.id)):
        # This form doesn't know templates, picked trips or driving reports: saving it would quietly drop them, and
        # could show more than the admin chose. The card opens Advanced instead; an older page gets this.
        return connection.send_error(
            msg["id"], "advanced", "These permissions are set under Settings, Advanced. Refresh this page to change them there."
        )
    # A page from before this choice leaves it out: keep what it was.
    other = msg.get("other_homes", access.perms_for(fl, user)["other_homes"] if not access.is_admin(fl, user) else False)
    perms = access.clean({"see": msg["see"], "history": msg["history"], "live": msg["live"], "other_homes": other})
    fl.data.setdefault("access", {})[user.id] = perms
    await fl.async_save()
    connection.send_result(msg["id"], {"user_id": user.id, "perms": perms})


# ---------- permission templates (the card's Settings -> Advanced, #216) ----------
_PICKED = vol.All([vol.All(str, vol.Length(max=255))], vol.Length(max=500))
_WHOSE = vol.Any(vol.In(access.HISTORY_CHOICES), _PICKED)
_PERMS = vol.Schema({
    vol.Required("see"): vol.Any("all", _PICKED),
    vol.Required("history"): _WHOSE,
    vol.Optional("driving"): vol.Any(None, _WHOSE),
    vol.Required("live"): bool,
    vol.Optional("other_homes", default=False): bool,
})


async def _access_change(fl, connection, msg, change) -> None:
    """Make one change to templates or a login, and answer with everything as it is now. Refused: nothing changed."""
    try:
        change()
    except access.Refused as err:
        return connection.send_error(msg["id"], str(err), str(err))
    await fl.async_save()
    connection.send_result(msg["id"], await _access_lists(fl))


@websocket_api.websocket_command({
    vol.Required("type"): "clan_radar/access/template_save",
    vol.Optional("template"): vol.Any(None, _ID),
    vol.Required("name"): vol.All(str, vol.Length(max=200)),
    vol.Required("perms"): _PERMS,
})
@require_cr_admin
@websocket_api.async_response
async def ws_access_template_save(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    fl = _fl(hass)
    if fl is None:
        return _not_ready(connection, msg)
    await _access_change(fl, connection, msg, lambda: access.save_template(fl, msg.get("template"), msg["name"], msg["perms"]))


@websocket_api.websocket_command({
    vol.Required("type"): "clan_radar/access/template_delete",
    vol.Required("template"): _ID,
})
@require_cr_admin
@websocket_api.async_response
async def ws_access_template_delete(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    fl = _fl(hass)
    if fl is None:
        return _not_ready(connection, msg)
    await _access_change(fl, connection, msg, lambda: access.delete_template(fl, msg["template"]))


@websocket_api.websocket_command({
    vol.Required("type"): "clan_radar/access/set_advanced",
    vol.Required("user_id"): str,
    vol.Required("template"): vol.Any(None, _ID),
    vol.Optional("own", default=list): [vol.In(access.PARTS)],
    vol.Required("perms"): _PERMS,
})
@require_cr_admin
@websocket_api.async_response
async def ws_access_set_advanced(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    fl = _fl(hass)
    if fl is None:
        return _not_ready(connection, msg)
    user = await hass.auth.async_get_user(msg["user_id"])
    if user is None or user.system_generated:
        return connection.send_error(msg["id"], "no_login", "Unknown login")
    await _access_change(
        fl, connection, msg, lambda: access.set_advanced(fl, user.id, msg["template"], msg["own"], msg["perms"])
    )


@websocket_api.websocket_command({
    vol.Required("type"): "clan_radar/hidden/set",
    vol.Required("entity_id"): vol.Match(r"^(person|device_tracker)\.[a-z0-9_]+$"),
    vol.Required("hidden"): bool,
})
@require_cr_admin
@websocket_api.async_response
async def ws_hidden_set(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Hide someone from the map for everyone (service logins like mqtt, old people)."""
    fl = _fl(hass)
    if fl is None:
        return _not_ready(connection, msg)
    hidden = set(fl.data.get("hidden", []))
    if msg["hidden"]:
        hidden.add(msg["entity_id"])
    else:
        hidden.discard(msg["entity_id"])
    fl.data["hidden"] = sorted(hidden)
    await fl.async_save()
    connection.send_result(msg["id"], {"hidden": fl.data["hidden"]})


@websocket_api.websocket_command({
    vol.Required("type"): "clan_radar/color/set",
    vol.Required("entity_id"): vol.Match(r"^(person|device_tracker)\.[a-z0-9_]+$"),
    vol.Required("color"): vol.Any(None, vol.Match(r"^#[0-9a-fA-F]{6}$")),
})
@require_cr_admin
@websocket_api.async_response
async def ws_color_set(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Pick a person's color on the map for everyone, or None to go back to the automatic one."""
    fl = _fl(hass)
    if fl is None:
        return _not_ready(connection, msg)
    colors = dict(fl.data.get("colors", {}))
    if msg["color"]:
        colors[msg["entity_id"]] = msg["color"].lower()
    else:
        colors.pop(msg["entity_id"], None)
    fl.data["colors"] = colors
    await fl.async_save()
    connection.send_result(msg["id"], {"colors": colors})


THING_KINDS = ("car", "keys", "bag", "pet", "bike", "tag")


@websocket_api.websocket_command({
    vol.Required("type"): "clan_radar/things/set",
    vol.Required("things"): [vol.Schema({
        vol.Required("entity_id"): vol.Match(r"^device_tracker\.[a-z0-9_]+$"),
        vol.Required("name"): vol.All(str, vol.Length(min=1, max=40)),
        vol.Optional("kind", default="tag"): vol.In(THING_KINDS),
    })],
})
@require_cr_admin
@websocket_api.async_response
async def ws_things_set(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Tags and trackers on the family map: a Tile on the keys, an AirTag in a bag, the car (#15, #25)."""
    fl = _fl(hass)
    if fl is None:
        return _not_ready(connection, msg)
    seen, out = set(), []
    for t in msg["things"]:
        if t["entity_id"] in seen:
            continue
        seen.add(t["entity_id"])
        out.append({"entity_id": t["entity_id"], "name": t["name"].strip(), "kind": t.get("kind", "tag")})
    fl.data["things"] = out
    await fl.async_save()
    connection.send_result(msg["id"], {"things": out})


# Per-person location source. Idea from Family Map by woody4165 (github.com/VicB3C/family-map).
@websocket_api.websocket_command({vol.Required("type"): "clan_radar/sources", vol.Required("member"): str})
@require_cr_admin
@callback
def ws_sources(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    fl = _fl(hass)
    if fl is None:
        return _not_ready(connection, msg)
    if msg["member"] not in fl.members:
        return connection.send_error(msg["id"], "not_found", "Unknown member")
    m = fl.members[msg["member"]]
    connection.send_result(msg["id"], {
        "current": fl.source_of(m), "person": m.get("person"), "sources": fl.source_candidates(msg["member"]),
        "app_backup": m.get("app_backup"), "app_backup_active": msg["member"] in fl._app_active,
    })


# The Home Assistant app on their phone as OwnTracks' backup: fills in, and switches its GPS on, when OwnTracks goes quiet.
@websocket_api.websocket_command({
    vol.Required("type"): "clan_radar/set_app_backup",
    vol.Required("member"): str,
    vol.Optional("tracker"): vol.Any(None, str),
})
@require_cr_admin
@websocket_api.async_response
async def ws_set_app_backup(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    fl = _fl(hass)
    if fl is None:
        return _not_ready(connection, msg)
    mid, trk = msg["member"], msg.get("tracker")
    if mid not in fl.members:
        return connection.send_error(msg["id"], "not_found", "Unknown member")
    if trk:
        if not fl.is_owntracks(fl.members[mid]):
            return connection.send_error(msg["id"], "not_owntracks", "A backup is only for people located by OwnTracks")
        if trk not in {c["id"] for c in fl.app_backup_candidates(mid)}:
            return connection.send_error(msg["id"], "bad_tracker", "That isn't this person's Home Assistant app")
    await fl.async_set_app_backup(mid, trk)
    connection.send_result(msg["id"], fl.member_info(mid))


@websocket_api.websocket_command({
    vol.Required("type"): "clan_radar/set_source",
    vol.Required("member"): str,
    vol.Required("source"): str,
})
@require_cr_admin
@websocket_api.async_response
async def ws_set_source(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    fl = _fl(hass)
    if fl is None:
        return _not_ready(connection, msg)
    mid, src = msg["member"], msg["source"]
    if mid not in fl.members:
        return connection.send_error(msg["id"], "not_found", "Unknown member")
    if src == SOURCE_FINDMY:
        if not (fl.members[mid].get("findmy") or {}).get("state") == "ok":
            return connection.send_error(msg["id"], "findmy_not_set_up", "Send them a Find My setup link first")
    elif src != SOURCE_OWNTRACKS:
        cand = {c["id"]: c for c in fl.source_candidates(mid)}
        if src not in cand:
            return connection.send_error(msg["id"], "bad_source", "That tracker isn't one of this person's trackers")
        if cand[src].get("in_use_by"):
            return connection.send_error(msg["id"], "source_in_use", "That tracker already locates someone else")
    await fl.async_set_source(mid, src)
    connection.send_result(msg["id"], fl.member_info(mid))


# Find My for iPhones: the person signs in to Apple themselves, on their own setup link.
@websocket_api.websocket_command({
    vol.Required("type"): "clan_radar/findmy_link",
    vol.Required("member"): str,
    vol.Optional("mode", default="backup"): vol.In(["backup", "only"]),
    vol.Optional("hours", default=INVITE_HOURS): vol.All(vol.Coerce(int), vol.Range(1, 168)),
})
@require_cr_admin
@websocket_api.async_response
async def ws_findmy_link(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    fl = _fl(hass)
    if fl is None:
        return _not_ready(connection, msg)
    if msg["member"] not in fl.members:
        return connection.send_error(msg["id"], "not_found", "Unknown member")
    connection.send_result(msg["id"], await fl.findmy.async_create_link(msg["member"], msg["mode"], msg["hours"]))


# A member's own photo. They change theirs themselves (as in check-ins, the login owns the member);
# an admin can change anyone's, also for someone with no login of their own.
@websocket_api.websocket_command({
    vol.Required("type"): "clan_radar/picture",
    vol.Optional("member"): str,
    vol.Optional("picture"): vol.Any(None, str),
})
@websocket_api.async_response
async def ws_picture(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    fl = _fl(hass)
    if fl is None:
        return _not_ready(connection, msg)
    user = connection.user
    if not _active(connection):
        return _not_allowed(connection, msg)
    asked = msg.get("member")
    if asked is not None and asked not in fl.members:
        return connection.send_error(msg["id"], "not_found", "Unknown member")
    try:
        mid = checkin.resolve_member(fl, user, asked)
    except checkin.Refused as err:
        # The one thing check-ins won't let a login do is allowed here: an admin may set anyone's photo.
        if access.is_admin(fl, user) and asked is not None:
            mid = asked
        else:
            return _refused(connection, msg, err)
    try:
        await fl.async_set_picture(mid, msg.get("picture"))
    except Exception as err:
        return connection.send_error(msg["id"], "bad_picture", str(err))
    connection.send_result(msg["id"], fl.member_info(mid))


@websocket_api.websocket_command({vol.Required("type"): "clan_radar/findmy_stop", vol.Required("member"): str})
@require_cr_admin
@websocket_api.async_response
async def ws_findmy_stop(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    fl = _fl(hass)
    if fl is None:
        return _not_ready(connection, msg)
    if msg["member"] not in fl.members:
        return connection.send_error(msg["id"], "not_found", "Unknown member")
    await fl.findmy.async_stop(msg["member"])
    connection.send_result(msg["id"], fl.member_info(msg["member"]))


@websocket_api.websocket_command({
    vol.Required("type"): "clan_radar/settings/set",
    vol.Optional("speeding_mph"): driving.speeding_speed,
    vol.Optional("private_mode"): bool,
})
@require_cr_admin
@websocket_api.async_response
async def ws_settings_set(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Family-wide settings an admin can change from the card. The speeding speed is read live by the
    driving report and the driving alerts, and private mode before every lookup, so they take effect without
    restarting the integration."""
    fl = _fl(hass)
    if fl is None:
        return _not_ready(connection, msg)
    opts = {**fl.entry.options, **{k: msg[k] for k in (CONF_SPEEDING_MPH, CONF_PRIVATE_MODE) if k in msg}}
    if opts != dict(fl.entry.options):
        fl.skip_reload = True
        hass.config_entries.async_update_entry(fl.entry, options=opts)
    if CONF_PRIVATE_MODE in msg:
        fl.forward.retry()  # what waited for a server outside the home while private mode was on can go again
    if fl.private_mode and not fl.valhalla_urls and fl.drive:
        gone = list(fl.drive)
        fl.drive.clear()  # the drive home came from a public service: don't keep showing an old one
        for mid in gone:
            async_dispatcher_send(hass, SIGNAL_MEMBER_UPDATED.format(mid))
    connection.send_result(msg["id"], {"speeding_mph": fl.speeding_mph, "private_mode": fl.private_mode})


@websocket_api.websocket_command({
    vol.Required("type"): "clan_radar/home_updates/set",
    vol.Optional("on"): bool,
    vol.Optional("minutes"): vol.All(vol.Coerce(int), vol.In(home_updates.MINUTES)),
    vol.Optional("members"): [str],
})
@require_cr_admin
@websocket_api.async_response
async def ws_home_updates_set(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """More updates at home: on or off, how often, and for whom. Only people with a phone in this home can be picked,
    and only when that phone can do it."""
    fl = _fl(hass)
    if fl is None:
        return _not_ready(connection, msg)
    now = fl.home_updates
    if "on" not in msg and now is None:
        # Another admin just turned it off: changing who or how often must not turn it back on.
        return connection.send_error(msg["id"], "off", "It's turned off now")
    already = set((now or {}).get("members", []))
    for mid in msg.get("members", []):
        m = fl.members.get(mid)
        if m is None:
            return connection.send_error(msg["id"], "not_found", "Unknown member")
        if mid not in already and home_updates.why_not(m, fl.is_owntracks(m)):
            return connection.send_error(msg["id"], "not_possible", "That phone can't do this")
    await fl.async_set_home_updates(msg.get("on", True), msg.get("minutes"), msg.get("members"))
    connection.send_result(msg["id"], fl.home_updates_info())


@websocket_api.websocket_command({
    vol.Required("type"): "clan_radar/walks/set",
    vol.Optional("on"): bool,
    vol.Optional("members"): [str],
})
@require_cr_admin
@websocket_api.async_response
async def ws_walks_set(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Walks and bike rides on an iPhone: on or off, and for whom. Works like ws_home_updates_set."""
    fl = _fl(hass)
    if fl is None:
        return _not_ready(connection, msg)
    now = fl.walks
    if "on" not in msg and now is None:
        return connection.send_error(msg["id"], "off", "It's turned off now")
    already = set((now or {}).get("members", []))
    for mid in msg.get("members", []):
        m = fl.members.get(mid)
        if m is None:
            return connection.send_error(msg["id"], "not_found", "Unknown member")
        if mid not in already and walks.why_not(m, fl.is_owntracks(m)):
            return connection.send_error(msg["id"], "not_possible", "That phone can't do this")
    await fl.async_set_walks(msg.get("on", True), msg.get("members"))
    connection.send_result(msg["id"], fl.walks_info())


# ---------- location forwarding (forward.py), in Settings > Advanced ----------
@websocket_api.websocket_command({vol.Required("type"): "clan_radar/forward/get"})
@require_cr_admin
@websocket_api.async_response
async def ws_forward_get(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Each server's settings and how it's going. Whether there is a login or a key, never what it is."""
    fl = _fl(hass)
    if fl is None:
        return _not_ready(connection, msg)
    connection.send_result(msg["id"], await fl.forward.async_info())


# No limits on the texts here: a login or key that doesn't fit one would be repeated in Home Assistant's own error.
@websocket_api.websocket_command({
    vol.Required("type"): "clan_radar/forward/set",
    vol.Required("target"): vol.In(forward.TARGETS),
    vol.Required("on"): bool,
    vol.Required("url"): str,
    vol.Required("people"): [{vol.Required("id"): str, vol.Optional("as"): str, vol.Optional("key"): str}],
    vol.Optional("user"): str,
    vol.Optional("password"): str,
    vol.Optional("no_login"): bool,
})
@require_cr_admin
@websocket_api.async_response
async def ws_forward_set(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Save one server. A login or key that's left out stays as it was, as long as the server is the same one."""
    fl = _fl(hass)
    if fl is None:
        return _not_ready(connection, msg)
    try:
        await fl.forward.async_set(msg["target"], msg)
    except forward.Refused as err:
        return connection.send_error(msg["id"], err.code, "Those settings can't be used")
    connection.send_result(msg["id"], await fl.forward.async_info())


@websocket_api.websocket_command({
    vol.Required("type"): "clan_radar/forward/remove", vol.Required("target"): vol.In(forward.TARGETS),
})
@require_cr_admin
@websocket_api.async_response
async def ws_forward_remove(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Forget one server, with its logins, keys and everything that waited for it."""
    fl = _fl(hass)
    if fl is None:
        return _not_ready(connection, msg)
    await fl.forward.async_remove(msg["target"])
    connection.send_result(msg["id"], await fl.forward.async_info())


@websocket_api.websocket_command({vol.Required("type"): "clan_radar/forward/retry"})
@require_cr_admin
@callback
def ws_forward_retry(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Don't wait for the next try."""
    fl = _fl(hass)
    if fl is None:
        return _not_ready(connection, msg)
    fl.forward.retry()
    connection.send_result(msg["id"])


@websocket_api.websocket_command({
    vol.Required("type"): "clan_radar/places/set",
    vol.Required("zone"): vol.Match(r"^zone\.[a-z0-9_]+$"),
    vol.Optional("address", default=""): vol.All(str, vol.Length(max=200)),
})
@require_cr_admin
@websocket_api.async_response
async def ws_places_set(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """A saved place's own street address, shown instead of the looked-up one while someone is there (#65).
    An empty address goes back to the looked-up one."""
    fl = _fl(hass)
    if fl is None:
        return _not_ready(connection, msg)
    places = dict(fl.data.get("places", {}))
    addr = " ".join(msg["address"].split())
    if addr:
        places[msg["zone"]] = {**places.get(msg["zone"], {}), "address": addr}
    else:
        places.pop(msg["zone"], None)
    fl.data["places"] = places
    await fl.async_save()
    connection.send_result(msg["id"], {"places": places})


_ZONE = vol.Match(r"^zone\.[a-z0-9_]+$")


@websocket_api.websocket_command({
    vol.Required("type"): "clan_radar/days_off/set",
    vol.Required("zone"): _ZONE,
    vol.Optional("entry"): str,  # to change one. Not "id": Home Assistant uses that for the message itself
    vol.Optional("name", default=""): vol.All(str, vol.Length(max=200)),
    vol.Required("start"): str,  # a whole day "2026-12-21", or a moment "2026-12-21T12:00", on the home's clock
    vol.Required("end"): str,    # the last whole day, or the moment it's over
})
@require_cr_admin
@websocket_api.async_response
async def ws_days_off_set(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Days a place is closed, like school holidays: its "hasn't arrived" alerts stay quiet then (days_off.py)."""
    fl = _fl(hass)
    if fl is None:
        return _not_ready(connection, msg)
    if hass.states.get(msg["zone"]) is None:
        return connection.send_error(msg["id"], "not_found", "Unknown place")
    try:
        await days_off.async_save(fl, msg["zone"], days_off.clean(msg["name"], msg["start"], msg["end"]), msg.get("entry"))
    except days_off.Refused as err:
        return _refused(connection, msg, err)
    connection.send_result(msg["id"], {"days_off": days_off.info(fl)})


@websocket_api.websocket_command({
    vol.Required("type"): "clan_radar/days_off/remove",
    vol.Required("zone"): _ZONE,
    vol.Optional("entry"): str,  # left out: all of them, when the place itself is removed
})
@require_cr_admin
@websocket_api.async_response
async def ws_days_off_remove(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    fl = _fl(hass)
    if fl is None:
        return _not_ready(connection, msg)
    await days_off.async_remove(fl, msg["zone"], msg.get("entry"))
    connection.send_result(msg["id"], {"days_off": days_off.info(fl)})


@websocket_api.websocket_command({
    vol.Required("type"): "clan_radar/one_time/set",
    vol.Optional("alert_id"): str,  # to change one
    vol.Required("people"): vol.All([vol.Match(r"^person\.[a-z0-9_]+$")], vol.Length(min=1, max=50), vol.Unique()),
    vol.Required("alert"): vol.In([one_time.ARRIVE, one_time.LEAVE]),
    vol.Optional("zone"): vol.Any(None, _ZONE),
    vol.Optional("spot"): vol.Any(None, {
        vol.Required("name"): vol.All(str, vol.Strip, vol.Length(min=1, max=60)),
        vol.Required("lat"): vol.All(vol.Coerce(float), vol.Range(min=-90, max=90)),
        vol.Required("lon"): vol.All(vol.Coerce(float), vol.Range(min=-180, max=180)),
        vol.Required("radius"): vol.All(vol.Coerce(int), vol.Range(min=25, max=5000)),
    }),
    vol.Required("subs"): {str: [vol.Match(r"^[a-z0-9_]+$")]},
    vol.Required("until"): vol.All(vol.Coerce(int), vol.Range(min=0)),
    vol.Optional("open"): vol.Any(None, vol.All(str, vol.Length(max=200), vol.Match(r"^/(?!/)"))),
    vol.Optional("lang"): vol.Any(None, vol.All(str, vol.Length(max=20))),
})
@require_cr_admin
@websocket_api.async_response
async def ws_one_time_set(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """An alert that goes off once, then takes itself away (one_time.py)."""
    fl = _fl(hass)
    if fl is None or fl.one_time is None:
        return _not_ready(connection, msg)
    alert = {
        "owner": connection.user.id, "people": msg["people"], "type": msg["alert"], "zone": msg.get("zone"), "spot": msg.get("spot"),
        "subs": {u: sorted(set(s)) for u, s in msg["subs"].items() if s}, "until": msg["until"], "open": msg.get("open"), "lang": msg.get("lang"),
    }
    try:
        await fl.one_time.async_set(alert, msg.get("alert_id"))
    except one_time.Refused as err:
        return _refused(connection, msg, err)
    connection.send_result(msg["id"], {"one_time": fl.one_time.info()})


@websocket_api.websocket_command({
    vol.Required("type"): "clan_radar/one_time/phones",
    vol.Required("alert_id"): str,
    vol.Required("phones"): [vol.Match(r"^[a-z0-9_]+$")],  # none: stop getting it
})
@require_cr_admin
@websocket_api.async_response
async def ws_one_time_phones(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Get this one too on your own phones, or stop getting it."""
    fl = _fl(hass)
    if fl is None or fl.one_time is None:
        return _not_ready(connection, msg)
    try:
        await fl.one_time.async_set_phones(msg["alert_id"], connection.user.id, sorted(set(msg["phones"])))
    except one_time.Refused as err:
        return _refused(connection, msg, err)
    connection.send_result(msg["id"], {"one_time": fl.one_time.info()})


@websocket_api.websocket_command({
    vol.Required("type"): "clan_radar/one_time/remove",
    vol.Required("alert_id"): str,
})
@require_cr_admin
@websocket_api.async_response
async def ws_one_time_remove(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    fl = _fl(hass)
    if fl is None or fl.one_time is None:
        return _not_ready(connection, msg)
    await fl.one_time.async_remove(msg["alert_id"])
    connection.send_result(msg["id"], {"one_time": fl.one_time.info()})


@websocket_api.websocket_command({
    vol.Required("type"): "clan_radar/address/set",
    vol.Required("lat"): vol.All(vol.Coerce(float), vol.Range(min=-90, max=90)),
    vol.Required("lon"): vol.All(vol.Coerce(float), vol.Range(min=-180, max=180)),
    vol.Required("address"): vol.All(str, vol.Length(max=200)),
})
@require_cr_admin
@websocket_api.async_response
async def ws_address_set(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    """Correct the address of a spot that isn't a saved place, for everyone and for good. Empty: the looked-up one."""
    fl = _fl(hass)
    if fl is None:
        return _not_ready(connection, msg)
    fixes = spots.corrected(fl.data.get("address_fixes", []), msg["lat"], msg["lon"], " ".join(msg["address"].split()))
    fl.data["address_fixes"] = fixes
    await fl.async_save()
    connection.send_result(msg["id"], {"address_fixes": fixes})


# ---------- each person's own Home, and travel mode (#116) ----------
def _may_change_home(fl, user, who: str) -> bool:
    """Admins for anyone; everyone else only for themselves, and kids not at all."""
    if user is None:
        return False
    if access.is_admin(fl, user):
        return True
    if who in fl.members:
        own = access.is_own(fl, user, who)
    else:
        st = fl.hass.states.get(who)
        own = bool(st and st.attributes.get("user_id") == user.id)
    return own and not fl.is_kid(who)


async def _home_change(hass: HomeAssistant, connection, msg: dict[str, Any], change) -> None:
    fl = _fl(hass)
    if fl is None:
        return _not_ready(connection, msg)
    if not fl.can_have_home(msg["member"]):
        return connection.send_error(msg["id"], "not_found", "Unknown member")
    if not _may_change_home(fl, connection.user, msg["member"]):
        return _not_allowed(connection, msg)
    try:
        await change(fl)
    except ValueError as err:
        return connection.send_error(msg["id"], "invalid", str(err))
    connection.send_result(msg["id"], fl.home_info(msg["member"]))


@websocket_api.websocket_command({
    vol.Required("type"): "clan_radar/home/set",
    vol.Required("member"): str,  # a member, or the person entity of someone Clan Radar doesn't track
    vol.Required("zone"): vol.Any(None, str),  # None: back to the family's Home (zone.home)
})
@websocket_api.async_response
async def ws_home_set(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    await _home_change(hass, connection, msg, lambda fl: fl.async_set_home(msg["member"], msg["zone"]))


@websocket_api.websocket_command({
    vol.Required("type"): "clan_radar/travel/set",
    vol.Required("member"): str,
    vol.Required("zone"): str,
    vol.Exclusive("hours", "end"): vol.All(vol.Coerce(int), vol.Range(1, TRAVEL_MAX_HOURS)),
    vol.Exclusive("until", "end"): vol.Coerce(int),  # unix time
})
@websocket_api.async_response
async def ws_travel_set(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    until = msg.get("until") or time.time() + msg.get("hours", 72) * 3600
    await _home_change(hass, connection, msg, lambda fl: fl.async_set_travel(msg["member"], msg["zone"], until))


@websocket_api.websocket_command({vol.Required("type"): "clan_radar/travel/end", vol.Required("member"): str})
@websocket_api.async_response
async def ws_travel_end(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
    await _home_change(hass, connection, msg, lambda fl: fl.async_end_travel(msg["member"]))
