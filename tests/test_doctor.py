"""What's wrong?: every fault it can name, and the times it has to say it doesn't know.

    python -m pytest tests
"""

import asyncio
import json
import time

from aiohttp import web

from app import doctor
from test_inventory import inventory, see

NOW = time.time()
A, B, C, D = (f"10:1D:42:00:00:0{n}" for n in "ABCD")
UP = {"state": "up", "age": 60, "down": 100.0, "up": 20.0, "margin": 9.0, "drops": 0, "last_drop": None}


def facts(**kw):
    return {"router": {"ok": True, "ms": 3, "lost": 0.0}, "net": {"ok": True, "ms": 14, "lost": 0.0}, "dns": True, "line": dict(UP), "busy": None, **kw}


DOWN = {"ok": False, "ms": None, "lost": 1.0}


def add(inv, mac, name, room=None, rssi=-50, conn="5 GHz", online=True, ago=0, **kw):
    d = see(inv, mac, f"192.168.50.{int(mac[-1], 16) + 100}", NOW - ago, name, conn)
    d.update(room=room, online=online, last_seen=NOW - ago, **kw)
    d["signals"]["router"].update(rssi=rssi if conn != "wired" else None, online=online)
    d["conn"] = conn
    return d


def home():
    """A home where nothing is wrong, past the settling time."""
    cm = inventory()
    inv = cm.__enter__()()
    inv._settle_until = 0
    inv.rstate["last_clients"] = NOW
    add(inv, A, "Laptop", "Office")
    add(inv, B, "TV", "Lounge", conn="wired")
    return cm, inv


def ask(change=None, mac=None, **f):
    cm, inv = home()
    try:
        if change:
            change(inv)
        r = doctor.diagnose(inv, facts(**f), inv.devices[mac] if mac else None, NOW)
        json.dumps(r)
        return r
    finally:
        cm.__exit__(None, None, None)


def title(*a, **kw):
    return ask(*a, **kw)["verdict"]["title"]


def test_all_well():
    for mac in (None, A, B):
        r = ask(mac=mac)
        assert r["ok"] and r["verdict"]["title"] == "Nothing looks wrong", r
        assert [s["state"] for s in r["steps"]] == ["ok"] * len(r["steps"])
        assert [s["key"] for s in r["steps"]] == (["device"] if mac else []) + ["wifi", "router", "net"]


def test_router_down_is_the_only_cause():
    r = ask(router=DOWN, net=DOWN, dns=False, line={"state": "unknown", "why": "x"}, mac=A)
    assert r["verdict"]["title"] == "Your router isn't answering" and not r["also"]
    assert all(s["state"] != "ok" for s in r["steps"])  # old readings aren't passed off as current


def test_old_readings():
    def stale(i):
        i.rstate["last_clients"] = NOW - 1000
        add(i, A, "Laptop", "Office", rssi=-88, ago=1000)
    r = ask(stale, A)
    assert [s["state"] for s in r["steps"]] == ["unknown", "unknown", "ok", "ok"] and r["ok"] and "Wi-Fi" in r["verdict"]["text"]
    # the scan still sees who is there, even when the router's list can't be read
    r = ask(lambda i: (stale(i), i.sstate.update(last=NOW), i.devices[A].update(last_seen=NOW)), A)
    assert [s["state"] for s in r["steps"]] == ["ok", "unknown", "ok", "ok"]


def test_broadband_faults():
    assert title(net=DOWN, dns=False, line={**UP, "state": "down"}) == "Your broadband line is down"
    r = ask(net=DOWN, dns=False)
    assert r["verdict"]["title"] == "The Internet isn't getting through" and "provider" in r["verdict"]["text"] and not r["verdict"]["sure"]
    r = ask(net=DOWN, dns=False, line=None)
    assert "line was up" not in r["verdict"]["text"]
    assert title(dns=False) == "Websites can't be looked up"
    assert title(line={**UP, "drops": 5, "last_drop": 7000}) == "Your broadband keeps dropping"
    assert title(line={**UP, "drops": 1, "last_drop": 300}) == "Your broadband has just dropped"
    assert title(line={**UP, "margin": 1.5}) == "Your broadband line is noisy"
    assert title(net={"ok": True, "ms": 400, "lost": 0.0}) == "The Internet is slow to answer"
    assert title(net={"ok": True, "ms": 20, "lost": 0.5}) == "The Internet is slow to answer"
    r = ask(line={**UP, "drops": 1, "last_drop": 40000})
    assert r["ok"] and "Dropped 1 time in" in r["steps"][-1]["text"]


def test_full_line_names_the_device():
    busy = {"down": 95e6, "up": 1e6, "top": {"mac": A, "down": 80e6, "up": 0.0}}
    r = ask(busy=busy)
    assert r["verdict"]["title"] == "Your Internet connection is full" and "Laptop is using the most" in r["verdict"]["text"]
    assert ask(busy={**busy, "down": 50e6})["ok"]
    assert ask(busy=busy, line=None)["ok"]  # without the line's speed there is nothing to compare with
    assert "Uploads" in ask(busy={"down": 1e6, "up": 19e6, "top": None})["verdict"]["text"]


def test_unknown_is_never_fine():
    r = ask(net=None)
    assert r["ok"] and r["verdict"]["title"] == "Nothing wrong that I can see" and "broadband" in r["verdict"]["text"]
    r = ask(line={"state": "unknown", "why": "Line monitoring has been off since 21 Dec"})
    assert "off since 21 Dec" in r["steps"][-1]["text"]


def test_wifi_faults():
    r = ask(lambda i: i.devices[A]["signals"]["router"].update(rssi=-88), A)
    assert r["verdict"]["title"] == "Very weak Wi-Fi" and "2.4 GHz" in r["verdict"]["fix"][0] and r["steps"][1]["state"] == "bad"

    def on_24(i):
        add(i, A, "Laptop", "Office", rssi=-80, conn="2.4 GHz")
        add(i, C, "Plug", "Office", rssi=-79, conn="2.4 GHz")
    r = ask(on_24, A)
    assert r["verdict"]["title"] == "Weak Wi-Fi in the Office" and "Plug" in r["verdict"]["fix"][-1]
    assert not any("2.4 GHz network" in x for x in r["verdict"]["fix"])
    r = ask(on_24)
    assert r["verdict"]["title"] == "Weak Wi-Fi in the Office" and r["verdict"]["weak"]
    # a dead connection matters more than a weak signal, which matters more than a slow line
    assert ask(on_24, A, net=DOWN, line=None)["also"][0]["title"] == "Weak Wi-Fi in the Office"
    assert ask(on_24, line={**UP, "drops": 5})["also"][0]["title"].startswith("Weak Wi-Fi")  # for the whole home, the line comes first
    r = ask(on_24, A, net={"ok": True, "ms": 400, "lost": 0.0})
    assert r["verdict"]["title"].startswith("Weak") and r["also"][0]["title"] == "The Internet is slow to answer"

    def patchy(i):
        for q in range(20):
            i.store.add_signals([(A, -82 if q % 2 else -60, "5 GHz")], NOW - 900 * (q + 1))
    assert title(patchy, A) == "Its Wi-Fi comes and goes"


def test_device_that_is_away():
    gone = dict(online=False, ago=1500)
    r = ask(lambda i: add(i, A, "Laptop", "Office", **gone), A)
    assert r["verdict"]["title"] == "Laptop is off or asleep" and not r["verdict"].get("wake") and "25 minutes" in r["steps"][0]["text"]
    assert [s["key"] for s in r["steps"]] == ["device", "router", "net"]
    assert ask(lambda i: add(i, B, "TV", "Lounge", conn="wired", **gone), B)["verdict"]["wake"] == B

    def behind(i):
        add(i, C, "Powerline", conn="wired", **gone)
        add(i, B, "TV", "Lounge", conn="wired", via=C, **gone)
    r = ask(behind, B)
    assert r["verdict"]["title"] == "Powerline is offline" and r["verdict"]["open"] == C

    def together(i):
        for m, n in ((A, "Laptop"), (C, "Lamp"), (D, "Plug")):
            add(i, m, n, "Office", **gone)
    assert title(together, A) == "Several things in the Office went off together"

    def faded(i):
        i.store.add_signals([(A, -86, "5 GHz")], NOW - 1600)
        add(i, A, "Laptop", "Office", **gone)
    assert title(faded, A) == "Laptop probably lost the Wi-Fi"
    # gone from the router's list a moment ago, though not called offline yet
    assert title(lambda i: (add(i, A, "Laptop", ago=300), i.devices[A]["signals"]["router"].update(online=False)), A) == "Laptop is off or asleep"

    def starting(i):
        add(i, A, "Laptop", **gone)
        i._settle_until = NOW + 200
    r = ask(starting, A)
    assert r["steps"][0]["state"] == "unknown" and r["ok"]
    r = ask(lambda i: add(i, B, "TV", conn="wired", watch=True, down=NOW - 1500, **gone))
    assert r["steps"][0]["text"] == "TV is offline" and r["verdict"]["title"] == "TV is off or asleep"


def test_line_monitor_readings():
    def j(**kw):
        return {"now": NOW, "poll_seconds": 300, "router": {}, "current": {"ts": NOW - 100, "status": "Up", "ds_rate": 100, "us_rate": 20, "ds_nm": 9},
                "drops": [], "counts": {"h24": 0}, **kw}
    assert doctor.line_state(j())["state"] == "up"
    assert doctor.line_state(j(current={"ts": NOW - 100, "status": "Initializing"}))["state"] == "down"
    # an "Up" from before monitoring stopped, or simply an old one, must not count
    assert doctor.line_state(j(router={"stopped_since": NOW - 9e5}))["state"] == "unknown"
    assert doctor.line_state(j(router={"paused_until": NOW + 60}))["state"] == "unknown"
    assert doctor.line_state(j(current={"ts": NOW - 5000, "status": "Up"}))["state"] == "unknown"
    assert doctor.line_state(j(current=None))["state"] == "unknown"
    assert doctor.line_state(j(drops=[{"down_ts": None, "up_ts": NOW - 200}], counts={"h24": 1}))["last_drop"] == 200


def test_measuring():
    s = doctor.score([0.01, 0.02, 1.2, None])
    assert s["ok"] and s["ms"] == 15 and s["lost"] == .5
    assert not doctor.score([None, None])["ok"] and not doctor.score([])["ok"]

    async def go():
        async def bad(_):
            return web.Response(text="[]", content_type="application/json")
        app = web.Application()
        app.router.add_get("/api/status", bad)
        r = web.AppRunner(app)
        await r.setup()
        site = web.TCPSite(r, "127.0.0.1", 0)
        await site.start()
        port = site._server.sockets[0].getsockname()[1]
        try:
            assert all(t is not None for t in await doctor.knock("127.0.0.1", port, 2))
            # one address that never answers is not counted against the connection
            n = await doctor.internet([("127.0.0.1", port), ("127.0.0.1", 1)])
            assert n["ok"] and n["lost"] == 0
            assert (await doctor.internet([("127.0.0.1", 1)]))["ok"] is False
            assert await doctor.internet([]) is None
            assert "understood" in (await doctor.read_line(f"http://127.0.0.1:{port}"))["why"]
            assert "answering" in (await doctor.read_line("http://127.0.0.1:1"))["why"]
            assert await doctor.read_line("") is None
        finally:
            await r.cleanup()
    asyncio.run(go())


def test_settings():
    from app.config import hosts
    from app.settings import clean
    assert hosts("1.1.1.1:443, 9.9.9.9") == [("1.1.1.1", 443), ("9.9.9.9", 443)] and hosts("") == []
    assert clean({"line_monitor": "http://192.168.50.10:8087/"}) == {"line_monitor": "http://192.168.50.10:8087"}
    for bad in ("javascript:alert(1)", "http://user:pw@host/"):
        try:
            clean({"line_monitor": bad})
        except ValueError:
            continue
        raise AssertionError(bad)


def test_starts_with_the_device_that_asks():
    from aiohttp.test_utils import TestClient, TestServer

    from app import server
    cm, inv = home()

    async def go():
        async def facts_now():
            return facts()
        app = web.Application()
        app["inv"], app["doctor"] = inv, doctor.Doctor(inv)
        app["doctor"].gather = facts_now
        app.router.add_post("/api/check", server.h_check)
        async with TestClient(TestServer(app)) as c:
            async def about(mac):
                r = await c.post("/api/check", json={"mac": mac})
                return r.status, (await r.json()).get("about")
            assert await about("") == (200, None)  # not a device it knows: the whole home
            inv.devices[A]["ip"] = "127.0.0.1"
            assert await about("") == (200, A)
            assert await about("home") == (200, None)
            assert await about(B.lower()) == (200, B)
            assert (await about("00:00:00:00:00:99"))[0] == 404
    try:
        asyncio.run(go())
    finally:
        cm.__exit__(None, None, None)
