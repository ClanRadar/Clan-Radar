"""Home Assistant's side of the circle keys, with PyNaCl (Home Assistant already has it). No password ever gets here.
The same checks as keys.ts, in the same order: the server may lie about anything, so only signatures and what this
Home Assistant remembers count. It reads and sends. It never changes who is in a circle and never makes a key: phones do that."""
import base64, json, math, re, time
from nacl.bindings import crypto_box_seal_open, crypto_generichash_blake2b_salt_personal as _blake
from nacl.exceptions import CryptoError
from nacl.public import PrivateKey, PublicKey, SealedBox
from nacl.secret import SecretBox
from nacl.signing import SigningKey, VerifyKey

from .clans import Refused as _ClansRefused


class Lie(Exception):
    """The server showed something that can't be true. Keep what you had, send nothing."""


class Refused(_ClansRefused):
    """The server said no: `status` and `code`. It is also a Clans Refused, so the card and tests see its code."""
    def __init__(self, status, code):
        super().__init__(code)
        self.status, self.code = status, code


b64 = lambda b: base64.b64encode(b).decode()
_hash = lambda data, size, key=b"": _blake(data, digest_size=size, key=key)
_named = lambda o, what: b64(_hash((o if isinstance(o, str) else canonical(o)).encode(), 32, what.encode()))
_whole = lambda n: isinstance(n, int) and not isinstance(n, bool) and abs(n) < 2**53


def unb64(s):
    """Only the one right way of writing it. Python's own reader also takes other spellings of the same bytes, so one signed thing could pass for two."""
    b = base64.b64decode(s, validate=True)
    if b64(b) != s: raise ValueError("not proper Base64")
    return b


# The exact form of every signed statement: the same table as shapes.ts (a test compares the two). "int": a whole number from 0
# up. "=x": exactly that text. A number: exactly that number. [what, most]: a list. {"*": [name, value, most]}: names and values.
# {"?": ...}: or nothing. Any other {}: exactly these fields.
_KINDS = {"id": r"[A-Za-z0-9_-]{10,64}", "dev": r"[0-9a-f]{32}", "key": r"[A-Za-z0-9+/]{42}[AEIMQUYcgkosw048]=", "sig": r"[A-Za-z0-9+/]{85}[AQgw]==", "inv": r"[A-Za-z0-9+/]{22}",
          "hex": r"[0-9a-f]{64}", "idor": r"|[A-Za-z0-9_-]{10,64}", "word": r"[A-Za-z0-9_-]{1,64}", "kind": r"phone|ha|web", "okay": r"|own|link|met|skipped", "prev": r"|[A-Za-z0-9+/]{42}[AEIMQUYcgkosw048]="}
_NAMES = {"constructor", "hasOwnProperty", "isPrototypeOf", "propertyIsEnumerable", "toLocaleString", "__defineGetter__", "__defineSetter__", "__lookupGetter__", "__lookupSetter__", "__proto__"}    # the phones refuse these
_who, _person = {"a": "id", "i": "key"}, {"a": "id", "i": "key", "x": "key"}
_at = {"o": _who, "ver": "int", "rh": "key"}
_heir = {"v": 2, "t": "=heir", "c": "id", "ver": "int", "to": _who, "at": "int", "s": "sig"}
_hand = {"v": 2, "t": "=hand", "c": "id", "ver": "int", "to": _who, "s": "sig"}
_list = {"v": 2, "t": "=devices", "a": "id", "n": "int", "cn": "int", "bn": "int", "x": "key", "live": ["dev", 20], "cut": [{"d": "dev", "at": "int"}, 500], "at": "int", "s": "sig"}
_pin = {**_at, "e": "int", "ok": "okay", "at": "int", "d": "dev", "used": {"*": ["inv", "id", 4096]}, "bye": {"*": ["id", {"i": "key", "at": "int"}, 64]}}
SHAPES = {
    "list": _list,
    "device": {"v": 1, "t": "=device", "a": "id", "d": "dev", "x": "key", "i": "key", "k": "kind", "at": "int", "s": "sig"},
    "epoch": {"v": 2, "t": "=epoch", "c": "id", "e": "int", "kh": "key", "ver": "int", "out": ["id", 64], "to": {"*": ["id", "int", 64]}, "d": "dev", "at": "int", "s": "sig"},
    "roster": {"v": 2, "t": "=roster", "c": "id", "ver": "int", "prev": "prev", "owner": "id", "heir": {"?": _heir}, "hand": {"?": _hand}, "members": [_person, 64], "by": {"*": ["id", "dev", 64]},
               "past": [{"a": "id", "i": "key", "at": "int"}, 64], "iv": "int", "used": ["inv", 4096], "d": "dev", "at": "int", "s": "sig"},
    "allow": {"v": 1, "t": "=allow", "a": "id", "do": "word", "c": "idor", "at": "int", "s": "sig"},
    "link": {"v": 2, "t": "=link", "c": "id", **_at, "k": "key", "d": "dev", "exp": "int", "s": "sig"},
    "join": {"v": 2, "t": "=join", "c": "id", "inv": "sig", "p": _person, "d": "dev", "at": "int", "s": "sig"},
    "leave": {"v": 2, "t": "=leave", "c": "id", "a": "id", "ver": "int", "d": "dev", "at": "int", "s": "sig"},
    "book": {"v": 2, "t": "=book", "a": "id", "n": "int", "l": _list, "circles": {"*": ["id", _pin, 1024]}, "left": {"*": ["id", "int", 4096]},
             "lists": {"*": ["id", {"n": "int", "h": "key", "i": "key", "cut": {"*": ["dev", "int", 500]}}, 8192]}, "met": {"*": ["id", "key", 8192]}, "d": "dev", "at": "int", "s": "sig"},
}
_name = lambda kind, v: isinstance(v, str) and bool(re.fullmatch(_KINDS[kind], v)) and v not in _NAMES


def fits(s, v):
    if isinstance(s, int): return _whole(v) and v == s
    if isinstance(s, str): return (_whole(v) and v >= 0) if s == "int" else v == s[1:] if s[0] == "=" else _name(s, v)
    if isinstance(s, list): return isinstance(v, list) and len(v) <= s[1] and all(fits(s[0], w) for w in v)
    if "?" in s: return v is None or fits(s["?"], v)
    if not isinstance(v, dict): return False
    if "*" in s: return len(v) <= s["*"][2] and all(_name(s["*"][0], k) and fits(s["*"][1], w) for k, w in v.items())
    return v.keys() == s.keys() and all(fits(s[k], w) for k, w in v.items())


def proper(what, v): return fits(SHAPES[what], v)


def _js_number(x):
    """A number written the way JavaScript's JSON.stringify writes it (the phones sign that text)."""
    if isinstance(x, int) and not isinstance(x, bool):
        if abs(x) < 10**21: return str(x)
        x = float(x)
    if not math.isfinite(x): raise ValueError("Numbers must be finite")
    if x == 0: return "0"
    neg, a = x < 0, abs(x)
    r = repr(a)
    if "e" in r or "E" in r:
        mant, _, ex = r.lower().partition("e"); exp = int(ex)
    else:
        mant, exp = r, 0
    if "." in mant:
        whole, frac = mant.split(".", 1); point = len(whole); digits = whole + frac
    else:
        point, digits = len(mant), mant
    lead = len(digits) - len(digits.lstrip("0")); digits = digits[lead:].rstrip("0") or "0"
    e = point - lead - 1 + exp
    if -6 <= e < 21:
        if e >= len(digits) - 1: out = digits + "0" * (e - len(digits) + 1)
        elif e >= 0: out = digits[:e + 1] + "." + digits[e + 1:]
        else: out = "0." + "0" * (-e - 1) + digits
    else:
        out = digits[0] + ("." + digits[1:] if len(digits) > 1 else "") + "e" + ("+" if e >= 0 else "-") + str(abs(e))
    return ("-" if neg else "") + out


def canonical(v):
    """Sorted keys, no spaces, JavaScript's number text. Used for signed statements and the shared test numbers."""
    if v is None: return "null"
    if v is True: return "true"
    if v is False: return "false"
    if isinstance(v, (int, float)): return _js_number(v)
    if isinstance(v, str): return json.dumps(v, ensure_ascii=False)
    if isinstance(v, (list, tuple)): return "[" + ",".join(canonical(x) for x in v) + "]"
    if isinstance(v, dict):
        return "{" + ",".join(json.dumps(str(k), ensure_ascii=False) + ":" + canonical(v[k]) for k in sorted(v)) + "}"
    raise ValueError("Not JSON")


def signed_by(o, pub):
    try:
        VerifyKey(unb64(pub)).verify(canonical({k: v for k, v in o.items() if k != "s"}).encode(), unb64(o["s"])); return True
    except (CryptoError, ValueError, KeyError, TypeError, AttributeError): return False


# ---------- devices ----------
def device_id(i): return _hash(unb64(i), 32)[:16].hex()


def new_device():
    x, i = PrivateKey.generate(), SigningKey.generate()
    return {"id": device_id(b64(bytes(i.verify_key))), "x": b64(bytes(x.public_key)), "xs": b64(bytes(x)), "i": b64(bytes(i.verify_key)), "is": b64(bytes(i))}


def link_check(d, kind="ha"): return _hash(canonical({"i": d["i"], "x": d["x"], "k": kind}).encode(), 16, b"clanradar/link/v1").hex()


def link_number(id_sign, device_sign):
    """20 digits. The phone shows them too. Different digits: this Home Assistant was linked to someone else's account."""
    h = _hash(f"clanradar/linked/v2|{id_sign}|{device_sign}".encode(), 60)
    return " ".join(f"{int.from_bytes(h[i * 5:i * 5 + 5], 'big') % 100000:05d}" for i in range(4))


def good_cert(c, a, id_sign):
    return proper("device", c) and c["a"] == a and device_id(c["i"]) == c["d"] and signed_by(c, id_sign)


def good_list(l, a, id_sign):
    if not proper("list", l) or l["n"] < 1 or l["cn"] > l["n"]: return False
    every = l["live"] + [c["d"] for c in l["cut"]]
    return len(set(every)) == len(every) and l["a"] == a and signed_by(l, id_sign)


def _seen_of(l, i): return {"n": l["n"], "h": _named(l, "clanradar/devices/v2"), "i": i, "cut": {c["d"]: c["at"] for c in l["cut"]}}


def devices_of(p, row, seen, out, notes):
    """One person's devices, from their own signed list. Refuses a list older than one already seen."""
    if not fits("id", p["a"]): raise Lie("Bad account id")
    l = (row or {}).get("list")
    if not l: notes.append(f"no-devices:{p['a']}"); return {**p, "list": None, "live": [], "old": []}
    if not good_list(l, p["a"], p["i"]): raise Lie(f"The device list of {p['a']} isn't signed by them")
    if l["x"] != p["x"]: raise Lie(f"The backup key of {p['a']} isn't theirs")
    now, was = _seen_of(l, p["i"]), seen.get(p["a"])
    if was and (l["n"] < was["n"] or (l["n"] == was["n"] and now["h"] != was["h"])): raise Lie(f"An old or second device list for {p['a']}")
    if was and was["i"] == p["i"] and not was["cut"].keys() <= now["cut"].keys(): raise Lie(f"A device that {p['a']} cut off is back")
    out[p["a"]] = now
    certs = {c["d"]: c for c in row["certs"] if good_cert(c, p["a"], p["i"])}
    notes += [f"no-cert:{d}" for d in l["live"] + [c["d"] for c in l["cut"]] if d not in certs]
    return {**p, "list": l, "live": [certs[d] for d in l["live"] if d in certs], "old": [{"cert": certs[c["d"]], "until": c["at"]} for c in l["cut"] if c["d"] in certs]}


def _phone_of(m, o): return bool(m) and any(d["k"] == "phone" and d["d"] == o.get("d") and signed_by(o, d["i"]) for d in m["live"])


# ---------- checking a circle ----------
roster_hash = lambda r: _named(r, "clanradar/roster/v2")
key_hash = lambda key: b64(_hash(unb64(key), 32, b"clanradar/epoch/v1"))
invite_id = lambda add: _named(add["s"], "clanradar/invite/v2")[:22]


def follow(c, pin, steps):
    """Follow the owner's lists from the one we remember to the newest. A new owner needs the old owner's identity key."""
    owner = pin["o"]
    if not steps or not proper("roster", steps[0]) or steps[0]["ver"] != pin["ver"] or roster_hash(steps[0]) != pin["rh"]: raise Lie("The member list we remember is gone or was changed")
    last = steps[0]
    for r in steps[1:]:
        if not proper("roster", r) or r["c"] != c or r["ver"] != last["ver"] + 1 or r["prev"] != roster_hash(last): raise Lie("A member list is missing or out of order")
        if r["owner"] != owner["a"]:
            to = next((p for p in r["members"] if p["a"] == r["owner"]), None)
            ok = lambda o, t: bool(to and o) and o.get("t") == t and o.get("c") == c and o["to"] == {"a": to["a"], "i": to["i"]} and signed_by(o, owner["i"])
            if not (ok(r.get("hand"), "hand") and r["hand"].get("ver") == r["ver"]) and not ok(last.get("heir"), "heir"): raise Lie("The new owner was never named by the old one")
            if r["heir"]: raise Lie("A new owner starts without a backup owner")
            owner = {"a": to["a"], "i": to["i"]}
        x = r["heir"]    # named with the owner's password for this very list, or the same as before. An old naming can't be used again.
        if x and not (any({"a": p["a"], "i": p["i"]} == x["to"] for p in r["members"]) and (x == last["heir"] or (x["c"] == c and x["ver"] == r["ver"] and signed_by(x, owner["i"])))): raise Lie("The backup owner was never named by the owner")
        last = r
    return last, owner


FRESH = 300  # seconds a look at the circles counts for sending
LATE = 7 * 86400  # how long after an invite ran out a join never seen before still counts


def _record(c, n): return next((e for e in c["epochs"] if isinstance(e, dict) and e.get("e") == n), None)


def check(c, pin, steps, seen, now, me=""):
    """Who is really in the circle, and which of their devices count."""
    r, o = follow(c["id"], pin, steps); notes, lists, h, here = [], {}, roster_hash(r), {m["account"] for m in c["members"]}
    if h != roster_hash(c["roster"]): raise Lie("Two different newest member lists")
    rows, listed, people, absent = {m["account"]: m for m in c["former"] + c["members"]}, r["members"], {}, []
    if len({p["a"] for p in listed}) != len(listed): raise Lie("Someone is on the member list twice")
    if not any(p["a"] == o["a"] and p["i"] == o["i"] for p in listed): raise Lie("The owner is not on the list")
    def out(p): notes.append(f"gone:{p['a']}"); absent.append({"a": p["a"], "i": p["i"]}); people.pop(p["a"], None)
    blank = lambda p: {**{q: p[q] for q in ("a", "i", "x")}, "list": None, "live": [], "old": []}
    vital = lambda a: a in (o["a"], me)

    def devices(p, row, into, note):    # a wrong or old list is that person's trouble, not the circle's: no new keys for them until it's right
        try: return devices_of(p, row, seen, into, note)
        except Lie:
            if vital(p["a"]): raise
            note.append(f"bad-list:{p['a']}"); return blank(p)
    same = lambda row, p: not (row or {}).get("list") or good_list(row["list"], p["a"], p["i"])    # not a new identity after starting over
    for p in listed:
        row = rows.get(p["a"]); proof = (row or {}).get("proof"); back = proof and ((proof.get("join") or {}).get("p") or {}).get("i") != p["i"]
        if p["a"] != o["a"] and (back or (p["a"] not in here and not (any(isinstance(l, dict) and l.get("a") == p["a"] for l in c["leaves"]) and same(row, p)))): out(p); continue
        people[p["a"]] = devices(p, row, lists, notes)
    if h != pin["rh"] and me == o["a"] and any(x["cert"]["k"] == "phone" and x["cert"]["d"] == r["d"] and signed_by(r, x["cert"]["i"]) for x in people[o["a"]]["old"]):
        notes.append("lost-phone")    # signed by a phone that this person, the owner, cut off since: they look it over on another phone
    elif h != pin["rh"] and not _phone_of(people.get(o["a"]), r): raise Lie("The newest member list isn't signed by a working phone of the owner")
    used = {} if r["iv"] > steps[0]["iv"] else dict(pin["used"])
    claims = [m for m in rows.values() if m["account"] not in people and m.get("proof")]
    for m in claims:
        a, add, j = m["account"], m["proof"].get("add"), m["proof"].get("join") or {}
        if not proper("link", add) or not _phone_of(people.get(o["a"]), add) or add["o"]["a"] != o["a"] or add["c"] != c["id"] or not r["iv"] <= add["ver"] <= r["ver"]: notes.append(f"bad-invite:{a}"); continue
        p = j.get("p")
        if not proper("join", j) or p["a"] != a or j["c"] != c["id"] or j["inv"] != add["s"] or not j["at"] <= add["exp"] or j["p"] != p: notes.append(f"bad-join:{a}"); continue
        if a not in here and not same(m, p): notes.append(f"gone:{a}"); continue    # left, and then started over
        them = devices(p, m, {}, [])
        if not signed_by(j, add["k"]): notes.append(f"bad-join:{a}"); continue
        inv = invite_id(add)
        if inv not in used and now > add["exp"] + LATE: notes.append(f"late-join:{a}"); continue
        if inv in r["used"] or (used[inv] != a if inv in used else any(q is not m and (q["proof"].get("add") or {}).get("s") == add["s"] for q in claims)): notes.append(f"invite-used-twice:{a}"); continue
        used[inv] = a; people[a] = devices(p, m, lists, notes)
    newest = _record(c, c["epoch"])    # made for a newer device list than the server shows: a cut-off is being held back
    if proper("epoch", newest) and any(_phone_of(p, newest) for p in people.values()):
        for a, p in list(people.items()):
            if not p["list"] or newest["to"].get(a, 0) <= p["list"]["n"]: continue
            if vital(a): raise Lie(f"The server is holding back a newer device list for {a}")
            notes.append(f"bad-list:{a}"); lists.pop(a, None); people[a] = blank(p)
    left = [{"a": l["a"], "i": people[l["a"]]["i"], "at": l["at"]} for l in c["leaves"] if proper("leave", l) and l["c"] == c["id"] and l["ver"] == r["ver"] and l["a"] != o["a"] and _phone_of(people.get(l["a"]), l)]
    if h == pin["rh"]: left += [{"a": a, **b} for a, b in pin["bye"].items() if a != o["a"] and people.get(a, {}).get("i") == b["i"] and not any(l["a"] == a for l in left)]    # a goodbye already seen stays said
    for p in list(people.values()):
        if p["a"] != o["a"] and p["a"] not in here and not any(l["a"] == p["a"] for l in left): out(p)
    if o["a"] not in here: notes.append(f"owner-gone:{o['a']}"); people[o["a"]] = {**people[o["a"]], "list": None, "live": [], "old": []}    # the owner started over: the backup owner takes it from here
    former = {}
    for p in r["past"]:
        row = next((f for f in c["former"] if f["account"] == p["a"]), None)
        former[f"{p['a']}|{p['i']}"] = {"a": p["a"], "live": [], "old": [{"cert": k, "until": p["at"]} for k in (row or {}).get("certs", []) if good_cert(k, p["a"], p["i"])]}
    for l in left:
        m = people.pop(l["a"])
        former[f"{m['a']}|{m['i']}"] = {**m, "live": [], "old": [{"cert": d, "until": l["at"]} for d in m["live"]] + [{**x, "until": min(x["until"], l["at"])} for x in m["old"]]}
    return {"id": c["id"], "roster": r, "people": people, "former": former, "left": left, "absent": absent, "lists": lists, "notes": notes, "pin": {**pin, "o": o, "ver": r["ver"], "rh": h, "used": used, "bye": {l["a"]: {"i": l["i"], "at": l["at"]} for l in left}}}


def trusted_epoch(c, k):
    """May this key be used for sending? If not, wait for a phone to make a new one."""
    if c["epoch"] < k["pin"]["e"]: raise Lie("An older clan key than before")
    r = _record(c, c["epoch"])
    if not r or not proper("epoch", r) or r["c"] != c["id"] or not any(_phone_of(p, r) for p in k["people"].values()): return False
    if r["ver"] > k["roster"]["ver"]: raise Lie("The server is holding back a newer member list")
    if r["ver"] < k["roster"]["iv"] or any(r["ver"] != k["roster"]["ver"] or p["a"] not in r["out"] for p in k["left"] + k["absent"]): return False
    if any(a not in r["to"] for a in k["people"]): return False    # someone joined since: they get a new key, never the old one
    for a, n in r["to"].items():
        p = k["people"].get(a)
        if not p: return False
        if not p["list"]:
            if n > 0: return False
            continue
        if not p["list"]["cn"] <= n <= p["list"]["n"]: return False
    return True


# ---------- keys and the clan book ----------
def _unseal(box, dev): return crypto_box_seal_open(unb64(box), unb64(dev["x"]), unb64(dev["xs"]))


def unwrap(box, circle, epoch, dev, record):
    o = json.loads(_unseal(box, dev))
    if o["c"] != circle or o["e"] != epoch or record["c"] != circle or record["e"] != epoch or key_hash(o["key"]) != record["kh"]: raise ValueError("not the key this circle agreed on")
    return o["key"]


new_book = lambda a: {"a": a, "n": 0, "circles": {}, "left": {}, "lists": {}, "met": {}}


def open_book(l, dev, mine):
    """Only a book counts that one of the person's own working phones wrote after it heard of every phone that is cut off now. None: it isn't, or it can't be read."""
    try: b = json.loads(SecretBox(_unseal(l["k"][dev["id"]], dev)).decrypt(unb64(l["c"])))["b"]
    except (CryptoError, KeyError, TypeError, ValueError): return None
    if not proper("book", b) or b["a"] != mine["a"] or b["n"] != l["n"] or not _phone_of(mine, b) or not good_list(b["l"], mine["a"], mine["i"]): return None
    heard = {c["d"] for c in b["l"]["cut"]} | {x["cert"]["d"] for x in mine["old"] if x["cert"]["k"] != "phone"}
    if any(c["d"] not in heard for c in mine["list"]["cut"]): return None    # a thief's word may still be in it
    return {**{k: b[k] for k in ("a", "n", "circles", "left", "met")}, "lists": {**b["lists"], mine["a"]: _seen_of(b["l"], mine["i"])}}


TOP = 2**49      # as in shapes.ts
def book_in(b, now):
    """Times that can't be real yet are cut down, or a stolen phone's "left in the year 9999" would stand for good. "Joined" stays a second above "left"."""
    return {**b, "n": min(b["n"], TOP), "circles": {i: {**p, "at": min(p["at"], now + 86401)} for i, p in b["circles"].items()}, "left": {i: min(at, now + 86400) for i, at in b["left"].items()}}


def merge_books(p, q):
    """Always keep the newer; never go back. Where both were shown something else under one number, `p` stands, and `check` finds out which one the
    server goes on with. This account's own device list never comes from a book: a cut-off that was missed has to be noticed."""
    out = {"a": p["a"], "n": max(p["n"], q["n"]), "circles": dict(p["circles"]), "left": dict(p["left"]), "lists": dict(p["lists"]), "met": {**p["met"], **q["met"]}}
    for i, at in q["left"].items(): out["left"][i] = max(at, out["left"].get(i, 0))      # first: an old book must not hand its "compared" to a circle they joined again since
    for i, at in out["left"].items():
        if i in out["circles"] and out["circles"][i]["at"] <= at: del out["circles"][i]
    for i, b in q["circles"].items():
        if b["at"] <= out["left"].get(i, -1): continue
        a = out["circles"].get(i)
        if not a: out["circles"][i] = b; continue
        if a["ver"] == b["ver"] and a["rh"] != b["rh"]: continue
        out["circles"][i] = {**(b if b["ver"] > a["ver"] else a), "e": max(a["e"], b["e"]), "ok": (a["ok"] or b["ok"]) if a["o"]["i"] == b["o"]["i"] else (b if b["ver"] > a["ver"] else a)["ok"], "at": max(a["at"], b["at"]), "used": {**a["used"], **b["used"]}, "bye": {**a["bye"], **b["bye"]} if a["ver"] == b["ver"] else (b if b["ver"] > a["ver"] else a)["bye"]}
    for a, l in q["lists"].items():
        if a == p["a"]: continue
        h = out["lists"].get(a)
        top = l if not h or l["n"] > h["n"] else h; out["lists"][a] = {**top, "cut": {**h["cut"], **l["cut"]}} if h and h["i"] == l["i"] else top
    return out


# ---------- messages ----------
_MSG = b"clanradar/message/v2\n"


def seal_message(circle, epoch, key, account, dev, message, now=None):
    """Signs the exact text that is sent, so it doesn't matter how this and other devices write a number like 5.0."""
    make = lambda p: json.dumps({"v": 2, "c": circle, "e": epoch, "a": account, "d": dev["id"], "t": int(now or time.time()), "m": message, "p": p}, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()
    body = make("x" * ((1024 - (64 + len(make(""))) % 1024) % 1024))
    return b64(bytes(SecretBox(unb64(key)).encrypt(SigningKey(unb64(dev["is"])).sign(_MSG + body).signature + body)))


def open_message(sealed, circle, epoch, key, k):
    plain = SecretBox(unb64(key)).decrypt(unb64(sealed)); sig, body = plain[:64], plain[64:]; o = json.loads(body)
    if o["v"] != 2 or o["c"] != circle or o["e"] != epoch or not _whole(o["t"]): raise Lie("A message was moved from another clan or key")
    for p in [*k["people"].values(), *k["former"].values()]:
        if p["a"] != o.get("a"): continue    # somebody else can put this device on their own list; the message says whose it is
        live = next((d for d in p["live"] if d["d"] == o["d"]), None); old = next((d for d in p["old"] if d["cert"]["d"] == o["d"]), None)
        if not live and not old: continue
        try: VerifyKey(unb64((live or old["cert"])["i"])).verify(_MSG + body, sig)
        except CryptoError: raise Lie("Bad signature on a message") from None
        if not live and o["t"] > old["until"] + 60: raise Lie("A message from a phone that was already cut off")
        return {"from": p["a"], "device": o["d"], "t": o["t"], "m": o["m"], "id": b64(sig)}
    raise Lie("A message from an unknown phone")


# ---------- one linked Home Assistant ----------
class _Newer(Lie): pass


class Home:
    """`api(method, path, body, token)` returns (status, answer). `save(state)`: keep it in Home Assistant's own storage, readable by Home Assistant only."""
    def __init__(self, api, state=None, save=lambda s: None, now=lambda: int(time.time())): self.api, self.s, self.save, self.now, self.seen, self.looked = api, state, save, now, {}, 0

    def _call(self, method, path, body=None):
        status, r = self.api(method, path, body, (self.s or {}).get("token"))
        if status == 401 and (r or {}).get("error") == "cut_off" and self.s: self._wipe()
        if status != 200: raise Refused(status, (r or {}).get("error", "server" if status else "offline"))
        return r

    def _wipe(self): self.s["keys"] = {}; self.seen = {}; self.save(self.s)    # cut off: the circle keys go

    def start_link(self):
        """Show this as a QR code. It works for ten minutes. Then call `finish_link` every few seconds."""
        dev = new_device(); r = self._call("POST", "/v2/link", {"device": {"i": dev["i"], "x": dev["x"], "k": "ha"}})
        self.s = {"dev": dev, "poll": r["poll"], "token": None}
        return f"clanradar://link/{r['link']}#{link_check(dev)}"

    def finish_link(self):
        """None until the phone approved. Then the 20 digits to show: nothing is read or sent before `confirm`."""
        if not self.s.get("idSign"):    # also when an answer got lost halfway: ask again
            r = self._call("POST", "/v2/link/poll", {"poll": self.s["poll"]})
            if r.get("waiting"): return None
            self.s.update(token=r["token"], account=r["account"]); d = self._call("GET", "/v2/devices"); l = d["list"]
            # The 20 digits cover the identity key, and that key signed the rest. Checked here, because a wrong value kept now would stay wrong.
            if not l or not good_list(l, r["account"], d["idSign"]) or l["x"] != d["idBox"]: raise Lie("The device list isn't signed by this account")
            self.s.update(idSign=d["idSign"], idBox=d["idBox"], ok=False, keys={}, book=new_book(r["account"]), own={"circles": {}, "lists": {}, "left": {}}); self.save(self.s)
        return link_number(self.s["idSign"], self.s["dev"]["i"])

    def confirm(self):
        """The person checked that their phone shows the same 20 digits."""
        self.s["ok"] = True; self.s.pop("poll", None); self.save(self.s)

    def sync(self, again=True):
        """On start, every few minutes, and when a send is refused with key_changed. Returns each circle's state: ok, waiting (for a phone), stopped (the server's story doesn't hold), compare, unknown or gone."""
        s = self.s
        if not s.get("ok"): raise Refused(0, "not_confirmed")
        me, d, lists = {"a": s["account"], "i": s["idSign"], "x": s["idBox"]}, self._call("GET", "/v2/devices"), {}
        if not d["list"]: raise Lie("This account's device list is missing")
        mine = devices_of(me, {"list": d["list"], "certs": d["certs"]}, s["book"]["lists"], lists, [])
        if any(c["d"] == s["dev"]["id"] for c in mine["list"]["cut"]): self._wipe(); raise Refused(401, "cut_off")      # signed with their password
        if not any(c["d"] == s["dev"]["id"] for c in mine["live"]): raise Lie("This Home Assistant is missing from its own account")
        b, own, a, was = s["book"], s["own"], s["account"], s["book"]["lists"].get(s["account"])
        if was and any(q not in was["cut"] and not any(x["cert"]["d"] == q and x["cert"]["k"] != "phone" for x in mine["old"]) for q in lists[a]["cut"]):
            # One of this person's phones was cut off since the last look. What it wrote in the book isn't to be trusted: back to what this Home
            # Assistant checked itself, and wait until a phone of theirs that still works says in a newer book that these circles are right.
            for q in own["circles"].values(): q["ok"] = ""
            b = s["book"] = {**new_book(a), "n": b["n"], **json.loads(json.dumps(own))}
        b["lists"].update(lists); b["n"] = max(b["n"], mine["list"]["bn"])
        l = self._call("GET", "/v2/book")
        if not isinstance(l, dict) or type(l.get("n")) is not int: raise Lie("That isn't a clan book")
        # From before a cut-off: not read, a phone writes a newer one. A lower number than ours is fine: ours may come from a server that lied, and reading never takes anything back.
        if l["n"] >= mine["list"]["bn"] and isinstance(l.get("k"), dict) and s["dev"]["id"] in l["k"]:       # if not yet: the phone adds this Home Assistant on its next look
            q = open_book(l, s["dev"], mine)      # None: not by a phone that still works. Go on with what we know; a phone writes a new one.
            if q and q["lists"][a]["n"] > mine["list"]["n"]:      # or changed just now
                if again: return self.sync(False)
                raise Lie("The server is holding back a newer list of this account's devices")
            if q: s["book"] = {**(g := merge_books(b, book_in(q, self.now()))), "met": {**g["met"], **(b["met"] if l["n"] < b["n"] else {})}}
        self.seen, states = {}, {}
        for c in self._call("GET", "/v2/circles"):
            try: states[c["id"]] = self._circle(c, mine["list"]["n"])
            except Refused as e:
                if e.status in (0, 401, 502, 503, 504): raise      # no network, or signed out. Anything else is this circle's trouble alone.
                self.seen.pop(c["id"], None); states[c["id"]] = f"stopped: {e}"
            except _Newer as e:
                if again: return self.sync(False)      # a device was added or cut off a moment ago
                self.seen.pop(c["id"], None); states[c["id"]] = f"stopped: {e}"
            except (Lie, LookupError, TypeError, ValueError, AttributeError) as e: self.seen.pop(c["id"], None); states[c["id"]] = f"stopped: {e}"
        for i in list(own["circles"]):      # left on a phone, and the server agrees
            if i not in states and i not in s["book"]["circles"] and i in s["book"]["left"]: own["left"][i] = s["book"]["left"][i]; del own["circles"][i]
        for i in s["book"]["circles"]: states.setdefault(i, "gone")
        self.save(s); self.looked = self.now(); return states

    def _own_step(self, c, k, start, was):
        """The same check again, only from what this Home Assistant saw itself. If it doesn't hold from there yet, that part stays where it was."""
        own = self.s["own"]
        try:
            j = check(c, was, start(was), own["lists"], self.now(), self.s["account"])
            if "lost-phone" in j["notes"]: return
            if trusted_epoch(c, j): j["pin"]["e"] = c["epoch"]
        except Lie: return
        j["pin"]["ok"] = k["pin"]["ok"]; j["lists"].pop(self.s["account"], None); own["lists"].update(j["lists"]); own["circles"][c["id"]] = j["pin"]

    def _circle(self, c, n):
        s, i, b, own = self.s, c["id"], self.s["book"], self.s["own"]; pin = b["circles"].get(i)
        if not pin: return "unknown"
        if i in own["circles"] and own["circles"][i]["at"] <= b["left"].get(i, 0): own["circles"][i].update(bye={}, at=b["left"][i] + 1)    # left, and joined again: the old goodbye is over
        mine = own["circles"].get(i); h = roster_hash(c["roster"])
        start = lambda p: steps[next((q for q, r in enumerate(steps) if isinstance(r, dict) and r.get("ver") == p["ver"]), 0):]
        if h == pin["rh"] and (not mine or h == mine["rh"]): steps = [c["roster"]]
        else:
            steps, at = [], min(pin["ver"], mine["ver"] if mine else pin["ver"])
            while True:
                more = self._call("GET", f"/v2/circles/{i}/rosters?after={at}"); steps += more
                if len(more) < 200: break
                at = steps[-1]["ver"] + 1
        k = check(c, pin, start(pin), b["lists"], self.now(), s["account"]); l = k["lists"].pop(s["account"], None)
        if l and l["n"] > n: raise _Newer("This account's devices changed a moment ago")    # their own list only ever comes from /v2/devices, where a new cut-off is noticed
        if "lost-phone" in k["notes"]: return "compare"    # until a phone signs a new list
        # What a phone wrote in the book has to go on from what this Home Assistant saw itself, or somebody put another circle in its place.
        if mine and follow(i, mine, start(mine))[1] != k["pin"]["o"]: raise Lie("Your phone says someone else owns this clan")
        self._own_step(c, k, start, mine or {**pin, "e": 0, "used": {}, "bye": {}})
        b["lists"].update(k["lists"]); b["circles"][i] = k["pin"]
        if s["account"] not in k["people"]: return "gone"
        for w in c["wraps"]:
            at, rec = f"{i}:{w['epoch']}", _record(c, w["epoch"])
            if at in s["keys"] and rec and key_hash(s["keys"][at]) != rec["kh"]: del s["keys"][at]
            if w["dest"] != f"d:{s['dev']['id']}" or not rec or at in s["keys"]: continue
            try: s["keys"][at] = unwrap(w["box"], i, w["epoch"], s["dev"], rec)
            except (CryptoError, ValueError, KeyError, TypeError):
                try: self._call("POST", f"/v2/circles/{i}/badwrap", {"epoch": w["epoch"], "dest": w["dest"]})
                except Refused as e:
                    if e.status in (0, 401, 502, 503, 504): raise
        ok = trusted_epoch(c, k)
        if ok: k["pin"]["e"] = c["epoch"]
        at, rec = f"{i}:{c['epoch']}", _record(c, c["epoch"]); self.seen[i] = (c, k)
        if not pin["ok"]: return "compare"
        return "ok" if ok and not c["rekey"] and at in s["keys"] and key_hash(s["keys"][at]) == rec["kh"] else "waiting"

    def send(self, circle, message):
        """False: a phone has to make a new key first. Keep the newest place and try again after the next `sync`."""
        for _ in range(3):
            if circle not in self.seen or abs(self.now() - self.looked) > FRESH: self.sync()    # never send on an old look: someone may have been cut off since
            if circle not in self.seen: return False
            c, k = self.seen[circle]; key = self.s["keys"].get(f"{circle}:{c['epoch']}")
            if not key or not k["pin"]["ok"] or c["rekey"] or not trusted_epoch(c, k): self.seen.pop(circle); return False
            try: self._call("POST", f"/v1/circles/{circle}/envelopes", [{"epoch": c["epoch"], "device": self.s["dev"]["id"], "sealed": seal_message(circle, c["epoch"], key, self.s["account"], self.s["dev"], message, self.now())}]); return True
            except Refused as e:
                if e.code != "key_changed": raise
                self.seen.pop(circle)
        return False

    def read(self, circle, after=0):
        """Everything after number `after`: the messages that checked out, each once, how many didn't, the last number, and whether something
        was sent with a newer key than this Home Assistant has (then call `sync`, and read again from the old number). Leave out what you already
        have (`id`): after trouble on the server it starts from the beginning again."""
        if circle not in self.seen: raise Lie("This clan couldn't be checked")
        c, k = self.seen[circle]; out, ids, bad, behind, more, again = [], set(), 0, False, True, False
        while more:
            page = self._call("GET", f"/v1/circles/{circle}/envelopes?after={after}"); more = bool(page.get("more")) and bool(page["envelopes"])
            if not page["envelopes"] and not again and _whole(page.get("top")) and page["top"] < after: again = more = True; after = 0      # as in phone.ts
            for e in page["envelopes"]:
                if not _whole(e["seq"]) or e["seq"] <= after: raise Lie("Messages in the wrong order")
                after = e["seq"]; key = self.s["keys"].get(f"{circle}:{e['epoch']}")
                if not key: behind = behind or e["epoch"] >= c["epoch"]; continue
                try: m = open_message(e["sealed"], circle, e["epoch"], key, k)
                except (CryptoError, ValueError, KeyError, TypeError, Lie): bad += 1; continue
                if m["id"] not in ids: ids.add(m["id"]); out.append(m)
        return out, bad, after, behind


# ---------- the clanradar.net web view of a Home Assistant (the relay only passes this on) ----------
def seal_web(key_b64url, request_id, result):
    """`id` ties the answer to its question, so the relay can't swap answers. Padded to 4 KB steps."""
    key = base64.urlsafe_b64decode(key_b64url + "=")
    if len(key) != 32 or base64.urlsafe_b64encode(key).decode() != key_b64url + "=": raise ValueError("not a proper key")
    text = lambda p: json.dumps({"id": request_id, "r": result, "p": p}, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()
    return {"v": 1, "enc": b64(bytes(SecretBox(key).encrypt(text("x" * ((4096 - len(text("")) % 4096) % 4096)))))}
