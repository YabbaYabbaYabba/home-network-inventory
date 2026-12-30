"""Checks for parsing, classification and the router client (against the fake router).

    python -m pytest tests          # or: python tests/test_inventory.py
"""

import asyncio
import os
import struct
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from aiohttp import web  # noqa: E402

from app import asus, dnsmsg  # noqa: E402
from app.classify import classify  # noqa: E402
from app.discovery import is_random_mac, norm_mac  # noqa: E402


# ---------------------------------------------------------------- parsing

def test_trailing_comma_json():
    assert asus.parse_json('{"productid":"RT-AXDEMO",}') == {"productid": "RT-AXDEMO"}


def test_clientlist():
    data = {"get_clientlist": {
        "AA:BB:CC:00:11:22": {"mac": "AA:BB:CC:00:11:22", "name": "iPhone", "nickName": "My phone",
                              "ip": "192.168.50.10", "isWL": "2", "isOnline": "1", "rssi": "-51",
                              "curTx": "866", "curRx": "", "vendor": "Apple", "amesh_papMac": ""},
        "maclist": ["AA:BB:CC:00:11:22"], "ClientAPILevel": "2"}}
    (c,) = asus.parse_clientlist(data)
    assert c["name"] == "My phone" and c["router_name"] == "iPhone"
    assert c["conn"] == "5 GHz" and c["online"] and c["rssi"] == -51 and c["link_tx"] == 866.0
    assert c["link_rx"] is None


def test_band_names():
    assert asus.band_name("0") == "wired"
    assert asus.band_name("3", "RT-AXDEMO") == "5 GHz-2"
    assert asus.band_name("3", "GT-AXE11000") == "6 GHz"


def test_netdev_and_traffic():
    nd = asus.parse_netdev({"netdev": {"INTERNET_rx": "0x10", "INTERNET_tx": "0x20", "WIRED_rx": "5", "junk": "x"}})
    assert nd == {"INTERNET": {"rx": 16, "tx": 32}, "WIRED": {"rx": 5}}
    tr = asus.parse_traffic('array_statistics = [["aa:bb:cc:dd:ee:ff", "100", "200"], [\'11:22:33:44:55:66\', 1, 2]];')
    assert tr == {"AA:BB:CC:DD:EE:FF": (100, 200), "11:22:33:44:55:66": (1, 2)}


def test_counter_delta():
    from app.inventory import _delta
    assert _delta(100, 150) == 50
    assert _delta(2 ** 32 - 10, 5) == 15          # 32-bit wrap
    assert _delta(10 ** 12, 100) == 0             # reset after a reboot


def test_macs():
    assert norm_mac("aa-bb-cc-dd-ee-ff") == "AA:BB:CC:DD:EE:FF"
    assert norm_mac("00:00:00:00:00:00") is None
    assert is_random_mac("DA:A1:19:5C:3E:01") and not is_random_mac("3C:22:FB:10:20:30")


# ---------------------------------------------------------------- DNS / NetBIOS

def _answer(qname: str, rtype: int, rdata: bytes) -> bytes:
    hdr = struct.pack("!HHHHHH", 7, 0x8400, 0, 1, 0, 0)
    return hdr + dnsmsg.encode_name(qname) + struct.pack("!HHIH", rtype, 1, 120, len(rdata)) + rdata


def test_dns_parse():
    pkt = _answer("10.50.168.192.in-addr.arpa", dnsmsg.PTR, dnsmsg.encode_name("nas.lan"))
    rec = dnsmsg.parse(pkt)["records"][0]
    assert rec["data"] == "nas.lan"
    txt = bytes([7]) + b"md=Echo" + bytes([4]) + b"flag"
    rec = dnsmsg.parse(_answer("x._googlecast._tcp.local", dnsmsg.TXT, txt))["records"][0]
    assert rec["data"] == {"md": "Echo", "flag": ""}


def test_dns_pointer_loop_is_rejected():
    hdr = struct.pack("!HHHHHH", 1, 0, 0, 1, 0, 0)
    try:
        dnsmsg.parse(hdr + b"\xc0\x0c")  # pointer to itself
    except ValueError:
        return
    raise AssertionError("loop not detected")


def test_nbstat():
    name = b"DESKTOP-7K2Q9LP".ljust(15) + b"\x00" + struct.pack("!H", 0x0400)
    group = b"WORKGROUP".ljust(15) + b"\x00" + struct.pack("!H", 0x8400)
    rdata = bytes([2]) + group + name + b"\0" * 6
    pkt = struct.pack("!HHHHHH", 5, 0x8400, 0, 1, 0, 0) + dnsmsg.NBSTAT_NAME + \
        struct.pack("!HHIH", 0x21, 1, 0, len(rdata)) + rdata
    assert dnsmsg.parse_nbstat(pkt) == "DESKTOP-7K2Q9LP"


# ---------------------------------------------------------------- classification

def dev(name="", vendor="", conn="wired", mac="00:11:22:33:44:55", **signals):
    return {"mac": mac, "vendor": vendor, "conn": conn, "random_mac": is_random_mac(mac),
            "signals": {"router": {"name": name, "conn": conn}, **signals}}


def test_classify_examples():
    cases = [
        (dev("NAS-1", "Synology Incorporated"), "servers"),
        (dev("MacBook-Pro", "Apple, Inc.", "5 GHz"), "computers"),
        (dev("iPhone", "", "5 GHz", mac="DA:A1:19:5C:3E:01"), "phones"),
        (dev("", "", "5 GHz", mac="DA:A1:19:5C:3E:01"), "phones"),
        (dev("", "Espressif Inc.", "2.4 GHz"), "smarthome"),
        (dev("BRW008077112233", "Brother industries, LTD.", "5 GHz"), "printers"),
        (dev("Reolink-Garden", "Reolink Innovation Limited", "2.4 GHz"), "cameras"),
        (dev("", "Google, Inc.", "5 GHz", mdns={"services": ["_googlecast._tcp"], "txt": {"md": "Chromecast"}}), "media"),
        (dev("", "Google, Inc.", "5 GHz", mdns={"services": ["_googlecast._tcp"], "txt": {"md": "Google Nest Mini"}},
             ), "media"),
        (dev("", "", "wired", mdns={"services": ["_ipp._tcp"]}), "printers"),
        (dev("", "", "5 GHz", mdns={"services": ["_hap._tcp"]}), "smarthome"),
        (dev("", "Apple, Inc.", "wired", mdns={"services": ["_airplay._tcp"], "txt": {"model": "AppleTV14,1"}}), "media"),
        (dev("mystery"), "unknown"),
        (dev("KL50", "TP-LINK TECHNOLOGIES CO.,LTD.", "2.4 GHz"), "smarthome"),
        (dev("P100", "TP-Link Corporation Limited"), "smarthome"),
        (dev("Tapo_C200", "TP-Link Corporation Limited", "2.4 GHz"), "cameras"),
        (dev("Archer-C80", "TP-LINK TECHNOLOGIES CO.,LTD."), "network"),
    ]
    for d, want in cases:
        got = classify(d)
        assert got["group"] == want, (d["signals"]["router"]["name"], d["vendor"], got)
    assert classify(cases[11][0])["kind"] == "Apple TV"


# ---------------------------------------------------------------- router client vs. fake router

async def _with_fake(fn, tls=False):
    import fake_asus
    fake_asus.STATS.update(logins=0, bad_logins=0, requests=0)
    fake_asus.TOKENS.clear()
    runner = web.AppRunner(fake_asus.make_app())
    await runner.setup()
    ctx = fake_asus.self_signed() if tls else None
    site = web.TCPSite(runner, "127.0.0.1", 0, ssl_context=ctx)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]
    try:
        await fn(f"{'https' if tls else 'http'}://127.0.0.1:{port}", fake_asus)
    finally:
        await runner.cleanup()


def test_router_session_reuse_and_relogin():
    async def body(url, fake):
        r = asus.AsusRouter(url, "admin", "pw")
        info = await r.info()
        assert info["productid"] == "RT-AXDEMO"
        clients = await r.clients()
        assert len(clients) >= 20
        await r.netdev()
        assert len(await r.traffic()) >= 20
        assert fake.STATS["logins"] == 1               # one login, token reused
        fake.TOKENS.clear()                            # router drops the session
        await r.clients()
        assert fake.STATS["logins"] == 2               # logged in again once
        await r.logout()
    asyncio.run(_with_fake(body))


def test_wrong_password_is_not_retried():
    async def body(url, fake):
        r = asus.AsusRouter(url, "admin", "wrong")
        try:
            await r.clients()
        except asus.AuthError as e:
            assert "Wrong router username or password" in str(e)
        else:
            raise AssertionError("expected AuthError")
        assert fake.STATS["logins"] == 1
        await r.logout()
    asyncio.run(_with_fake(body))


def test_certificate_pinning():
    async def body(url, fake):
        saved = {}
        r = asus.AsusRouter(url, "admin", "pw", on_pin=lambda p: saved.setdefault("pin", p))
        await r.info()
        assert len(saved["pin"]) == 64                  # trusted on first use
        await r.logout()
        bad = asus.AsusRouter(url, "admin", "pw", saved_pin="00" * 32)
        try:
            await bad.info()
        except asus.CertChanged as e:
            assert e.got == saved["pin"]
        else:
            raise AssertionError("a changed certificate must be refused")
        await bad.logout()
    asyncio.run(_with_fake(body, tls=True))


def test_inventory_end_to_end():
    async def body(url, fake):
        from app.inventory import Inventory
        from app.store import Store
        cfg = {"router_url": url, "router_user": "admin", "router_password": "pw", "router_cert_sha256": "",
               "device_traffic": "auto", "scan": False, "netbios": False, "mdns": False, "ssdp": False,
               "port_probe": False, "subnet": "", "alert_webhook": "", "offline_after": 600, "keep_days": 30,
               "clients_seconds": 60, "scan_seconds": 120, "live_seconds": 3, "idle_traffic_seconds": 60}
        with tempfile.TemporaryDirectory() as d:
            inv = Inventory(Store(Path(d) / "t.db"), cfg)
            await inv.router_clients()
            assert any(x.get("is_router") for x in inv.devices.values())
            mesh = inv.devices[fake.MESH_MAC]
            assert mesh["mesh_node"] and inv.group_of(mesh) == "network"
            assert inv.devices["6E:4B:7C:21:90:AA"]["mesh_parent"] == fake.MESH_MAC
            sig = {r["mac"] for r in inv.store.signals(0, 900)}
            assert fake.P + "62" in sig and fake.P + "10" not in sig and "AE:21:0F:88:12:35" not in sig  # wired, offline
            await inv.sample_traffic()
            await asyncio.sleep(1.1)
            await inv.sample_traffic()
            assert inv.live["ifaces"]["wan"]["down"] > 0
            assert inv.live["device_traffic"] == "on" and inv.live["devices"]
            # manual group wins, and survives a reload
            inv.update_device(fake.P + "10", {"group": "computers", "label": "Backup box"})
            again = Inventory(Store(Path(d) / "t.db"), cfg)
            dd = again.devices[fake.P + "10"]
            assert again.group_of(dd) == "computers" and dd["label"] == "Backup box"
            await inv.close()
            await again.close()
            inv.store.db.close()
            again.store.db.close()
    asyncio.run(_with_fake(body))


# ---------------------------------------------------------------- owners, rooms, merging, retiring, restarts

A, B, C = "DA:A1:19:00:00:01", "DA:A1:19:00:00:02", "00:11:22:00:00:03"


@contextmanager
def inventory():
    from app.inventory import Inventory
    from app.store import Store
    cfg = {"router_url": "http://127.0.0.1:1", "router_user": "admin", "router_password": "pw",
           "router_cert_sha256": "", "device_traffic": "auto", "scan": False, "alert_webhook": "", "subnet": ""}
    with tempfile.TemporaryDirectory() as tmp:
        stores = []

        def start():
            stores.append(Store(Path(tmp) / "t.db"))
            inv = Inventory(stores[-1], cfg)
            inv.info = {"lan_ipaddr": "192.168.50.1", "lan_netmask": "255.255.255.0"}
            return inv
        try:
            yield start
        finally:
            for s in stores:
                s.db.close()


def see(inv, mac, ip, ts, name=None, conn="5 GHz"):
    r = {"name": name, "conn": conn} if name else None
    d = inv.observe(mac, ip, "router", ts, router=r)
    inv.save(d)
    return d


def kinds(inv, kind):
    return [e["text"] for e in inv.store.events(500, kinds=[kind])]


def refused(fn, *a):
    try:
        fn(*a)
    except ValueError:
        return
    raise AssertionError("should have been refused")


def test_important_events_survive_a_busy_log():
    with inventory() as start:
        s = start().store
        s.add_event("new", C, "New device")
        for i in range(400):
            s.add_event("online", C, str(i))
        assert [e["text"] for e in s.events(150, kinds=["new"])] == ["New device"]
        page = s.events(150)
        older = s.events(150, before=page[-1]["id"])
        assert older[0]["id"] == page[-1]["id"] - 1 and len(older) == 150


def test_event_search():
    with inventory() as start:
        inv = start()
        now = time.time()
        see(inv, A, "192.168.50.2", now, "iPad")
        see(inv, B, "192.168.50.3", now, "Watch")
        inv.update_device(A, {"label": "Sam's tablet"})
        find = lambda q, **k: [e["text"] for e in inv.store.events(50, text=q, text_macs=inv.find(q), **k)]  # noqa: E731
        assert any("iPad" in t for t in find("sam tablet"))        # logged under its old name, found by its new one
        assert find("watch") and not any("iPad" in t for t in find("watch"))
        assert find("%") == [] and find("_") == [] and find("nothing here") == []
        assert find("watch", macs=[A]) == []


def test_gap_text():
    from app.inventory import _gap_text
    day = time.mktime((2026, 12, 21, 1, 0, 0, 0, 0, -1))
    assert _gap_text(day, day + 8 * 3600) == "Not monitored 01:00\u201309:00 (8 h)"
    assert _gap_text(day - 7200, day) == "Not monitored from 20 Dec 23:00 to 21 Dec 01:00 (2 h)"


def test_restart_is_one_line():
    with inventory() as start:
        inv = start()
        now = time.time()
        for m, ip, n in ((A, "192.168.50.2", "One"), (B, "192.168.50.3", "Two"), (C, "192.168.50.4", "Three")):
            see(inv, m, ip, now - 9000, n)
        inv.devices[B]["online"] = False
        inv.save(inv.devices[B])
        inv.store.set_meta("alive", str(now - 8 * 3600))
        inv = start()
        assert not any(d["online"] for d in inv.devices.values())
        see(inv, A, "192.168.50.2", now)
        see(inv, B, "192.168.50.3", now)
        inv.finish_settling()
        assert kinds(inv, "online") == []
        (text,) = kinds(inv, "gap")
        assert text.startswith("Not monitored ")
        assert text.endswith("(8 h). 2 online; joined meanwhile: Two; no longer seen: Three")
        again = start()                       # Three is old news at the next restart
        for m, ip in ((A, "192.168.50.2"), (B, "192.168.50.3")):
            see(again, m, ip, now)
        again.finish_settling()
        assert kinds(again, "gap")[0].endswith("(8 h). 2 online")
        see(inv, C, "192.168.50.4", now + 1)  # after settling, it's normal news again
        assert kinds(inv, "online") == ["Three came online"]


def test_merge_follows_the_new_mac_and_splits_again():
    with inventory() as start:
        inv = start()
        now = time.time()
        see(inv, A, "192.168.50.2", now - 90000, "iPad")
        inv.update_device(A, {"label": "Sam's iPad", "owner": "Sam", "approved": True})
        inv.devices[A]["online"] = False
        see(inv, B, "192.168.50.3", now, "iPad")
        inv.match_new()                               # just "iPad" could be anyone's: suggested, not merged
        assert inv.devices[B]["maybe_same"] == [A]
        d = inv.merge(B, A)
        assert B not in inv.devices and d["name"] == "Sam's iPad" and d["online"] and d["ip"] == "192.168.50.3"
        assert d["active_mac"] == B and d["approved"]

        inv = start()                                  # survives a restart, and B doesn't come back as new
        see(inv, B, "192.168.50.3", now + 60)
        assert list(inv.devices) == [A] and len(kinds(inv, "new")) == 2
        see(inv, A, "192.168.50.2", now + 70)          # both at once: keeps the one in use, no "moved" noise
        assert inv.devices[A]["ip"] == "192.168.50.3" and kinds(inv, "ip") == []
        see(inv, A, "192.168.50.2", now + 1000)        # B has gone quiet: switch
        assert inv.devices[A]["ip"] == "192.168.50.2" and kinds(inv, "ip") == []
        assert {r["ip"] for r in inv.store.ip_history(inv.macs_of(inv.devices[A]))} == {"192.168.50.2", "192.168.50.3"}

        inv.split(A, B)
        assert set(inv.devices) == {A, B} and inv.devices[A]["owner"] == "Sam"
        assert set(start().devices) == {A, B}
        refused(inv.merge, A, A)


OLD, NEW = "DA:00:00:00:00:11", "DA:00:00:00:00:12"
PORT1, PORT2 = "3C:22:FB:00:00:0F", "3C:22:FB:00:00:10"


def returns(start, old, new, name, conn="5 GHz", gone=3600, new_name=None):
    """A known device, gone for a while, and a new address that joins now."""
    inv = start()
    inv._settle_until = 0
    now = time.time()
    see(inv, old, "192.168.50.2", now - 90000, name, conn)
    inv.update_device(old, {"label": "Known", "owner": "Sam"})
    see(inv, old, "192.168.50.2", now - gone, name, conn)
    inv.devices[old]["online"] = False
    see(inv, new, "192.168.50.3", now, new_name or name, conn)
    return inv, now


def test_clear_match_is_merged():
    for old, new, name, conn in ((OLD, NEW, "Sams-iPhone", "5 GHz"), (PORT1, PORT2, "NAS1A2B3C", "wired"),
                                 (PORT1, NEW, "Sams-iPhone", "5 GHz")):
        with inventory() as start:
            inv, now = returns(start, old, new, name, conn)
            inv.match_new()
            assert list(inv.devices) == [old] and inv.devices[old]["name"] == "Known"
            assert inv.devices[old]["approved"] and inv.devices[old]["ip"] == "192.168.50.3"
            assert kinds(inv, "merged") == [f"Known is back with another address ({new[-5:]}), merged automatically"]
            see(inv, new, "192.168.50.3", now + 60)
            assert len(kinds(inv, "new")) == 2          # not announced again
            inv.split(old, new)                         # a wrong merge stays undone, also after a restart
            for i in (inv, start()):
                i._settle_until = 0
                i.devices[old]["online"] = False
                i.match_new()
                assert set(i.devices) == {old, new} and not i.devices[new]["maybe_same"]


def test_unclear_match_is_only_suggested():
    for old, new, name, conn in ((OLD, NEW, "iPhone", "5 GHz"), (OLD, NEW, "Galaxy-S25", "5 GHz"),
                                 (OLD, NEW, "CPH2451", "5 GHz"), (OLD, NEW, "Samsung-Galaxy-S25", "5 GHz"),
                                 (PORT1, PORT2, "SmartPlug-X", "2.4 GHz")):
        with inventory() as start:
            inv, _ = returns(start, old, new, name, conn)
            inv.match_new()
            assert set(inv.devices) == {old, new} and inv.devices[new]["maybe_same"] == [old], name


def test_no_match():
    with inventory() as start:                          # unrelated factory addresses, even with the same name
        inv, _ = returns(start, PORT1, C, "NAS1A2B3C", "wired")
        inv.match_new()
        assert C in inv.devices and not inv.devices[C].get("maybe_same")
    with inventory() as start:                          # the old one is used again after the new one joined
        inv, now = returns(start, OLD, NEW, "Sams-iPhone")
        see(inv, OLD, "192.168.50.2", now + 1800, "Sams-iPhone")
        inv.match_new()
        inv.devices[OLD]["online"] = False
        inv.match_new()
        assert set(inv.devices) == {OLD, NEW} and not inv.devices[NEW].get("maybe_same")
    with inventory() as start:                          # two known devices fit: ask
        inv, now = returns(start, OLD, NEW, "Sams-iPhone")
        see(inv, B, "192.168.50.9", now - 80000, "Sams-iPhone")
        inv.update_device(B, {"approved": True})
        inv.devices[B]["online"] = False
        inv.match_new()
        assert inv.devices[NEW]["maybe_same"] == [OLD, B]
    with inventory() as start:                          # not while it is still collecting who is there
        inv, now = returns(start, OLD, NEW, "Sams-iPhone")
        inv._settle_until = now + 60
        inv.match_new()
        assert NEW in inv.devices


def test_match_waits_for_the_name_and_the_old_address():
    with inventory() as start:
        inv, now = returns(start, OLD, NEW, "Sams-iPhone", gone=30, new_name="unknown")
        inv.devices[OLD]["online"] = True
        inv.match_new()
        assert NEW in inv.devices
        inv.devices[NEW]["signals"]["router"] = {"name": "Sams-iPhone", "conn": "5 GHz"}
        inv.match_new()
        assert NEW in inv.devices                       # the old address is still listed
        inv.devices[OLD]["online"] = False
        inv.match_new()
        assert list(inv.devices) == [OLD]


def test_only_an_owners_name_is_proof():
    from app.naming import has_owner
    for n in ("sams-iphone", "robin-s-s25", "alex's laptop", "zo\u00e9\u2019s ipad", "mackenzies-iphone", "esperanzas-iphone", "sams-mbp"):
        assert has_owner(n), n
    for n in ("iphone", "ipad", "galaxy-s25", "galaxy-s-25", "samsung-galaxy-s25", "samsung-sm-s931b", "cph2451", "rmx3363", "m2101k6g",
              "xiaomi-pad-7", "oneplus-12", "oneplus-phone", "nexus-5x", "nexus-tablet", "asus-phone", "windows-pc", "windows-phone",
              "lenovo-tab-m10", "surface-pro", "moto-g-plus-5", "vivo-s-1", "redmi-note-10s", "iphone-plus", "desktop-ab12cd"):
        assert not has_owner(n), n


def test_a_router_nickname_doesnt_hide_the_real_name():
    with inventory() as start:
        inv, _ = returns(start, OLD, NEW, "Sams-iPhone")
        inv.devices[OLD]["signals"]["router"] = {"name": "Dad phone", "router_name": "Sams-iPhone", "conn": "5 GHz"}
        inv.match_new()
        assert list(inv.devices) == [OLD]
    with inventory() as start:                          # the maker's name isn't a name: these ports could be two boxes
        inv, _ = returns(start, PORT1, PORT2, "Example", "wired")
        for m in (PORT1, PORT2):
            inv.devices[m]["vendor"] = "Example Networks Ltd"
        inv.match_new()
        assert set(inv.devices) == {PORT1, PORT2} and inv.devices[PORT2]["maybe_same"] == [PORT1]


def test_a_device_named_at_once_is_still_suggested():
    with inventory() as start:
        inv, now = returns(start, OLD, NEW, "Sams-iPhone", gone=30)
        inv.devices[OLD]["online"] = True
        inv.match_new()
        inv.update_device(NEW, {"label": "Sam's phone"})
        inv.devices[OLD]["online"] = False
        inv.match_new()
        d = inv.devices[NEW]
        assert d["approved"] and d["maybe_same"] == [OLD]     # asked, not merged
        inv.update_device(NEW, {"other": True})
        inv.match_new()
        assert not d["maybe_same"]                            # "it's another one" is remembered
        d["not_same"] = None
        inv.match_new()
        assert d["maybe_same"] == [OLD]
        d["first_seen"] = now - 90000 + 1                     # and it stops asking after a day
        inv.match_new()
        assert not d["maybe_same"]


def test_naming_a_device_means_you_know_it():
    with inventory() as start:
        inv = start()
        see(inv, A, "192.168.50.2", time.time())
        assert not inv.update_device(A, {"notes": "?"})["approved"]
        assert not inv.update_device(A, {"label": ""})["approved"]
        assert inv.update_device(A, {"label": "Lamp"})["approved"]
        assert not inv.update_device(A, {"approved": False})["approved"]


def test_retire_and_come_back():
    with inventory() as start:
        inv = start()
        now = time.time()
        see(inv, C, "192.168.50.4", now, "Old-NAS")
        refused(inv.update_device, C, {"retired": True})   # still online
        inv.devices[C]["online"] = False
        inv.update_device(C, {"retired": True})
        assert start().devices[C]["retired"]
        see(inv, C, "192.168.50.4", now + 5)
        assert not inv.devices[C]["retired"] and len(kinds(inv, "back")) == 1


def test_watched_device():
    with inventory() as start:
        inv = start()
        now = time.time()
        inv.cfg["offline_after"] = 600
        for m, ip, n in ((A, "192.168.50.2", "NAS"), (B, "192.168.50.3", "Phone"), (C, "192.168.50.4", "TV")):
            see(inv, m, ip, now, n)
        inv._settle_until = 0
        inv.update_device(A, {"watch": True})
        see(inv, C, "192.168.50.4", now + 700)
        inv.check_offline(now + 700)
        assert kinds(inv, "down") == ["NAS is offline (last seen 11 min ago)"]      # said once, and only for the NAS
        assert kinds(inv, "offline") == ["Phone went offline"]
        inv.check_offline(now + 730)
        assert len(kinds(inv, "down")) == 1 and start().devices[A]["down"]          # nor again after a restart
        see(inv, A, "192.168.50.2", now + 1300)
        assert kinds(inv, "up") == ["NAS is back online after 21 min"] and not inv.devices[A].get("down")
        inv.check_offline(now + 9000)                                               # nothing heard at all: our own fault
        assert not inv.devices[A]["online"] and len(kinds(inv, "down")) == 1
        see(inv, C, "192.168.50.4", now + 9100)
        inv.check_offline(now + 9100)                                               # others are there, so it really is off
        assert len(kinds(inv, "down")) == 2
        inv.update_device(B, {"watch": True})                                       # already off when chosen
        inv.check_offline(now + 9110)
        assert len(kinds(inv, "down")) == 2


def test_watched_device_gone_during_a_restart():
    with inventory() as start:
        inv = start()
        now = time.time()
        inv.cfg["offline_after"] = 600
        see(inv, A, "192.168.50.2", now - 9000, "NAS")
        see(inv, C, "192.168.50.4", now - 9000, "TV")
        inv.update_device(A, {"watch": True})
        inv = start()
        inv.cfg["offline_after"] = 600
        see(inv, C, "192.168.50.4", now)
        inv.check_offline(now)
        assert kinds(inv, "down") == []                  # still finding out who is there
        inv.finish_settling()
        inv.check_offline(now)
        assert len(kinds(inv, "down")) == 1


def test_settings():
    from app.settings import clean, web_url
    with inventory() as start:
        inv = start()
        inv.change_settings({"scan_seconds": 300, "alert_webhook": "https://ntfy.sh/demo", "mdns": False})
        again = start()
        assert again.cfg["scan_seconds"] == 300 and again.cfg["alert_webhook"].endswith("/demo") and not again.cfg["mdns"]
        again.reset_settings()
        assert start().cfg["alert_webhook"] == "" and start().saved == {}
    for bad in ({"scan_seconds": 5}, {"scan_seconds": "300"}, {"scan_seconds": True}, {"mdns": 1}, {"router_password": "x"},
                {"alert_webhook": "javascript:alert(1)"}, {"alert_webhook": "ftp://x"}):
        refused(clean, bad)
    for bad in ("javascript:alert(1)", "http://", "http://a b", "http://user:pw@host/", "http://x:99999/", 'http://x/"'):
        refused(web_url, bad)
    assert web_url(" http://192.168.50.250:9999/ ") == "http://192.168.50.250:9999/"


def test_alert_webhook():
    async def body():
        got = []

        async def hook(request):
            got.append(await request.json())
            return web.Response(status=204 if request.path == "/ok" else 302, headers={"Location": "/ok"})
        app = web.Application()
        app.router.add_post("/{x}", hook)
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        port = site._server.sockets[0].getsockname()[1]
        with inventory() as start:
            inv = start()
            inv.baseline = True
            inv.change_settings({"alert_webhook": f"http://127.0.0.1:{port}/ok"})
            see(inv, A, "192.168.50.2", time.time(), "NAS")
            inv._event("down", A, "NAS is offline", alert=True)
            inv._event("offline", A, "not an alert")
            await asyncio.sleep(0.4)
            assert sorted(g["event"] for g in got) == ["down", "new"] and inv.alert_state["error"] is None
            inv.change_settings({"alert_watch": False})
            inv._event("down", A, "NAS is offline", alert=True)
            await asyncio.sleep(0.2)
            assert len(got) == 2
            inv.change_settings({"alert_webhook": f"http://127.0.0.1:{port}/secret-topic"})
            err = await inv._webhook("test", None, "x")
            assert "302" in err and "secret-topic" not in err
            await inv.close()
        await runner.cleanup()
    asyncio.run(body())


def test_wake():
    import ipaddress
    from unittest import mock
    from app import discovery
    assert discovery.magic_packet(C) == b"\xff" * 6 + bytes.fromhex("001122000003") * 16
    with inventory() as start:
        inv = start()
        now = time.time()
        see(inv, A, "192.168.50.2", now, "Phone")
        see(inv, C, "192.168.50.4", now, "PC")
        inv.local_ip, inv.subnet = "192.168.50.250", ipaddress.ip_network("192.168.50.0/24")
        refused(inv.wake, C)                             # online already
        inv.devices[A]["online"] = inv.devices[C]["online"] = False
        with mock.patch.object(discovery, "wake") as w:
            refused(inv.wake, A)                         # private MAC
            inv.wake(C)
        w.assert_called_once_with([C], "192.168.50.255", "192.168.50.250")
        inv.local_ip = "172.17.0.2"
        refused(inv.wake, C)


def test_web_page():
    with inventory() as start:
        inv = start()
        d = see(inv, C, "192.168.50.4", time.time(), "Printer")
        assert inv.web_page(d) is None
        d["signals"]["ports"] = [443, 8080]
        assert inv.web_page(d) == "https://192.168.50.4"
        d["signals"]["ports"] = [5000]
        assert inv.web_page(d) == "http://192.168.50.4:5000"
        inv.update_device(C, {"url": "http://192.168.50.4:9999/"})
        assert inv.web_page(d) == "http://192.168.50.4:9999/"
        refused(inv.update_device, C, {"url": "javascript:alert(1)"})


def test_wifi_history():
    with inventory() as start:
        s = start().store
        t = int(time.time()) // 3600 * 3600
        s.add_signals([(A, -60, "5 GHz")], t)
        s.add_signals([(A, -80, "5 GHz"), (B, -50, "6 GHz")], t + 60)
        s.add_signals([(A, -90, "2.4 GHz")], t + 900)
        quarter = s.signals(t, 900, [A])
        assert [(r["n"], r["total"], r["lo"], r["hi"]) for r in quarter] == [(2, -140, -80, -60), (1, -90, -90, -90)]
        (hour,) = s.signals(t, 3600, [A])
        assert hour["n"] == 3 and hour["lo"] == -90 and len(s.signals(t, 3600)) == 2
        s.add_signals([(A, -40, None)], t - 40 * 86400)
        s.prune(365)
        assert len(s.signals(0, 900, [A])) == 2
        s.delete_device(A)
        assert s.signals(0, 900, [A]) == []


PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 40


def test_purchase_details():
    from app.belongings import clean_own
    with inventory() as start:
        inv = start()
        see(inv, C, "192.168.50.4", time.time(), "TV")
        inv.update_device(C, {"own": {"price": 499.999, "bought": "2026-03-01", "serial": " AB  12 ", "shop": ""}})
        assert start().devices[C]["own"] == {"price": 500.0, "bought": "2026-03-01", "serial": "AB 12"}
        inv.update_device(C, {"own": {"price": None}})
        assert inv.devices[C]["own"] == {"bought": "2026-03-01", "serial": "AB 12"}
        refused(inv.update_device, C, {"owner": "Sam", "own": {"price": -1}})
        assert not inv.devices[C]["owner"]               # refused as a whole
    for bad in ({"price": "12"}, {"price": True}, {"price": float("nan")}, {"bought": "2026-02-30"}, {"x": 1}, "text"):
        refused(clean_own, bad)


def test_items_and_receipts():
    with inventory() as start:
        inv = start()
        t = inv.things
        refused(t.save_item, None, {"name": "  "})
        refused(t.save_item, None, {"name": "Drill", "category": "nope"})
        it = t.save_item(None, {"name": "Drill", "category": "tools", "own": {"price": 80}})
        ref = f"item-{it['id']}"
        t.save_item(ref, {"room": "Garage"})
        again = start().things.item(ref)
        assert again["room"] == "Garage" and again["own"] == {"price": 80.0} and again["category"] == "tools"
        f = t.add_file(ref, "../../etc/pass<wd>.exe", PNG)
        assert f["name"].endswith(".png") and not set(f["name"]) & set("/\\<>") and t.file_path(f).read_bytes() == PNG
        assert t.file_path(f).parent == t.folder
        for bad in (b"<html><script>", b"<svg onload=x>", b"MZ", b""):
            refused(t.add_file, ref, "x.png", bad)
        t.delete_item(ref)
        assert t.item(ref) is None and not inv.store.files() and not list(t.folder.iterdir())
        assert t.save_item(None, {"name": "Saw"})["id"] > it["id"]      # a printed label never points at something else


def test_receipts_follow_a_merge():
    with inventory() as start:
        inv = start()
        now = time.time()
        see(inv, A, "192.168.50.2", now - 900, "Laptop")
        see(inv, C, "192.168.50.4", now, "Laptop-LAN")
        inv.update_device(A, {"own": {"serial": "S1"}})
        inv.update_device(C, {"own": {"price": 900}})
        f = inv.things.add_file(A, "receipt.png", PNG)
        inv.merge(A, C)
        assert inv.devices[C]["own"] == {"serial": "S1", "price": 900.0} and [x["id"] for x in inv.store.files(C)] == [f["id"]]
        inv.split(C, A)
        assert not inv.devices[A].get("own") and len(inv.store.files(C)) == 1    # counted once
        inv.forget(C)
        assert not inv.store.files() and not inv.things.file_path(f).exists()


def test_belongings_over_http():
    import aiohttp
    from app import server

    async def body(tmp):
        old = dict(server.CFG)
        server.CFG.update(data=Path(tmp), app_password="", router_password="x")
        app = server.make_app()
        inv = app["inv"]
        see(inv, C, "192.168.50.4", time.time(), "=TV")
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        base = f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}"
        h = {"X-Requested-With": "inventory"}
        try:
            async with aiohttp.ClientSession(base) as s:
                async with s.post("/api/items", json={"name": "Sofa"}) as r:
                    assert r.status == 403               # another site can't do this
                async with s.post("/api/items", json={"name": "Sofa", "own": {"price": 1200}}, headers=h) as r:
                    ref = (await r.json())["ref"]
                async with s.post(f"/api/files/{ref}?name=caf%C3%A9.jpg", data=PNG, headers=h) as r:
                    f = await r.json()
                    assert f["name"] == "café.png" and "path" not in f
                async with s.get(f"/api/file/{f['id']}") as r:
                    assert await r.read() == PNG and r.headers["Content-Type"] == "image/png"
                    assert r.headers["X-Content-Type-Options"] == "nosniff" and r.headers["Cache-Control"] == "no-store"
                async with s.post(f"/api/files/{ref}?name=big", data=b"\xff\xd8\xff" + b"0" * (12 * 1024 * 1024), headers=h) as r:
                    assert r.status == 413
                async with s.post(f"/api/files/{C}?name=r", data=b"%PDF-1.4 x", headers=h) as r:
                    assert r.status == 200
                for path in ("/api/files/item-99", "/api/files/00:11:22:99:99:99"):
                    async with s.post(path, data=PNG, headers=h) as r:
                        assert r.status == 404
                async with s.get("/api/state") as r:
                    st = await r.json()
                    assert st["items"][0]["name"] == "Sofa" and set(st["files"]) == {ref, C}
                async with s.get(f"/api/qr/{ref}") as r:
                    assert r.status == 200 and "<svg" in await r.text()
                async with s.get("/api/items.csv") as r:
                    text = await r.text()
                    assert "Sofa,other" in text and "1200.00,EUR" in text and "'=TV" in text
                async with s.post(f"/api/items/{ref}/delete", json={}, headers=h) as r:
                    assert r.status == 200
                async with s.get(f"/api/file/{f['id']}") as r:
                    assert r.status == 404
        finally:
            await runner.cleanup()
            inv.store.db.close()
            server.CFG.clear()
            server.CFG.update(old)
    with tempfile.TemporaryDirectory() as tmp:
        asyncio.run(body(tmp))


def test_connected_through():
    with inventory() as start:
        inv = start()
        now = time.time()
        see(inv, A, "192.168.50.2", now, "Powerline-1", "wired")
        d = see(inv, C, "192.168.50.4", now, "Smart-Plug-1", "wired")
        assert d["indirect"]                             # no plug has a network socket
        inv.update_device(C, {"via": A})
        assert d["via"] == A and not d["indirect"]
        refused(inv.update_device, A, {"via": C})        # no loops
        refused(inv.update_device, C, {"via": C})
        inv.forget(A)
        assert d["via"] is None


def test_page_loads_the_matching_script():
    import re
    from app.server import index_html
    html = index_html()
    assert re.search(r'src="/app\.js\?v=[0-9a-f]{12}"', html) and re.search(r'href="/style\.css\?v=[0-9a-f]{12}"', html)


def test_other_network():
    with inventory() as start:
        inv = start()
        assert inv.other_network({"ip": "192.168.52.99"}) == "192.168.52.0/24"
        assert inv.other_network({"ip": "192.168.50.12"}) is None and inv.other_network({"ip": None}) is None


def test_poor_names_and_suggestions():
    from app.naming import is_poor, noun, suggestions
    d = {"vendor": "Nintendo Co.,Ltd", "auto": {"kind": "Games console"}}
    assert is_poor(d, "Nintendo Co  Ltd") and suggestions(d, "Nintendo Co  Ltd") == ["Nintendo games console"]
    for bad in ("dhcpcd-9 9 9 Linux-1 2 3 armv", "0a1b2c3d4e5f", "iPhone", "android-dhcp-1", "amazon-0a1b2c3d4",
                "Private \u00b7AB12"):
        assert is_poor({}, bad), bad
    for good in ("Mesh-Node-1", "StudyPC", "KL50", "Phone-1", "Printer-1"):
        assert not is_poor({"vendor": "Example Inc"}, good), good
    assert not is_poor({"label": "iPhone"}, "iPhone")    # chosen by hand, so it's fine
    assert noun({}, "iPad") == "iPad"
    assert noun({"auto": {"kind": "Phone/Tablet"}}, "Sam's iPad") == "iPad"
    d = {"signals": {"mdns": {"instances": ["SpotifyConnect #5", "none-2", "0123456789abcdef0123456789abcdef",
                                            "01234567-89ab-cdef-0123-456789abcdef", "TV-0123456789abcdef0123456789abcdef",
                                            "AbCdEfGhIjKlMnOp/QrStUvWxYz01/23456789"]},
                     "ssdp": {"friendlyName": "[TV] Example 7 Series (50)"}}}
    assert suggestions(d, "Example") == ["Example 7 Series (50)"]


if __name__ == "__main__":
    fails = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("ok  ", name)
            except Exception as e:  # noqa: BLE001
                fails += 1
                print("FAIL", name, repr(e))
    sys.exit(1 if fails else 0)
