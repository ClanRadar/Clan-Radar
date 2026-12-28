# Days off and one-time alerts

Two extras for alerts. **Days off** keep "hasn't arrived" alerts quiet during school holidays. A **Just once** alert goes off
one time and then removes itself.

Both are for admins, like all alerts.

## Days off for a place

An alert like "Leo hasn't arrived at School by 8:00 AM" can't know that school is closed. Tell the place when it is:

1. On the Clan Radar map, scroll below the People list and tap **Saved places**.
2. Tap **Edit** next to the place, like School, then tap **Days off**.
3. Tap **+ Add days off**. Give it a name if you like, and pick the **first day off** and the **last day off**. For one
   day, leave the last day empty.
4. Only part of a day, like a late start? Tick **Only part of the day** and pick the times. If school starts at 10:30 AM
   that day, start at 12:00 AM and end at 10:30 AM.
5. Tap **Save**.

There is a **Days off** button in the form of a "hasn't arrived" alert too.

What to expect:

- "Hasn't arrived" alerts for that place stay quiet on those days and **start again by themselves**. That goes for everyone on
  them, and for the alerts you already have.
- **All other alerts still work:** arriving, leaving, "hasn't left" and speeding.
- While it's a day off, the alert says so in the list: "off now: Winter break".
- Add as many as you like, for example the whole school year. **Edit** and **Delete** are next to each one. One that's over goes
  away by itself a day later.
- Dates and times are in the time zone of your Home Assistant.

## An alert that goes off just once

For a trip, an airport or a friend's house: somewhere you don't usually get alerts from.

1. Tap **Alerts**, then **+ New alert**, and pick who it's about.
2. Under **How often**, pick **Just once**.
3. Pick **Arrives at a place** or **Leaves a place**.
4. Pick one of your saved places, or **A spot on the map, only for this alert**. For a spot, search for the address, use the
   middle of the map, or use where the person is right now. Give it a name and a size.
5. Pick how long it should **keep waiting**: 1 to 30 days, or until a day and time you choose.
6. Tick the phones that should get it, then tap **Save alert**.

What to expect:

- It goes off **once for each person** you picked. After the last one it's gone.
- The spot isn't added to your saved places, and it's gone with the alert.
- Someone who is **already there** when you make it sets it off the next time they arrive. For **Leaves a place** they can be
  there already, or go there first.
- It waits **one minute** to be sure, so driving past doesn't count.
- If nothing happens by then, it goes away without a message.
- Until then it's in the Alerts list with **Just once**. **Edit** changes it, also how long it waits, and **Delete** removes it.
- It carries on after a restart of Home Assistant.
