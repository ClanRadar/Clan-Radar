# Permission list

**Experimental, and in test builds only.** With the permission list you set up permissions once, as a **template**, and
give that template to as many logins as you like. If one person needs something else, you make an **exception** for them.

You don't have to use it. The normal **Permissions** form (tap someone → **Permissions**) still works, and nothing
changes until you save something here.

## Open it

Only Admins see it.

1. Open the map and tap **⋮ → Settings**.
2. Scroll down to **Advanced** and tap **Open** next to **Permission list**.
3. Read the warning, then tap **Continue**. You see it every time, because a wrong choice here can show someone more than
   you meant. **Go back** changes nothing.

## Make a template

1. Tap **+ New template** and give it a name, like Friends or Grandparents.
2. Choose what it allows:
   - **On the map:** everyone, or only the people you pick.
   - **Trip history:** trips of everyone they can see, only the people you pick, only their own, or none.
   - **Driving reports:** the same as trip history, or their own choice.
   - **Live:** whether they can follow people live.
3. If you chose **Only the people I pick**, tick those people in the table under **What they can see**. Ticking someone's
   trips also puts that person on the map, because trips need it.
4. Tap **Save**.

A template does nothing until you give it to someone.

## Give it to someone

1. Under **Logins**, tap **Change** next to their name.
2. Pick the template.
3. Check the table: it shows whom they'll see on the map, and whose trips and driving reports.
4. Tap **Save**.

## Make an exception

Open their login the same way and tick **Different for** (their name) next to the part you want to change, like
**Trip history**. It starts from what the template says, and you change it from there. That part then stays as you set it,
also when you change the template later. Untick it to follow the template again.

One thing always wins: trips and driving reports need the map. If someone comes off a login's map, their ticks for trips and
driving reports go too, and you tick them again if you want them back.

## Change or delete a template

- **Change it**, and everyone who uses it changes too, except where they have an exception. The form names them before you save.
- **Delete it**, and the people who use it keep exactly what they can see now. They just don't follow a template any more.

## Good to know

- **Admins always see everything**, so they aren't in the list. Everyone always sees themselves.
- **A driving report shows when and where each drive started and ended**, also for someone whose trips that login can't see.
  Where they braked hard or sped along the way isn't shown then, only that it happened and when. Choose **No driving reports**
  if they shouldn't know any of it.
- **Someone new in your home** shows up for logins that see **Everyone**. Logins with **Only the people I pick** don't see
  them until you tick them.
- **New logins don't get a template by themselves.** They start with the normal permissions until you change them.
- **People from other homes in your clans** aren't in the table. Whether a login sees their trips is the box **Also trips of
  people from other homes in their clans**, under **Trip history**.
- **Someone set up here** has a button, **Open permission list**, in place of the normal form when you tap them →
  **Permissions**. To go back to the normal form, open their login here and pick **No template**, **Trip history** without
  **Only the people I pick**, and **Same as trip history** under **Driving reports**.
- **It isn't a locked door.** Home Assistant itself shows every login where people are right now, about 10 days of where they've
  been, and Clan Radar's sensors with each person's driving totals for the week, whatever you choose here.
  More about that in [SECURITY.md](../SECURITY.md#permissions-for-each-login).
- It has nothing to do with the phones, so it uses no extra battery.

## Going back to an older version

Versions without the permission list don't know templates. If you go back to one, logins with picked trips see **only their
own trips**, and driving reports follow the trips again. If a login has fewer driving reports than trips now,
check its **Permissions** after going back.
