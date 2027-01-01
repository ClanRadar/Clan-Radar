# More updates at home

A phone lying still says little, to save battery. That's fine for most families: when someone leaves, the phone reports it
by itself. If you want a newer location and battery level while phones are at home, an admin can turn on
**More updates at home**.

It's off until an admin turns it on, and it uses more battery on the phones you pick. Android phones and iPhones each have
their own option, because they work in a different way. For iPhones, see [iPhones](#iphones).

## Turn it on for Android phones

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
| iPhone with OwnTracks and the Home Assistant app | Yes, with the option for iPhones. See [iPhones](#iphones) |
| iPhone with only OwnTracks | No. Apple decides when OwnTracks on a parked iPhone may send something, and that can be a day apart |
| Located another way (Find My, Google Maps, the Home Assistant app, another tracker) | No. That tracker decides how often it reports |
| Added, but not connected yet | After its first report |

Only people whose phone was added to this home, under **Phones**, are on the list.

## iPhones

OwnTracks on a parked iPhone can't be asked anything. So Clan Radar asks the **Home Assistant app** on the same iPhone where it
is, every 15 or 30 minutes, only while that person is at home and lying still.

**Turn it on** (an admin can do this from their own phone or computer, the iPhone isn't needed for it):

1. On the Clan Radar map tap **⋮ → Settings**.
2. Under **More updates at home**, tick **More updates at home for iPhones**. Read what it says and tap **OK**. Cancel leaves it off.
3. Pick **How often** and tick the iPhones you want it for. Nothing changes until you tick someone.
4. Someone can't be ticked? The line under their name says why.

**On the iPhone itself** this has to be done once. Clan Radar can't do it from a distance:

1. OwnTracks, set up with your setup link as usual.
2. The Home Assistant app on **that iPhone**, signed in with that person's own login. An iPad doesn't count.
3. The iPhone settings listed in [Home Assistant app as a backup](app-backup.md#phone-settings-the-app-needs): location on
   **Always**, **Push Notification Request** on, the exact location sent, notifications allowed and **Background App Refresh** on.

If the app was already set up that way, there's nothing to do on the iPhone. Clan Radar can see that the app is there, but not
whether those settings are right. No newer times in the Phones list after an hour or so? Check them on the iPhone.

More than one iPhone with their login? Clan Radar asks the one picked under **Phones → the person → Change source → Backup when
OwnTracks goes quiet**, and otherwise the first one on their person in Home Assistant.

**Good to know before you tick someone:**

- **Let that person know** their iPhone is sending more updates.
- **It uses more battery** on that iPhone. Keep watch on its battery level so it doesn't drain too much. Nobody else's phone is
  asked.
- **Apple can still delay an update**, or not let the iPhone answer at all. So it can come later than the time you picked.
- **GPS indoors can't tell one room from another.**
- **A location sent through the Home Assistant app isn't end-to-end encrypted the way OwnTracks is.** It goes the way
  everything in that app goes: encrypted on the way when your Home Assistant address starts with https.
- **An iPhone you tick needs attention after 12 hours** without any report. Other iPhones at home get
  [3 days](troubleshooting.md#an-iphone-at-home-says-nothing-all-day).

**What Clan Radar does with the answer:** at home it updates the location, the battery level and when the phone was last heard
from. If it's too rough to tell, only the battery level counts. If it says they're somewhere else, Clan Radar leaves that to OwnTracks, or
to the app when it's their backup. So an answer doesn't start a trip or a crash alert.

**Leave and arrive alerts:** these go by the person in Home Assistant. If the Home Assistant app's tracker is on that person too, Home
Assistant uses the answer by itself, and a rough one could look like they left for a moment. Clan Radar says so under their
name. To prevent it, open **Settings → People** in Home Assistant, tap the person, take the app's tracker off and tap **Save**. Keep
the Clan Radar one. The app can still be asked after that, and if it's already their backup, it stays that.

## Check in when an iPhone is plugged in

An iPhone can send **one check-in each time it's plugged in**, not updates the whole time it charges. Apple's **Shortcuts** app on the
iPhone does that, so it's set up once, **on the iPhone itself**. Nobody can do it from a distance. The same steps are on the map under
**⋮ → Settings → Check in when an iPhone is plugged in**.

These steps come from Apple's, Home Assistant's and OwnTracks' own pages and code. They haven't been tried on a real iPhone yet, and the
names of the buttons can differ a little.

### With the Home Assistant app

**On iOS 27:**

1. Open the **Shortcuts** app and tap **+**.
2. Search for **Home Assistant** and add **Update location**. Is **Location** empty? Tap it and choose **Current Location**.
3. Also add **Update sensors** from Home Assistant. That sends the battery level.
4. Tap **Edit**, **Automation**, then **Charger**, and choose **Is Connected**.
5. In the shortcut's settings tap **Privacy** and turn on **Allow Running When Locked**.

**On iOS 17, 18 or 26:**

1. Open **Shortcuts**, tap **Automation** at the bottom, then **+**.
2. Tap **Charger**, choose **Is Connected** and **Run Immediately**, then tap **Next**.
3. Tap **New Blank Automation**.
4. Search for **Home Assistant** and add **Update location**. Is **Location** empty? Tap it and choose **Current Location**.
5. Also add **Update sensors** from Home Assistant. That sends the battery level.
6. Tap **Done**.

**Did it work?** Plug the iPhone in and allow what it asks. A minute later its battery level on the map is new.

The battery level and charging count for everyone with the app. The location counts for iPhones picked under [iPhones](#iphones), while
that person is at home and lying still. Away from home OwnTracks reports where they are.

### With only OwnTracks (still being tested)

**On iOS 27:**

1. In OwnTracks tap **ⓘ** on the map, then **Settings → Remote Control**. Turn on **Allow Intent Control** and copy the **Intent auth
   key**. Don't share that key.
2. Open the **Shortcuts** app and tap **+**.
3. Search for **OwnTracks**, add **Send Now** and paste the key in **Intent Auth Key**.
4. Tap **Edit**, **Automation**, then **Charger**, and choose **Is Connected**.
5. In the shortcut's settings tap **Privacy** and turn on **Allow Running When Locked**.

**On iOS 17, 18 or 26:**

1. In OwnTracks tap **ⓘ** on the map, then **Settings → Remote Control**. Turn on **Allow Intent Control** and copy the **Intent auth
   key**. Don't share that key.
2. Open **Shortcuts**, tap **Automation** at the bottom, then **+**.
3. Tap **Charger**, choose **Is Connected** and **Run Immediately**, then tap **Next**.
4. Tap **New Blank Automation**.
5. Search for **OwnTracks**, add **Send Now** and paste the key in **Intent Auth Key**.
6. Tap **Done**.

**Did it work?** Plug the iPhone in and allow what it asks. A minute later **⋮ → Phones** says it was just heard from.

**Why it's still being tested:** the shortcut only leaves a note for OwnTracks, and OwnTracks has to be awake to read it. Apple may keep
it asleep. Then the check-in comes only once it wakes up, or when someone opens it. To test it, don't open OwnTracks for a few
hours, keep the iPhone locked and plug it in.

OwnTracks sends the last location it knew, which can be from hours before. So the battery level and the time it was last heard from
are new, but the spot on the map can stay the same. It's encrypted like every other report.

### Good to know

- **It can keep saying "charging"** after it's unplugged, until the next report. To prevent that, choose **Is Disconnected** too, next to
  **Is Connected**. Then it also checks in once when it's unplugged.
- **A phone that's off can't tell anyone.** Clan Radar shows when it was last heard from and how full its battery was then. For an
  iPhone it only says "Phone off or battery dead" when the battery was at 5% or less and it wasn't charging.
- **To stop it,** delete the shortcut or automation in the Shortcuts app.

## Still late?

Android can hold a phone's reports back while it sleeps. On each phone you pick:

- **Settings → Apps → OwnTracks → Battery → Unrestricted**. The words can differ a little per brand.
- Some brands have an extra list of sleeping apps. Take OwnTracks off it.

On an iPhone, check the settings under [iPhones](#iphones). Low Power Mode also makes Apple hold requests back.

Even then, a report can come later than the time you picked, and a phone that's off or has no internet can't answer.

## Turn it off

Untick **More updates at home** or **More updates at home for iPhones**, or untick one person. Clan Radar stops asking right away. It never changes a setting on the
phone, so there's nothing to put back.

## Battery level without it

You don't need this setting for the battery level and charging status. OwnTracks on Android sends those about every
15 minutes by itself, also while the phone lies still.
