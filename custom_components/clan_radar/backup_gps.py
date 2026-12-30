"""High accuracy GPS on Android phones that back up OwnTracks with the Home Assistant app.

Clan Radar switches it on while the app fills in, and it costs battery: the phone sends its location every few
seconds until it's told to stop. So which phones it's on for is kept with the saved data, not only in memory (#223).
A restart, a start that broke off, another phone chosen as the backup or a member who was removed can't leave it on.

It's only on while the app fills in for someone who isn't settled at a saved place. A phone that had it on already,
because the family chose that in the app, is left alone.
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import TYPE_CHECKING, Any

from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er

from .const import APP_SETTLED, GPS_CHECK, GPS_RETRY, GPS_TRIES

if TYPE_CHECKING:
    from .hub import ClanRadar

_LOGGER = logging.getLogger(__name__)

KEY = "backup_gps"               # the app tracker's registry id (it survives a rename) -> on since, off sent, tries
CHECKED = "backup_gps_checked"   # phones an older version may have left on were looked for
NOT_A_PLACE = ("not_home", "unknown", "unavailable")
START_SECONDS = 180              # Home Assistant may still be starting: phones and their notify services come back


class BackupGps:
    def __init__(self, fl: ClanRadar) -> None:
        self.fl = fl
        self.hass = fl.hass
        self._lock = asyncio.Lock()
        self._tried: dict[str, float] = {}  # last command that didn't get through
        self._stopped = False

    @property
    def phones(self) -> dict[str, dict[str, Any]]:
        """Phones we switched it on for and haven't seen go off yet."""
        return self.fl.data.setdefault(KEY, {})

    @callback
    def soon(self, now: float | None = None) -> None:
        """Bring the phones in line with who needs it, in the background."""
        self.hass.async_create_task(self.async_sync(now))

    async def async_sync(self, now: float | None = None) -> None:
        async with self._lock:  # one at a time, so on and off can't pass each other
            if self._stopped:
                return
            now = now or time.time()
            if not self.fl.data.get(CHECKED) and now >= self.fl._started + START_SECONDS:
                await self._find_left_on()
            for key in [k for k in self._wanted(now) if k not in self.phones] + list(self.phones):
                if key in self._wanted(now):
                    await self._on(key, now)
                elif key in self.phones:
                    await self._off(key, now)

    def _wanted(self, now: float) -> set[str]:
        reg = er.async_get(self.hass)
        out = set()
        for mid in self.fl._app_active:
            m = self.fl.members.get(mid)
            ent = reg.async_get(m.get("app_backup") or "") if m and self.fl.is_owntracks(m) else None
            if ent and not self._settled(ent.entity_id, now):
                out.add(ent.id)
        return out

    def _settled(self, tracker: str, now: float) -> bool:
        """At a saved place for a few minutes, not just driving past it. The app itself notices when they leave."""
        st = self.hass.states.get(tracker)
        return bool(st and st.state not in NOT_A_PLACE and now - st.last_changed.timestamp() >= APP_SETTLED)

    def _says_on(self, ent: er.RegistryEntry) -> bool | None:
        """What the phone's own "High accuracy mode" sensor says. None when that sensor isn't turned on in the app."""
        entry = self.hass.config_entries.async_get_entry(ent.config_entry_id) if ent.config_entry_id else None
        ours = f"{entry.data.get('webhook_id')}_high_accuracy_mode" if entry else None
        for e in er.async_entries_for_device(er.async_get(self.hass), ent.device_id) if ent.device_id else []:
            if e.domain == "binary_sensor" and e.platform == "mobile_app" and (
                e.unique_id == ours or e.entity_id.endswith("_high_accuracy_mode")
            ):
                st = self.hass.states.get(e.entity_id)
                return {"on": True, "off": False}.get(st.state) if st else None
        return None

    async def _on(self, key: str, now: float) -> None:
        phone = self.phones.get(key)
        if (phone and phone["on"] and not phone.get("off")) or now - self._tried.get(key, 0) < GPS_RETRY:
            return
        ent = er.async_get(self.hass).entities.get_entry(key)
        svc, os_name = self.fl._app_target(ent.entity_id) if ent else (None, "")
        if not svc or os_name != "android":
            return
        if phone is None and self._says_on(ent):
            return  # it was on before we needed it: theirs, so not ours to switch off afterwards either
        # Written down before the phone hears about it: whatever happens next, it will be switched off again.
        self.phones[key] = {"on": int(now)}
        await self.fl.async_save()
        if not await self._send(svc, "turn_on"):
            self._tried[key] = now
            self.phones[key]["on"] = 0  # nobody knows: try again, or switch it off when it's no longer needed

    async def _off(self, key: str, now: float) -> None:
        phone = self.phones[key]
        if phone["on"] < int(self.fl._started) and now < self.fl._started + START_SECONDS:
            return  # from before the restart: the backup may be about to pick up where it was
        ent = er.async_get(self.hass).entities.get_entry(key)
        if ent is None:
            await self._forget(key)  # the phone was removed from Home Assistant: no way to reach it
            return
        sent = phone.get("off")
        if sent and (not self._says_on(ent) or phone.get("tries", 0) >= GPS_TRIES):
            await self._forget(key)  # it's off, or the family switched it on themselves in the meantime
            return
        if (sent and now - sent < GPS_CHECK) or now - self._tried.get(key, 0) < GPS_RETRY:
            return
        svc, _os = self.fl._app_target(ent.entity_id)
        if not svc:
            return  # can't be reached right now: it stays on the list
        if await self._send(svc, "turn_off"):
            phone["off"], phone["tries"] = int(now), phone.get("tries", 0) + 1
            await self.fl.async_save()
        else:
            self._tried[key] = now

    async def _forget(self, key: str) -> None:
        self.phones.pop(key, None)
        self._tried.pop(key, None)
        await self.fl.async_save()

    async def _send(self, svc: str, command: str) -> bool:
        _LOGGER.debug("High accuracy GPS, notify.%s: %s", svc, command)
        try:
            await self.hass.services.async_call(
                "notify", svc, {"message": "command_high_accuracy_mode", "data": {"command": command}}, blocking=True)
        except Exception as err:  # noqa: BLE001 - the app may be signed out or offline; it's tried again
            _LOGGER.debug("notify.%s didn't take %s: %s", svc, command, err)
            return False
        return True

    async def _find_left_on(self) -> None:
        """Once: phones an older version may have switched on and forgotten.

        Only Android backups that did fill in before this start (since then we keep track ourselves), and whose own
        sensor doesn't say it's off already. They go on the list as if we had just switched them on, so they're
        switched off unless the backup needs them right now.
        """
        reg = er.async_get(self.hass)
        for mid, m in list(self.fl.members.items()):
            ent = reg.async_get(m.get("app_backup") or "")
            if (ent is None or ent.id in self.phones or self.fl._app_target(ent.entity_id)[1] != "android"
                    or self._says_on(ent) is False):
                continue
            if await self.hass.async_add_executor_job(self.fl.db.filled_in, mid, int(self.fl._started)):
                self.phones.setdefault(ent.id, {"on": 0})
        self.fl.data[CHECKED] = True  # saved with the next change; looking again after a restart does no harm
        if self.phones:
            await self.fl.async_save()

    async def async_unload(self) -> None:
        """Clan Radar stops: reloaded, switched off, removed, or its start broke off. Nobody would switch it off later."""
        reg = er.async_get(self.hass)

        async def _one(key: str, phone: dict[str, Any]) -> bool:
            ent = reg.entities.get_entry(key)
            svc = self.fl._app_target(ent.entity_id)[0] if ent and not phone.get("off") else None
            if not svc or not await self._send(svc, "turn_off"):
                return False
            phone["off"], phone["tries"] = int(time.time()), 1
            return True

        try:
            async with asyncio.timeout(10), self._lock:
                self._stopped = True
                if any(await asyncio.gather(*(_one(k, p) for k, p in self.phones.items()))):
                    await self.fl.async_save()
        except TimeoutError:
            self._stopped = True  # still on the list: the next start switches it off
