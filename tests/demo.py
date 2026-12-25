"""Try the app with a made-up home: python tests/demo.py, then open http://127.0.0.1:8099

Starts the fake router and the app together, on this computer only, with names, rooms, receipts and Wi-Fi
history filled in. Everything is kept in a temporary folder and starts afresh each time. Works on Windows too.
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
                  DATA_DIR=str(DATA), PORT=str(PORT), ALERT_WEBHOOK_URL="", APP_PASSWORD="", ROUTER_CERT_SHA256="")
sys.path[:0] = [str(Path(__file__).parents[1]), str(Path(__file__).parent)]

from aiohttp import web  # noqa: E402

import fake_asus  # noqa: E402
from app import server  # noqa: E402

P = fake_asus.P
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
    app = server.make_app()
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
