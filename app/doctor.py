"""What's wrong? One tap checks a device, its Wi-Fi, the router and the broadband, and names the likely cause.

gather() measures. diagnose() decides, from those measurements alone, so every rule can be read and tested.
A rule only blames something it has evidence for. What couldn't be checked is shown as not checked, never as fine.
"""

from __future__ import annotations

import asyncio
import logging
import random
import statistics
import time
from urllib.parse import urlsplit

import aiohttp

from . import discovery, dnsmsg
from .asus import RouterError

log = logging.getLogger("doctor")

WEAK, VERY_WEAK = -75, -85   # dBm; the page uses the same limits
LOST = 0.9                   # seconds: a slower answer means the first packet was lost and sent again
SLOW_NET, SLOW_ROUTER = 0.15, 0.1
FULL = 0.85                  # share of the line's speed in use that counts as full
NOISY = 3.0                  # dB of noise margin; lines normally run at 6 or more
MANY_DROPS = 3               # in 24 hours
TOGETHER = 180               # seconds: devices that vanish this close together probably share a cause
OLD = 300                    # seconds: a device list older than this says nothing about now
REUSE = 10                   # seconds a set of measurements can be used again


# ================================================================ measuring

async def knock(host: str, port: int, tries: int = 4) -> list[float | None]:
    """Seconds taken to open a connection, once per try. None = no answer. Nothing is sent over it."""
    out: list[float | None] = []
    for _ in range(tries):
        t = time.perf_counter()
        try:
            _, w = await asyncio.wait_for(asyncio.open_connection(host, port), 2)
            out.append(time.perf_counter() - t)
            w.close()
        except (OSError, asyncio.TimeoutError):
            out.append(None)
            if out == [None, None]:
                break
        await asyncio.sleep(0.1)
    return out


def score(tries: list[float | None]) -> dict:
    """ok: did it answer at all. ms: the usual time. lost: the share that got no prompt answer."""
    good = [t for t in tries if t is not None and t < LOST]
    any_ = [t for t in tries if t is not None]
    return {"ok": bool(any_), "ms": round(statistics.median(good or any_) * 1000) if any_ else None,
            "lost": round(1 - len(good) / len(tries), 2) if tries else 1.0}


async def internet(targets: list[tuple[str, int]]) -> dict | None:
    if not targets:
        return None
    res = await asyncio.gather(*(knock(h, p) for h, p in targets))
    heard = [r for r in res if any(t is not None for t in r)]  # one silent address is that address's own trouble
    return score([t for r in heard for t in r]) if heard else {"ok": False, "ms": None, "lost": 1.0}


async def names_work(server: str) -> bool | None:
    """Can names be looked up? The router is asked first, as most devices do, then whatever this app itself uses."""
    if server:
        qid = random.randint(1, 65535)
        pkt = dnsmsg.query(qid, [("example.com", dnsmsg.A)])
        for data, src in await asyncio.to_thread(discovery._udp_exchange, [(pkt, (server, 53))], 2.0):
            try:
                msg = dnsmsg.parse(data)
            except ValueError:
                continue
            if src == server and msg["id"] == qid and msg["records"]:
                return True
    try:
        await asyncio.wait_for(asyncio.get_running_loop().getaddrinfo("example.com", 443), 3)
        return True
    except (OSError, asyncio.TimeoutError):
        return False


async def read_line(url: str) -> dict | None:
    """The broadband line, from a line monitor's /api/status. See line_state()."""
    if not url:
        return None
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=5)) as s:
            async with s.get(url.rstrip("/") + "/api/status", allow_redirects=False) as r:
                if r.status == 401:
                    return {"state": "unknown", "why": "The line monitor asks for a password"}
                if r.status != 200:
                    return {"state": "unknown", "why": f"The line monitor answered {r.status}"}
                return line_state(await r.json())
    except (aiohttp.ClientError, asyncio.TimeoutError, OSError):
        return {"state": "unknown", "why": "The line monitor isn't answering"}
    except (ValueError, TypeError, KeyError, AttributeError):
        return {"state": "unknown", "why": "The line monitor's answer wasn't understood"}


def line_state(j: dict) -> dict:
    """state: up, down or unknown. A reading that is old, or from before monitoring was stopped, says nothing about now."""
    now, r, cur = float(j["now"]), j.get("router") or {}, j.get("current") or {}
    if r.get("stopped_since"):
        t = time.localtime(r["stopped_since"])
        return {"state": "unknown", "stopped": True, "why": f"Line monitoring has been off since {t.tm_mday} {time.strftime('%b', t)}"}
    if (r.get("paused_until") or 0) > now:
        return {"state": "unknown", "why": "Line monitoring is paused"}
    age = now - float(cur.get("ts") or 0)
    if age > max(3 * float(j.get("poll_seconds") or 300), 900):
        return {"state": "unknown", "why": "The line monitor has no recent reading"}
    last = max((max(d.get("down_ts") or 0, d.get("up_ts") or 0) for d in j.get("drops") or []), default=0)
    return {"state": "up" if str(cur.get("status") or "").lower().startswith("up") else "down",
            "age": age, "down": cur.get("ds_rate"), "up": cur.get("us_rate"), "margin": cur.get("ds_nm"),
            "drops": int((j.get("counts") or {}).get("h24") or 0), "last_drop": now - last if last else None}


class Doctor:
    def __init__(self, inv):
        self.inv = inv
        self.lock = asyncio.Lock()  # two people tapping at once share one set of measurements
        self.facts: dict = {}
        self.at = 0.0

    async def check(self, mac: str | None) -> dict:
        async with self.lock:
            if time.monotonic() - self.at > REUSE or not self.facts:
                self.facts = await self.gather()
                self.at = time.monotonic()
        d = self.inv.devices.get(mac) if mac else None
        return diagnose(self.inv, self.facts, d, time.time())

    async def gather(self) -> dict:
        i = self.inv
        u = urlsplit(i.env["router_url"])
        port = u.port or (443 if u.scheme == "https" else 80)
        router, net, dns, line, busy, _ = await asyncio.gather(
            knock(u.hostname or "", port), internet(i.env.get("internet_hosts") or []),
            names_work(i.info.get("lan_ipaddr") or i.router_host), read_line(i.cfg.get("line_monitor") or ""),
            self.traffic(), self.clients())
        return {"router": score(router), "net": net, "dns": dns, "line": line, "busy": busy}

    async def clients(self) -> None:
        """A fresh device list, unless the router is paused or one has only just been read."""
        i = self.inv
        if not i.router_allowed() or time.time() - (i.rstate["last_clients"] or 0) < 15:
            return
        try:
            await asyncio.wait_for(i.router_clients(), 12)
            i._router_ok()
        except RouterError as e:
            i._router_fail(e)
        except Exception as e:  # noqa: BLE001 - the check goes on with what is already known
            log.warning("Client list not refreshed: %s", type(e).__name__)

    async def traffic(self) -> dict | None:
        """How much of the Internet connection is in use. Needs two readings, a few seconds apart."""
        i, start = self.inv, time.time()
        if not i.router_allowed():
            return None
        before, mine = i.viewer_ts, start
        i.viewer_ts = mine  # as if someone had opened the map
        try:
            while time.time() - start < 2 * i.cfg["live_seconds"] + 4:
                await asyncio.sleep(0.25)
                live = i.live
                if (live.get("ts") or 0) > start and "wan" in live["ifaces"]:
                    top = max(live["devices"].items(), key=lambda kv: kv[1]["down"] + kv[1]["up"], default=None)
                    return {**live["ifaces"]["wan"], "top": top and {"mac": top[0], **top[1]}}
        finally:
            if i.viewer_ts == mine:
                i.viewer_ts = before
        return None


# ================================================================ deciding

def _join(names: list[str], most: int = 3) -> str:
    more = len(names) - most
    if more > 0:
        return f"{', '.join(names[:most])} and {more} more"
    return " and ".join([", ".join(names[:-1]), names[-1]]) if len(names) > 1 else "".join(names)


def _span(s: float) -> str:
    m = max(1, round(s / 60))
    if m < 90:
        return f"{m} minute{'' if m == 1 else 's'}"
    h = round(m / 60)
    return f"{h} hours" if h < 48 else f"{round(h / 24)} days"


def _rssi(d: dict) -> int | None:
    v = ((d.get("signals") or {}).get("router") or {}).get("rssi")
    return v if d.get("online") and d.get("conn") != "wired" and v and v < 0 else None


def _cause(title: str, text: str, fix: list[str], sure: bool = True, **more) -> dict:
    return {"title": title, "text": text, "fix": fix, "sure": sure, **more}


def _step(key: str, name: str, state: str, text: str) -> dict:
    return {"key": key, "name": name, "state": state, "text": text}  # state: ok, warn, bad or unknown


def diagnose(inv, f: dict, d: dict | None, now: float) -> dict:
    """The steps from the device to the broadband, and the causes found, most likely first."""
    away, wifi, router, net = [], [], [], []
    steps = []
    # Old readings say nothing about now: the router may be down, paused, or refusing the login.
    old = not f["router"]["ok"] or now - (inv.rstate["last_clients"] or 0) > OLD
    blind = old and now - (inv.sstate["last"] or 0) > OLD
    no_wifi = _step("wifi", "Wi-Fi", "unknown", "The router can't be read right now")
    if d and d.get("is_router"):
        d = None
    if d and blind:
        steps += [_step("device", d["name"], "unknown", "Can't tell while the router can't be read"), no_wifi]
    elif d:
        steps.append(_device(inv, d, now, away))
        if steps[0]["state"] == "ok":
            steps.append(_step("wifi", "Connection", "ok", "Connected by cable") if d.get("conn") == "wired" and not d.get("indirect")
                         else no_wifi if old else _wifi(inv, d, now, wifi))
    if not d:
        down = [o for o in inv.devices.values() if o.get("watch") and o.get("down") and not o.get("retired")]
        for o in down if not blind else ():
            _device(inv, o, now, away)
        if down:
            steps.append(_step("device", "Always-on devices", "bad", f"{_join([o['name'] for o in down])} {'is' if len(down) == 1 else 'are'} offline"))
        steps.append(no_wifi if old else _all_wifi(inv, wifi))
    steps += [_router(inv, f, router), _broadband(inv, f, net, not router)]
    # When the router is down everything else follows from it. A device that is away needs its own answer first.
    # A broken connection comes before weak Wi-Fi. A slow one comes after it for one device, but before it for the
    # whole home, where a far corner is nearly always weak and would hide everything else.
    dead, slow = [c for c in net if c.get("dead")], [c for c in net if not c.get("dead")]
    causes = router + away + dead + (wifi + slow if d or any(c.get("many") for c in wifi) else slow + wifi)
    if router:
        causes = router + dead
    if causes:
        head = causes[0]
    elif any(s["state"] == "unknown" for s in steps):
        gaps = _join([s["name"] if s["key"] in ("device", "wifi") else s["name"].lower() for s in steps if s["state"] == "unknown"])
        head = _cause("Nothing wrong that I can see", f"Not everything could be checked, though: {gaps}.", [])
    else:
        head = _cause("Nothing looks wrong", f"{'It is' if d else 'Your Wi-Fi, router and broadband are'} working normally right now.",
                      ["If something is still slow or won't connect, turn it off and on again.",
                       "If it comes and goes, check again while it is happening."])
    return {"ok": not causes, "about": d["mac"] if d else None, "steps": steps, "verdict": head, "also": causes[1:3], "checked": now}


def _device(inv, d: dict, now: float, causes: list) -> dict:
    name, seen = d["name"], now - (d.get("last_seen") or 0)
    raw = (d.get("signals") or {}).get("router") or {}
    left = d.get("online") and raw.get("online") is False and seen > 150  # gone from the router's list, not yet called offline
    if d.get("online") and not left:
        return _step("device", name, "ok", "On the network")
    if inv._settle_until and not left:
        return _step("device", name, "unknown", "This app has only just started. Try again in five minutes")
    ago = _span(seen) if d.get("last_seen") else None
    step = _step("device", name, "bad", f"Not on the network for {ago}" if ago else "Never seen online")
    parent = inv.devices.get(inv.resolve(d.get("via") or d.get("mesh_parent") or ""))
    if parent and not parent.get("online") and not parent.get("is_router"):
        causes.append(_cause(f"{parent['name']} is offline", f"{name} connects through it, so it has lost its connection too.",
                             [f"Check that {parent['name']} has power and its lights are on.", "Unplug it for ten seconds, then plug it in again."],
                             open=parent["mac"]))
        return step
    peers = [o for o in inv.devices.values() if o is not d and d.get("room") and o.get("room") == d["room"] and not o.get("retired")]
    gone = [o for o in peers if not o.get("online") and o.get("last_seen") and abs(o["last_seen"] - (d.get("last_seen") or 0)) < TOGETHER]
    if gone and len(gone) * 2 >= len(peers):
        causes.append(_cause(f"Several things in the {d['room']} went off together",
                             f"{_join([name] + [o['name'] for o in gone])} disappeared within {TOGETHER // 60} minutes of each other, so they probably share a cause.",
                             [f"Check the power in the {d['room']}: a socket, an extension lead or a tripped switch.",
                              "If they share an extender or powerline adapter, unplug it for ten seconds."], sure=False))
        return step
    last = [r["total"] / r["n"] for r in inv.store.signals((d.get("last_seen") or now) - 3600, 900, inv.macs_of(d))] if d.get("last_seen") else []
    wake = bool(inv.can_wake(d)) and d.get("conn") == "wired"
    if last and last[-1] <= WEAK:
        causes.append(_cause(f"{name} probably lost the Wi-Fi", "Its signal was already weak just before it disappeared.",
                             ["Move it closer to the router and see if it comes back.",
                              "If it does, it needs a stronger signal where it normally is."], sure=False))
    else:
        causes.append(_cause(f"{name} is off or asleep", "The rest of your network can't see it, so the trouble is at the device.",
                             ["Check that it has power and is switched on."] +
                             (["Wake it up from here, if it allows that."] if wake else ["Check that its Wi-Fi is on and it is using your home network."]
                              if d.get("conn") != "wired" else ["Check the cable at both ends."]),
                             sure=False, **({"wake": d["mac"]} if wake else {})))
    return step


def _wifi(inv, d: dict, now: float, causes: list) -> dict:
    v = _rssi(d)
    if v is None:
        if d.get("indirect"):
            return _step("wifi", "Wi-Fi", "unknown", "It uses an extender, so its signal can't be seen")
        return _step("wifi", "Wi-Fi", "unknown", "The router didn't give its signal")
    band = d.get("conn") or "Wi-Fi"
    slots = [r["total"] / r["n"] for r in inv.store.signals(now - 86400, 900, inv.macs_of(d))]
    share = sum(s <= WEAK for s in slots) / len(slots) if len(slots) >= 8 else None
    if v > WEAK:
        if share is not None and share >= .25:
            causes.append(_cause("Its Wi-Fi comes and goes", f"The signal is fine now, but it was weak for {round(share * 100)}% of the last day.",
                                 ["If it moves around, it is probably used where the signal doesn't reach well.",
                                  "If it stays in one place, check what stands between it and the router: metal, mirrors, a closed cupboard."], sure=False, open=d["mac"]))
            return _step("wifi", "Wi-Fi", "warn", f"Fine now, weak for {round(share * 100)}% of the day")
        return _step("wifi", "Wi-Fi", "ok", f"{'Strong' if v >= -60 else 'Good'} signal, {band}")
    very = v <= VERY_WEAK
    near = [o["name"] for o in inv.devices.values() if o is not d and d.get("room") and o.get("room") == d["room"] and (_rssi(o) or 0) <= WEAK]
    fix = []
    if band.startswith(("5", "6")):
        fix.append(f"Connect it to the 2.4 GHz network if your router shows one. It reaches further than {band}.")
    fix.append("Move it, or whatever stands between it and the router: metal, mirrors and thick walls block the most.")
    fix.append(f"Add a Wi-Fi point near the {d['room']}. It would help {_join(near)} too." if near else "If it can take a cable, that solves it for good.")
    causes.append(_cause(f"{'Very weak' if very else 'Weak'} Wi-Fi" + (f" in the {d['room']}" if near else ""),
                         f"{d['name']} is too far from {'the mesh point' if d.get('mesh_parent') else 'the router'} to work well."
                         + (f" It has been like this {'all day' if share >= .95 else f'for {round(share * 100)}% of the last day'}." if share is not None and share >= .5 else ""),
                         fix, open=d["mac"]))
    return _step("wifi", "Wi-Fi", "bad" if very else "warn", f"{'Very weak' if very else 'Weak'} signal, {band}")


def _all_wifi(inv, causes: list) -> dict:
    on = [(o, v) for o in inv.devices.values() if not o.get("retired") and (v := _rssi(o)) is not None]
    if not on:
        return _step("wifi", "Wi-Fi", "unknown", "No signal readings yet")
    weak = [o for o, v in sorted(on, key=lambda x: x[1]) if v <= WEAK]
    if not weak:
        return _step("wifi", "Wi-Fi", "ok", f"Good for all {len(on)} devices on it" if len(on) > 1 else "Good signal")
    rooms = {o.get("room") for o in weak}
    where = f" in the {rooms.pop()}" if len(rooms) == 1 and None not in rooms else ""
    many = len(weak) * 2 >= len(on) and len(on) >= 4
    causes.append(_cause("Weak Wi-Fi all over the house" if many else f"Weak Wi-Fi{where}",
                         f"It affects {_join([o['name'] for o in weak])}. " + ("With so many at once, look at the router first." if many else "Everything else has a good signal."),
                         ["Check that the router stands in the open, upright and away from metal.", "Restart it if this is new."] if many else
                         ["Choose one of them above to see what would help it.", f"A Wi-Fi point{' near' + where[3:] if where else ' nearby'} would fix it for good."],
                         weak=True, many=many))
    return _step("wifi", "Wi-Fi", "warn", f"Weak for {len(weak)} of {len(on)} devices on it")


def _router(inv, f: dict, causes: list) -> dict:
    r = f["router"]
    if not r["ok"]:
        causes.append(_cause("Your router isn't answering", "Nothing in the house can reach the Internet without it.",
                             ["Check that it has power and its lights are on.", "Unplug it for ten seconds, plug it in again and give it three minutes.",
                              "If other things still work, check the cable between the router and the NAS."]))
        return _step("router", "Router", "bad", "Not answering")
    if r["lost"] >= .5 or (r["ms"] or 0) > SLOW_ROUTER * 1000:
        causes_text = "It answers, but slowly or only some of the time. It may be overloaded."
        causes.append(_cause("Your router is struggling", causes_text, ["Restart it: unplug it for ten seconds, then give it three minutes.",
                                                                       "If it keeps happening, check for a firmware update."], sure=False))
        return _step("router", "Router", "warn", "Slow to answer")
    return _step("router", "Router", "ok", "Answering normally")


def _broadband(inv, f: dict, causes: list, router_ok: bool) -> dict:
    n, line, name = f["net"], f["line"] or {}, "Broadband"
    state = line.get("state")
    if n is None:
        return _step("net", name, "unknown", "The Internet check is turned off")
    if not n["ok"]:
        if state == "down":
            causes.append(_cause("Your broadband line is down", "Your home network is fine. The line from your provider has lost its connection.",
                                 ["Check the phone cable at the provider's box.", "Lines often come back on their own, so give it ten minutes.",
                                  "If it stays down, call your provider and say the line has no sync."], dead=True))
            return _step("net", name, "bad", "The line is down")
        if router_ok:
            up = state == "up"
            causes.append(_cause("The Internet isn't getting through",
                                 f"Your router works, and the broadband line was up {_span(line['age'])} ago. The fault is probably at your provider." if up else
                                 "Your router works, but nothing beyond it answers.",
                                 ["Restart the provider's box: unplug it for ten seconds, then give it five minutes.",
                                  "If that doesn't help, check your provider's status page on mobile data, or call them."], sure=False, dead=True))
        return _step("net", name, "bad", "No answer from the Internet")
    if f["dns"] is False:
        causes.append(_cause("Websites can't be looked up", "The Internet answers, but names like example.com can't be turned into addresses. It looks like the Internet is down when it isn't.",
                             ["Restart the router: unplug it for ten seconds, then give it three minutes.",
                              "If it happens again, set another DNS server in the router, such as 9.9.9.9."], sure=False, dead=True))
        return _step("net", name, "bad", "Connected, but names can't be looked up")
    text = f"Answers in {n['ms']} ms"
    b = f["busy"]
    if b and state == "up":
        for way, label in (("down", "Downloads"), ("up", "Uploads")):
            if line.get(way) and b[way] / 1e6 >= FULL * line[way]:
                top, who = b.get("top"), ""
                if top and top[way] >= b[way] * .4 and top["mac"] in inv.devices:
                    who = f" {inv.devices[top['mac']]['name']} is using the most."
                causes.append(_cause("Your Internet connection is full", f"{label} are using {round(min(b[way] / 1e6, line[way]))} of {round(line[way])} Mbps, so everything else has to wait.{who}",
                                     ["Pause the big one, or let it finish."] + (["Uploads slow down everything. Look for a cloud backup or a camera."] if way == "up" else [])
                                     + ["Things will be quick again as soon as it stops."], **({"open": top["mac"]} if who else {})))
                return _step("net", name, "warn", f"Full: {round(min(b[way] / 1e6, line[way]))} of {round(line[way])} Mbps in use")
    recent = line.get("last_drop")
    if state == "up" and (line["drops"] >= MANY_DROPS or (recent is not None and recent < 900)):
        k = line["drops"]
        often = k >= MANY_DROPS
        causes.append(_cause("Your broadband keeps dropping" if often else "Your broadband has just dropped",
                             f"The line lost its connection {k} times in the last 24 hours. Your home network isn't the cause." if often else
                             f"The line came back about {_span(recent)} ago. Calls and streams will have been cut off.",
                             ["Check the phone cable and the filter at the provider's box."] +
                             ([f"Call your provider and say the line dropped {k} times in 24 hours."] if often else ["If it happens again today, call your provider."])))
        return _step("net", name, "warn", f"Dropped {k} time{'' if k == 1 else 's'} in 24 hours")
    if n["lost"] >= .25 or n["ms"] > SLOW_NET * 1000:
        causes.append(_cause("The Internet is slow to answer", "Your router answers quickly, so the delay is on the broadband side."
                             if router_ok else "The delay may come from the router or the broadband.",
                             ["Check whether something is downloading or uploading a lot.", "Restart the provider's box if it goes on for more than an hour."], sure=False))
        return _step("net", name, "warn", f"Slow: {n['ms']} ms" + (f", {round(n['lost'] * 100)}% lost" if n["lost"] >= .25 else ""))
    if state == "up" and line.get("margin") is not None and line["margin"] < NOISY:
        causes.append(_cause("Your broadband line is noisy", "It works now, but there is little to spare before it drops.",
                             ["Check the phone cable and the filter at the provider's box.", "If it starts dropping, call your provider and say the noise margin is low."], sure=False))
        return _step("net", name, "warn", "Working, but the line is noisy")
    if state == "up":
        text += ". No drops in 24 hours" if not line["drops"] else f". Dropped {line['drops']} time{'' if line['drops'] == 1 else 's'} in 24 hours"
    elif state == "down":
        text += ". The line monitor's last reading said the line was down"
    elif line.get("why"):
        text += f". {line['why']}"
    return _step("net", name, "ok", text)
