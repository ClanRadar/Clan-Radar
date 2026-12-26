# More updates at home

A phone lying still says little, to save battery. That's fine for most families: when someone leaves, the phone reports it
by itself. If you want a newer location and battery level while phones are at home, an admin can turn on
**More updates at home**.

It's off until an admin turns it on, and it uses more battery on the phones you pick.

## Turn it on

1. On the Clan Radar map tap **⋮ → Settings**.
2. Tick **More updates at home**. It shows what it does and that it uses more battery.
3. Tap **OK** to turn it on, or **Cancel** to leave it off.
4. Pick **How often** (every 15 or 30 minutes) and tick the people you want it for. Nothing changes until you tick someone.

Only admins see this setting, and Home Assistant refuses it from anyone else.

## What it does

While a picked person is at home and their phone lies still, Clan Radar asks the phone where it is now. The answer brings a
new location, battery level and charging status.

- **Away from home nothing changes.** Trips, live view and alerts work as before.
- **Home** is that person's own Home if they [picked one](own-home.md), and the travel mode place while that's on.
- **Everyone you didn't pick** keeps using the battery they use today.
- **Rough readings are ignored.** Indoors a phone can place itself down the street or claim a speed it doesn't have. An
  answer like that only updates the battery level, so it can't start a trip or a crash alert.

## Who can be picked

| Phone | Works? |
| --- | --- |
| Android with OwnTracks | Yes |
| iPhone | No. Apple decides when a parked phone may send something, and that can be hours apart |
| Located another way (Find My, Google Maps, the Home Assistant app, another tracker) | No. That tracker decides how often it reports |
| Added, but not connected yet | After its first report |

Only people whose phone was added to this home, under **Phones**, are on the list.

## Still late?

Android can hold a phone's reports back while it sleeps. On each phone you pick:

- **Settings → Apps → OwnTracks → Battery → Unrestricted**. The words can differ a little per brand.
- Some brands have an extra list of sleeping apps. Take OwnTracks off it.

Even then, a report can come later than the time you picked, and a phone that's off or has no internet can't answer.

## Turn it off

Untick **More updates at home**, or untick one person. Clan Radar stops asking right away. It never changes a setting on the
phone, so there's nothing to put back.

## Battery level without it

You don't need this setting for the battery level and charging status. OwnTracks on Android sends those about every
15 minutes by itself, also while the phone lies still.
