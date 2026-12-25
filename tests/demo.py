"""Try the app with a made-up home: python tests/demo.py, then open http://127.0.0.1:8099

Starts the fake router and the app together, on this computer only, with names, rooms, receipts and Wi-Fi
history filled in. To see what "What's wrong?" says about a fault, open http://127.0.0.1:8099/demo/<fault>:
fine, line, drops, provider, full, slow, names, router, powerline, asleep or unwatched.
To see how a Wi-Fi fix turns out, start one on a weak device (the soundbar), then open /demo/early, /demo/helped, /demo/nohelp or
/demo/undone. Everything is kept in a temporary folder and starts afresh each time. Works on Windows too.
"""

import asyncio
import os
import random
import sys
import tempfile
import time
import types
from datetime import date, timedelta
from pathlib import Path

try:
    import fcntl  # noqa: F401
except ImportError:  # Windows. Only the network scan needs it, and that is off here.
    sys.modules["fcntl"] = types.ModuleType("fcntl")

ROUTER_PORT, PORT = int(os.environ.get("ROUTER_PORT", "8444")), int(os.environ.get("PORT", "8099"))
DATA = Path(tempfile.mkdtemp(prefix="inventory-demo-"))
os.environ.update(ROUTER_URL=f"http://127.0.0.1:{ROUTER_PORT}", ROUTER_USER="admin", ROUTER_PASSWORD="pw", SCAN="0",
                  DATA_DIR=str(DATA), PORT=str(PORT), LINE_MONITOR_URL=f"http://127.0.0.1:{PORT}/demo/monitor", ALERT_WEBHOOK_URL="", APP_PASSWORD="", ROUTER_CERT_SHA256="")
sys.path[:0] = [str(Path(__file__).parents[1]), str(Path(__file__).parent)]

from aiohttp import web  # noqa: E402

import fake_asus  # noqa: E402
from app import doctor, server  # noqa: E402

P = fake_asus.P
fake_asus.WEAK[P + "42"] = -82  # a weak device on 5 GHz
# mac: name, group, owner, room
HOME = {
    P + "10": ("Family NAS", "servers", None, "Office"),
    P + "11": ("Media server", "servers", None, "Office"),
    P + "20": ("Sam's laptop", "computers", "Sam", "Office"),
    P + "21": ("Alex's laptop", "computers", "Alex", None),
    P + "22": ("Desktop PC", "computers", None, "Office"),
    "DA:A1:19:5C:3E:01": ("Sam's phone", "phones", "Sam", None),
    "6E:4B:7C:21:90:AA": ("Alex's phone", "phones", "Alex", None),
    "A6:21:0F:88:12:34": ("Kids' tablet", "phones", "Kids", "Living room"),
    "AE:21:0F:88:12:35": ("Old tablet", "phones", None, None),
    P + "40": ("Living room TV", "media", None, "Living room"),
    P + "41": ("Bedroom TV", "media", None, "Bedroom"),
    P + "42": ("Soundbar", "media", None, "Living room"),
    P + "43": ("Games console", "media", "Kids", "Living room"),
    P + "50": ("Lamp plug", "smarthome", None, "Living room"),
    P + "51": ("Heater plug", "smarthome", None, "Bedroom"),
    P + "52": ("Hall light", "smarthome", None, "Hall"),
    P + "53": ("Thermostat", "smarthome", None, "Hall"),
    P + "54": ("Garden sensor", "smarthome", None, "Garden"),
    P + "55": ("Smart home hub", "smarthome", None, "Office"),
    P + "60": ("Garage camera", "cameras", None, "Garage"),
    P + "61": ("Hall camera", "cameras", None, "Hall"),
    P + "62": ("Garden camera", "cameras", None, "Garden"),
    P + "70": ("Printer", "printers", None, "Office"),
    fake_asus.MESH_MAC: ("Upstairs mesh node", None, None, "Bedroom"),
    P + "03": ("Powerline adapter", None, None, "Garage"),
}
PDF = b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj 2 0 obj<</Type/Pages/Kids[]/Count 0>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF"


# ---------------------------------------------------------------- faults to try. Nothing here touches a real network.
FAULTS = ("fine", "line", "drops", "provider", "full", "slow", "names", "router", "powerline", "asleep", "unwatched")
AWAY = {"powerline": {P + "03", P + "56"}, "asleep": {P + "22"}}  # out of the router's list
fault = "fine"


async def knock(host, port, tries=4):
    await asyncio.sleep(0.6)
    if host == "127.0.0.1":
        return [None, None] if fault == "router" else [0.003] * tries
    if fault in ("line", "provider", "router"):
        return [None, None]
    return [0.31, 0.28, 1.4, 0.35][:tries] if fault == "slow" else [0.014, 0.012, 0.019, 0.013][:tries]


async def names_work(server_):
    return fault not in ("names", "line", "provider", "router")


def monitor() -> dict:
    now = time.time()
    return {"now": now, "poll_seconds": 300, "router": {"stopped_since": now - 4 * 86400 if fault == "unwatched" else None},
            "current": {"ts": now - 120, "status": "Down" if fault == "line" else "Up", "ds_rate": 80 if fault == "full" else 500,
                        "us_rate": 100, "ds_nm": 9.5},
            "drops": [{"down_ts": now - 4000, "up_ts": now - 3900}] if fault == "drops" else [],
            "counts": {"h24": 6 if fault == "drops" else 0}}


FIXES = ("early", "helped", "nohelp", "undone")


async def fix_outcome(inv, what: str) -> None:
    """Move every fix being tried on in time, as if the readings since then had said this."""
    for d in inv.devices.values():
        f = d.get("fix")
        if not f:
            continue
        good, moved = what in ("early", "helped"), what != "undone"
        v = -58 if good else round(f["before"]["avg"])
        n = 20 if what == "early" else 300
        fake_asus.WEAK[d["mac"]] = v
        if f["kind"] == "band" and moved:
            fake_asus.BAND[d["mac"]] = "1"
        f.update(at=time.time() - (1200 if what == "early" else 90000), off=0 if moved else n)
        if moved:
            f.update(n=n, total=v * n, weak=n * (v <= -75))
    await inv.router_clients()


@web.middleware
async def demo_pages(request, handler):
    global fault
    what = request.path.removeprefix("/demo/")
    if what == "monitor/api/status":
        return web.json_response(monitor())
    if request.path.startswith("/demo/") and what in FIXES:
        await fix_outcome(request.app["inv"], what)
        raise web.HTTPFound("/")
    if request.path.startswith("/demo/") and what in FAULTS:
        fault = what
        inv = request.app["inv"]
        fake_asus.OFFLINE = {"AE:21:0F:88:12:35"} | AWAY.get(fault, set())
        for d in inv.devices.values():  # as if it had happened a while ago
            if d["mac"] in AWAY.get(fault, ()):
                d.update(online=False, last_seen=time.time() - 1500)
        if fault == "powerline":
            inv.update_device(P + "56", {"via": P + "03"})
        await inv.router_clients()
        request.app["doctor"].at = 0
        raise web.HTTPFound("/")
    return await handler(request)


async def fill(inv) -> None:
    while not inv.rstate["last_clients"]:
        await asyncio.sleep(0.2)
    for mac, (name, group, owner, room) in HOME.items():
        if mac in inv.devices:
            inv.update_device(mac, {"label": name, "group": group, "owner": owner, "room": room, "approved": True})
    ago = lambda days: (date.today() - timedelta(days=days)).isoformat()  # noqa: E731
    inv.update_device(P + "40", {"own": {"maker": "Demo", "model": "D-55", "serial": "SN-0040", "shop": "Demo Store",
                                         "price": 799.0, "bought": ago(340), "warranty": ago(-25)}, "notes": "Wall bracket is in the garage."})
    inv.things.add_file(P + "40", "TV receipt.pdf", PDF)
    inv.update_device(P + "10", {"watch": True, "own": {"price": 420.0, "bought": ago(200), "warranty": ago(-530)}})
    for name, cat, room, price, bought, years in (("Washing machine", "appliance", "Kitchen", 549.0, 700, 5),
                                                  ("Mountain bike", "sport", "Garage", 890.0, 400, 2),
                                                  ("Coffee machine", "kitchen", "Kitchen", 129.5, 900, 2)):
        it = inv.things.save_item(None, {"name": name, "category": cat, "room": room, "own": {
            "price": price, "bought": ago(bought), "warranty": ago(bought - 365 * years)}})
        if cat == "appliance":
            inv.things.add_file(f"item-{it['id']}", "Manual.pdf", PDF)
    now = time.time()
    for d in list(inv.devices.values()):
        v = ((d.get("signals") or {}).get("router") or {}).get("rssi")
        if v and d.get("conn") != "wired":
            for q in range(96):
                inv.store.add_signals([(d["mac"], int(v + random.randint(-4, 4)), d["conn"])], now - q * 900)
    inv.baseline = True
    inv.notify()


async def main() -> None:
    doctor.knock, doctor.names_work, doctor.REUSE = knock, names_work, 0
    app = server.make_app()
    app.middlewares.append(demo_pages)
    app.on_startup.append(server.on_start)
    app.on_cleanup.append(server.on_stop)
    runners = []
    for a, port in ((fake_asus.make_app(), ROUTER_PORT), (app, PORT)):
        r = web.AppRunner(a, access_log=None)
        await r.setup()
        await web.TCPSite(r, "127.0.0.1", port).start()
        runners.append(r)
    await fill(app["inv"])
    print(f"Demo: http://127.0.0.1:{PORT}   (Ctrl+C to stop)", flush=True)
    try:
        await asyncio.Event().wait()
    finally:
        for r in reversed(runners):
            await r.cleanup()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
