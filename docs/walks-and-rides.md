# Walks and bike rides on iPhone

To save battery, an iPhone doesn't tell OwnTracks where it is at set times. iOS wakes the app when the phone has moved a
few hundred meters. That works for a car, which switches to live by itself, but a walk or a bike ride only gets a point
every few minutes. If you want to see the way someone walked or rode, an admin can turn on **Walks and bike rides on iPhone**.

It's off until an admin turns it on, and it uses more battery on the iPhones you pick while those people are out moving.

## Turn it on

1. On the Clan Radar map tap **⋮ → Settings**.
2. Tick **Walks and bike rides on iPhone**. It shows what it does and that it uses more battery.
3. Tap **OK** to turn it on, or **Cancel** to leave it off.
4. Tick the people you want it for. Nothing changes until you tick someone.

Only admins see this setting, and Home Assistant refuses it from anyone else.

## What it does

Once it's clear that a picked person is on their way, their iPhone goes live, like it does on a drive. It then sends a point
about every 30 seconds, or every 50 meters if that's sooner. A few minutes after they stop it goes back to saving battery,
and about a minute after they're back at a saved place.

- **At home the phone keeps saving battery.** Indoors a phone can place itself down the street. One report like that isn't
  enough to go live: the phone has to say that it left, or report from outside twice.
- **Drives stay as they are.** From driving speed it uses the same live tracking as before.
- **Everyone you didn't pick** keeps using the battery they use today.

## Who can be picked

| Phone | Works? |
| --- | --- |
| iPhone with OwnTracks | Yes |
| Android with OwnTracks | Not needed. It already reports about every 2 minutes on the way |
| Located another way (Find My, Google Maps, the Home Assistant app, another tracker) | No. That tracker decides how often it reports |
| Added, but not connected yet | After its first report |

Only people whose phone was added to this home, under **Phones**, are on the list.

## Good to know

- **The first 3 to 8 minutes can be missing.** iOS decides when it wakes OwnTracks after someone sets off. A very short walk
  can be over before that.
- **It uses GPS the whole way**, as on a drive, so a long hike uses a lot more battery than without it.
- **At a place you haven't saved**, like a friend's house, a phone that keeps misplacing itself indoors can go live now and
  then for a few minutes. Save the place in Clan Radar to stop that.
- **Inside a saved place** it doesn't start, so a lap around the yard stays as it is. In a very big one (more than 500 meters
  around its middle, like a whole town) it does.
- **A bike ride can show as a trip by car.** Clan Radar goes by speed and can't tell a fast bike from a slow car.

- **Walks around the block** only show as trips with [Short walks](short-walks.md) on. That's a setting everyone has for themselves.

## Turn it off

Untick **Walks and bike rides on iPhone**, or untick one person. If they're out walking at that moment, their iPhone goes back
to saving battery with its next report.
