"""A phone that's minutes behind gets settings that let it catch up (iPhone #123, Android 0.9.9b31)."""
from __future__ import annotations

from datetime import datetime, timezone
import json
import time

import pytest

from custom_components.clan_radar import hub
from custom_components.clan_radar.const import MODE_MOVE, MODE_SIGNIFICANT
from custom_components.clan_radar.crypto import decrypt_payload, encrypt_payload, new_key
from custom_components.clan_radar.stay import Zone

from .test_encrypted_reply import _setup

IOS, ANDROID = "OwnTracks/27.1.2 CFNetwork/3900 Darwin/27.1.0", "Owntracks-Android/gms/420600000"
OLD = {"locatorInterval": 5, "locatorDisplacement": 15}  # what phones were told before 0.8.20


class _Req:
    def __init__(self, body, ua):
        self._body, self.headers = body, {"User-Agent": ua}

    async def json(self):
        return self._body


class Phone:
    """Sends one point per request, oldest first, and does what the encrypted reply says."""

    def __init__(self, hass, fl, m, ua=IOS):
        self.hass, self.fl, self.m, self.ua = hass, fl, m, ua
        self.cfg, self.queue, self.last = dict(OLD), [], 0.0
        self.got = []

    def record(self, now, mps):
        c = self.cfg
        if now - self.last >= min(c["locatorInterval"], max(1, c["locatorDisplacement"] / max(mps, 0.01))):
            self.last = now
            self.queue.append(int(now))

    async def send(self, tst=None, kmh=100, t=None):
        tst = self.queue.pop(0) if tst is None else tst
        key = self.fl.members[self.m]["enc_key"]
        loc = {"_type": "location", "lat": 41 + (tst % 86400) * 0.0002, "lon": -102.0, "tst": tst, "acc": 5, "vel": kmh}
        if t:
            loc["t"] = t
        body = {"_type": "encrypted", "data": encrypt_payload(key, json.dumps(loc))}
        r = await self.fl._handle_location_hook(self.hass, self.fl.members[self.m]["webhook_id"], _Req(body, self.ua))
        reply = json.loads(r.text)
        msgs = json.loads(decrypt_payload(key, reply["data"])) if isinstance(reply, dict) else reply
        for c in msgs:
            if c.get("action") == "setConfiguration":
                self.got.append(c["configuration"])
                self.cfg.update({k: v for k, v in c["configuration"].items() if k != "_type"})
        return reply


@pytest.fixture
async def phone(hass, monkeypatch):
    fl = await _setup(hass)

    async def no_lookup(*_a, **_k):
        return None

    monkeypatch.setattr(fl, "_drive_home", no_lookup)  # nothing here may go online
    m = await fl.async_add_member("EncAnn")
    await hass.async_add_executor_job(fl.db.delete_member, m["id"])
    fl.members[m["id"]]["enc_key"] = new_key()  # comes with a setup link
    return Phone(hass, fl, m["id"])


async def test_a_phone_thats_far_behind_catches_up_while_driving(hass, phone, freezer):
    """25 m/s (55 mph), already over 6 minutes behind, live mode set by a version from before the fix."""
    phone.fl.members[phone.m]["mode"] = MODE_MOVE
    start = time.time()
    phone.queue = [int(start - 400 + i) for i in range(400)]
    lag = []
    for s in range(900):
        freezer.move_to(datetime.fromtimestamp(start + s, timezone.utc))
        phone.record(start + s, 25)
        if phone.queue:
            lag.append(start + s - phone.queue[0])
            await phone.send()
    assert lag[0] > 390 and lag[-1] < 10  # minutes behind, then live
    assert [c["locatorInterval"] for c in phone.got] == [15, 2]  # calmer while behind, the normal live setting after


async def test_the_old_behaviour_never_caught_up(hass, phone, freezer, monkeypatch):
    monkeypatch.setattr(phone.fl, "_keep_settings", lambda mid: None)
    phone.fl.members[phone.m]["mode"] = MODE_MOVE
    start = time.time()
    phone.queue = [int(start - 400 + i) for i in range(400)]
    for s in range(300):
        freezer.move_to(datetime.fromtimestamp(start + s, timezone.utc))
        phone.record(start + s, 25)
        await phone.send()
    assert phone.got == [] and time.time() - phone.queue[0] > 390


async def test_settings_are_sent_once_not_every_time(phone):
    now = int(time.time())
    for i in range(5):
        await phone.send(now - 20 + i, kmh=0)
    assert len(phone.got) == 1 and phone.got[0]["monitoring"] == MODE_SIGNIFICANT


async def test_a_late_android_phone_records_less_until_it_has_caught_up(phone):
    """It used to stay on every 2 s (every second with a navigator running), so it could be hours behind, at home too."""
    phone.ua = ANDROID
    phone.fl.members[phone.m]["mode"] = MODE_MOVE
    now = int(time.time())
    await phone.send(now - 900)
    assert phone.got[-1]["moveModeLocatorInterval"] == 15 and phone.got[-1][hub.STICK_TO_INTERVAL] is True
    await phone.send(now - 5)   # caught up: every 2 s again, but not every second along with another app
    assert phone.got[-1]["moveModeLocatorInterval"] == 2 and phone.got[-1][hub.STICK_TO_INTERVAL] is True
    phone.fl._set_mode(phone.m, MODE_SIGNIFICANT)   # they've arrived: the next trip starts afresh
    await phone.send(now - 4, kmh=0)
    assert phone.got[-1]["monitoring"] == MODE_SIGNIFICANT and phone.got[-1][hub.STICK_TO_INTERVAL] is False
    phone.fl._set_mode(phone.m, MODE_MOVE)
    await phone.send(now - 3)
    assert phone.got[-1]["moveModeLocatorInterval"] == 2 and phone.got[-1][hub.STICK_TO_INTERVAL] is False


async def test_an_android_phone_on_time_keeps_every_reading(phone):
    phone.ua = ANDROID
    phone.fl.members[phone.m]["mode"] = MODE_MOVE
    now = int(time.time())
    for i in range(20):
        await phone.send(now - 60 + i)
    assert len(phone.got) == 1 and phone.got[0]["moveModeLocatorInterval"] == 2 and phone.got[0][hub.STICK_TO_INTERVAL] is False


async def test_an_android_hello_with_an_old_time_isnt_behind(phone):
    phone.ua = ANDROID
    phone.fl.members[phone.m]["mode"] = MODE_MOVE
    now = int(time.time())
    await phone.send(now - 1)
    await phone.send(now - 900, t="p")
    assert [c["moveModeLocatorInterval"] for c in phone.got] == [2]


async def test_a_pile_of_old_points_is_told_now_and_then_not_every_time(phone, monkeypatch, freezer):
    """A phone back in signal sent thousands, and each one wrote every sensor again and the whole saved file."""
    told, saved = [], []
    monkeypatch.setattr(hub, "async_dispatcher_send", lambda _h, signal, *_a: told.append(signal))
    phone.ua = ANDROID
    start = time.time()
    await phone.send(int(start) - 4000)

    async def save():
        saved.append(1)

    monkeypatch.setattr(phone.fl, "_save", save)
    told.clear()
    for i in range(1, 121):   # two a second for a minute
        freezer.move_to(datetime.fromtimestamp(start + i / 2, timezone.utc))
        await phone.send(int(start) - 4000 + i)
    assert 3 <= len(told) <= 6 and not saved
    assert phone.fl.last[phone.m]["tst"] == int(start) - 4000 + 120   # nothing is lost
    told.clear()
    for i in range(5):   # live ones: every time
        await phone.send(int(time.time()) - 10 + i)
    assert len(told) == 5


async def test_an_old_point_that_enters_or_leaves_a_place_is_told_at_once(phone, monkeypatch):
    told = []
    now = int(time.time())
    lat = 41 + ((now - 3990) % 86400) * 0.0002   # where this phone is at that time
    phone.fl._stay_zones = [Zone("zone.home", lat, -102.0, 60)]   # points are about 22 m apart
    monkeypatch.setattr(hub, "async_dispatcher_send", lambda _h, signal, *_a: told.append(phone.fl.last[phone.m]["tst"]))
    for i in range(21):
        await phone.send(now - 4000 + i)
    assert len(told) == 3   # the first, coming in and going out


async def test_an_iphone_gets_an_encrypted_empty_reply(phone):
    """A plain [] made OwnTracks log "Object type is not allowed" every time, though nothing was wrong."""
    now = int(time.time())
    await phone.send(now - 10, kmh=0)
    reply = await phone.send(now - 5, kmh=0)
    assert reply["_type"] == "encrypted"
    assert json.loads(decrypt_payload(phone.fl.members[phone.m]["enc_key"], reply["data"])) == []


async def test_a_new_phone_is_sent_its_settings_again(phone):
    await phone.send(int(time.time()), kmh=0)
    assert phone.fl.members[phone.m]["cfg_sent"]
    phone.hass.config.external_url = "https://ha.example.com"
    await phone.fl.async_create_invite(phone.m)
    assert "cfg_sent" not in phone.fl.members[phone.m]
