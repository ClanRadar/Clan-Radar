# The Home Assistant app as a backup

OwnTracks is the best way to locate someone: it's end-to-end encrypted and reports often enough for trips, live
follow and the crash check. But phones sometimes stop it: an iPhone update, low power mode, or the app being swiped
away. If that person also has the **Home Assistant app** on their phone, Clan Radar can use it as a backup.

## What it does

- OwnTracks stays the main source. Nothing changes while it's reporting.
- If OwnTracks goes quiet for **15 minutes**, the Home Assistant app's location fills in on the map and in trips.
- As soon as the app shows them **somewhere else** (more than about 200 m from where OwnTracks last put them), or
  OwnTracks doesn't answer when Clan Radar wakes the phone, the backup switches on:
  - **Android:** the app's **high accuracy GPS** is turned on. It goes off once they've been at a saved place for 5 minutes, and
    comes back on when they leave.
  - **Both:** the app is asked for a fresh location every **5 minutes** (every 30 minutes while they're at a saved
    place).
- When OwnTracks reports again, the backup stands down (and high accuracy is turned off again on Android). Clan Radar keeps
  track of that across restarts, and tells the phone again if the message didn't get through.
- In **Phones**, their row says *Backup: Home Assistant app*, or *Home Assistant app is filling in* while it's on.

While the app fills in, their location isn't end-to-end encrypted (it still travels over your Home Assistant's
secure connection), points are less frequent, and there's no crash check.

## When the map says someone may be somewhere else

Without this backup, the map goes by OwnTracks alone. If OwnTracks stops and their Home Assistant app goes on, they'd stay where they
were. The People list, the Phones list and **⋮ → Troubleshooting** then say that they may be somewhere else. It shows once:

- OwnTracks has been quiet for 15 minutes, and
- their Home Assistant app has been clearly somewhere else for 5 minutes, with a newer location.

**What to do:** have them open OwnTracks and leave it in the background, or turn on this backup for them.

Clan Radar doesn't switch to the newest tracker by itself: an old phone or an iPad left at home would pull them home. Those don't
set off the warning either. An app only counts once it has moved after OwnTracks last reported, and iPads and Macs never do. The
app's tracker has to be on their person in Home Assistant.

## Turn it on

1. The Home Assistant app must be on their phone, signed in with **their** Home Assistant login, and their app
   tracker must be on their person (**Settings → People → them → Track devices**).
2. In the map card: **⋮ → Phones**, tap them, **Change source**.
3. Under **Backup when OwnTracks goes quiet**, tap their **Home Assistant app**. Tap it again to turn it off.
   Has OwnTracks been quiet, and is the app's last location newer? Then the map shows it right away.

## Phone settings the app needs

**iPhone** (Home Assistant app → Settings → Companion App):
- Location permission: **Always**, with **Precise Location** on (iPhone Settings → Home Assistant → Location).
- Under **Location → Update Sources**, turn on **Push Notification Request** (that's how Clan Radar asks for a
  fresh location), plus **Significant Location Change** and **Background Fetch**.
- In the server's settings, **Privacy → Location Sent** must be the exact location, not *Zone only*.
- Notifications allowed for Home Assistant (iPhone Settings → Notifications), or push requests can't reach the app.
- iPhone Settings → General → **Background App Refresh** on for Home Assistant.
- An iPhone app can't be switched into a constant-GPS mode remotely, so on iPhone the backup works by asking for a
  fresh location every few minutes. Apple may delay some of those requests, especially in Low Power Mode.

**Android** (Home Assistant app → Settings → Companion app → Manage sensors → Background location):
- Location permission: **Allow all the time**, precise.
- Battery: set the Home Assistant app to **Unrestricted** so it can run in the background.
- High accuracy mode is switched on and off by Clan Radar; the app may show a notification while it's on. Do you want to keep it
  on yourself? Also turn on the **High accuracy mode** sensor in the app. Clan Radar then sees that it was on already, and leaves
  it alone.
