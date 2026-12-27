# Location forwarding

**Experimental, and in test builds only.** If you run your own [OwnTracks Recorder](https://github.com/owntracks/recorder)
or [Dawarich](https://dawarich.app), Clan Radar can pass new locations on to it, or to both. The phones keep sending to
Clan Radar only, so it uses no extra battery and nobody has to change anything on their phone.

It's off until an Admin turns it on.

> **Know what you're turning on.** The other server gets everywhere the people you pick go from then on, and keeps it by its
> own rules. Deleting something in Clan Radar doesn't delete it there. Tell the people you pick. They can also see it
> themselves, in their own **Settings**.

## Before you start

- **OwnTracks Recorder:** you need its address, for example `http://192.168.1.10:8083`. The Recorder has no login of its own.
  If you put a web server with a login in front of it, have that user name and password ready.
- **Dawarich:** you need its address, and an account for **each person**. Every account has its own **API key**. You find it
  in Dawarich when you're signed in as that person, on the account page. With one account for everybody, Dawarich would
  draw all of you as one person, so Clan Radar doesn't take the same key twice.

## Turn it on

1. Open the map and tap **⋮ → Settings**.
2. Scroll down to **Advanced** and tap **Open** next to **Location forwarding**.
3. Read the warning, then tap **Continue**.
4. Tap **Set up** next to **OwnTracks Recorder** or **Dawarich**.
5. Type the server's address. Inside your home it can start with `http://`. Outside your home it has to be `https://`.
6. Tick the people whose locations you want to pass on. Under each name goes:
   - **OwnTracks Recorder:** the user name their locations get in the Recorder. It's filled in for you.
   - **Dawarich:** that person's API key.
7. Tick **Pass new locations on** if it isn't ticked yet, and tap **Save**.

The next time someone's phone sends a location, **last sent** shows up under their name.

## What is passed on, and what isn't

- **Passed on:** new locations of the people you picked, from the moment you turn it on. That's the spot, the time, how exact
  it is, height, speed, direction, battery, whether the phone was on Wi-Fi or mobile data, and the person's initials. A location the phone saved
  without signal and sends later counts as new.
- **Never passed on:** people from another home in your [clan](clans.md), the history from before you turned it on, history you
  [imported](import-owntracks.md), check-ins, saved places, addresses and Wi-Fi names.

The same Recorder can be the one you import from. Imported history isn't sent back, so nothing goes around in circles.

## If the server is down

- **Nothing in Clan Radar waits for it.** Live tracking, alerts and the crash check go on as always.
- **New locations wait** in your Home Assistant and go out, oldest first, once the server is back. A restart doesn't lose them.
- **They wait up to 30 days**, or shorter if you keep less history than that, and at most 200,000 at a time. After that the
  oldest are left out.
- **A single location the server keeps refusing** while it takes others is left out after five tries.
- The screen shows what's waiting, what's wrong and how many were left out. After an hour, Admins also see a note at the
  top of the map. Fixed it? Tap **Try now**.

## If it doesn't work

| What it says | What to do |
|---|---|
| The server isn't answering | Is it on, and is the address right? Home Assistant itself has to reach it, not your phone. |
| The server refuses the user name or password | Type both again. If the server has no login, tick **Remove the saved login**. |
| Dawarich refuses this API key | Copy that person's API key again, and check that their Dawarich account still works. |
| The server's https certificate isn't valid | Home Assistant doesn't trust the certificate. Inside your home you can use `http://`. |
| Something answered, but it isn't OwnTracks Recorder / Dawarich | Check the address and the port. If the server sends you on to another address in a browser, type that one: Clan Radar doesn't follow it by itself, to keep your login safe. |
| The server refuses the locations | The server had a problem of its own. Look in its log. Clan Radar keeps trying. |

## Stop it

- **For a while:** open the server under **Location forwarding**, untick **Pass new locations on** and save. The address and
  keys stay. What was waiting is deleted, and what happens while it's off isn't sent later.
- **For one person:** untick that person and save. The same happens if you remove them from Clan Radar.
- **For good:** tap **Forget this server**. That deletes the address, the login, the keys and everything that was waiting.

What the other server already has stays there. Delete it there if you don't want it any more.

## Good to know

- **[Private mode](private-mode.md)** pauses it for a server outside your home. Locations from that time aren't sent later. A
  server inside your home keeps getting them.
- **The login and keys are saved in Home Assistant**, in the same place as its other settings, and in its backups. The card
  never shows them again, and they're never in the log. If you change to another server you type them again.
- **In the Recorder** the locations are saved under the device name `clanradar`, so you can tell them from what a phone sent
  there itself. If the connection breaks at just the wrong moment, one location can be in the Recorder twice. Dawarich skips
  doubles.
- **If you use a login in front of the Recorder:** the web server example in the Recorder's own instructions replaces every
  user name with the login's. Then everyone ends up as one person. Leave out that line (`X-Limit-U`) for Clan Radar.
- Clan Radar only sends. It never reads or changes anything on the other server.
- Going back to an older version: it stops forwarding and ignores these settings.
