"""The inventory engine: merges what the router and the scanner see, classifies, keeps history."""

from __future__ import annotations

import asyncio
import ipaddress
import json
import logging
import time
from urllib.parse import urlsplit

import aiohttp

from . import discovery, fixes, naming
from .asus import AsusRouter, AuthError, CertChanged, LockedOut, RouterError, band_name, fmt_fp
from .belongings import Belongings, clean_own, merge_own
from .classify import GROUP_IDS, classify, model_text, wifi_only
from .settings import clean, web_url
from .store import Store

log = logging.getLogger("inventory")

try:
    from netaddr import EUI
except ImportError:  # pragma: no cover
    EUI = None


IMPORTANT = ["new", "ip", "cert", "approved", "forgot", "baseline", "back", "retired", "merged", "gap",
             "down", "up", "fix"]
SETTLE_SECONDS = 300      # after a start, collect who is there before logging anyone as online
ALERT_TITLES = {"back": "device is back", "down": "device offline", "up": "device back online", "test": "test alert"}
WEB_PORTS = {80: "http", 443: "https", 8080: "http", 8443: "https", 5000: "http", 5001: "https"}
GAP_SECONDS = 600         # off for longer than this is shown as time that was not monitored
SUGGEST_SECONDS = 86400   # a device you named at once can still turn out to be an old one
HANDOVER_SECONDS = 900    # the router may list an old address as online for a while after a device drops it
SAME_VISIT_SECONDS = 180  # a merged device keeps its current address until that one goes quiet this long


def span(seconds: float) -> str:
    m = int(seconds // 60)
    if m < 60:
        return f"{max(m, 1)} min"
    if m < 48 * 60:
        return f"{m // 60} h {m % 60} min" if m % 60 else f"{m // 60} h"
    return f"{m // 1440} days"


def _gap_text(start: float, end: float) -> str:
    a, b = time.localtime(start), time.localtime(end)
    if a[:3] == b[:3]:
        when = f"{time.strftime('%H:%M', a)}\u2013{time.strftime('%H:%M', b)}"
    else:
        when = f"from {a.tm_mday} {time.strftime('%b %H:%M', a)} to {b.tm_mday} {time.strftime('%b %H:%M', b)}"
    return f"Not monitored {when} ({span(end - start)})"


def _names(devs: list[dict]) -> str:
    names = sorted((display_name(d) for d in devs), key=str.lower)
    return ", ".join(names[:6]) + (f" and {len(names) - 6} more" if len(names) > 6 else "")


def oui_vendor(mac: str) -> str | None:
    if EUI is None or discovery.is_random_mac(mac):
        return None
    try:
        return EUI(mac).oui.registration().org.strip()
    except Exception:  # noqa: BLE001 - unregistered prefix
        return None


def display_name(d: dict) -> str:
    sig = d.get("signals") or {}
    r = sig.get("router") or {}
    md = sig.get("mdns") or {}
    sd = sig.get("ssdp") or {}
    for n in (d.get("label"), r.get("name"), (md.get("instances") or [None])[0], sig.get("ptr"),
              md.get("hostname"), sig.get("netbios"), sd.get("friendlyName")):
        if n and n.strip() and n.strip().upper() != d["mac"] and not n.strip().startswith("*"):
            return n.strip()
    if d.get("is_self"):
        return "This NAS (inventory scanner)"
    v = d.get("vendor") or ("Private address" if d.get("random_mac") else "Unknown")
    return f"{v.split(',')[0].split(' ')[0]} ·{d['mac'][-5:].replace(':', '')}"


class Inventory:
    def __init__(self, store: Store, cfg: dict):
        self.store = store
        self.things = Belongings(store, store.folder / "files")
        self.env = cfg  # from .env; what is changed in the page is kept in the database and wins
        self.saved: dict = json.loads(store.get_meta("settings") or "{}")
        self.cfg = {**cfg, **self.saved}
        self.alert_state = {"last": None, "error": None}
        self.devices: dict[str, dict] = store.load_devices()
        self.alias: dict[str, str] = {}  # MAC of a merged device -> MAC of the device it is part of
        for d in self.devices.values():
            for m in d.get("merged") or {}:
                self.alias[m] = d["mac"]
        for m in self.alias:
            self.devices.pop(m, None)
        self._begin_settling()
        self.router = AsusRouter(cfg["router_url"], cfg["router_user"], cfg["router_password"],
                                 pin=cfg["router_cert_sha256"], saved_pin=store.get_meta("router_cert") or "",
                                 on_pin=lambda p: store.set_meta("router_cert", p))
        self.router_host = urlsplit(cfg["router_url"]).hostname or ""
        self.info: dict = {}
        self.rstate = {"ok": None, "error": None, "fails": 0, "next_try": 0.0, "paused_until": 0.0,
                       "cert_pending": None, "last_ok": None, "last_clients": None}
        self.sstate = {"enabled": cfg["scan"], "error": None, "last": None, "found": 0, "subnet": None,
                       "running": False, "last_enrich": 0.0}
        self.subnet: ipaddress.IPv4Network | None = None
        self.local_ip = self.iface = self.local_mac = None
        self.baseline = store.get_meta("baseline_done") == "1"
        self.version = 1  # bumps whenever the device list changes, so the page can skip unchanged polls
        # live traffic
        self.viewer_ts = 0.0
        self.live: dict = {"ts": None, "ifaces": {}, "devices": {}, "device_traffic": cfg["device_traffic"]}
        self._prev_nd: tuple[float, dict] | None = None
        self._prev_tr: tuple[float, dict] | None = None
        self._tr_fails = 0
        self._tr_retry = 0.0
        self._alert_session: aiohttp.ClientSession | None = None

    # ================================================================ start-up
    def _begin_settling(self) -> None:
        """Nothing is online until it's seen again, but a restart is one line in the log, not one per device."""
        now = time.time()
        self._settle_back: set[str] = set()
        self._was_online = {m for m, d in self.devices.items() if d.get("online")}
        for d in self.devices.values():
            d["online"] = False
        self._settle_until = now + SETTLE_SECONDS if self.devices else 0.0
        self._restart_event = None
        if self.devices:
            alive = float(self.store.get_meta("alive") or 0) or max(d.get("last_seen") or 0 for d in self.devices.values())
            gap = now - alive > GAP_SECONDS
            self._restart_text = _gap_text(alive, now) if gap else f"Monitoring restarted after {span(max(now - alive, 0))} off"
            self._restart_event = self.store.add_event("gap" if gap else "restart", None, self._restart_text)["id"]

    def finish_settling(self) -> None:
        if not self._settle_until:
            return
        self._settle_until = 0.0
        on = {m for m, d in self.devices.items() if d.get("online")}
        parts = [f"{len(on)} online"]
        # new devices have their own line, and retired ones their own "is back" line
        back = [self.devices[m] for m in on - self._was_online if m in self._settle_back]
        gone = [self.devices[m] for m in self._was_online - on if m in self.devices]
        if back:
            parts.append(f"joined meanwhile: {_names(back)}")
        for d in gone:
            self.store.save_device(d)  # stored as offline now, so the next restart doesn't report it again
        if gone:
            parts.append(f"no longer seen: {_names(gone)}")
        self.store.update_event(self._restart_event, f"{self._restart_text}. " + "; ".join(parts))
        self.notify()

    # ================================================================ devices
    def resolve(self, mac: str) -> str:
        return self.alias.get(mac, mac)

    def macs_of(self, d: dict) -> list[str]:
        return [d["mac"], *(d.get("merged") or {})]

    def find(self, q: str) -> list[str]:
        """MACs of the devices whose current name, owner, room or address has every word of q."""
        words = q.lower().split()
        out = []
        for d in self.devices.values() if words else ():
            hay = " ".join(str(d.get(k) or "") for k in ("name", "label", "owner", "room", "ip", "mac")).lower()
            if all(w in hay for w in words):
                out += self.macs_of(d)
        return out

    @staticmethod
    def is_active(d: dict, mac: str) -> bool:
        """Is this the address a (merged) device is using now?"""
        return (d.get("active_mac") or d["mac"]) == mac

    def observe(self, mac: str, ip: str | None, source: str, ts: float, online: bool = True,
                router: dict | None = None) -> dict:
        d = self.devices.get(self.resolve(mac))
        switched = False
        if d is not None and d.get("merged") and online:
            seen = d.setdefault("mac_seen", {})
            seen[mac] = ts
            if not self.is_active(d, mac):
                if seen.get(d.get("active_mac") or d["mac"], 0) > ts - SAME_VISIT_SECONDS:
                    d["last_seen"] = max(d.get("last_seen") or 0, ts)
                    self.store.seen_ip(mac, ip, ts) if ip else None
                    return d  # e.g. a laptop on Wi-Fi and Ethernet at once: keep showing the one in use
                d["active_mac"], switched = mac, True
                d["random_mac"] = discovery.is_random_mac(mac)
        if d is None:
            d = {"mac": mac, "first_seen": ts, "last_seen": ts if online else 0, "ip": ip, "online": False,
                 "vendor": oui_vendor(mac) or (router or {}).get("vendor"),
                 "random_mac": discovery.is_random_mac(mac), "signals": {"router": router} if router else {},
                 "conn": (router or {}).get("conn") if online else None,
                 "label": None, "group_manual": None, "notes": "", "approved": False, "seen": {},
                 "owner": None, "room": None, "via": None, "retired": False}
            self.devices[mac] = d
            self._event("new", mac, f"New device: {display_name(d)}" + (f" at {ip}" if ip else "")
                        + ("" if online else " (from the router's history, offline)"), alert=online)
        if online:
            d["last_seen"] = max(d.get("last_seen") or 0, ts)
            d.setdefault("seen", {})[source] = ts
            if not d.get("online"):
                d["online"] = True
                down = d.pop("down", None)
                if down:
                    self._event("up", d["mac"], f"{display_name(d)} is back online after {span(ts - down)}", alert=True)
                elif d.get("retired"):
                    d["retired"] = False
                    self._event("back", d["mac"], f"{display_name(d)} is back on the network (it was retired)", alert=True)
                elif d.get("first_seen") != ts:
                    if ts < self._settle_until:
                        self._settle_back.add(d["mac"])
                    else:
                        self._event("online", d["mac"], f"{display_name(d)} came online")
        if ip and online:
            if d.get("ip") and d["ip"] != ip and not switched:
                self._event("ip", d["mac"], f"{display_name(d)} moved from {d['ip']} to {ip}")
            d["ip"] = ip
            self.store.seen_ip(mac, ip, ts)
        elif ip and not d.get("ip"):
            d["ip"] = ip
        return d

    def match_new(self) -> None:
        """Has a new device only changed its address? A clear match is merged, others are suggested.

        Runs after every pass, because names arrive late and the old address takes a while to go offline."""
        if self._settle_until:
            return  # just started: a device that hasn't been heard yet isn't gone
        for d in list(self.devices.values()):
            known = d.get("approved")  # never merged without asking, only suggested for a while
            late = known and time.time() - d["first_seen"] > SUGGEST_SECONDS
            if d.get("is_router") or d.get("is_self") or d.get("mesh_node") or (late and not d.get("maybe_same")):
                continue
            likely, clear = [], []
            for o in self.devices.values() if not late else ():
                if (o is d or o.get("online") or o.get("retired") or o.get("is_router") or o.get("is_self") or o.get("mesh_node")
                        or (o.get("last_seen") or 0) > d["first_seen"] + HANDOVER_SECONDS  # both in use: two devices
                        or o["first_seen"] >= d["first_seen"] or self._told_apart(d, o)):
                    continue
                private = d.get("random_mac") or o.get("random_mac")
                ports = any(discovery.adjacent(a, b) for a in self.macs_of(d) for b in self.macs_of(o))
                shared = naming.own_names(d) & naming.own_names(o)
                if not ports and not (private and shared):
                    continue
                likely.append(o)
                wired = d.get("conn") == o.get("conn") == "wired"
                sure = naming.has_owner if private else naming.is_distinct
                if o.get("approved") and not known and (private or wired) and any(sure(n) for n in shared):
                    clear.append(o)
            if len(clear) == 1:
                self.merge(d["mac"], clear[0]["mac"], auto=True)
                continue
            likely.sort(key=lambda o: o.get("last_seen") or 0, reverse=True)
            macs = [o["mac"] for o in likely[:3]]
            if macs != (d.get("maybe_same") or []):
                d["maybe_same"] = macs
                self.save(d)

    def _told_apart(self, a: dict, b: dict) -> bool:
        """You split these two before, so they are never matched again."""
        return any(m in (x.get("not_same") or []) for x, y in ((a, b), (b, a)) for m in self.macs_of(y))

    def reclassify(self, d: dict) -> None:
        d["auto"] = classify(d)
        d["model"] = model_text(d)
        d["name"] = display_name(d)
        d["poor_name"] = naming.is_poor(d, d["name"])
        d["suggest"] = naming.suggestions(d, d["name"]) if d["poor_name"] or not d.get("approved") else []
        d["noun"] = naming.noun(d, d["name"])
        d["indirect"] = d.get("conn") == "wired" and not d.get("via") and not d.get("is_router") and wifi_only(d)

    def other_network(self, d: dict) -> str | None:
        """The /24 of a device that isn't on the main network (a guest or IoT Wi-Fi), else None."""
        try:
            ip = ipaddress.ip_address(d.get("ip") or "")
            net = self.subnet or ipaddress.ip_network(f"{self.info['lan_ipaddr']}/{self.info['lan_netmask']}", strict=False)
        except (ValueError, KeyError):
            return None
        return None if ip in net else str(ipaddress.ip_network(f"{ip}/24", strict=False))

    def group_of(self, d: dict) -> str:
        g = d.get("group_manual")
        return g if g in GROUP_IDS else (d.get("auto") or {}).get("group", "unknown")

    def save(self, d: dict) -> None:
        self.reclassify(d)
        self.store.save_device(d)

    def update_device(self, mac: str, changes: dict) -> dict:
        d = self.devices[mac]
        own = clean_own(changes["own"]) if "own" in changes else None  # checked first, so a mistake changes nothing
        url = web_url(changes.get("url"))
        if "via" in changes:
            d["via"] = self._check_via(d, changes["via"])
        for k in ("owner", "room"):
            if k in changes:
                d[k] = " ".join(str(changes[k] or "").split())[:40] or None
        if "retired" in changes:
            want = bool(changes["retired"])
            if want and (d.get("is_router") or d.get("online")):
                raise ValueError("Only a device that is offline can be retired.")
            if want != bool(d.get("retired")):
                d["retired"] = want
                self._event("retired", mac, f"{display_name(d)} " + ("retired" if want else "is no longer retired"))
        if "watch" in changes:
            d["watch"] = bool(changes["watch"])
            d.pop("down", None)
            if d["watch"] and not d.get("online"):
                d["down"] = d.get("last_seen") or time.time()  # already off: nothing to report until it's back
        if "own" in changes:
            d["own"] = merge_own(d.get("own"), own)
        if "url" in changes:
            d["url"] = url or None
        if "label" in changes:
            d["label"] = (str(changes["label"] or "").strip()[:80]) or None
        if "group" in changes:
            g = changes["group"]
            d["group_manual"] = g if g in GROUP_IDS else None
        if "notes" in changes:
            d["notes"] = str(changes["notes"] or "")[:2000]
        if changes.get("other"):  # "it's another one": not any of the suggested devices
            d["not_same"] = [*(d.get("not_same") or []), *(d.get("maybe_same") or [])]
            d["maybe_same"] = None
        if "approved" not in changes and any(changes.get(k) for k in ("label", "owner", "room")):
            changes = {**changes, "approved": True}  # you wouldn't name a device you don't know
        if "approved" in changes:
            was = d.get("approved")
            d["approved"] = bool(changes["approved"])
            if d["approved"] and not was:
                self._event("approved", mac, f"{display_name(d)} approved")
        self.save(d)
        self.notify()
        return d

    def _check_via(self, d: dict, parent: str | None) -> str | None:
        """What a device plugs into or gets its Wi-Fi from. One level deep, so the map can always draw it."""
        if not parent:
            return None
        p = self.devices.get(self.resolve(str(parent).upper()))
        if p is None or p is d or p.get("is_router"):
            raise ValueError("Choose another device for \u201cconnected through\u201d.")
        if p.get("via"):
            raise ValueError(f"{display_name(p)} is itself connected through another device.")
        if any(o.get("via") == d["mac"] for o in self.devices.values()):
            raise ValueError("Other devices connect through this one, so it can't go behind another.")
        return p["mac"]

    def _repoint(self, old: str, new: str | None) -> None:
        for o in self.devices.values():
            if o.get("via") == old:
                o["via"] = new if new != o["mac"] else None
                self.save(o)

    def merge(self, src: str, dst: str, auto: bool = False) -> dict:
        """src is really dst (a new private MAC, or its other network card). Reversible with split()."""
        s, d = self.devices.get(src), self.devices.get(dst)
        if s is None or d is None or s is d:
            raise ValueError("Choose two different devices.")
        if s.get("is_router") or d.get("is_router") or s.get("is_self") or s.get("mesh_node"):
            raise ValueError("The router, mesh nodes and this NAS can't be merged into another device.")
        name = display_name(s)
        seen = {d["mac"]: d.get("last_seen") or 0, **(d.get("mac_seen") or {}),
                s["mac"]: s.get("last_seen") or 0, **(s.get("mac_seen") or {})}
        merged = {**(d.get("merged") or {}), **(s.get("merged") or {})}
        merged[src] = {k: v for k, v in s.items() if k not in ("merged", "mac_seen", "active_mac")}
        newer = (bool(s.get("online")), s.get("last_seen") or 0) > (bool(d.get("online")), d.get("last_seen") or 0)
        d["signals"] = {**(d.get("signals") or {}), **(s.get("signals") or {})} if newer else \
            {**(s.get("signals") or {}), **(d.get("signals") or {})}
        if newer:
            d["active_mac"] = s.get("active_mac") or src
            for k in ("ip", "conn", "mesh_parent", "online", "random_mac"):
                d[k] = s.get(k)
        d["watch"] = bool(d.get("watch") or s.get("watch"))
        d["own"] = {**(s.get("own") or {}), **(d.get("own") or {})}
        self.store.move_files(src, dst)
        if d.get("online") or not d["watch"]:
            d.pop("down", None)
        for k in ("label", "owner", "room", "notes", "group_manual", "vendor", "url"):
            d[k] = d.get(k) or s.get(k)
        d["first_seen"] = min(d["first_seen"], s["first_seen"])
        d["last_seen"] = max(d.get("last_seen") or 0, s.get("last_seen") or 0)
        d["approved"] = bool(d.get("approved") or s.get("approved"))
        d["retired"] = bool(d.get("retired") and s.get("retired"))
        d["merged"], d["mac_seen"] = merged, seen
        if not d.get("via") and s.get("via") != dst:
            d["via"] = s.get("via")
        del self.devices[src]
        for m in merged:
            self.alias[m] = dst
        self._repoint(src, dst)
        if d.get("via") and any(o.get("via") == dst for o in self.devices.values()):
            d["via"] = None
        d["maybe_same"] = None
        self.save(d)  # saved before src is deleted: a crash in between loses nothing
        self.store.delete_device(src, keep_history=True)
        self._event("merged", dst, f"{display_name(d)} is back with another address ({src[-5:]}), merged automatically" if auto
                    else f"{name} ({src[-5:]}) merged into {display_name(d)}")
        self.notify()
        return d

    def split(self, dst: str, src: str) -> dict:
        """Undo a merge: src becomes a device of its own again."""
        d = self.devices[dst]
        if src not in (d.get("merged") or {}):
            raise ValueError("That address isn't part of this device.")
        s = d["merged"].pop(src)
        self.alias.pop(src, None)
        s["not_same"] = [*(s.get("not_same") or []), dst]
        s.update(mac=src, online=False, maybe_same=None, own=None)  # purchase details and receipts stay with dst
        s["last_seen"] = max(s.get("last_seen") or 0, (d.get("mac_seen") or {}).pop(src, 0))
        if s.get("via") not in self.devices or self.devices[s["via"]].get("via"):
            s["via"] = None
        self.devices[src] = s
        if d.get("active_mac") == src:  # its other address is picked up again at the next pass
            d.update(active_mac=None, online=False, random_mac=discovery.is_random_mac(dst))
            old = self.store.ip_history([dst])
            d["ip"] = old[0]["ip"] if old else None
        self.save(s)
        self.save(d)
        self._event("merged", src, f"{display_name(s)} ({src[-5:]}) split from {display_name(d)}")
        self.notify()
        return d

    def forget(self, mac: str) -> None:
        d = self.devices.pop(mac, None)
        if d:
            for m in self.macs_of(d):
                self.alias.pop(m, None)
                self.store.delete_device(m)
            self.things.delete_files(mac)
            self._repoint(mac, None)
            self._event("forgot", mac, f"Removed {display_name(d)} from the inventory")

    def approve_all(self) -> int:
        n = 0
        for d in self.devices.values():
            if not d.get("approved"):
                d["approved"] = True
                self.save(d)
                n += 1
        if n:
            self._event("approved", None, f"Approved {n} devices")
        return n

    # ================================================================ events + alerts
    def _event(self, kind: str, mac: str | None, text: str, alert: bool = False) -> None:
        self.store.add_event(kind, mac, text)
        log.info("%s", text)
        wanted = self.cfg.get("alert_watch" if kind in ("down", "up") else "alert_new", True)
        if alert and wanted and self.baseline and self.cfg["alert_webhook"]:
            asyncio.get_event_loop().create_task(self._send_alert(kind, mac, text))

    async def _send_alert(self, kind: str, mac: str | None, text: str) -> None:
        for delay in (0, 60, 300):  # the Internet may be what just dropped
            await asyncio.sleep(delay)
            if not self.cfg["alert_webhook"] or not await self._webhook(kind, mac, text):
                return

    async def _webhook(self, kind: str, mac: str | None, text: str) -> str | None:
        """Send one alert. Returns what went wrong, or None."""
        url = self.cfg["alert_webhook"]
        title = ALERT_TITLES.get(kind, "new device")
        d = self.devices.get(mac or "", {})
        dev = {k: d.get(k) for k in ("mac", "ip", "vendor", "name", "conn")} if d else None
        if self._alert_session is None or self._alert_session.closed:
            self._alert_session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10))
        try:
            if "ntfy" in (urlsplit(url).hostname or ""):
                req = {"data": text.encode(), "headers": {
                    "Title": f"Home network: {title}", "Tags": "white_check_mark" if kind in ("up", "test") else "warning"}}
            else:  # Slack, Discord, Home Assistant and most others accept one of these keys
                req = {"json": {"text": text, "content": text, "title": title[0].upper() + title[1:],
                                "event": kind, "device": dev}}
            async with self._alert_session.post(url, allow_redirects=False, **req) as r:
                error = None if r.status < 300 else f"The alert address answered {r.status}" + (
                    " (it redirects: use the address it points to)" if r.status < 400 else "")
        except asyncio.TimeoutError:
            error = "The alert address didn't answer in time"
        except Exception as e:  # noqa: BLE001 - never put the address itself in the message: it can be a secret
            error = f"Couldn't reach the alert address ({type(e).__name__})"
        if error:
            log.warning("Alert not sent: %s", error)
        self.alert_state = {"last": time.time(), "error": error}
        self.notify()
        return error

    def change_settings(self, changes: dict) -> None:
        self.saved.update(clean(changes))
        self._store_settings()

    def reset_settings(self) -> None:
        self.saved = {}
        self._store_settings()

    def _store_settings(self) -> None:
        self.saved = {k: v for k, v in self.saved.items() if v != self.env.get(k)}
        self.store.set_meta("settings", json.dumps(self.saved))
        self.cfg = {**self.env, **self.saved}
        self.notify()

    # ================================================================ Wake-on-LAN and web pages
    def can_wake(self, d: dict) -> list[str]:
        """The addresses a wake-up signal can go to. A private MAC changes, and only Wi-Fi uses those."""
        return [m for m in self.macs_of(d) if not discovery.is_random_mac(m)]

    def wake(self, mac: str) -> None:
        d = self.devices[mac]
        macs = self.can_wake(d)
        if d.get("online"):
            raise ValueError("This device is already online.")
        if not macs:
            raise ValueError("This device uses a private MAC address, so it can't be woken over the network.")
        if not self.local_ip or not self.subnet or ipaddress.ip_address(self.local_ip) not in self.subnet:
            raise ValueError("This app isn't on the home network, so it can't send a wake-up signal.")
        try:
            discovery.wake(macs, str(self.subnet.broadcast_address), self.local_ip)
        except OSError as e:
            raise ValueError(f"The wake-up signal couldn't be sent: {e.strerror or e}") from None
        self._event("wake", mac, f"Sent a wake-up signal to {display_name(d)}")
        self.notify()

    def web_page(self, d: dict) -> str | None:
        """Where the device's own web page is: what you entered, or the first usual web port that was found open."""
        if d.get("url"):
            return d["url"]
        if d.get("is_router"):
            return self.env["router_url"]
        try:
            ip = ipaddress.ip_address(d.get("ip") or "")
        except ValueError:
            return None
        ports = (d.get("signals") or {}).get("ports") or []
        for port, scheme in WEB_PORTS.items():
            if port in ports:
                return f"{scheme}://{ip}" + ("" if port in (80, 443) else f":{port}")
        return None

    def notify(self) -> None:
        self.version += 1

    # ================================================================ router
    def router_allowed(self) -> bool:
        now = time.time()
        r = self.rstate
        return not r["cert_pending"] and now >= r["next_try"] and now >= r["paused_until"]

    def _router_ok(self) -> None:
        self.rstate.update(ok=True, error=None, fails=0, next_try=0.0, last_ok=time.time())

    def _router_fail(self, e: Exception) -> None:
        r = self.rstate
        r["fails"] += 1
        r["ok"] = False
        if isinstance(e, CertChanged):
            r["cert_pending"] = e.got
            delay = 0
        elif isinstance(e, LockedOut):
            delay = max(e.seconds, 300)
        elif isinstance(e, AuthError):
            delay = 1800  # wrong password: don't keep trying and trip the router's lockout
        else:
            delay = min(30 * 2 ** (r["fails"] - 1), 600)
        r["error"] = str(e) or type(e).__name__
        r["next_try"] = time.time() + delay
        log.warning("Router: %s (next try in %ss)", r["error"], delay)

    async def router_clients(self) -> None:
        if not self.info:
            self.info = await self.router.info()
            self._add_router_device()
        clients = await self.router.clients()
        now = time.time()
        router_mac = (self.info.get("label_mac") or "").upper()
        parents = {c["mesh_parent"] for c in clients if c.get("mesh_parent")} - {router_mac, ""}
        for c in clients:
            d = self.observe(c["mac"], c["ip"], "router", now, online=c["online"], router=c)
            if not self.is_active(d, c["mac"]):
                continue  # an old or second address of a merged device
            d.setdefault("signals", {})["router"] = c
            if c["online"]:
                d["conn"] = c["conn"]
                d["mesh_parent"] = c["mesh_parent"] if c["mesh_parent"] in parents else None
            if not d.get("vendor") and c.get("vendor"):
                d["vendor"] = c["vendor"]
            d["mesh_node"] = c["mac"] in parents
            self.save(d)
        self.store.add_signals([(d["mac"], r["rssi"], d.get("conn")) for d in self.devices.values()
                                if d.get("online") and d.get("conn") != "wired" and d.get("seen", {}).get("router") == now
                                and ((r := (d.get("signals") or {}).get("router") or {}).get("rssi") or 0) < 0], now)
        for d in list(self.devices.values()):
            if d.get("fix") and (d.get("seen") or {}).get("router") == now:
                fixes.reading(self, d, now)
                self.save(d)
        self.match_new()
        self.rstate["last_clients"] = now
        self.notify()

    def _add_router_device(self) -> None:
        mac = discovery.norm_mac(self.info.get("label_mac") or "")
        if not mac:
            return
        d = self.observe(mac, self.info.get("lan_ipaddr"), "router", time.time())
        d.update(is_router=True, conn="wired", approved=True)
        if not d.get("label"):
            d["label"] = f"ASUS {self.info.get('productid') or 'router'}"
        d["group_manual"] = d.get("group_manual") or "network"
        self.save(d)

    async def router_loop(self) -> None:
        while True:
            if self.router_allowed():
                try:
                    await self.router_clients()
                    self._router_ok()
                except RouterError as e:
                    self._router_fail(e)
                except Exception as e:  # noqa: BLE001
                    log.exception("Router read failed")
                    self._router_fail(e)
            await asyncio.sleep(self.cfg["clients_seconds"])

    # ================================================================ scanning
    def _setup_scan(self) -> None:
        target = self.router_host or "192.168.50.1"
        if self.cfg["subnet"]:
            try:
                target = str(next(ipaddress.ip_network(self.cfg["subnet"], strict=False).hosts()))
            except (ValueError, StopIteration):
                pass
        self.local_ip = discovery.local_ip_towards(target)
        if self.local_ip:
            self.iface, self.local_mac = discovery.iface_for_ip(self.local_ip)
        sub = self.cfg["subnet"]
        if not sub and self.info.get("lan_ipaddr") and self.info.get("lan_netmask"):
            sub = f"{self.info['lan_ipaddr']}/{self.info['lan_netmask']}"
        if not sub and self.local_ip:
            sub = f"{self.local_ip}/24"
        try:
            self.subnet = ipaddress.ip_network(sub, strict=False) if sub else None
        except ValueError:
            self.subnet = None
        self.sstate["subnet"] = str(self.subnet) if self.subnet else None
        if self.subnet and self.subnet.num_addresses > discovery.MAX_HOSTS + 2:
            self.sstate["error"] = f"{self.subnet} is large; only the first {discovery.MAX_HOSTS} addresses are scanned."
        if not self.cfg["scan"]:
            self.sstate.update(enabled=False, error=None)
        elif not self.local_ip or not self.subnet or ipaddress.ip_address(self.local_ip) not in self.subnet:
            self.sstate.update(enabled=False, error=(
                "Scanning is off: this container isn't on the home network "
                f"(its address is {self.local_ip or 'unknown'}). Use network_mode: host. "
                "Devices still come from the router's list."))

    async def scan_loop(self) -> None:
        # Give the router a moment, so its subnet and the router device are known first
        for _ in range(20):
            if self.info or self.rstate["error"]:
                break
            await asyncio.sleep(1)
        self._setup_scan()
        if self.local_mac and self.local_ip and self.sstate["enabled"]:
            d = self.observe(self.local_mac, self.local_ip, "scan", time.time())
            for o in self.devices.values():
                if o is not d and o.pop("is_self", None):  # the app has moved here from another machine
                    self.save(o)
            d["is_self"] = True
            d["approved"] = True
            d["conn"] = d.get("conn") or "wired"
            d["group_manual"] = d.get("group_manual") or "servers"
            self.save(d)
        while True:
            if self.sstate["enabled"]:
                try:
                    await self.scan_once()
                    self.sstate["error"] = None if self.subnet.num_addresses <= discovery.MAX_HOSTS + 2 else self.sstate["error"]
                except Exception as e:  # noqa: BLE001
                    log.exception("Scan failed")
                    self.sstate["error"] = f"Scan failed: {e}"
            try:
                await self.enrich()
            except Exception:  # noqa: BLE001
                log.exception("Discovery failed")
            if not self.baseline and (self.rstate["last_clients"] or self.sstate["last"]):
                self.baseline = True
                self.store.set_meta("baseline_done", "1")
                self._event("baseline", None, f"First inventory done: {len(self.devices)} devices. "
                                              "New devices from now on raise alerts.")
            self.notify()
            await asyncio.sleep(self.cfg["scan_seconds"])

    async def scan_once(self) -> None:
        self.sstate["running"] = True
        try:
            skip = {self.local_ip} if self.local_ip else set()
            found = await discovery.sweep(self.subnet, self.iface, skip)
        finally:
            self.sstate["running"] = False
        now = time.time()
        for ip, mac in found.items():
            self.save(self.observe(mac, ip, "scan", now))
        if self.resolve(self.local_mac or "") in self.devices:
            self.observe(self.local_mac, self.local_ip, "scan", now)
        self.sstate.update(last=now, found=len(found))

    async def enrich(self) -> None:
        """Names and service clues: cheap lookups for new/unnamed devices, multicast discovery every 15 min."""
        now = time.time()
        online = {d["ip"]: d for d in self.devices.values() if d.get("online") and d.get("ip")}
        if self.subnet:
            online = {ip: d for ip, d in online.items() if ipaddress.ip_address(ip) in self.subnet}
        stale = [ip for ip, d in online.items() if now - (d.get("enriched") or 0) > 6 * 3600]
        full = now - self.sstate["last_enrich"] > 900
        if not stale and not full:
            return
        dns_server = self.info.get("lan_ipaddr") or self.router_host
        tasks = {}
        if stale and dns_server:
            tasks["ptr"] = discovery.reverse_dns(stale, dns_server)
        if stale and self.cfg["netbios"]:
            tasks["netbios"] = discovery.netbios(stale)
        if full and self.cfg["mdns"] and self.sstate["enabled"]:
            unnamed = [ip for ip, d in online.items() if not (d.get("signals") or {}).get("mdns")]
            tasks["mdns"] = discovery.mdns(unnamed)
        if full and self.cfg["ssdp"] and self.sstate["enabled"] and self.subnet:
            tasks["ssdp"] = discovery.ssdp(self.subnet)
        results = dict(zip(tasks, await asyncio.gather(*tasks.values(), return_exceptions=True)))
        for key, res in results.items():
            if isinstance(res, Exception):
                log.warning("%s discovery failed: %s", key, res)
                continue
            for ip, val in res.items():
                d = online.get(ip)
                if d is not None:
                    d.setdefault("signals", {})[key] = val
        for ip in stale:
            online[ip]["enriched"] = now
        if self.cfg["port_probe"]:
            for ip in stale:
                d = online[ip]
                if "ports" not in d.get("signals", {}):
                    d["signals"]["ports"] = await discovery.port_probe(ip)
        if full:
            self.sstate["last_enrich"] = now
        for d in online.values():
            if self.devices.get(d["mac"]) is d:  # not merged into another one while the lookups ran
                self.save(d)
        self.match_new()

    async def probe_now(self, mac: str) -> list[int]:
        d = self.devices[mac]
        if not d.get("ip"):
            return []
        d.setdefault("signals", {})["ports"] = await discovery.port_probe(d["ip"])
        self.save(d)
        return d["signals"]["ports"]

    async def offline_loop(self) -> None:
        n = 0
        while True:
            await asyncio.sleep(30)
            now = time.time()
            self.store.set_meta("alive", str(now))
            if self._settle_until and now >= self._settle_until:
                self.finish_settling()
            if self.check_offline(now):
                self.notify()
            if n % 2880 == 0:  # at the start too: a NAS that is off every night never runs for a whole day
                self.store.prune(self.cfg["keep_days"])
            n += 1

    def check_offline(self, now: float) -> bool:
        changed = False
        # If nothing at all has been heard, the trouble is this app's own connection. Don't raise alarms about it.
        hearing = any(now - (d.get("last_seen") or 0) < 300 for d in self.devices.values()
                      if not d.get("is_self") and not d.get("is_router"))
        for d in self.devices.values():
            if d.get("is_router") and self.rstate["ok"]:
                d["last_seen"] = now
                continue
            gone = d.get("online") and now - (d.get("last_seen") or 0) > self.cfg["offline_after"]
            if gone:
                d["online"] = False
            alarm = (d.get("watch") and not d["online"] and not d.get("down") and not d.get("retired")
                     and hearing and not self._settle_until)
            if alarm:
                d["down"] = d.get("last_seen") or now
                self._event("down", d["mac"], f"{display_name(d)} is offline (last seen {span(now - d['down'])} ago)", alert=True)
            elif gone:
                self._event("offline", d["mac"], f"{display_name(d)} went offline")
            if gone or alarm:
                self.store.save_device(d)
                changed = True
        return changed

    # ================================================================ live traffic
    async def traffic_loop(self) -> None:
        while True:
            if time.time() - self.viewer_ts < self.cfg["idle_traffic_seconds"] and self.router_allowed():
                try:
                    await self.sample_traffic()
                    self._router_ok()
                except RouterError as e:
                    self._router_fail(e)
                except Exception as e:  # noqa: BLE001
                    log.exception("Traffic read failed")
                    self._router_fail(e)
                await asyncio.sleep(self.cfg["live_seconds"])
            else:
                self._prev_nd = self._prev_tr = None
                await asyncio.sleep(1)

    def _hub(self, iface: str) -> str | None:
        if iface == "INTERNET":
            return "wan"
        if iface == "WIRED":
            return "wired"
        if iface.startswith("WIRELESS") and iface[8:].isdigit():
            return band_name(str(int(iface[8:]) + 1), self.info.get("productid") or "")
        return None

    async def sample_traffic(self) -> None:
        now = time.time()
        nd = await self.router.netdev()
        ifaces = {}
        if self._prev_nd:
            t0, prev = self._prev_nd
            dt = max(now - t0, 0.5)
            for name, cur in nd.items():
                hub = self._hub(name)
                if not hub or name not in prev:
                    continue
                rx = _delta(prev[name].get("rx"), cur.get("rx")) * 8 / dt
                tx = _delta(prev[name].get("tx"), cur.get("tx")) * 8 / dt
                # WAN: rx is download. LAN/Wi-Fi: the router transmits what devices download.
                ifaces[hub] = {"down": rx, "up": tx} if hub == "wan" else {"down": tx, "up": rx}
        self._prev_nd = (now, nd)
        devices = {}
        mode = self.cfg["device_traffic"]
        state = self.live.get("device_traffic")
        if mode != "off" and (state != "unavailable" or now >= self._tr_retry):
            try:
                tr = await self.router.traffic()
                if not tr:
                    raise RouterError("empty")
                if self._prev_tr:
                    t0, prev = self._prev_tr
                    dt = max(now - t0, 0.5)
                    for mac, (tx, rx) in tr.items():
                        if mac in prev:
                            r = devices.setdefault(self.resolve(mac), {"down": 0.0, "up": 0.0})
                            r["down"] += _delta(prev[mac][0], tx) * 8 / dt
                            r["up"] += _delta(prev[mac][1], rx) * 8 / dt
                self._prev_tr = (now, tr)
                state, self._tr_fails = "on", 0
            except (RouterError, ValueError) as e:
                if isinstance(e, (AuthError, CertChanged, LockedOut)):
                    raise
                self._tr_fails += 1
                if self._tr_fails >= 2 or mode == "auto":
                    state = "unavailable"
                    self._tr_retry = now + 600
                    self._prev_tr = None
        else:
            state = "off" if mode == "off" else state
        self.live = {"ts": now, "ifaces": ifaces, "devices": devices, "device_traffic": state}

    # ================================================================ lifecycle
    async def run(self) -> None:
        await asyncio.gather(self.router_loop(), self.scan_loop(), self.offline_loop(), self.traffic_loop())

    async def close(self) -> None:
        self.store.set_meta("alive", str(time.time()))
        await self.router.logout()
        if self._alert_session:
            await self._alert_session.close()

    def pause_router(self, minutes: int) -> None:
        self.rstate["paused_until"] = time.time() + minutes * 60
        asyncio.get_event_loop().create_task(self.router.logout())

    def resume_router(self) -> None:
        self.rstate.update(paused_until=0.0, next_try=0.0)

    def trust_cert(self) -> str | None:
        got = self.rstate.get("cert_pending")
        if not got or self.router.pin_fixed:
            return None
        self.router.pin = got
        self.store.set_meta("router_cert", got)
        self.rstate.update(cert_pending=None, next_try=0.0, error=None)
        self._event("cert", None, f"Trusted the router's new certificate {fmt_fp(got)}")
        return got


def _delta(a, b) -> float:
    if a is None or b is None:
        return 0.0
    d = b - a
    if d < 0:
        d += 2 ** 32 if a < 2 ** 32 else 2 ** 64  # counter wrapped
        if d > 2 ** 31:  # more likely the counter was reset (router reboot)
            return 0.0
    return float(d)
