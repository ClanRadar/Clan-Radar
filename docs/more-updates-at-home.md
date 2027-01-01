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
5. Someone can't be ticked? The line under their name says why.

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
| iPhone with OwnTracks and the Home Assistant app | Yes, through the Home Assistant app. See [iPhones](#iphones) |
| iPhone with only OwnTracks | No. Apple decides when OwnTracks on a parked iPhone may send something, and that can be a day apart |
| Located another way (Find My, Google Maps, the Home Assistant app, another tracker) | No. That tracker decides how often it reports |
| Added, but not connected yet | After its first report |

Only people whose phone was added to this home, under **Phones**, are on the list.

## iPhones

OwnTracks on a parked iPhone can't be asked anything. So Clan Radar asks the **Home Assistant app** on the same iPhone where it
is, every 15 or 30 minutes, only while that person is at home and lying still.

**What they need:**

1. OwnTracks, set up with your setup link as usual.
2. The Home Assistant app on **that iPhone**, signed in with their own login. An iPad doesn't count.
3. The iPhone settings listed in [Home Assistant app as a backup](app-backup.md#phone-settings-the-app-needs): location on
   **Always**, **Push Notification Request** on, the exact location sent, notifications allowed and **Background App Refresh** on.

More than one iPhone with their login? Clan Radar asks the one picked under **Phones → the person → Change source → Backup when
OwnTracks goes quiet**, and otherwise the first one on their person in Home Assistant.

**Good to know before you tick someone:**

- **Apple may delay a request**, or not let the iPhone answer at all. So an update can come later than the time you picked.
- **It uses a little more battery** on that iPhone. Nobody else's phone is asked.
- **It can't show moving from room to room.** Indoors a phone's location isn't that exact.
- **A location sent through the Home Assistant app isn't end-to-end encrypted the way OwnTracks is.** It goes the way
  everything in that app goes: encrypted on the way when your Home Assistant address starts with https.

**What Clan Radar does with the answer:** at home it updates the location, the battery level and when the phone was last heard
from. If it's too rough to tell, only the battery level counts. If it says they're somewhere else, Clan Radar leaves that to OwnTracks, or
to the app when it's their backup. So an answer doesn't start a trip or a crash alert.

**Leave and arrive alerts:** these go by the person in Home Assistant. If the Home Assistant app's tracker is on that person too, Home
Assistant uses the answer by itself, and a rough one could look like they left for a moment. Clan Radar says so under their
name. To prevent it, open **Settings → People** in Home Assistant, tap the person, take the app's tracker off and tap **Save**. Keep
the Clan Radar one. The app can still be asked after that, and if it's already their backup, it stays that.

## Still late?

Android can hold a phone's reports back while it sleeps. On each phone you pick:

- **Settings → Apps → OwnTracks → Battery → Unrestricted**. The words can differ a little per brand.
- Some brands have an extra list of sleeping apps. Take OwnTracks off it.

On an iPhone, check the settings under [iPhones](#iphones). Low Power Mode also makes Apple hold requests back.

Even then, a report can come later than the time you picked, and a phone that's off or has no internet can't answer.

## Turn it off

Untick **More updates at home**, or untick one person. Clan Radar stops asking right away. It never changes a setting on the
phone, so there's nothing to put back.

## Battery level without it

You don't need this setting for the battery level and charging status. OwnTracks on Android sends those about every
15 minutes by itself, also while the phone lies still.
