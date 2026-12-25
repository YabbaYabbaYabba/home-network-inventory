"""Wi-Fi fixes: suggest one, then measure whether it helped.

The person does the fix and taps "I've done this". From then on the device's readings are added up and compared with
the day before. A fix the app can see for itself (another band, a cable) only counts once it has really happened.

A device holds   fix:   the one being tried now {kind, at, before, conn, n, total, weak, off, hid}
                 fixes: finished ones, newest last {kind, at, end, before, after, result, seen}
"""

from __future__ import annotations

import re

WEAK = -75               # dBm, as in doctor.py and the page
SETTLE = 120             # seconds after "I've done this" that don't count: it may still be reconnecting
FIRST, FIRST_N = 600, 5  # seconds and readings before "so far" says anything
DAY, DAY_N = 86400, 30   # seconds and readings for the final answer: signals differ between day and night
GIVE_UP = 7 * 86400      # a device that is hardly ever on is let go after a week
CLEAR = 5                # dB. Smaller changes happen by themselves
PATCHY = .25             # weak for this share of the time counts as a problem
KEEP = 8

MOVES = ("phones",)                          # goes around the house, so its own place can't be changed
CABLE = ("computers", "media", "servers", "printers", "cameras")
# smart speakers have no network socket
NO_SOCKET = re.compile(r"\b(echo|alexa|homepod|google home|home mini|nest (mini|audio|hub)|smart speaker)\b", re.I)


def _good(avg: float, share: float) -> bool:
    return avg > WEAK and share < PATCHY


def judge(before: dict, after: dict) -> str:
    """Both: {avg: dBm, weak: share of readings}."""
    gain, less = after["avg"] - before["avg"], before["weak"] - after["weak"]
    if gain <= -CLEAR:
        return "worse"
    if gain >= CLEAR or less >= PATCHY:
        return "fixed" if _good(after["avg"], after["weak"]) else "better"
    return "same"


def rssi(d: dict) -> int | None:
    v = ((d.get("signals") or {}).get("router") or {}).get("rssi")
    return v if d.get("online") and d.get("conn") != "wired" and v and v < 0 else None


def last_day(inv, d: dict, now: float) -> dict | None:
    """The usual signal: the last 24 hours, or since the last fix if that is shorter."""
    since = max([now - DAY] + [f["at"] for f in (d.get("fixes") or [])[-1:]])
    slots = [(r["total"] / r["n"], r["n"]) for r in inv.store.signals(since, 900, inv.macs_of(d))]
    v = rssi(d)
    if not slots:
        return {"avg": v, "weak": float(v <= WEAK), "n": 1} if v else None
    n = sum(k for _, k in slots)
    return {"avg": round(sum(a * k for a, k in slots) / n, 1), "weak": round(sum(a <= WEAK for a, _ in slots) / len(slots), 2), "n": n}


def _has_socket(d: dict) -> bool:
    text = " ".join(str(v or "") for v in (d.get("label"), d.get("name"), d.get("model"), (d.get("auto") or {}).get("kind")))
    return not NO_SOCKET.search(re.sub(r"[-_]+", " ", text))


def _nearby(inv, d: dict) -> list[str]:
    return [o["name"] for o in inv.devices.values() if o is not d and d.get("room") and o.get("room") == d["room"]
            and not o.get("retired") and (rssi(o) or 0) <= WEAK]


def options(inv, d: dict) -> list[dict]:
    """What to try, easiest first, without what has already been tried and didn't help."""
    tried = {f["kind"] for f in d.get("fixes") or [] if f["result"] in ("same", "worse", "better")}
    conn, group, room = d.get("conn") or "", inv.group_of(d), d.get("room")
    out = []

    def add(kind, title, do, steps):
        if kind not in tried:
            out.append({"kind": kind, "title": title, "do": do, "steps": steps})

    if conn.startswith(("5", "6")) and group not in MOVES:
        on24 = sum(1 for o in inv.devices.values() if o.get("online") and o.get("conn") == "2.4 GHz")
        add("band", "Use 2.4 GHz", f"Connect it to 2.4 GHz instead of {conn}, which doesn't reach as far.",
            ["Open the Wi-Fi settings on the device itself.",
             "Choose your network's 2.4 GHz name. It often ends in 2.4 or 2G." + (f" {on24} of your devices already use it." if on24 > 1 else ""),
             "If there is only one name for both, skip this and try the next one."])
    if group in MOVES:
        add("router", "Give the router more room", "Put the router in the open, upright and as central as you can.",
            ["Take it out of any cupboard and away from the TV and other metal.", "Raise it: a shelf is better than the floor."])
    else:
        add("move", "Move it a little", "Move it, or whatever stands between it and the router.",
            ["Even half a metre can matter. Try the side of the room nearest the router.",
             "Keep it away from metal, mirrors, a fridge or the back of a TV."])
        add("router", "Give the router more room", "Put the router in the open, upright and as central as you can.",
            ["Take it out of any cupboard and away from the TV and other metal.", "Raise it: a shelf is better than the floor."])
    near = _nearby(inv, d)
    help_too = f" It would help {near[0] if len(near) == 1 else f'{len(near)} other devices there'} too." if near else ""
    add("point", "Add a Wi-Fi point", f"Add a Wi-Fi point near {f'the {room}' if room else 'it'}.{help_too}",
        ["Put it halfway between the router and the weak spot, not in the weak spot itself.",
         "A mesh point of the same make as your router is the easiest to set up."])
    if group in CABLE and _has_socket(d):
        add("cable", "Use a cable", "Connect it with a network cable. That ends the problem for good.",
            ["Plug it into the router, a mesh point or a powerline adapter.", "Turn its Wi-Fi off if it stays on Wi-Fi.",
             "If it shows up here as a new device, open the new one and merge it into this one."])
    return out


def start(inv, d: dict, kind: str, now: float) -> None:
    if kind not in [o["kind"] for o in options(inv, d)]:
        raise ValueError("That isn't one of the suggestions for this device.")
    if d.get("fix"):
        raise ValueError("One fix at a time, or you can't tell which one helped.")
    before = last_day(inv, d, now)
    if not before:
        raise ValueError("There are no Wi-Fi readings to compare with yet.")
    d["fix"] = {"kind": kind, "at": now, "before": before, "conn": d.get("conn"), "n": 0, "total": 0, "weak": 0, "off": 0, "hid": 0}
    _seen(d)
    inv.save(d)


def cancel(inv, d: dict) -> None:
    d.pop("fix", None)
    inv.save(d)


def _seen(d: dict) -> None:
    for f in d.get("fixes") or []:
        f["seen"] = True


def seen(inv, d: dict) -> None:
    _seen(d)
    inv.save(d)


def _done(kind: str, conn: str | None) -> bool:
    """Has the fix really happened? Only a band or a cable can be seen from here."""
    return conn == "2.4 GHz" if kind == "band" else conn == "wired" if kind == "cable" else True


def _after(f: dict) -> dict | None:
    return {"avg": round(f["total"] / f["n"], 1), "weak": round(f["weak"] / f["n"], 2), "n": f["n"]} if f["n"] else None


def reading(inv, d: dict, now: float) -> None:
    """Called for each device the router has just listed. Ends the fix once there is enough to go on."""
    f = d.get("fix")
    if not f:
        return
    if d.get("online") and now - f["at"] >= SETTLE:
        if d.get("conn") == "wired":
            if f["kind"] == "cable" and not d.get("indirect"):
                return _finish(inv, d, "fixed", now)
            f["hid"] += 1  # behind an extender the router doesn't manage, so there is no signal to read
        v = rssi(d)
        if v is not None:
            if _done(f["kind"], d.get("conn")):
                f.update(n=f["n"] + 1, total=f["total"] + v, weak=f["weak"] + (v <= WEAK))
            else:
                f["off"] += 1
    age = now - f["at"]
    if age < DAY:
        return
    if f["off"] >= DAY_N and f["off"] > f["n"]:
        _finish(inv, d, "undone", now)
    elif f["hid"] >= DAY_N and f["hid"] > f["n"]:
        _finish(inv, d, "hidden", now)
    elif f["n"] >= DAY_N:
        _finish(inv, d, judge(f["before"], _after(f)), now)
    elif age >= GIVE_UP:
        _finish(inv, d, "undone" if f["off"] > f["n"] else "unknown", now)


SAY = {"fixed": "worked", "better": "helped, but the signal is still weak", "same": "made no difference", "worse": "made the signal worse",
       "undone": "couldn't be checked, because it didn't change its connection", "hidden": "couldn't be checked, because the router can't see its signal any more",
       "unknown": "couldn't be checked, because it was hardly ever on"}
NAMES = {"band": "using 2.4 GHz", "move": "moving it", "router": "moving the router", "point": "adding a Wi-Fi point", "cable": "using a cable"}


def _finish(inv, d: dict, result: str, now: float) -> None:
    f = d.pop("fix")
    d["fixes"] = [*(d.get("fixes") or []), {"kind": f["kind"], "at": f["at"], "end": now, "before": f["before"], "after": _after(f),
                                            "result": result, "seen": False}][-KEEP:]
    inv._event("fix", d["mac"], f"{d['name']}: {NAMES[f['kind']]} {SAY[result]}")


def advice(inv, d: dict) -> list[str]:
    """One line per suggestion, for What's wrong?"""
    if d.get("fix"):
        return [f"You're trying this already: {NAMES[d['fix']['kind']]}. Its page shows whether it is helping."]
    return [o["do"] for o in options(inv, d)[:3]]


def brief(d: dict, now: float) -> dict | None:
    """For every device in the list: the fix being tried, or a result nobody has looked at yet."""
    f = d.get("fix")
    if f:
        after, enough = _after(f), f["n"] >= FIRST_N and now - f["at"] >= FIRST
        waiting = "band" if f["kind"] == "band" and f["off"] > f["n"] else "cable" if f["kind"] == "cable" and f["off"] \
            else "hidden" if f["hid"] > f["n"] else None
        return {"on": True, "kind": f["kind"], "at": f["at"], "before": f["before"], "after": after if enough else None,
                "result": judge(f["before"], after) if enough and not waiting else None, "waiting": waiting}
    last = (d.get("fixes") or [None])[-1]
    return {**last, "on": False} if last and not last["seen"] else None


def full(inv, d: dict, now: float) -> dict:
    """For a device's own page. needed: is its Wi-Fi weak enough to do something about?"""
    v, day = rssi(d), last_day(inv, d, now)
    last = (d.get("fixes") or [None])[-1]
    if last and last["result"] == "fixed" and now - last["end"] < DAY and v is not None and v > WEAK:
        day = None  # just put right: the weak hours before it no longer count
    needed = v is not None and (v <= WEAK or (day and day["n"] >= 8 and day["weak"] >= PATCHY))
    return {"needed": bool(needed) and not d.get("is_router") and not d.get("retired"),
            "options": options(inv, d) if needed or d.get("fixes") else [], "tried": (d.get("fixes") or [])[::-1]}
