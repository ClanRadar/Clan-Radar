# Changelog

## 0.9.9b45
> [!NOTE]
> **Test build, not released.**

**What to do:**

1. Update Clan Radar in HACS and restart Home Assistant.
2. Does the People list say someone may be somewhere else? Tap **⋮ → Troubleshooting**. It says what to do, and has a button to set up
   the backup.
3. Don't see that? Then there's nothing else to do.

- **The map now tells you when it may be wrong.** OwnTracks can stop on a phone while its Home Assistant app goes on. Alerts that go by the
  app still worked, but the map kept that person where they were and said nothing. Now the People list, the Phones list and **⋮ →
  Troubleshooting** say so, once OwnTracks has been quiet for 15 minutes and the app has clearly been somewhere else for 5.
- **How to fix it:** have them open OwnTracks and leave it in the background. Or let their Home Assistant app fill in: **⋮ → Phones → the
  person → Change source → Backup when OwnTracks goes quiet →** their Home Assistant app.
- **Nobody is moved by this.** An old phone or iPad left at home doesn't set it off either: an app only counts once it has moved after
  OwnTracks last reported, and iPads never do.
- **Turning the backup on shows their last location right away,** if it's newer than what the map has. Before, the map waited until the app
  sent something new. The app now also counts when it keeps reporting from the same spot.
- **It uses no extra battery.** Clan Radar only looks at what the app already sends. Only people who can see someone see the warning, and
  it never says where the app is.
- The texts of that backup setting are now in every language. [More about the backup](https://github.com/ClanRadar/Clan-Radar/blob/BETA-RELEASE/docs/app-backup.md).

## 0.9.9b44
> [!NOTE]
> **Test build, not released.**

**What to do:**

1. Update Clan Radar in HACS and restart Home Assistant.
2. Nothing else. Want to see it? In Home Assistant's developer tools, run **Clan Radar: Watch live** and look at the response below it.

- **The Watch live action (`clan_radar.watch`) now says when it's waiting for the phone.** It gave no sign of that, so it looked like it had
  failed. Clan Radar can't wake a phone up. It goes live the next time the phone sends something by itself, and lying still at home
  that can take hours.
- **It also tells you** when the phone is already live, isn't connected yet, or isn't located by OwnTracks.
- **The minutes count from when you run it.** If the phone is only heard from after that, it sends one new location and doesn't go live.
  That's how it already worked. The action's description now says so.
  [More about the actions](https://github.com/ClanRadar/Clan-Radar/blob/BETA-RELEASE/README.md#settings).

## 0.9.9b43
> [!NOTE]
> **Test build, not released.**

**What to do:**

1. Update Clan Radar in HACS and restart Home Assistant.
2. Want newer locations from an iPhone at home? It needs the Home Assistant app too, signed in with that person's login. On the
   map tap **⋮ → Settings**, tick **More updates at home for iPhones**, tap **OK** and tick the person. What to set on the iPhone
   itself is [in the guide](https://github.com/ClanRadar/Clan-Radar/blob/BETA-RELEASE/docs/more-updates-at-home.md#iphones).
3. Don't want that? Then there's nothing else to do. It's off for every iPhone until an admin ticks it.

- **An iPhone at home isn't called lost anymore just for being quiet.** When someone with OwnTracks on an iPhone stayed home for a
  day, Clan Radar could say "No signal" and that their phone needs attention, though nothing was wrong. Apple decides when a
  parked iPhone may send something. It now gets **3 days**, with or without the Home Assistant app on it. The Phones list
  still shows when it last reported. Home is that person's own Home if they picked one, and the travel mode place while that's on.
- **Everything else is noticed as before:** Android phones, iPhones away from home or last seen moving, location turned off, a phone
  that said it had no connection, and a battery at 5% or less. The Home Assistant app still fills in as it did.
- **New: More updates at home for iPhones.** OwnTracks on a parked iPhone can't be asked where it is, but the Home Assistant app on it
  can. For the iPhones an admin ticks, Clan Radar asks it every 15 or 30 minutes while that person is at home and lying still. You
  get a new location, battery level and the time it was last heard from. It has its own switch in Settings, for iPhones only, and
  it's off until you turn it on. Someone can't be ticked? It says why under their name.
- **Before you tick someone:** let them know their iPhone is sending more updates, and keep watch on its battery level so it doesn't
  drain too much. Apple can still delay an update, and GPS indoors can't tell one room from another. A location sent through the Home
  Assistant app isn't end-to-end encrypted the way OwnTracks is.
- **An iPhone you tick keeps the 12 hours.** It's asked all day, so half a day without any report does say something.
- **New: an iPhone can check in when it's plugged in.** Once per time, with its battery level, not the whole time it charges. Apple's
  Shortcuts app does it, so it's set up once on the iPhone itself. The steps are on the map under **⋮ → Settings** and [in the
  guide](https://github.com/ClanRadar/Clan-Radar/blob/BETA-RELEASE/docs/more-updates-at-home.md#check-in-when-an-iphone-is-plugged-in), with the Home Assistant app or with only OwnTracks. The OwnTracks way is **still being
  tested**: Apple may keep OwnTracks asleep, and then it comes later.
- **A phone that's off can't say so.** Clan Radar shows when it was last heard from and how full its battery was then. An iPhone that was
  charging when last heard from is no longer called "Phone off or battery dead" when it goes quiet.
- **Alerts:** an answer never starts a trip or a crash alert. If the Home Assistant app's tracker is on the person in Home Assistant, a
  rough answer could still look like leaving for a moment. The setting tells you when that's the case and what to do.
  [More in the guide](https://github.com/ClanRadar/Clan-Radar/blob/BETA-RELEASE/docs/more-updates-at-home.md#iphones).

## 0.9.9b42
> [!NOTE]
> **Test build, not released.**

**What to do:**

1. Update Clan Radar in HACS and restart Home Assistant.

- **Clan Radar has a new address on GitHub:** [github.com/ClanRadar/Clan-Radar](https://github.com/ClanRadar/Clan-Radar). Every link in Clan Radar and in the guides now goes there, like **Report a problem** and **Release notes on GitHub**.
- **You don't need to add Clan Radar again.** Updates keep coming in the same place, and old links and bookmarks still open the right page. Please don't uninstall it.
- Nothing else changes: the map, trips, alerts and phones work as before.

## 0.9.9b41
> [!NOTE]
> **Test build, not released.**

**What to do:**

1. Update Clan Radar in HACS and restart Home Assistant.

- **The Clans page keeps what you type.** A clan name, the person you picked or a pasted invite link could disappear when you tapped the
  next box, Create or Join. Now it stays until you use it or leave the page, also when the map gets new locations meanwhile. If
  something goes wrong, it's still there to try again.
- **You see what happened after Create or Join.** The answer is at the top of the page, which was off the screen on a phone. The page
  now scrolls up to it.
- **An invite link stays private.** What you type is never saved in the browser, and it's gone once you leave the page.
- **The first tap counts.** Tapping a button right after typing or picking something could do nothing, because the page was redrawn
  under your finger. You had to tap again. This was in Settings (Save at the speeding speed, and the switches) and on someone's trips
  with All movement on (Show this time and the day buttons).
- Locations keep coming in on the map as before.

## 0.9.9b40
> [!NOTE]
> **Test build, not released.**

**What to do:**

1. Update Clan Radar in HACS and restart Home Assistant.

- **The radar on the setup pages too.** The page someone opens from a setup link and the page where they sign in to Find My still had
  a pin at the top. Both now show the radar from our logo. The icon is part of the page, so nothing extra is loaded.
- **Guide pictures and demo videos match.** The pictures of those pages and both demo videos show the radar as well.
- Nothing else changes: links you already sent still work, and phones that are set up need nothing.

## 0.9.9b39
> [!NOTE]
> **Test build, not released.**

**What to do:**

1. Update Clan Radar in HACS and restart Home Assistant.
2. In Home Assistant, open **Settings → Devices & services** and look for Clan Radar. It should show the radar. Still the green pin?
   Reload the page.

- **New icon: the radar from our logo.** Clan Radar still had the old green pin as its icon in Home Assistant. Now it's the radar,
  with lines that stay clear when it's small. You need Home Assistant 2026.3 or newer to see it there.
- **On alerts too.** An alert shows the Clan Radar icon when someone has no photo. A phone can keep the old picture for up to a day.
- **[Clans guide](https://github.com/hurrell87/Clan-Radar/blob/BETA-RELEASE/docs/clans.md) corrected:** only an admin can invite another home, and only an admin or whoever started the clan can remove one.
  The guide said more people could. Nothing changes in how clans work.

## 0.9.9b38
> [!NOTE]
> **Test build, not released.**

**What to do:**

1. Update Clan Radar in HACS and restart Home Assistant.

Want to see short walks? Then also:

2. Open Clan Radar and tap **⋮ → Settings**.
3. Tick **Short walks**.
4. Tap a person to see their trips. The short walks are in the list with the other trips and say **Short Walk**.

Everyone turns it on for themselves: it changes what you see, on every phone and computer with your login. To turn it off, untick
it. Leave it off and nothing changes.

- **New: short walks can count as trips (#238).** Clan Radar leaves out anything shorter than a quarter mile (400 meters), so a walk
  around the block or with the dog never showed. With **Short walks** on, any time someone leaves home and comes back it's a trip,
  even if it's just a few blocks. You see it in their trips and on the map with a **Short Walk** label, and you can play it back. [Guide](https://github.com/hurrell87/Clan-Radar/blob/BETA-RELEASE/docs/short-walks.md)
- **A phone lying at home doesn't make trips.** Phones sometimes think they're down the street. Clan Radar only counts it when the
  phone was really moving.
- **It works with what the phone already sends.** Phones don't report more often and use no extra battery. That also means a very
  short walk can be missed, when the phone sent nothing on the way.
- **Private:** the way someone walked on a short walk isn't sent to the public road service.
- Driving reports, alerts and arrival times stay as they are.
- **Setup and guides:** Home Assistant Cloud is called Home Assistant Link since Home Assistant 2026.12, so we use the new name too.
  The [crash check guide](https://github.com/hurrell87/Clan-Radar/blob/BETA-RELEASE/docs/crash-detection.md) now says better how hard a stop has to be. The crash check itself works as before.

## 0.9.9b37
> [!NOTE]
> **Test build, not released.**

**What to do:**

1. Update Clan Radar in HACS and restart Home Assistant.
2. That's all. Phones that were left on are turned off by themselves, about 3 minutes after the restart.

To check a phone by hand: on that phone, open the Home Assistant app, then **Settings → Companion app → Manage sensors → Background
location**. **High accuracy mode** should be off. If you had turned it on there yourself, turn it on again after this update: Clan
Radar can't always tell your choice from its own, so it turns it off once on phones that were used as a backup.

- **Fixed: a parked Android phone could send its location every few seconds, all day (#223).** This is about phones that have the
  Home Assistant app as their backup for when OwnTracks goes quiet. Clan Radar turns on that app's high accuracy GPS while it fills
  in, and turns it off again afterwards. After a restart of Home Assistant it had forgotten that it turned it on, so it stayed on.
  Now Clan Radar remembers it, also when a restart goes wrong, when you pick another backup phone or when you remove someone.
- **Less battery at home.** While the backup fills in for someone who's at one of your saved places for more than 5 minutes, high
  accuracy GPS is off. It comes back on when they leave. On the road nothing changes.
- **A phone that didn't get the message to turn it off is told again.**
- **Good to know:** if someone already has high accuracy on by choice, Clan Radar now leaves it alone. It can only see that when
  the **High accuracy mode** sensor is turned on in their Home Assistant app.

## 0.9.9b36
> [!NOTE]
> **Test build, not released.**

**This one is about privacy, so please update.**

**What to do:**

1. Update Clan Radar in HACS and restart Home Assistant.
2. If everyone in your family may see everyone, you're done.
3. If you limited who someone can see, take their phone and clear the people who shouldn't be there anymore:
   - **iPhone:** open OwnTracks, tap **Friends**, swipe left on their name and tap **Delete**.
   - **Android:** open OwnTracks, tap them on the map, tap their name at the bottom and tap **Clear**.
4. **A phone whose person never had a Home Assistant login still shows everyone in OwnTracks.** To see which phones those are, open
   **Phones** and tap **Permissions**: they're under **Phones without a login**. If someone there shouldn't see everyone, the same
   screen says how to give them a login.

- **Fixed: OwnTracks could show people someone isn't allowed to see.** Permissions decided who a login sees on the Clan Radar map, but
  not who the OwnTracks app on their phone got. So OwnTracks could still show the latest spot of people you had turned off for
  them. Now OwnTracks gets the same people as Permissions, from the next time that phone sends a location. In this test build that counts for
  roles and permission templates too.
- **Someone you turn off can stay on that phone at their last spot.** They don't move anymore, but Clan Radar can't make OwnTracks
  take them off. Clear them once on the phone, as above, and they don't come back.
- **Turned off or deleted someone's login?** OwnTracks on their phone doesn't get anyone anymore.
- **No Home Assistant login at all, like a grandparent who only has OwnTracks?** There's nothing to limit then, so that phone still
  shows everyone, as before. Permissions now lists those phones and says how to change it.
- **Permissions says all this in the app too**, with what to tap on that person's kind of phone.
- Admins still see everyone, and phones report just as often as before.

## 0.9.9b35
> [!NOTE]
> **Test build, not released.**

**What to do:**

1. Update Clan Radar in HACS and restart Home Assistant.
2. Open the map. That's all, there's nothing to set up.

- **Fixed: with a lot of saved trips, Clan Radar could fail to start after Home Assistant restarted (#223).** You saw no map, "Handler
  is already defined!" in the log, and phones that couldn't report until it finally started. Clan Radar went through everyone's
  last 30 days before it did anything else. With a phone that reports every few seconds that took so long that Home Assistant gave
  up on it. Now the map shows and phones can report first, and the 30 days are gone through quietly in the background.
- **A start that gets cut off doesn't block the next one anymore.** Clan Radar cleans up after itself, so reloading it works.
- **Less work for Home Assistant all day.** When a phone sent an old location late, Clan Radar went through all 30 days again. Now
  it only goes over the part that changed.
- **Good to know:** right after a restart, "since" times can take a moment to show for someone with a very long history. Trips,
  addresses and arrival times come out the same as before, and phones report just as often as before.

## 0.9.9b34
> [!NOTE]
> **Test build, not released.**

- **Fixed: a parked phone could set off "left home" alerts for a second or two (#233).** A phone in battery saver can go quiet for
  a while, then wake with one rough location far from home before it gets a good fix. Home Assistant took that one reading and
  marked the person as away, so automations for leaving home fired. Clan Radar now holds back one rough, still location while
  someone is parked. The move shows as soon as the phone is moving, has a good fix, or sends a second location in the same place.
- **Good to know:** a real departure whose first reading is rough and still can take one more reading (usually a few seconds) to
  show. A departure with any speed or a good fix shows at once, as before.
- Nothing changes for phones that aren't parked with a rough wake-up reading.

**What to do:** nothing. Update, restart Home Assistant and open the map.

## 0.9.9b33
> [!NOTE]
> **Test build, not released.**

### 🏫 School holidays: tell Clan Radar when a place is closed

A "hasn't arrived" alert, like "Leo hasn't arrived at School by 8:00 AM", used to go off during school holidays too. A place
can now have **days off**. Its "hasn't arrived" alerts stay quiet then and **start again by themselves**.

**Updating alone doesn't do it. An admin still has to add the days:**

1. Update Clan Radar, restart Home Assistant and open the map.
2. Scroll below the People list and tap **Saved places**.
3. Tap **Edit** next to the place, like School, then **Days off**, then **+ Add days off**.
4. Pick the **first day off** and the **last day off**. A name like "Winter break" is optional. For one day, leave the last
   day empty. For a late start or an early finish, tick **Only part of the day** and pick the times.
5. Tap **Save**. Add as many as you like, for example the whole school year.

Good to know:

- The alerts you already have follow days off too. You don't have to make them again.
- Everything else still works on a day off: arriving, leaving, "hasn't left" and speeding.
- While it's a day off, the alert says so in the list, like "off now: Winter break".
- **Edit** and **Delete** are next to each one. One that's over goes away by itself a day later.

### 📍 An alert that goes off just once

For an airport, a trip or a friend's house: somewhere you don't usually get alerts from.

1. Tap **Alerts**, then **+ New alert**, and pick who it's about.
2. Under **How often**, pick **Just once**.
3. Pick **Arrives at a place** or **Leaves a place**.
4. Pick a saved place, or **A spot on the map, only for this alert**. The spot isn't added to your saved places.
5. Pick how long it keeps waiting, tick the phones that should get it, and tap **Save alert**.

Good to know:

- It goes off **once for each person** you picked, then removes itself. If nothing happens in time, it goes away without a
  message. It waits a week unless you pick something else.
- Someone who's already there when you make it sets it off the next time they arrive.
- It waits one minute to be sure, so driving past doesn't count.
- Until then it's in the Alerts list, where you can edit or delete it. It carries on after a restart.

Both are for admins, like all alerts, and for the people of your own home, not for people a clan shares with you. More help:
[Days off and one-time alerts](https://github.com/hurrell87/Clan-Radar/blob/BETA-RELEASE/docs/days-off-and-one-time-alerts.md)

### Also in this update

- The README said alerts skip weeks when someone is somewhere else. That's only true for "hasn't left" alerts, so it no longer
  says that. For a "hasn't arrived" alert, use days off, or tap **Pause** when only one person is away.

## 0.9.9b32
> [!NOTE]
> **Test build, not released.**

- **Fixed: someone could go from home to away when Home Assistant restarted**, although they hadn't moved. It happened to people
  with a second tracker (another location app or the Home Assistant app) while their phone was still sending old locations after a
  time without signal. Clan Radar forgot during the restart that the other tracker was newer. Now it remembers.
- **Good to know:** until their phone has caught up, their Clan Radar tracker itself can say **Unknown** after a restart. Their
  person in Home Assistant and the map go by the other tracker meanwhile.
- People with one tracker weren't affected, and nothing changes for them.

**What to do:** nothing. It starts to remember once this version is running, so the restart that installs it can still show the
jump one last time.

## 0.9.9b31
> [!NOTE]
> **Test build, not released.**

- **Fixed: an Android phone could show up minutes or hours late** after it had no signal or a slow connection, also when it was
  already home. It kept recording every second or two, faster than it could send. A phone that's more than 5 minutes behind now
  records a location every 15 seconds until it has caught up, and then goes back to live by itself. iPhones already did this.
- **Fixed: old locations flooded Home Assistant.** A phone that's catching up can send thousands of them, and each one updated all
  of that person's sensors. Now that's about every 15 seconds, and right away when someone arrives at or leaves a saved place.
  Every location still ends up in the trip.
- With the **Home Assistant app as a backup**, that app now keeps showing where someone is while OwnTracks is still sending old
  locations, instead of stopping at the first one.
- **Good to know:** while a phone is catching up, that part of the trip has fewer points and the crash check doesn't work until
  it's live again. Phones that keep up aren't affected.
- OwnTracks always sends the oldest location first, so after a long time without signal the map still needs some time to
  catch up.

**What to do:** nothing for the fix, phones get it by themselves. If OwnTracks on a **Samsung** sends nothing until you open it:

1. On that phone, open **Settings → Battery** (on some phones **Battery and device care → Battery**).
2. Tap **Background usage limits**, then **Never sleeping apps**.
3. Tap **+** and add **OwnTracks**.

## 0.9.9b30
> [!NOTE]
> **Test build, not released.**

- **Fixed: a phone's or tracker's name could show twice (#215)**, like **Source: Home Assistant app · Sam's phone Sam's phone**.
  Home Assistant puts the device's name in front of the tracker's own name, so when the two are the same, the name came
  twice. It's now there once: under **Source**, in the lists where you pick a tracker, and in your own list of phones for alerts.
- Only how the name is shown has changed. You don't have to do or rename anything.

## 0.9.9b29
> [!NOTE]
> **Test build, not released.**

### New: Location forwarding (experimental, #178)

For Admins who run their own **OwnTracks Recorder** or **Dawarich**. Clan Radar can now pass new locations on to it, or to
both. The phones keep sending to Clan Radar only, so it uses no extra battery. Suggested by IOTomGER.

**To try it:** open the map, tap **⋮ → Settings**, scroll down to **Advanced** and tap **Open** next to
**Location forwarding**. Then tap **Set up** next to your server, type its address and pick the people.

- **It's off until an Admin turns it on**, and you choose whose locations go.
- **Know what you're turning on:** that server then gets everywhere those people go and keeps it by its own rules. Deleting
  something in Clan Radar doesn't delete it there. The people you pick can see it in their own **Settings**.
- **Only new locations are sent.** Not your earlier history, and never people from another home in your clan.
- **If the server is down,** locations wait in Home Assistant for up to 30 days and go out when it's back. Live tracking,
  alerts and the crash check never wait for it.
- **Dawarich needs an account and an API key for each person.**
- A server outside your home needs an https address, and **Private mode** pauses it.
- Tested with a stand-in server, not yet with a real Dawarich or Recorder. If you try it, please say how it goes in #178.

Guide: [Location forwarding](https://github.com/hurrell87/Clan-Radar/blob/BETA-RELEASE/docs/forward-locations.md)

## 0.9.9b28
> [!NOTE]
> **Test build, not released.**

### New: Permission list (experimental, #216)

For Admins with several logins to look after. Set up permissions once as a **template**, give it to as many logins as you
like, and make **exceptions** for one person. Suggested by BigFlubba.

**To try it:** open the map, tap **⋮ → Settings**, scroll down to **Advanced** and tap **Open** next to **Permission list**.

- **You get a warning first, every time.** These features are still being tested, and a wrong choice can show someone more of
  your family than you meant. If you aren't sure what something does, leave it as it is.
- **Pick person by person** who a login sees on the map, whose trips it sees and whose driving reports.
- **Change a template and everyone who uses it changes too**, except where you made an exception. Delete it, and they keep what
  they can see now.
- **A driving report shows where each drive started and ended**, also for someone whose trips that login can't see.
- **Nothing changes until you use it.** The normal **Permissions** form is still there and works the same.
- As before, Home Assistant itself shows every login where people are right now, where they've been lately and their driving
  totals for the week, so this isn't a locked door.
- If you go back to an older version later, check **Permissions** for the logins you set up here.

Guide: [Permission list](https://github.com/hurrell87/Clan-Radar/blob/BETA-RELEASE/docs/permission-list.md)

## 0.9.9b27
> [!NOTE]
> **Test build, not released.**

### ⚠️ Does someone show as home when they're out? You need to do this

This is for anyone with **more than one tracker** on their Home Assistant person, like two Tiles or an old phone. Home
Assistant uses the tracker it heard from last. If that's one left at home, it says the person is home, and the map
follows Home Assistant. **Updating shows you which tracker it is. You still have to take it off the person yourself:**

1. Update Clan Radar, restart Home Assistant and open the map.
2. While they show as home, look at **Source** under their name in the People list. It now names the tracker, like
   **Source: Tile · House keys**.
3. If that one stays at home, open **Settings → People** in Home Assistant and tap the person.
4. Under **Select the devices that belong to this person**, tap the **X** next to that tracker. Leave the ones they
   really carry.
5. Tap **Save**. The map now goes by the trackers that are left.

**Still want the tracker you took off on the map?** As an Admin, open the map, tap **⋮ → Phones → + Add a tag or tracker**,
pick it, give it a name and tap **Add to map**. It gets its own pin and no longer changes where the person is.

More help: [Someone shows as home, but they're out](https://github.com/hurrell87/Clan-Radar/blob/BETA-RELEASE/docs/troubleshooting.md#someone-shows-as-home-but-theyre-out)

### What changed

- **Everything from 0.9.8.20 is in this test build too.**
- **Fixed: you couldn't see which of someone's trackers put them on the map (#215).** With two Tiles, both just said
  **Source: Tile**. If someone has more than one tracker, Source now adds its name. It's shown for people who came
  onto the map from Home Assistant, not for people you added in Clan Radar yourself.
- Nobody's location is worked out differently, and no trackers are changed for you.
- People from another home in your clans show no source here, as before.
- **Fixed: Find My could show an iPhone's battery as 0%.** When Apple doesn't know the level it sends 0, and Clan Radar took
  that as an empty battery. That could set off low battery alerts, or show **Phone off** when the phone went quiet. Those
  readings are now left out: you see the level from the Home Assistant app if it's on that phone, or no level until the next
  real reading. Other homes in your clans no longer get the false 0% either. Thanks to lewisfab (#214).
- Find My is still only a backup, for when someone closes OwnTracks. Don't count on it for tracking.

## 0.9.9b26
> [!NOTE]
> **Test build, not released.**

- **Everything from 0.9.8.19 is in this test build too.** Its fix, for logins that could see everyone's trips, has been in the
  test builds since 0.9.9b2, so nothing changes here.
- **New license: AGPL-3.0.** Clan Radar for Home Assistant is still free and open source. Anyone who shares a changed version,
  or runs one as a service, now has to share its source code too. **If you just use Clan Radar, nothing changes for you.**
  Earlier versions stay under the MIT license.

## 0.9.9b25
> [!NOTE]
> **Test build, not released.**

- **Everything from 0.9.8.18 is in this test build too.**
- **New: Walks and bike rides on iPhone (optional, off for everyone).** To save battery, an iPhone only sent a point every few
  minutes on a walk or bike ride. An admin can now pick people whose iPhone goes live once they're on their way, with a point
  about every 30 seconds: **⋮ → Settings → Walks and bike rides on iPhone** (#194).
- It uses more battery on the iPhones you pick **while they're out moving**. At home they keep saving battery, and it stops
  a few minutes after they do. It first shows what it does; after **OK**, pick the people it's for.
- The first 3 to 8 minutes can still be missing, because iOS decides when it wakes OwnTracks after someone sets off.
- Only people whose role is **Admin** can turn it on or off, or change who has it, and never for someone from another home in
  your clans. Android phones don't need it: they already report about every 2 minutes on the way.
  [Guide](https://github.com/hurrell87/Clan-Radar/blob/BETA-RELEASE/docs/walks-and-rides.md)
- **New: More updates at home (optional, off for everyone).** An admin can have Clan Radar ask Android phones lying at home
  for a new location, battery level and charging status every 15 or 30 minutes: **⋮ → Settings → More updates at home**.
  It first shows what it does and that it uses more battery. After **OK**, pick the people it's for.
- Only the phones you pick use more battery, and only while that person is at home. Turn it off or untick someone and their
  phone is no longer asked. No settings on any phone are changed.
- Only people whose role is **Admin** can turn it on or off, or change who has it. Only people whose phone was added to this
  home can be picked, never someone from another home in your clans.
- It needs **OwnTracks on Android**. Apple decides when a parked iPhone may send something, so iPhones can't be picked.
  Android phones can still be late while asleep: set OwnTracks to **Unrestricted** battery use.
  [Guide](https://github.com/hurrell87/Clan-Radar/blob/BETA-RELEASE/docs/more-updates-at-home.md)
- **Fixed: the battery level and charging status of an Android phone lying still could be hours old.** OwnTracks on Android
  sends them about every 15 minutes, but Clan Radar skipped them because the location hadn't changed. This works for every
  Android phone with OwnTracks, with the new setting on or off, and uses no extra battery. Other homes in your clans get
  the newer battery level too.
- **Fixed: a phone taken off its charger at home could still count as charging for hours.** The charging status
  (`charging` on the person's tracker and phone battery sensor) only came from OwnTracks, which stays quiet while a phone
  is parked. It now also uses the Home Assistant app on that phone, and goes with whichever of the two reported last. For
  this the phone needs the **Home Assistant app**, signed in as that person, with its **Battery State** sensor on. It uses
  no extra battery.
  Other homes in your clans get the corrected charging status too.
- **Fixed: the crash check could ask "Are you OK?" at home.** One wrong GPS speed, even with the phone lying indoors, looked
  like a crash. It now needs a real drive first: the phone must have come from somewhere else in the half minute before
  the stop. Crashes on short drives, and with a phone that reports seldom, still count.
- **Fixed: a speeding speed of 110 km/h turned into 109.** It was saved in whole miles per hour. It's now kept exactly as you
  type it, in km/h or mph. If yours shows one less than you picked, type it once more in **⋮ → Settings → Speeding starts at**.
- **New: the Phones list says when a phone has gone quiet**, like **No report for 4 hr**. Android phones with OwnTracks check
  in about every 15 minutes, so they get the note after 3 hours. An iPhone can be quiet all night while it's parked, so
  iPhones, Find My, Google Maps and the Home Assistant app get it after 12 hours. Nobody gets a notification, and the map
  stays as it was.
- **New: No battery data** in the Phones list, when a phone reports for 3 hours without its battery level. On Android, setting
  OwnTracks to **Unrestricted** battery use usually helps both. **⋮ → Troubleshooting** shows the steps.
- **New: a tracker goes by its real name**, like **Source: Life360**, instead of "Other tracker".
- Someone can be on the map before you add them, because another app already locates their Home Assistant person. The People
  list now shows that source too, and tapping them says why they're there.
- People from another home in your clans never get these notes or a source here: their own home sees to their phones.
- **Fixed: the alert for "Hasn't arrived at a place by a certain time" showed the wrong help text.** It said weeks they're
  somewhere else are skipped, but that's only true for "Hasn't left". It now says what it does: it alerts if they're not at
  that place at that time, even if they weren't going that day. Pick only the days you expect them there. The alert itself
  works as before.

## 0.9.9b21
> [!NOTE]
> **Test build, not released.**

- **Fixed: coming home could mark someone as left for a moment.** When their phone also has the Home Assistant app, the
  app saw them arrive, then OwnTracks sent the last minutes of the drive a little late and put them just outside Home
  again, so arrive and leave alerts could fire. Late readings no longer undo where the newer one put them.
- **Fixed: one broken location from a phone could stop Clan Radar from starting (#190).** A position that isn't a real
  place on Earth is now refused, and one saved by an older version is cleared at the next start.
- **Fixed: playing a trip started hours before it (#191).** After a quiet night, ▶ began at the evening's last reading
  and the drive itself went by in a blink. It now starts when they left.

## 0.9.9b20
> [!NOTE]
> **Test build, not released.**

- **Fixed: alerts you set up before 0.9.9b19 still came from "Clan Radar".** They now get the person's name as the title
  and their photo by themselves, the next time whoever set the alert up opens the map. Until then, **Edit** and **Save**
  on an alert does the same.

## 0.9.9b19
> [!NOTE]
> **Test build, not released.**

- **Check-ins and alerts are titled with the person's name.** On an iPhone their photo shows in a circle with their
  name beside it, like a message from them, the way the old family circle alerts looked.
- **Homes in a clan tell each other which Clan Radar they run.** ⋮ → Clans shows the other home's version next to its
  name (from this version on).
- **A clan rule that needs both homes on a newer Clan Radar no longer breaks the clan.** If a later version needs it, a
  home that's too old is told to update when it joins. With a home that's already in the clan, sharing pauses until it
  updates, and nothing is deleted. Admins see it in Troubleshooting and in the clan. This version still shares with every
  home from 0.9.9b6 on.
- **When a home in the clan updates, the others see its new version straight away**, and a pause lifts at once instead
  of up to five minutes later.
- **Fixed: after updating, someone who joined another home's clan with a link counted as having started it.** Clans
  joined on 0.9.9b14 or older now know they were joined, so only an admin renames, deletes or removes a home from them,
  and the clan no longer closes at your home when that person leaves.
- **Fixed: starting a clan for someone you can't add left an empty clan behind.** It's now refused without making one.

## 0.9.9b18
> [!NOTE]
> **Test build, not released.**

- **Everything from 0.9.8.13 is in this test build too:** tapping someone's **Live** trip shows only the drive they're on,
  also with **Show all movement** on, and dotted lines from older drives no longer show with it. It works the same for
  people from another home in your clans. To see all movement, tap the person, tap **Show all movement**, pick a time and
  tap **Show this time**.

## 0.9.9b17
> [!NOTE]
> **Test build, not released.**

- **Everything from 0.9.8.12 is in this test build too:** **+ Add a tag or tracker** now says to add the tracker to Home
  Assistant with its own integration first (Settings → Devices & services → Add integration), then pick it in Clan Radar.
  AirTags can't be added, because Apple doesn't share their locations outside its own apps.

## 0.9.9b16
> [!NOTE]
> **Test build, not released.**

- **Everything from 0.9.8.11 is in this test build too.** Someone at a house shows that house's address, not the one next
  door's: Clan Radar now looks at the building outlines around them and sees which house they're in. Places already looked
  up are downloaded again once, and addresses saved on your phone or computer by the old way are forgotten.

## 0.9.9b15
> [!NOTE]
> **Test build, not released.**

- **Roles: Admin, Adult (no admin) and Kid.** Admins tap a person on the map and pick their **Role**. Only admins see it.
  The role decides what that person's login can do everywhere in Clan Radar, not Home Assistant's own admin setting.
  After updating, everyone starts where they were: Home Assistant admins are Admins, kids are Kids, everyone else is an
  Adult. Someone who stops being an Admin keeps seeing what they saw, until you change their Permissions.
- **A home always keeps an Admin.** The last Admin can't make themselves an Adult or a Kid.
- **Who can do what in a clan:**
  - **Start a clan:** Admins for anyone; Adults and Kids with themselves in it. A Kid waits for an Admin's OK.
  - **Add someone:** Admins anyone; Adults anyone in the home, to a clan they're in; Kids only themselves, and they wait.
  - **Allow someone waiting, remove someone else, invite another home, cancel invites, name this home:** Admins only.
  - **Rename, delete the clan, or remove another home:** Admins, or whoever started the clan.
  - **Join another home's clan with a link:** Admins for anyone in the home; Adults and Kids only themselves, and they
    wait for an Admin's OK before the other homes see them.
  - **Leave:** anyone.
- **When whoever started a clan leaves it, the whole clan closes**, for everyone in it.
- **Waiting for an Admin's OK shows in Troubleshooting**, with an Allow button, besides the clan itself.

## 0.9.9b14
> [!NOTE]
> **Test build, not released.**

- **Everything from the releases up to 0.9.8.10 is in this test build too**, so the beta has every fix the regular
  version has: the name you typed in Clan Radar shows everywhere (Phones → Rename), the map centers everyone again after
  a minute left alone, Check in can be hidden per card, Phones says when a Home Assistant person was deleted, check-ins
  go by where the map shows someone, Stopped after 5 minutes at a restaurant or store, and All movement keeps your dates.

## 0.9.9b13
> [!NOTE]
> **Test build, not released.**

- **Your photo.** Open ⋮ → Settings → Your photo and choose a picture: it shows on your pin and on the
  check-ins and alerts your family gets about you. The middle of the photo is used, cropped square. Admins can
  also set a photo for anyone in the family — tap the person, then Photo — handy for someone with no login of
  their own. Alerts about a person show their photo; everything else shows the Clan Radar icon.

## 0.9.9b12
> [!NOTE]
> **Test build, not released.**

- **Fixed: a home nobody named showed as "Home" to the other homes in its clan.** Without a name set under ⋮ → Clans →
  **This home in clans**, other homes see Home Assistant's own name, which is often just "Home". Next to someone from
  another house that reads as if they're at home. A home named "Home" now shows as **Another home**, like a home with
  no name. Thanks to Jster42 (#167).

## 0.9.9b11
> [!NOTE]
> **Test build, not released.**

- **Fixed: everyone was told to update Clan Radar, also kids and wall displays.** Only an admin can install an update, so
  now only admins see "Version … is available" in ⋮ → What's new, the Update mark next to it, and the note in
  ⋮ → Troubleshooting. Everyone else still sees what's new.

## 0.9.9b10
> [!NOTE]
> **Test build, not released.**

- **Fixed: someone from another home who was at their own home showed this home's address.** Their Home is their home, not
  yours, so the card took your Home's address and showed it under their name. Now only a saved place here that they're really
  standing in shows its address; otherwise it's looked up from where they are, like anywhere else.

## 0.9.9b9
> [!NOTE]
> **Test build, not released.**

- **Fixed: the home name an admin sets never showed at the other homes** (#167). People from another home now show their
  home's name, in the people list and under ⋮ → Clans, and still **Another home** when it has none.

## 0.9.9b8
> [!NOTE]
> **Test build, not released.**

- **"From you" instead of "from home".** In the people list, everyone else now shows how far they are from you, and no
  longer how far from home as well. Your own entry, and a login with no phone of its own like a wall display, still show
  **from home**.
- **A quiet home is forgotten after 30 days**, not 7. A family whose Home Assistant is off or offline for a week, on
  vacation for example, no longer loses its people's history at the other homes.
- **Fixed: a home two links away was forgotten after 30 minutes.** When a home went quiet, the homes it was linked to stopped
  passing it on, so homes further away dropped it and its history right away. Now every home keeps it, shown as out of reach,
  until the 30 days are up.
- **Limits:** up to 20 homes in a clan and 30 people from one home. Adding a 31st person says so, instead of other homes
  quietly leaving them out. Homes that left no longer count toward the 20.
- **This home's name:** an admin can change the name other homes see for your home, under ⋮ → **Clans** → **This home in
  clans**.

## 0.9.9b7
> [!NOTE]
> **Test build, not released.**

- **How far someone is from you.** In the people list, each person shows the distance and drive time by road from where you
  are, for example **12 mi · 18 min from you**. This works for people from another home in your clans too. It uses the
  public route server, like the drive home does. If your family has its own road server, it uses only that one. In private
  mode without your own road server, it isn't shown. Nothing shows for yourself, or for someone less than 150 m away.

## 0.9.9b6
> [!NOTE]
> **Test build, not released.** Clans version 2: a clan is made of homes, and each home's people are under it.

- **Homes can link to a clan any way they like now**, including a triangle where every home links to every other. Each
  person shows up once. Before, a home could join a clan through only one other home.
- **Each home signs its own list of people.** Another home passes that list on but can't change it, so no home can add,
  move or hide someone from another home. People also see which home someone is from.
- **A home that isn't heard from for 30 minutes shows as out of reach.** Its people stay where they were last seen.
  After 7 days it's removed. A home that leaves the clan tells the others, and it stays gone.
- **Clans from earlier test builds are deleted when you update.** They can't talk to this version. Make the clan again
  and send new invites. A home that hasn't updated gets **The other home has a different version of Clan Radar.**

## 0.9.9b5
> [!NOTE]
> **Test build, not released.**

- **Fixed: a home that joined its clan again lost everyone else in it.** In 0.9.9b4, only the person who joined again came
  back; everyone else from that home in the clan, kids' OKs and open invites were gone. Now the clan stays as it was and
  gets the new link.
- **Fixed: All movement went back to the last 3 hours when you tapped Show this time** (also in 0.9.8.7). The dates you pick
  now stay until you tap it.

## 0.9.9b4
> [!NOTE]
> **Test build, not released.**

- **Fixed: a home whose only link to a clan ended couldn't join it again.** It was told it was already in the clan. Now it can
  join with a new invite. A home that's still linked is refused, as in 0.9.9b3.
- **Fixed: deleting a clan could fail with an unknown error** when the other home sent an update at the same moment. Delete
  works the first time now.

## 0.9.9b3
> [!NOTE]
> **Test build, not released.**

- **Fixed: people copied over and over in a clan of three homes.** When a home that was already in a clan through one home
  also joined it through another, everyone passed around that loop came back as a new copy, and someone who left stayed on
  the map. A home can now join a clan only once: it says **Your home is already in this clan through another home.** Clans
  of any size still work, with each new home joining through one that's already in.
  If your homes already joined twice, remove one of the extra links under ⋮ → Clans → the clan, or delete the clan and make it again.

## 0.9.9b2
> [!NOTE]
> **Test build, not released.** Fixes from the first full test of clans with two homes.

- **Fixed: a login could see everyone's trips when its phone was linked only in Clan Radar.** If the phone couldn't be added to
  the person under Settings → People, their login was treated like a wall display, which sees everything. It now starts with
  its own trips only, like anyone else with a phone. If someone in your family should see everyone's trips and no longer does,
  tap them, then **Permissions**.
- **Trips of people from another home are off until an admin allows them**, also for logins that can already see everyone's
  trips at home. Tap the person, then **Permissions**, and tick **Also trips of people from other homes in their clans**. Where
  people are still shows to everyone in the clan, and admins in the clan see trips as before.
- **Fixed: "0 trips · 0.0 mi" showed when trip history is turned off for your login.** It now only says that it's off.
- **Fixed: an old speed stayed next to "No signal"** in the list and when following someone.
- Right after joining, the clan says **Connecting to the other home…** until its people arrive, and they show up sooner.
- After you make or join a clan, **Show clan** takes you straight to it.
- The map credit at the bottom folds into its ⓘ after a few seconds, so it no longer covers names.

## 0.9.9b1
> [!NOTE]
> **Test build, not released.** For trying clans on one home before they go out to everyone.

- **New: clans.** A clan is a group of people who see each other on the map. Open ⋮ → **Clans** to start one. Nothing
  about clans shows on the map until you have one: then the buttons above the list switch between **My home** and your
  clans. Your home stays as it is, and the permissions you set for each login still count.
- **Someone from another home** with their own Home Assistant joins with an invite link: tap **Invite someone from another
  home**, send the link, and they paste it in their own Clan Radar under **Join with a link**. Each home picks who of
  theirs is in the clan. The two Home Assistants then talk to each other directly, through Nabu Casa or your own web
  address, encrypted with a key only those two have. Nothing goes through anyone else's server.
- People from another home show on the map with their trips and driving report from when they joined. They're shown only
  to the logins in that clan, and never as Home Assistant entities.
- A kid is shared with another home only after an admin taps **Allow**, and kids can't invite another home.
- Leaving, removing someone or removing a home deletes what the other side had of them.

## 0.9.8.20
> [!CAUTION]
> **🛑 Make a Home Assistant backup before you update:** Settings → System → Backups → Back up now. Coming from 0.9.1 or older?
> Follow the [update steps](https://github.com/hurrell87/Clan-Radar/blob/main/docs/updating.md) and don't uninstall first.

### ⚠️ Does someone show as home when they're out? You need to do this

This is for anyone with **more than one tracker** on their Home Assistant person, like two Tiles or an old phone. Home
Assistant uses the tracker it heard from last. If that's one left at home, it says the person is home, and the map
follows Home Assistant. **Updating shows you which tracker it is. You still have to take it off the person yourself:**

1. Update Clan Radar, restart Home Assistant and open the map.
2. While they show as home, look at **Source** under their name in the People list. It now names the tracker, like
   **Source: Tile · House keys**.
3. If that one stays at home, open **Settings → People** in Home Assistant and tap the person.
4. Under **Select the devices that belong to this person**, tap the **X** next to that tracker. Leave the ones they
   really carry.
5. Tap **Save**. The map now goes by the trackers that are left.

**Still want the tracker you took off on the map?** As an admin, open the map, tap **⋮ → Phones → + Add a tag or tracker**,
pick it, give it a name and tap **Add to map**. It gets its own pin and no longer changes where the person is.

More help: [Someone shows as home, but they're out](https://github.com/hurrell87/Clan-Radar/blob/main/docs/troubleshooting.md#someone-shows-as-home-but-theyre-out)

### What changed

- **Fixed: you couldn't see which of someone's trackers put them on the map (#215).** With two Tiles, both just said
  **Source: Tile**. If someone has more than one tracker, Source now adds its name. It's shown for people who came
  onto the map from Home Assistant, not for people you added in Clan Radar yourself.
- Nobody's location is worked out differently, and no trackers are changed for you.
- **Fixed: Find My could show an iPhone's battery as 0%.** When Apple doesn't know the level it sends 0, and Clan Radar took
  that as an empty battery. That could set off low battery alerts, or show **Phone off** when the phone went quiet. Those
  readings are now left out: you see the level from the Home Assistant app if it's on that phone, or no level until the next
  real reading. Thanks to lewisfab (#214).
- Find My is still only a backup, for when someone closes OwnTracks. Don't count on it for tracking.

## 0.9.8.19
> [!CAUTION]
> **🛑 Make a Home Assistant backup before you update:** Settings → System → Backups → Back up now. Coming from 0.9.1 or older?
> Follow the [update steps](https://github.com/hurrell87/Clan-Radar/blob/main/docs/updating.md) and don't uninstall first.

- **Fixed: some logins could see everyone's trips.** If someone was picked as a person in Clan Radar, but had no phone or
  other tracker listed under their person in Home Assistant, their login was treated like a wall display, which sees
  everything. A login like that now sees only its own trips until an admin allows more. To check or change it, tap
  the person on the map and open **Permissions**. Logins that already have saved permissions keep them, also ones from
  before Permissions was added, so give those a look too. Admins still see everyone.
- **New license: AGPL-3.0.** Clan Radar for Home Assistant is still free and open source. Anyone who shares a changed version,
  or runs one as a service, now has to share its source code too. **If you just use Clan Radar, nothing changes for you.**
  Earlier versions stay under the MIT license.

## 0.9.8.18
> [!CAUTION]
> **🛑 Make a Home Assistant backup before you update:** Settings → System → Backups → Back up now. Coming from 0.9.1 or older?
> Follow the [update steps](https://github.com/hurrell87/Clan-Radar/blob/main/docs/updating.md) and don't uninstall first.

- **New: Walks and bike rides on iPhone (optional, off for everyone).** To save battery, an iPhone only sent a point every few
  minutes on a walk or bike ride. An admin can now pick people whose iPhone goes live once they're on their way, with a point
  about every 30 seconds: **⋮ → Settings → Walks and bike rides on iPhone** (#194).
- It uses more battery on the iPhones you pick **while they're out moving**. At home they keep saving battery, and it stops
  a few minutes after they do. It first shows what it does; after **OK**, pick the people it's for.
- The first 3 to 8 minutes can still be missing, because iOS decides when it wakes OwnTracks after someone sets off.
- Only admins can turn it on or off, or change who has it. Android phones don't need it: they already report about every
  2 minutes on the way. [Guide](https://github.com/hurrell87/Clan-Radar/blob/main/docs/walks-and-rides.md)
- **New: More updates at home (optional, off for everyone).** An admin can have Clan Radar ask Android phones lying at home
  for a new location, battery level and charging status every 15 or 30 minutes: **⋮ → Settings → More updates at home**.
  It first shows what it does and that it uses more battery. After **OK**, pick the people it's for.
- Only the phones you pick use more battery, and only while that person is at home. Turn it off or untick someone and their
  phone is no longer asked. No settings on any phone are changed.
- Only admins can turn it on or off, or change who has it. Only people whose phone was added to this home can be picked.
- It needs **OwnTracks on Android**. Apple decides when a parked iPhone may send something, so iPhones can't be picked.
  Android phones can still be late while asleep: set OwnTracks to **Unrestricted** battery use.
  [Guide](https://github.com/hurrell87/Clan-Radar/blob/main/docs/more-updates-at-home.md)
- **Fixed: the battery level and charging status of an Android phone lying still could be hours old.** OwnTracks on Android
  sends them about every 15 minutes, but Clan Radar skipped them because the location hadn't changed. This works for every
  Android phone with OwnTracks, with the new setting on or off, and uses no extra battery.
- **Fixed: a phone taken off its charger at home could still count as charging for hours.** The charging status
  (`charging` on the person's tracker and phone battery sensor) only came from OwnTracks, which stays quiet while a phone
  is parked. It now also uses the Home Assistant app on that phone, and goes with whichever of the two reported last. For
  this the phone needs the **Home Assistant app**, signed in as that person, with its **Battery State** sensor on. It uses
  no extra battery.
- **Fixed: the crash check could ask "Are you OK?" at home.** One wrong GPS speed, even with the phone lying indoors, looked
  like a crash. It now needs a real drive first: the phone must have come from somewhere else in the half minute before
  the stop. Crashes on short drives, and with a phone that reports seldom, still count.
- **Fixed: a speeding speed of 110 km/h turned into 109.** It was saved in whole miles per hour. It's now kept exactly as you
  type it, in km/h or mph. If yours shows one less than you picked, type it once more in **⋮ → Settings → Speeding starts at**.
- **New: the Phones list says when a phone has gone quiet**, like **No report for 4 hr**. Android phones with OwnTracks check
  in about every 15 minutes, so they get the note after 3 hours. An iPhone can be quiet all night while it's parked, so
  iPhones, Find My, Google Maps and the Home Assistant app get it after 12 hours. Nobody gets a notification, and the map
  stays as it was.
- **New: No battery data** in the Phones list, when a phone reports for 3 hours without its battery level. On Android, setting
  OwnTracks to **Unrestricted** battery use usually helps both. **⋮ → Troubleshooting** shows the steps.
- **New: a tracker goes by its real name**, like **Source: Life360**, instead of "Other tracker".
- Someone can be on the map before you add them, because another app already locates their Home Assistant person. The People
  list now shows that source too, and tapping them says why they're there.
- **Fixed: the alert for "Hasn't arrived at a place by a certain time" showed the wrong help text.** It said weeks they're
  somewhere else are skipped, but that's only true for "Hasn't left". It now says what it does: it alerts if they're not at
  that place at that time, even if they weren't going that day. Pick only the days you expect them there. The alert itself
  works as before.

## 0.9.8.14
> [!CAUTION]
> **🛑 Make a Home Assistant backup before you update:** Settings → System → Backups → Back up now. Coming from 0.9.1 or older?
> Follow the [update steps](https://github.com/hurrell87/Clan-Radar/blob/main/docs/updating.md) and don't uninstall first.

- **Fixed: coming home could mark someone as left for a moment.** When their phone also has the Home Assistant app, the
  app saw them arrive, then OwnTracks sent the last minutes of the drive a little late and put them just outside Home
  again, so arrive and leave alerts could fire. Late readings no longer undo where the newer one put them.
- **Fixed: one broken location from a phone could stop Clan Radar from starting (#190).** A position that isn't a real
  place on Earth is now refused, and one saved by an older version is cleared at the next start.
- **Fixed: playing a trip started hours before it (#191).** After a quiet night, ▶ began at the evening's last reading
  and the drive itself went by in a blink. It now starts when they left.

## 0.9.8.13
> [!CAUTION]
> **🛑 Make a Home Assistant backup before you update:** Settings → System → Backups → Back up now. Coming from 0.9.1 or older?
> Follow the [update steps](https://github.com/hurrell87/Clan-Radar/blob/main/docs/updating.md) and don't uninstall first.

- **Fixed: tapping someone's live trip showed all their trips.** With **Show all movement** on, tapping the trip marked
  **Live** drew everything from the last 24 hours, 3 days or 7 days. Now it shows only the drive they're on, the same way
  an older trip does. Thanks to Dylan for finding it.
- Dotted lines (stretches filled in after no signal) from older drives no longer show with a live trip.
- When the drive ends while you're watching it, it stays on the map until you close it.
- To see all movement, tap the person, tap **Show all movement**, pick a time and tap **Show this time**.

## 0.9.8.12
> [!CAUTION]
> **🛑 Make a Home Assistant backup before you update:** Settings → System → Backups → Back up now. Coming from 0.9.1 or older?
> Follow the [update steps](https://github.com/hurrell87/Clan-Radar/blob/main/docs/updating.md) and don't uninstall first.

- **Clearer steps for tags and trackers.** Clan Radar shows trackers Home Assistant already has; it doesn't connect to
  tags itself. **+ Add a tag or tracker** now says so: first add the tracker to Home Assistant with its own integration
  (**Settings → Devices & services → Add integration**, for example Tile or your car's brand), then pick it in Clan Radar.
  AirTags can't be added, because Apple doesn't share their locations outside its own apps. The README explains it too,
  and these texts are now in every language.

## 0.9.8.11
> [!CAUTION]
> **🛑 Make a Home Assistant backup before you update:** Settings → System → Backups → Back up now. Coming from 0.9.1 or older?
> Follow the [update steps](https://github.com/hurrell87/Clan-Radar/blob/main/docs/updating.md) and don't uninstall first.

- **Fixed: someone at a house could show the address of the house next door.** Clan Radar picked whichever official
  address point was closest. Those points are often out by the street, so the one for the house next door can be closer
  to someone sitting in their own house. Now Clan Radar looks at the outlines of the buildings around them, sees which
  house they're in, and shows that house's address. You don't need to save the place, and phones don't use any more
  battery: it works from the same readings as before.
- The building outlines come from the same free map service as the addresses and are kept on your Home Assistant, so
  only the neighbourhood is asked for, never a spot or a person. Places already looked up are downloaded again once,
  the first time someone is there after the update. With **Private mode** on, nothing new is downloaded, so places you
  already had keep their old addresses. Out in a yard or a field away from any building, it works as before.
- Addresses saved on your phone or computer by the old way are forgotten, so the map looks them up again.

## 0.9.8.10
> [!CAUTION]
> **🛑 Make a Home Assistant backup before you update:** Settings → System → Backups → Back up now. Coming from 0.9.1 or older?
> Follow the [update steps](https://github.com/hurrell87/Clan-Radar/blob/main/docs/updating.md) and don't uninstall first.

- **The name you typed in Clan Radar is the one everyone sees.** The map and check-ins used to show the name of the
  Home Assistant person someone is linked to, so someone linked to the admin's person showed up under the server's name.
  Now the map, check-ins and OwnTracks all use the name in Clan Radar. If someone's name changed after updating, open
  **Phones**, tap their name and tap **Rename**. Renaming also renames their phone's device in Home Assistant, unless you
  gave it a name of your own there. Thanks to Steve Hess.
- **The map centers everyone again by itself.** Moving or zooming the map by hand stops it from following people, so
  coming back to it later could show home near the edge (with the list open, at the bottom). Now, once the map has been
  left alone for a minute, it centers everyone again. The target button under Satellite/3D still does it right away.

## 0.9.8.9
> [!CAUTION]
> **🛑 Make a Home Assistant backup before you update:** Settings → System → Backups → Back up now. Coming from 0.9.1 or older?
> Follow the [update steps](https://github.com/hurrell87/Clan-Radar/blob/main/docs/updating.md) and don't uninstall first.

- **Fixed: checking in while parked could name the place next door.** When a parked phone wakes up, its first reading can be
  rough. The Check in box, a check-in from an automation and corrected addresses now go by where the map shows the person,
  not that rough reading. Thanks to Neil (neilbrencode).
- **Hide the Check in button on a card.** Handy for a wall display: in the card editor tick **Hide Check in button**, or set
  `hide_check_in: true` in the card's code. It only hides the button on that card. Who can check in and who gets told don't
  change. Thanks to Xento.
- **Phones says when a Home Assistant person was deleted.** Clan Radar keeps its own list of people, so deleting someone
  in Home Assistant doesn't take them off the map. Their row in **Phones** now says so: tap **Remove** there to take them
  off. The [adding family guide](https://github.com/hurrell87/Clan-Radar/blob/main/docs/adding-family.md) explains how the
  two lists fit together, and why a second entry shows as a friend in OwnTracks.

## 0.9.8.8
> [!CAUTION]
> **🛑 Make a Home Assistant backup before you update:** Settings → System → Backups → Back up now. Coming from 0.9.1 or older?
> Follow the [update steps](https://github.com/hurrell87/Clan-Radar/blob/main/docs/updating.md) and don't uninstall first.

- **How far someone is from you.** In the people list, each person now shows the distance and drive time by road from where
  you are, for example **12 mi · 18 min from you**, in place of how far they are from home. Your own entry, and a login with
  no phone of its own like a wall display, still show **from home**. It uses the public route server, like the drive home
  does. If your family has its own road server, it uses only that one. In private mode without your own road server, it
  isn't shown. Nothing shows for someone less than 150 m away. Thanks to Jster42.

## 0.9.8.7
> [!CAUTION]
> **🛑 Make a Home Assistant backup before you update:** Settings → System → Backups → Back up now. Coming from 0.9.1 or older?
> Follow the [update steps](https://github.com/hurrell87/Clan-Radar/blob/main/docs/updating.md) and don't uninstall first.

- **Fixed: All movement went back to the last 3 hours when you tapped Show this time.** The From and To dates you picked were
  replaced every few seconds as locations came in, so the map showed the last 3 hours instead. The dates you pick now stay
  until you tap **Show this time**, go back, or open someone else.

## 0.9.8.6
> [!CAUTION]
> **🛑 Make a Home Assistant backup before you update:** Settings → System → Backups → Back up now. Coming from 0.9.1 or older?
> Follow the [update steps](https://github.com/hurrell87/Clan-Radar/blob/main/docs/updating.md) and don't uninstall first.

- **Fixed: someone parked at a restaurant or a store showed "Driving (stopped)" for up to 15 minutes.** Clan Radar waited that
  long so a stop in heavy traffic wouldn't end a drive. Now 5 minutes without the car moving more than 25 m means parked: they
  show **Stopped**, and their trip ends where they pulled in. A queue that creeps forward still counts as driving. A jam frozen
  solid for over 5 minutes shows Stopped until it moves again.
- **Fixed: a phone lying still could flicker to "Walking".** A phone at rest sometimes reports a speed of 1-2 mph; someone now
  only shows Walking once they've really moved away from where they were. Their phone also goes back to battery saver sooner
  after parking.

## 0.9.8.5
> [!CAUTION]
> **🛑 Make a Home Assistant backup before you update:** Settings → System → Backups → Back up now. Coming from 0.9.1 or older?
> Follow the [update steps](https://github.com/hurrell87/Clan-Radar/blob/main/docs/updating.md) and don't uninstall first.

- **Fixed: after a restart, someone at home could still show at a neighbour's house.** 0.9.8.4 keeps a parked pin on the
  house, but after Home Assistant restarted it only remembered the last 15 minutes of readings, so someone who had been home
  for hours went back to their phone's last rough guess. It now remembers their sure readings from the whole stay, also ones a
  phone sends late after being without signal. Their pin goes back to the house as soon as Home Assistant has started.

## 0.9.8.4
> [!CAUTION]
> **🛑 Make a Home Assistant backup before you update:** Settings → System → Backups → Back up now. Coming from 0.9.1 or older?
> Follow the [update steps](https://github.com/hurrell87/Clan-Radar/blob/main/docs/updating.md) and don't uninstall first.

- **Fixed: someone at home could show at a neighbour's house.** When a parked phone wakes up, it often sends a rough guess
  of where it is first, and the pin jumped to it. While someone is staying somewhere, their pin now stays where their phone's
  sure readings agree they are, so a rough reading nearby no longer moves it. It still moves when they really go somewhere,
  and Home Assistant's own "home" or "away" goes by the same spot.
- **Fixed: Any place alerts for several people could miss an iPhone** when someone had a very long name. Alerts you already
  saved are updated by themselves the next time their owner opens the map. Fixed by @neilbrencode. (#142, #152)
- **Fixed: an alert saved while the alert list was still loading** showed its old settings until you reloaded the page.
  Fixed by @neilbrencode. (#142, #152)

## 0.9.8.3
> [!CAUTION]
> **🛑 Make a Home Assistant backup before you update:** Settings → System → Backups → Back up now. Coming from 0.9.1 or older?
> Follow the [update steps](https://github.com/hurrell87/Clan-Radar/blob/main/docs/updating.md) and don't uninstall first.

- **Fixed: Turn off in the Christmas greeting** sat right against the text since 0.9.8.1. It's back at the right edge. Found and
  fixed by @neilbrencode. (#149, #150)

## 0.9.8.2
> [!CAUTION]
> **🛑 Make a Home Assistant backup before you update:** Settings → System → Backups → Back up now. Coming from 0.9.1 or older?
> Follow the [update steps](https://github.com/hurrell87/Clan-Radar/blob/main/docs/updating.md) and don't uninstall first.

A small safety fix. Nothing changes on your phones or your map.

- **Fixed: crash alerts for someone with a very long name** (about 50 letters or more) might not have reached an iPhone. Apple
  refuses a notification when a hidden label on it is too long, and ours was made from the person's name. It's now always short
  enough. The same goes for the Find My notices. Found thanks to a report by @neilbrencode. (#142)

## 0.9.8.1
> [!CAUTION]
> **🛑 Make a Home Assistant backup before you update:** Settings → System → Backups → Back up now. Coming from 0.9.1 or older?
> Follow the [update steps](https://github.com/hurrell87/Clan-Radar/blob/main/docs/updating.md) and don't uninstall first.

- **New: New Year's on the map.** On December 31 and January 1, everyone wears a headband with the new year bouncing on
  springs. The year changes by itself.
- **New: Valentine's Day.** On February 14 there's a heart above everyone, and whoever is driving turns into Cupid's arrow.
- Both come back every year. Don't want them? Turn off **Holiday decorations** in **⋮ → Settings**, the same switch as Christmas.
- **Fixed: an error in the log at every start.** The first setup screen had the wrong text in every language except English.
  Thanks to @GAFrank for finding the exact cause. (#145)
- **The setup and Configure screens are now translated** into all 14 languages. Most of them were still in English. If something
  reads oddly in your language, please tell us.

## 0.9.8
> [!CAUTION]
> **🛑 Make a Home Assistant backup before you update:** Settings → System → Backups → Back up now. Coming from 0.9.1 or older?
> Follow the [update steps](https://github.com/hurrell87/Clan-Radar/blob/main/docs/updating.md) and don't uninstall first.

- **Fixed: icons missing all over Home Assistant.** From 0.9.2 on, Clan Radar could make Home Assistant lose its default
  icons everywhere: battery sensors, area cards and more. They come back after this update. Thanks to @skurv, @GAFrank and
  @SkinnyT81 for the reports. (#138, #143)
- **New: check-ins.** Tap **Check in** to tell the family where you are: "Sam checked in at Grandma's". It's off until
  someone turns on **Get check-ins** in **⋮ → Settings**, and you can only check yourself in. Made by @neilbrencode.
  [How it works](https://github.com/hurrell87/Clan-Radar/blob/main/docs/check-ins.md) (#90, #141)
- **New: alerts for Any place.** One alert for every saved place, also ones you add later: "Sam left Grandma's and arrived at
  School". Pick **Any place** at the top of **Place**. The alerts you already have don't change. Idea by @neilbrencode. (#142)
- **Mark as kid now works for everyone.** It's on each person's page, also without a login, and it can undo the Kid box ticked
  when someone was added. (#140)
- **Other logins** now says why someone who is on the map is listed there, and can connect their login to them. (#140)
- **Admins can send alerts to other people.** Under **Send to**, tick anyone's phone that has the Home Assistant app. Nobody gets
  an alert until an admin picks their phone. (#140)
- **Fixed:** after changing an alert, the list and **Edit** showed the old one until you reloaded the page.

## 0.9.7
> [!CAUTION]
> **🛑 Make a Home Assistant backup before you update:** Settings → System → Backups → Back up now. Coming from 0.9.1 or older?
> Follow the [update steps](https://github.com/hurrell87/Clan-Radar/blob/main/docs/updating.md) and don't uninstall first.

- **New: full map on a computer.** Tap **Full map** on the map to put the list away, and **Show list** to bring it back. To always
  open that way, turn on **⋮ → Settings → Open with the full map**. It's just for you, and phones stay as they are.
- **"Unknown command" when adding a person or phone?** Your browser is still showing the old Family Locator page. Refresh it with
  Ctrl + Shift + R, or close the Home Assistant app and open it again. The old page now tells you this itself.

**Also new since 0.9.5** (tested in the 0.9.6 pre-release)
- **Fixed: iPhones that fell minutes behind stayed behind.** Once a phone was more than 5 minutes late, Clan Radar stopped
  sending it new settings, so it kept recording more than it could send. It now records less until it has caught up, then goes
  back to normal live tracking by itself. Thanks to @FarmerJack69 for the detailed reports. (#123)
- **Settings changed by an update now reach every phone** the next time it checks in. Before, a phone only got them when it
  switched between live and battery-saving. Nothing to do on the phones.
- **No more "Object type is not allowed" in the OwnTracks log on iPhone.** It was harmless: OwnTracks writes it when there's
  nothing new to tell the phone.

## 0.9.6
> [!CAUTION]
> **🛑 Make a Home Assistant backup before you update:** Settings → System → Backups → Back up now. Coming from 0.9.1 or older?
> Follow the [update steps](https://github.com/hurrell87/Clan-Radar/blob/main/docs/updating.md) and don't uninstall first.

- **Fixed: iPhones that fell minutes behind stayed behind.** Once a phone was more than 5 minutes late, Clan Radar stopped
  sending it new settings, so it kept recording more than it could send. It now records less until it has caught up, then goes
  back to normal live tracking by itself. Thanks to @FarmerJack69 for the detailed reports. (#123)
- **Settings changed by an update now reach every phone** the next time it checks in. Before, a phone only got them when it
  switched between live and battery-saving. Nothing to do on the phones.
- **No more "Object type is not allowed" in the OwnTracks log on iPhone.** It was harmless: OwnTracks writes it when there's
  nothing new to tell the phone.

## 0.9.5
> [!CAUTION]
> **🛑 Make a Home Assistant backup before you update:** Settings → System → Backups → Back up now. Coming from 0.9.1 or older?
> Follow the [update steps](https://github.com/hurrell87/Clan-Radar/blob/main/docs/updating.md) and don't uninstall first.

- **Fixed: the map could stay basic after an update.** If you opened it while Home Assistant was still starting, there was no
  satellite or 3D, no holiday decorations, and everyone's trips were drawn over each other. The full map now loads by itself as
  soon as it can, and until then you only see where everyone is.
- **Fixed: the map opens on everyone and keeps everyone in view**, in 3D too. If the server for 3D buildings is down, people
  still show.
- **Fixed: tapping someone zooms in and follows them**, on the Clan Radar page in the sidebar too. It drew all their trips there.
- **A trip is only on the map when you tap one** in someone's list.
- **Coloring trips by speed is now off** unless you turn it on: **⋮ → Settings → Colour routes by speed**.

## 0.9.4
> [!CAUTION]
> # 🛑 STOP: MAKE A BACKUP FIRST
> **Don't update, uninstall or delete anything until you have a fresh Home Assistant backup.**
> Go to **Settings → System → Backups → Back up now** and wait until it's finished. It's the only sure way back.

**What's new in 0.9.4**
- **Uninstalled the old version first, and now the map is empty?** Clan Radar finds the family you had and offers to bring
  them back: while you add it, or under **Settings → Repairs** if you already did.
- **Backup check:** before your family is moved, you tick that you've made a backup. Nothing is touched until then.

**Already on 0.9.2 or 0.9.3 and your family is on the map?** Back up, update and restart. That's all.

### Coming from 0.9.1 or older

The new version uses a new folder name. Home Assistant 2026.11 and newer (Marketplace) won't update across that. It says
*"changed its domain from family_locator to clan_radar, uninstall it and install it again"*. **Don't uninstall yet.** Pick one:

#### Way 1: keep everything (recommended)
1. **Make a backup** (see above).
2. With File editor, Studio Code Server or Samba, make a folder called `old_clan_radar` in `/config`. Move the
   `family_locator` folder that's **inside `custom_components`** into it. **Leave `/config/family_locator` alone: that's your location history.**
3. Restart Home Assistant. Clan Radar shows an error for now. That's expected.
4. Go to **Settings → Marketplace → Clan Radar → ⋮ → Refresh information**, then **Install**. Restart again.
5. Go to **Settings → Devices & services → Add integration → Clan Radar**. On **Bring your family over**, tick the backup
   box and tap **Submit**.

#### Way 2: if you can't move folders
1. **Make a backup** (see above).
2. In the Marketplace, open **Clan Radar → ⋮ → Uninstall** and choose **Delete and uninstall**.
3. **Before restarting**, choose **⋮ → Refresh information**, check that the version is **0.9.4 or newer**, and tap **Install**.
   Then restart.
4. Go to **Settings → Devices & services → Add integration → Clan Radar**. Choose **Bring my family back**, tick the backup box
   and tap **Submit**.
5. Choose the same way to connect as before: **Use my own remote access** for Nabu Casa, Cloudflare or Tailscale, or
   **Connect an existing household** for clanradar.net.

People, phone links, location history, Find My sign-ins and map alerts come back. Your choices under **Configure** (like private
mode) and any entities you renamed don't, so check those afterwards.

#### Home Assistant 2026.10 and older (HACS)
Make a backup, update in HACS and restart. Then do step 5 of Way 1.

**With each of these, nobody has to set up their phone again.** Until your family is over, the map shows nobody and phones aren't
tracked. Can't find Clan Radar in the Marketplace? Use **Add from link** and enter `hurrell87/clan-radar`.

## 0.9.3
- **Fixed: "Bring your family over" stopped partway on Home Assistant 2026.12** and left the family offline. It now goes all
  the way through. Thanks to @Jster42 for finding it and fixing it (#132, #133).

**Coming from 0.9.1 or older? Do this once after updating:**
1. Make a Home Assistant backup.
2. Update Clan Radar and restart Home Assistant.
3. Go to **Settings → Devices & services → Add integration**, search for **Clan Radar** and pick it. If you see it twice and
   one says it's already set up, pick the other one.
4. On **Bring your family over**, tap **Submit**. You may get an arrival alert for everyone right then. That's normal.
5. If there's still a `family_locator` folder in `custom_components`, delete it and restart Home Assistant.
6. Open the map. If a screen still shows the old one, close the app completely and open it again.

Until you do this, the map shows nobody and phones aren't tracked. Nobody has to set up their phone again. Everything that
changed with the new name is in the 0.9.2 notes.

**Did 0.9.2 stop with "Failed to set up"?** The easiest way back is to restore the backup you made before 0.9.2, then follow the
steps above. No backup? Update and restart, then:
- In **Settings → People**, open each person and pick their `clan_radar_` tracker instead of the old `family_locator_` one.
- In **Settings → Automations & scenes**, delete the map alerts that say **Unavailable**. The working copies stay.

## 0.9.2
**Clan Radar now uses its own name inside Home Assistant too.** Entities, actions and files still had the old name.
Everything now starts with `clan_radar`.

**After updating, bring your family over once (it takes a minute):**
1. Make a Home Assistant backup.
2. Update Clan Radar in HACS and restart Home Assistant.
3. Go to **Settings → Devices & services → Add integration**, search for **Clan Radar** and pick it.
4. On **Bring your family over**, tap **Submit**.
5. Open the map. **Coming from 0.9.1, phones, tablets and wall displays refresh themselves.** Coming from an older version,
   or if a screen still shows the old map, do this once on it: in the phone app go to **Settings → Companion app →
   Troubleshooting** (**Debugging** on iPhone) **→ Reset frontend cache**, then close the app completely and open it
   again. In a browser, press Ctrl+F5 (Cmd+Shift+R on a Mac).

Everything comes along: people and their phone links, location history, Find My sign-ins, the clanradar.net connection,
places, settings, permissions, and the alerts made on the map. Nobody has to set up their phone again. **Until you do
this, the map shows nobody and phones aren't tracked.**
- **Entity names now start with `clan_radar_`**, for example `device_tracker.clan_radar_sam`, and keep their history. Alerts
  made on the map are updated for you. Automations, scripts or dashboards you built yourself need the new names, and once
  your family is over, Home Assistant shows a notice listing the renamed trackers so you know what to change.
- **Actions now start with `clan_radar.`**, for example `clan_radar.watch`.
- Your old family file stays in `.storage` as a safety copy.
- If the old `family_locator` folder is still in `custom_components` afterwards, delete it and restart.

## 0.9.1
- **Fixed:** after an update, phones, tablets and wall displays could keep showing the old map, with old addresses. Home
  Assistant shows the copy saved on the device first. Clan Radar now notices and refreshes the page by itself, once per update.
- **This one time you still do it by hand:** in the phone app go to **Settings → Companion app → Troubleshooting**
  (**Debugging** on iPhone) **→ Reset frontend cache**, then close the app completely and open it again.

## 0.9.0
- **Wrong house number? Fix it for good.** As an admin, tap the person, then **Wrong address?**, and type the right one.
  Anyone who stops there shows it from then on, in trips too. At a saved place it opens that place's own address.
- **The right house number, anywhere in the world.** Addresses now come from official government lists in 41 countries, with
  OpenStreetMap for everywhere else. If a house isn't on the map you see the street, not a guessed number.
- **More private.** Your Home Assistant downloads a small neighbourhood map once and finds the house itself. Until now every
  spot was sent to OpenStreetMap to get an address. ([How it works](docs/addresses.md))
- **Better at finding the right house.** While someone is parked, the address is looked up from the middle of all their
  phone's readings there, not just the last one, which can be a house or two off.
- **Fixed:** after Home Assistant restarted, the map could show a looked-up address instead of the one you saved for a
  place, until Home Assistant had finished starting. Saved addresses now show right away.
- **Did a place's address disappear in version 0.8.9 or older?** Those versions lost it on every restart. Type it in once
  more and it stays.

## 0.8.21
- **Pick each person's color.** As an admin, tap someone and choose **Color**. Their pin, trail and trips change on every
  screen in the family. Thanks to @lewisfab (#80).
- **People glide on the map** to their new position instead of jumping, in the overview and while you follow someone.
  Phones set to reduce motion still jump. Thanks to @Xento (#98).
- **Wall tablets and shared dashboards can hide update reminders:** set `hide_update_notification: true` on the card.
  Thanks to @Xento (#99).
- **Fixed:** in other languages, some texts still said Family Locator and a few had gone back to English, like the crash alert.
- Nothing changes until you choose it, apart from the smoother movement.

## 0.8.20
- **Fixed:** iPhones could fall several minutes behind on the map while driving, then catch up after parking. Clan Radar asked
  for points faster than OwnTracks on iPhone can send them, so they queued up on the phone. It now asks for one every
  2 seconds, the same as Android. Thanks to @FarmerJack69 for the careful report (#123).
- **Fixed:** a phone that's behind but still sending no longer shows "No signal", and a late point from a red light no longer
  ends live tracking in the middle of a drive.
- **Nothing to do on the phones.** Each iPhone picks this up the next time it switches to live tracking, usually on the next drive.

## 0.8.19
- **Fixed:** the weekly driving distance sensor now shows kilometres when Home Assistant uses them. It was always in miles.
  It's now called **Distance driven this week**, and its entity id stays `sensor.family_locator_<name>_miles_this_week`, so
  dashboards and automations still find it. Thanks to @woody4165 (#124).
- **Using kilometres and have an automation with a number for this sensor?** That number was in miles, so change it to
  kilometres. Homes that use miles have nothing to change.

## 0.8.18
- **Everyone can set their own Home**, and **travel mode** borrows another saved place as Home for up to 14 days. Tap yourself on the map to set it.
- **Server outage notices.** If your own road or address server stops answering, admins get a push and a note at the top of the map. Nothing is sent to the public services instead.
- **Optional hosted connection.** Phones can reach your Home Assistant through clanradar.net, as an alternative to Nabu Casa, Cloudflare or Tailscale. It's opt-in, web sharing is off by default, and it still uses the free OwnTracks app.
- **Speed-coloured trip routes.** See recorded driving speed in colour; tap a route for its speed and time.
- **Private mode**, plus support for your own Photon address server, Valhalla road server, and OwnTracks Recorder import.
- **Fixed:** the map could come up blank on a fresh page open.
- **Fixed:** trips could fail at random on large replies from your own road server (#119).
- **Fixed:** a malformed frame from the hosted connection could stop phones from reaching home.
- Restored the project README.

## 0.8.6
- **Less scrolling.** Alerts and Saved places are now one line each under the People list, like Phones. Tap one to
  open it. Family Locator remembers what you leave open.
- **No more "Home" after leaving.** If someone had both OwnTracks and the Home Assistant app on their person, and
  OwnTracks missed a trip or sent it late, Home Assistant could keep them at home although the app had already
  reported them away. The newer position now wins. Thanks to @lewisfab for finding this and how to fix it (#85, #86).
- Nothing to change after updating: your alerts, places, automations and entities stay as they are. Only while the
  Home Assistant app has someone's newer position does their Family Locator tracker wait, with its details standing
  still. Their status sensor (`sensor.family_locator_<name>_status`) stays up to date the whole time.

## 0.8.5
- **The Home Assistant app as OwnTracks' backup.** If someone also has the Home Assistant app on their phone, it can
  fill in when OwnTracks goes quiet, so you don't lose them. OwnTracks stays the main source. After 15 minutes of
  silence the app's location shows on the map, and once it shows them on the move (or OwnTracks doesn't answer),
  Family Locator switches the app's GPS on: high accuracy mode on Android, and a fresh location every 5 minutes on
  both. When OwnTracks is back, everything goes back to normal.
- Turn it on in **⋮ → Phones → the person → Change source → Backup when OwnTracks goes quiet**. Phones shows
  "Backup: Home Assistant app", or "filling in" while it's working.
- See [docs/app-backup.md](docs/app-backup.md) for the phone settings the app needs on iPhone and Android.
- **Turn all movement on and off from the person's page.** Tap **Show all movement** to see every saved point, and
  **Trips only** to go back, without opening Settings. Thanks to @richsimpson for the idea (#74).
- **Use your own address lookup server.** If you run your own Nominatim (or anything that answers like it), street
  names and place searches can go through it instead of the public one. See
  [docs/address-server.md](docs/address-server.md). Thanks to @Shuengr for the idea (#78).
- **Dropdowns in Settings stay open** while you choose, instead of closing by themselves. Thanks to @lewisfab (#79).
- **Alerts say what went wrong** when they can't be saved or deleted, instead of "[object Object]". Thanks to
  @neilbrencode (#83, #84).

## 0.8.4
- **"Location off" works for iPhones.** When OwnTracks on an iPhone reported that location was turned off, Family
  Locator didn't understand it and never showed **Location off**. Now it does, and it clears by itself as soon as a
  new position comes in.
- OwnTracks doesn't send this report by itself, so a phone with location turned off can still show **No signal** or
  its last place instead.

## 0.8.3
- **The holiday note shows up.** The one-time note explaining the holiday decorations could miss its moment when
  the map opened, or end up hidden inside a dashboard you swipe between pages. It now opens on top of the whole
  screen once the map is ready. Tap **OK** and it doesn't come back.
- If your map still looks like before the update, see "The map didn't change after an update" in
  [docs/troubleshooting.md](docs/troubleshooting.md).

## 0.8.2
- **🎄 Holiday decorations.** Every year from December 1 to December 26, the map dresses up for the holidays:
  Christmas lights twinkle around the map, everyone wears a Santa hat, and whoever is driving turns into Santa's
  sleigh, with their name still under it. A Happy Holidays greeting sits above the People list. On December 27
  everything goes back to normal by itself, with no update needed, and it comes back next December.
- Don't want it? Tap **Turn off** in the greeting, or turn off **Holiday decorations** in Settings (⋮ → Settings).
  Like other settings, it's just for you and follows your login to every device.
- After this update, everyone sees a short note explaining it once. Tap **OK** and it doesn't come back.
- Phones set to reduce motion get still lights, without the twinkle.

## 0.8.1
- **Find My stays signed in.** Apple now ends a Find My sign-in that has no password behind it within hours, so
  iPhones on Find My needed a new link every day. The Find My link now has a **Keep me signed in** box. With it
  ticked, the person's Apple password is saved on your Home Assistant, encrypted, and used only to sign back in by
  itself, the way Home Assistant's own iCloud integration does. A new 6-digit code is only needed about every two
  months. It's off unless they tick it; without it, the password is still used once and thrown away.
- **Phones** shows "stays signed in" for Find My, or a **Reconnect Find My** button if it was set up without it.
- A kept password that Apple rejects (they changed it) is deleted right away, **Stop Find My** deletes it, and an
  unfinished sign-in leaves nothing behind. See [docs/find-my.md](docs/find-my.md) and SECURITY.md.

## 0.8.0
- **Trip playback (#64).** Pick a trip, or a drive in a driving report, and press play: a dot moves along the route
  with the time and the speed at that moment. Drag the slider to jump around, and tap **30×** to switch between
  10×, 30×, 60× and 120×.
- **Edit saved places and alerts (#71).** Places have an **Edit** button: change the name, move it or change its
  size. Home's spot and size stay in Home Assistant's settings, but you can still set its address. Alerts have an
  **Edit** button for the person who made them; other parents who chose **Get these too** keep getting them.
- **A saved place's own address (#65).** Give a place the address you want to see. While someone is there, the
  People list shows it instead of the street address looked up from the map, which can be off by a house or two.
  Leave it empty to go back to the looked-up one.
- **iPhone setup:** the setup page and Help now say what to do when OwnTracks 26.2.3 or newer says "not allowed"
  again after an update.

## 0.7.10
- **New versions show up on the map.** When a Family Locator update is out, admins see a banner at the top of the
  People list: the new version, the one you have, **What's new** (the release notes) and **Update**, which opens Home
  Assistant's update window with the Install button. **Later** hides it until the next version. People who can't
  install updates (not admins) don't see it.
- **Get an email for every release:** the README explains GitHub's **Watch → Custom → Releases**.

## 0.7.9
- **No more false hard braking.** When the phone briefly doesn't know its speed (OwnTracks sends -1), the driving
  report counted it as 0 mph, so a drive at 30 mph could show a hard brake that never happened. Unknown speed is now
  treated as missing, in the driving report and on the map.
- **Speeding has to last.** Two one-second bursts over the speeding speed with slightly slower driving between them
  counted as one 30-second speeding event. Now only time actually over the speed counts toward the 10 seconds; a
  short dip still keeps one stretch as one event.
- **Long history isn't cut short.** A time range with more than 20,000 points showed only the oldest 20,000, so the
  newest trips could be missing. History now comes in pages, and the From / To picker and driving report drives ask
  for exactly their time range.
- **README:** install from Home Assistant's Marketplace on 2026.11 and newer (HACS steps kept for older versions),
  and a clearer list of what leaves your home (map tiles, street names, road matching, notifications).
- Thanks @curfew3749 for the careful review (#68).

## 0.7.8
- **Your own public address wins over Home Assistant Cloud.** With a Nabu Casa subscription, setup links always
  went through Nabu Casa, even when you'd set your own address under Family Locator → Configure. Now your address
  is used when it's set; Nabu Casa only when it isn't. Phones already set up keep working; tap **New phone** to move
  one to your own address. (#59, thanks @daschmidt1994)
- **Alerts for several people can include people without a Home Assistant login** (phone-only family members).
  Before, only people with a Home Assistant person could be picked in **+ New alert**. (#60, thanks @richsimpson)
- **The overview map keeps everyone in view.** It smoothly zooms and pans as people move apart or closer, and
  pauses when you move the map yourself until you tap re-center. Turn it off with `auto_zoom: false`. (#62,
  thanks @Xento)
- **Compact layout:** `hide_header: true` hides the title and back button and puts 24h / 3d / 7d beside People.
  (#61, thanks @Xento)
- **Notifications open the map.** Tapping a crash alert, a Find My "sign in again" notice or "OwnTracks stopped"
  opens the Family Locator page you use (it used to open a page that doesn't exist on most installs). The Find My
  notice is sent once per problem instead of repeating, and Find My and OwnTracks notices have their own Android
  channel, **Family Locator notices**, which can be silenced without silencing crash alarms or alerts. (#66, thanks
  @lewisfab)

## 0.7.7
- **Stop-and-go traffic stays "Driving".** In a traffic jam the status, the pins and the live view kept switching
  between Driving, Walking and Stopped, because creeping forward looks like walking speed. Now, once someone is
  driving, Family Locator watches for what a jam has and a walk doesn't: the queue moving at car speed every few
  minutes, and staying on the road the car was on. They stay **Driving** (or **Driving (stopped)**) until they
  walk away from the road after parking, walk at a steady pace for 4 minutes with nothing faster, arrive at a saved
  place, or don't move on for 15 minutes. Walks after parking are still walks, and "Show all movement" colours
  them the same way.
- Live tracking stays on while sitting in traffic, so the phone doesn't drop to battery saver (or show No signal)
  in a long queue, and catches the drive again as soon as it moves.
- Checked on about a day of real driving: status changes inside drives went from 90 to 3, with walks outside drives
  still counted as walks.
- The Validate (Hassfest) check passes again (the setup example address is now a placeholder).

## 0.7.6
- **Setup works with a Cloudflare Tunnel or reverse proxy.** If Home Assistant didn't know its public address (its
  **Internet** URL was never filled in, which a working Cloudflare Tunnel doesn't need), setup stopped with "needs to
  be reachable from outside your home". Now it asks for the address instead (like `https://ha.example.com`), checks
  it's https and not an IP or `.local` name, and uses it for every setup and Find My link. It can be changed later
  under Family Locator → **Configure**. The remote access guide also explains the Cloudflare Access bypass for
  `/api/webhook/*`. (#43, thanks @mammothguns, @StevieMac70, and @richsimpson for the tips)
- **iPhones can get alerts.** Making an alert said there was no phone when the Home Assistant app's tracker wasn't on
  the person (common when Family Locator's tracker is used instead). Phones are now also found from the Home Assistant
  app signed in with that login. The quiet-phone recheck uses this too. (#44, thanks @Pocketsizedhulk)
- **Other trackers show their real speed.** With a tracker other than Family Locator or the Home Assistant app
  (Traccar, GPS Logger, a car...), the live view showed 0 and Stopped while driving. Speed is now worked out from
  the last two positions when the tracker's own speed can't be trusted. (#47, thanks @whistleon)
- **Driving reports use your units:** km and km/h for metric users, like the rest of the card. (#47)
- A SECURITY.md explains how to report a security or privacy problem privately. (#48, thanks @sloncek)

## 0.7.5
- **Alerts for several people work on a test run.** The message named whoever arrived or left with a template that
  read `trigger.to_state`, which a manual test run (Run actions in the automation) doesn't have, so it failed with
  `'dict object' has no attribute 'to_state'` and nothing was sent. It now names everyone on the alert when there's
  no one who triggered it. The same goes for "arrives or leaves" and for speeding alerts. (#46, #49, thanks
  @kanalia7355, and @Pocketsizedhulk for reporting)
  Alerts made before this are updated by themselves the next time the person who set them up opens the map.
- **Copy link works on http and in the Home Assistant app.** Copy link on a setup link or Find My link did nothing
  when Home Assistant was opened over http (common at home) or the app blocked the clipboard. It now falls back to
  the older copy command, and if that fails too it says to press and hold the link or use Share. (#45, thanks
  @lewisfab)

## 0.7.4
- **iPhones on Find My stay signed in.** Apple's sign-in has a short web session (runs out within about a day) and
  a long-lived "keep me signed in" token. Family Locator only reused the short session, so once it ran out it asked
  the person to sign in again, often every day or two. Now it renews the session from the saved token, the way
  icloud.com does, with no password or code. A new link is only needed when Apple really ended the sign-in
  (password changed, signed out everywhere, trusted browser removed, or Apple's trust ran out after about two months).
- A check that finds Apple's session stale renews it and tries again once, instead of going straight to
  "sign in again". Apple outages (5xx) no longer count as being signed out.
- Anyone already showing **Apple sign-in expired** is retried every hour from their saved token, so they come back
  by themselves if Apple still accepts it.

## 0.7.3
- **Find the drives with the events you're looking for.** In a driving report, tapping **Speeding**, **Hard braking**
  or **Rapid accel** now also filters the drives underneath to only the ones that had that event, with that event
  highlighted on each drive. A line above the list says how many there are, with **Show all drives** to go back
  (or tap **All drives**).

## 0.7.2
- **No more "No signal" after every drive.** In live mode OwnTracks only reports after the phone moves, so a parked
  phone went quiet and showed No signal about two minutes after arriving, until it moved again. Now a phone that
  slowed down and then went quiet goes back to battery saver after a few minutes, without the No signal flash.
  A phone last heard at driving speed still shows No signal, so a real loss of signal on the road is still shown.
  (#39, thanks @lewisfab)
- **Find My is only offered for iPhones.** Android phones no longer get "Add Find My backup" or "iPhone Find My"
  under Change source, unless Find My was already set up for them. A Find My link that was sent but never used
  can now be cancelled (**Cancel Find My link**). (#40, thanks @lewisfab)

## 0.7.1
- **Set your family's speeding speed in the card.** ⋮ → Settings → **Speeding starts at**: one family can flag 70 mph,
  another 80 mph (the default). Admins change it; everyone else sees it. It applies to speeding alerts straight
  away and to driving reports, older weeks included, without restarting anything. Shown in mph or km/h, whichever
  you use. **How speeding is checked** explains it underneath: speed comes from each phone's GPS, 10+ seconds at or
  over the speed counts, there are no road speed limits, and only drives count.
- **New "Is speeding" alert.** Alerts → New alert → Is speeding, for one person or several: one notification per
  stretch of speeding, with how fast they were going.
- Expanded sections in Settings and Troubleshooting no longer snap closed when someone's location updates.
- **See a drive from the driving report on the map.** Tap any drive in a person's driving report: the map comes
  into view with that drive's route, where it started and ended, and a marker everywhere a hard brake (red), rapid
  acceleration (red) or speeding (orange) happened. Tap a marker to see what it was, how fast, and when. Back
  returns to the whole report. Before, tapping a drive did nothing.

## 0.7.0
**A ⋮ menu keeps the screen tidy.** The new ⋮ button at the top of the card opens Settings, Troubleshooting and
What's new.

- **Settings, just for you.** Each login picks its own: **Units** (Automatic, Miles and mph, or Kilometres and km/h;
  Automatic uses your Home Assistant's units), clock (12 or 24 hours), language, map style, and who the map opens on.
  They're saved to your Home Assistant login, so they follow you to every phone and computer. (#24, thanks
  @richsimpson)
- **Troubleshooting inside the card.** It checks your own family first (phones not connected or not reporting,
  iPhones that should get a new setup link, Find My sign-ins that expired, your phone missing for alerts, an update
  waiting) and says exactly what to tap. Then common problems, a list of what was fixed in every earlier version, and
  a link to the full guide.
- **What's new** shows the version you have, whether a newer one is out (from Home Assistant's own update check, no
  extra internet calls), and what's in this release.
- **Show all movement** (Settings): draws every saved point as a line, not just trips, so you can retrace a walk around
  a park or a mall. Driving and walking get their own colours (pick your own), walking lines have a dark edge so they
  show on any map, and a From/To picker looks back at any time. No extra battery use. (#32, thanks @poetmike)
- **Alerts for several people at once.** Pick everyone an alert is about in one go, and choose **Arrives at or leaves a
  place** to cover both in one alert. Alerts for several people name whoever it was. Tapping an alert now opens the
  dashboard it was made on (it used to open `/mobile-dashboard`). (#25, thanks @cjhofer1979)
- **Tags and trackers on the map.** Phones → **+ Add a tag or tracker** puts anything Home Assistant already tracks on
  the family map with its own name and icon: a Tile on the keys, an AirTag or SmartTag shared into Home Assistant, the
  car, a GPS tracker. They're marked as less up to date than a phone. (#15, #25, thanks @TurboNikko)
- **Status says what's really happening.** The People list, the pins and the live view now use the same rule, so
  they agree: **Driving**, **Walking** (also when someone gets out of the car), **Stopped**, the saved place, or the
  name of the place they're at. The status sensor no longer stays on "Driving" for minutes after a stop.
- **An address for everyone**, also when they're in a saved place and for trackers without the Home Assistant app.
  The Home Assistant app's address is used from whichever of the person's trackers has one, and iPhone addresses
  are written on one line with commas. (#20, thanks @HQOFIQ)
- **Open on one person.** Card option `focus: person.leo`, a link ending in `?person=leo`, or Settings → Open on.
  (#30, thanks @JunpeiIchiban)
- **iPhones follow drives more closely.** New setup links include a `+follow` region, so iPhones report about every
  35 seconds while driving instead of minutes apart. iPhones set up earlier: Phones → the person → **New phone**
  (Troubleshooting points them out). (#27, thanks @bgriffis-griffenium)
- **iPhones no longer get "command_update_sensors" notices** when they go quiet: they get Apple's silent location
  request instead. (#22, #31, thanks @xgfreon and @Xento)
- **Encrypted iPhones now switch to live tracking.** Replies to encrypting phones were wrapped in a list, so OwnTracks
  on iPhone ignored every command, including the switch to Move mode while driving. (#28, #29, thanks @wandr247;
  this is very likely the "no live view" in #23)
- **Driving reports** for each person: drives, speeding, hard braking and rapid acceleration. (#26, thanks
  @bgriffis-griffenium)
- **Crash alert test**: the full YAML in the README, a person picker and a clear error. (#21, thanks @lewisfab)
- **Turkish.** The card, the phone setup page, crash alerts and the integration's settings are now in Turkish.
  (Thanks @erhanmete for asking, #16)
- **Find My in every language.** The Find My screens and messages from 0.6.0 are translated into all 13 languages,
  using Apple's own local name for Find My (Wo ist?, Buscar, Localiser, Dov'è, Zoek mijn, Encontrar, Znajdź, Hitta,
  Find, Finn, Etsi, Najít, Bul). The driving report title is translated too.
- **Troubleshooting and setup guide.** [docs/troubleshooting.md](docs/troubleshooting.md) now covers installing,
  setup links, phones that stop reporting, jumpy locations, alerts and the crash check, iPhone Find My, the map card,
  units (mph or km/h) and language, and privacy, with a link from the top of the README.
- Fixed a test that read a phone's encryption key before any setup link had made one.
- **ZeroTier**: a section in the remote access guide. (#18, thanks @AndriesMuylaert)
- New text in 0.7.0 is translated for the menu, Settings and form labels; the longer help text is English in other
  languages for now.

## 0.6.0
- **iPhones with Find My.** An iPhone can be located through Apple's Find My, either as a **backup for OwnTracks**
  (recommended) or as the person's **only** source. Find My keeps working even if someone closes all their apps.
  - **They sign in themselves.** Each person signs in to their own Apple Account on their setup link, enters Apple's
    code and picks their iPhone. The password is used once and never saved or shown to anyone; Home Assistant keeps
    only Apple's session. Only the person being located needs an iPhone.
  - **Adding someone:** tick **Also use Find My as a backup (iPhone)**, or choose **iPhone Find My** under
    "How to find them". **Already on the map:** Phones → the person → **Add Find My backup** or **Change source**.
  - **Backup:** when OwnTracks goes quiet for 15 minutes, Find My fills in (every minute while they move, 5 minutes
    away, 15 at home), and OwnTracks takes over again as soon as it reports.
  - **"Open OwnTracks" reminder:** if OwnTracks is quiet but Find My shows they've gone somewhere, they get a
    reminder through the Home Assistant app that opens OwnTracks, or the parents do. At most every 3 hours, never at
    night.
  - **Apple sign-in expired:** the person's row says so and the parents are told; **Reconnect Find My** sends them a
    new link. **Stop Find My** deletes the session.
  - Guide: [docs/find-my.md](docs/find-my.md).

## 0.5.2
- **Fixed: map squeezed beside the lists on computers.** The map card only put the map on top (with people, alerts,
  places and phones underneath) on phone-sized windows, so in a narrow dashboard column on a big screen it squeezed
  everything side by side. It now follows the card's own width: narrower than 700 px, the map goes on top; wider,
  side by side, as before. New card option `layout: stacked` or `layout: side` forces one. (Thanks Mike Cole, and
  @richsimpson in #9)

## 0.5.1
- **"Got it" on crash alerts.** When a crash alert goes out, whoever taps **Got it** clears it from every phone,
  and the rest of the family is told who has it, so nobody else calls around. The first tap wins. (Thanks @Jster42, #12)
- **Crash check can be turned off.** Settings → Devices & services → Family Locator → Configure → untick
  **Crash check**. It stays on by default, and the test action still works. (Thanks @rickyrickuk, #14)
- **Fixed: people showing up twice** on the map and in the People list. If someone already had a Home Assistant
  person (for example with the Home Assistant app), adding their phone to Family Locator could list the person and
  the phone separately. Family Locator now treats the phone as part of that person: it uses the profile chosen when
  they were added, or a person with the same first name if exactly one matches, and attaches the phone to that
  person in Home Assistant when an admin opens the map. If you hid one of the doubles, show them again from
  "Hidden from the map" at the bottom of the People list. (Thanks @Vidania80, #13)
- Family Locator now finds each phone's tracker even when Home Assistant gave it a different name (like `_2`).

## 0.5.0
- **People in the same spot no longer pile up on the map.** Their pins fan out around the spot, each with a
  line pointing back to exactly where they are (like Life360). Zoom in or out and they regroup on their own.
  (Thanks @HQOFIQ, #7)
- **13 languages.** The map card, the phone setup page, crash alerts, the status sensor and the setup screens now
  come in English, German, Spanish, French, Italian, Dutch, Portuguese, Polish, Swedish, Danish, Norwegian, Finnish
  and Czech. The card follows each user's Home Assistant language (or set `language:` on the card); the setup page
  follows the phone's language. (Thanks @HQOFIQ, #7)
- **Fixed: impossible top speeds** like "top 99 mph" on a short city trip. Speeds from trackers other than
  OwnTracks and the Home Assistant app (Traccar, car integrations…) come in their own units, so Family Locator now
  works their speed out from how far they moved. Single bad GPS fixes that jump out and back are ignored, and top
  speed is checked against how far the trip actually went. (Thanks @HQOFIQ, #7)
- Trips now show **average and top speed** side by side, in the list and in the trip details.

## 0.4.0
- **Choose how each person is located.** Besides OwnTracks, someone can be located by a tracker Home Assistant
  already has: **Google Maps location sharing**, the **Home Assistant app**, or another GPS tracker on their person.
  Pick it when adding them ("How to find them"), or later with **Phones → the person → Change source**. Trips are
  kept when switching. People located this way need no setup link. (Idea and approach from **Family Map** by
  @woody4165. Thank you! Also helps #1 and #8.)
- **A warning before leaving OwnTracks.** Switching someone to Google Maps, the Home Assistant app or another tracker
  first shows what they lose: no encryption on the phone, less accurate trips and alerts, no crash check, and for
  Google Maps that it can stop when Google signs Home Assistant out.
- The Phones list shows each person's source, and whether it's encrypted.
- New guide: [docs/google-maps.md](docs/google-maps.md), to set up Google Maps location sharing.
- **Address search follows your Home Assistant's country** instead of always searching the US. (From Family Map by @woody4165.)
- Crash check and live mode stay OwnTracks-only; other trackers report too seldom for them.

## 0.3.0
- **Permissions per login.** Admins can choose who each Home Assistant login sees on the map, whether it sees trip
  history (everyone's, only its own, or none) and whether it can follow someone live. Family Locator checks this
  inside Home Assistant for every request. Logins that existed before this update keep full access; new logins start
  with "only their own trips, no live". (Thanks @iacsha, #3)
- **Tap a person to follow them live.** Tapping someone zooms to where they are and follows them. Trips stay in the
  list until you tap one; closing a trip goes back to following. Add `on_person_tap: trail` to keep the old view.
  (Thanks @rainman149, #6)
- **Status above every pin** on the map, like "Driving · 45 mph" or "School · 20 min". (Thanks @HQOFIQ, #7)
- **km/h and km** when Home Assistant uses the metric system, including crash alerts (or set `units:` on the card). (Thanks @HQOFIQ and @whistleon, #7, #8)
- **Map-only mode** (`map_only: true`) for a full-screen map on phones. (#7)
- **Status sensor** per person (`sensor.family_locator_<name>_status`: "At School since 3:15 PM", "Driving", "No signal") for phone home-screen widgets. (#7)
- **Fixed:** with more than one person on the map, every pin after the first was drawn too low.
- Tapping someone with no phone no longer shows "Loading trips…" forever.
- **People without a phone are left off the map and People list automatically** (wall displays, MQTT logins).
- **Wall displays see everything by default:** a login without a phone sees everyone, all trips and live follow,
  like an admin, but can't change anything. An admin can still limit it.
- **Hide people from the map**, such as logins made for MQTT or other apps (admins: tap them → Hide from map), or with
  the card's new `exclude:` option.
- **The map library now ships with the integration** instead of loading from unpkg.com, so the map works without
  that CDN and no outside code runs inside Home Assistant. (Thanks @iacsha, #4)
- The `family_locator.watch` and `family_locator.test_crash_alert` actions are admin-only when a person runs them.
  Automations and scripts are unaffected.
- **Other trackers on the map:** new card option `trackers:` shows trackers that aren't a person, such as Traccar or a car tracker. (Thanks @whistleon, #8)
- **iPhone setup fixed:** the setup page now shows the iPhone step to turn on **Allow external configuration** in OwnTracks (Settings → Remote Control). Newer OwnTracks for iPhone has it off by default, which caused "URI or file configuration not allowed". (Thanks @richsimpson, #9)
- **Tidier Phones list:** it folds into one line ("3 phones · all connected"). Tap it to open, then tap a phone for New phone or Remove.
- First automated tests.

## 0.2.1
- Family Locator icon on the Integrations page and in HACS (Home Assistant 2026.3 and newer).
- The setup message now mentions Tailscale and links to the remote-access guide properly.
- Automatic checks (HACS and Home Assistant hassfest) run on every change.

## 0.2.0 (first public release)
- End-to-end encryption for every phone set up with a link (new key per link, no downgrade).
- Off-road aware trip lines: stretches away from roads are drawn exactly as recorded.
- Crash check with alarm, spoken warning, 30 s reminder and 60 s family alert; safe test action.
- "No signal" vs "Phone dead" using the Home Assistant app to check on quiet phones; near-live battery.
- Drive time and distance home by road.
- Driving / Walking status, saved place names, trips with filled-in no-signal gaps.
- Smart alerts (arrives, leaves, not there by a time, chosen days).
- One-time 24-hour setup links for iPhone and Android, kid accounts.
- The map card loads automatically with the integration.
