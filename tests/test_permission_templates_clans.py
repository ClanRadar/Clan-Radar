"""The permission list and people from another home in a clan (#216). Beta only: main has no clans, and leaves this file out."""

from __future__ import annotations

import time

from .test_access import _call
from .test_clans import ANN, _link_other_home, _pid, _sync, _ws, home  # noqa: F401 - home is the fixture
from .test_permission_templates import _put


async def test_other_homes_keep_needing_their_own_tick(hass, hass_ws_client, hass_client_no_auth, home):  # noqa: F811
    """Someone from another home: picked trips never cover them, and their driving reports can be turned off apart."""
    fl, mom, dad, _kid, _sent = home
    cid = await fl.clans.async_create(dad, "Cousins", None)
    client, _lid, path = await _link_other_home(hass, hass_client_no_auth, fl, cid, dad)
    now = int(time.time())
    pts = [{"tst": now - 60, "lat": 41.0, "lon": -102.0, "acc": 10}]
    assert await _sync(client, path, 1, [{"rid": ANN, "name": "Ann", "kid": False, "points": pts}]) == 200
    await hass.async_block_till_done()
    pid = _pid(path, ANN)
    admin, dws = await _ws(hass, hass_ws_client, mom), await _ws(hass, hass_ws_client, dad)
    full = {"see": "all", "history": "all", "live": True}
    for perms, want in (
        (full, (False, False)),
        ({**full, "driving": "all"}, (False, False)),
        ({**full, "other_homes": True}, (True, True)),
        ({**full, "other_homes": True, "driving": "all"}, (True, True)),
        ({**full, "other_homes": True, "driving": "none"}, (True, False)),
        ({**full, "other_homes": True, "driving": "own"}, (True, False)),
        ({**full, "other_homes": True, "driving": ["person.mom"]}, (True, False)),
        ({**full, "other_homes": True, "history": ["person.mom"], "driving": "all"}, (False, False)),
        ({**full, "other_homes": True, "history": "none", "driving": "all"}, (False, False)),
    ):
        await _put(admin, dad, None, perms=perms)
        track = await _call(dws, type="clan_radar/track", member=pid, start=now - 3600)
        report = await _call(dws, type="clan_radar/driving_report", member=pid)
        assert (track["success"], report["success"]) == want, perms
