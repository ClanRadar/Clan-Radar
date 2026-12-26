"""The speeding speed comes back as it was typed.

It was kept in whole mph, so 110 km/h was saved as 68 mph and shown as 109 km/h.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import time
from pathlib import Path

import pytest

from custom_components.clan_radar import driving
from custom_components.clan_radar.const import DOMAIN
from tests.test_access import _call, _client, family  # noqa: F401  (fixture)

KM = 1.609344
JS = (Path(__file__).parents[1] / "custom_components/clan_radar/frontend/clan-radar.js").read_text(encoding="utf-8")


def _kmh(mph: float) -> int:
    """As the card shows it."""
    return int(mph * KM + 0.5)


def test_every_whole_kmh_and_mph_comes_back():
    for kmh in range(48, 194):
        kept = driving.speeding_speed(round(kmh / KM, 4))
        assert _kmh(kept) == kmh
        assert _kmh(driving.tidy(kept)) == kmh       # as an alert says it
    for mph in range(30, 121):
        assert driving.speeding_speed(mph) == mph and isinstance(driving.speeding_speed(mph), int)


@pytest.mark.parametrize("bad", [0, 10, 29, 47 / KM, 194 / KM, 121, float("nan"), float("inf"), None, [70], "fast"])
def test_limits(bad):
    with pytest.raises(ValueError):
        driving.speeding_speed(bad)


def test_driving_at_exactly_that_speed_counts():
    for kmh in range(48, 194):
        limit = driving.speeding_speed(round(kmh / KM, 4))
        def pts(v):
            return [{"tst": 1_800_000_000 + t, "lat": 10.0, "lon": 20.0 + t / 1e4, "acc": 5, "vel": v} for t in range(0, 30, 5)]
        fast = driving.detect_events(pts(kmh), limit)
        assert [e["kind"] for e in fast] == ["speeding"] and _kmh(fast[0]["peak_mph"]) == kmh
        assert driving.detect_events(pts(kmh - 1), limit) == []


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_card_sends_what_was_typed():
    save = re.search(r"const pick = inp.*?\n\s+const mph = .*?\n\s+if \((!\(pick.*?\))\) \{", JS, re.S)
    assert save
    body = save.group(0).rsplit("if (", 1)[0]
    script = f"""
      const KM = 1.609344, U = {{ metric: true }}, spd = (mph) => Math.round(U.metric ? mph * KM : mph);
      const send = (value) => {{ const inp = {{ value: String(value) }}; {body} return {save.group(1)} ? null : mph; }};
      const out = {{ km: [], mi: [] }};
      for (let v = 40; v <= 200; v++) out.km.push([v, send(v), send(v) && spd(send(v))]);
      U.metric = false;
      for (let v = 20; v <= 130; v++) out.mi.push([v, send(v), send(v) && spd(send(v))]);
      out.empty = send('');
      console.log(JSON.stringify(out));"""
    out = json.loads(subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout)
    assert out["empty"] is None
    for v, sent, shown in out["km"]:
        assert (sent is not None) == (48 <= v <= 193), v
        if sent is not None:
            assert shown == v and driving.speeding_speed(sent) == sent
    for v, sent, shown in out["mi"]:
        assert (sent == v == shown) if 30 <= v <= 120 else sent is None


async def test_kept_and_shown_everywhere(hass, hass_ws_client, hass_admin_user, family):  # noqa: F811
    fl, _kid = family
    ws = await _client(hass, hass_ws_client, hass_admin_user)
    exact = round(110 / KM, 4)
    r = await _call(ws, type="clan_radar/settings/set", speeding_mph=exact)
    assert r["success"] and r["result"]["speeding_mph"] == exact
    await hass.async_block_till_done()
    assert (await _call(ws, type="clan_radar/members"))["result"]["settings"]["speeding_mph"] == exact
    assert (await fl.async_driving_report(next(iter(fl.members))))["speeding_mph"] == exact

    # Saving the integration's own settings with that field left alone keeps it.
    step = await hass.config_entries.options.async_init(fl.entry.entry_id)
    if step["type"] == "menu":
        step = await hass.config_entries.options.async_configure(step["flow_id"], {"next_step_id": "settings"})
    form = {k.schema: k.default() for k in step["data_schema"].schema if type(k).__name__ == "Required"}
    assert form["speeding_mph"] == 68
    done = await hass.config_entries.options.async_configure(step["flow_id"], form)
    assert done["type"] == "create_entry" and done["data"]["speeding_mph"] == exact
    await hass.async_block_till_done()


async def test_the_alert_says_the_speed_that_was_set(hass, family):  # noqa: F811
    from homeassistant.util.unit_system import METRIC_SYSTEM

    fl, _kid = family
    hass.config.units = METRIC_SYSTEM
    hass.config_entries.async_update_entry(fl.entry, options={**fl.entry.options, "speeding_mph": round(110 / KM, 4)})
    await hass.async_block_till_done()
    fl = hass.data[DOMAIN]
    seen = []
    hass.bus.async_listen("clan_radar_driving_event", lambda e: seen.append(e.data))
    mid, now = next(iter(fl.members)), int(time.time())
    for ago in range(30, 0, -5):
        await fl._add_point(mid, {"tst": now - ago, "lat": 10.0 - ago * 30 / 111_195, "lon": 20.0, "acc": 5, "vel": 110, "t": "u"})
    await hass.async_block_till_done()
    speeding = [e for e in seen if e["kind"] == "speeding"]
    assert len(speeding) == 1
    assert _kmh(speeding[0]["threshold_mph"]) == 110 and _kmh(speeding[0]["peak_mph"]) == 110
