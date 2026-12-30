"""Home Network Inventory: web app and API.

Run:  python -m app.server   (settings come from environment variables / .env)
"""

from __future__ import annotations

import asyncio
import base64
import csv
import hashlib
import hmac
import io
import json
import logging
import time
from urllib.parse import quote, urlsplit

import segno
from aiohttp import web

from . import fixes
from .asus import RouterError, fmt_fp
from .belongings import CURRENCIES, MAX_FILE
from .classify import GROUPS, GROUP_IDS
from .config import BASE, CFG
from .doctor import Doctor
from .inventory import IMPORTANT, Inventory
from .store import Store

STATIC = BASE / "static"
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logging.getLogger("aiohttp.access").setLevel(logging.WARNING)
log = logging.getLogger("server")

PUBLIC = {"/manifest.webmanifest", "/icon-192.png", "/icon-512.png", "/apple-touch-icon.png", "/healthz"}


@web.middleware
async def security(request: web.Request, handler):
    pw = CFG["app_password"]
    if pw and request.path not in PUBLIC:
        ok = False
        h = request.headers.get("Authorization", "")
        if h.startswith("Basic "):
            try:
                _, given = base64.b64decode(h[6:]).decode().split(":", 1)
                ok = hmac.compare_digest(given.encode(), pw.encode())
            except Exception:  # noqa: BLE001
                ok = False
        if not ok:
            return web.Response(status=401, headers={"WWW-Authenticate": 'Basic realm="Network Inventory"'})
    if request.method not in ("GET", "HEAD"):
        # Cross-site request protection: browsers can't add this header to a cross-site form post
        # without a CORS preflight, which this server never approves.
        if request.headers.get("X-Requested-With") != "inventory":
            return web.json_response({"error": "Missing X-Requested-With header"}, status=403)
        origin = request.headers.get("Origin")
        if origin and origin.split("://", 1)[-1] != request.host:
            return web.json_response({"error": "Cross-origin request refused"}, status=403)
    resp = await handler(request)
    resp.headers.update({
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
        "X-Frame-Options": "DENY",
        "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
        "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; style-src 'self'; "
                                   "script-src 'self'; connect-src 'self'; frame-ancestors 'none'; "
                                   "form-action 'self'; base-uri 'none'",
    })
    if request.path.startswith("/api/"):
        resp.headers["Cache-Control"] = "no-store"
    else:
        resp.headers.setdefault("Cache-Control", "no-cache")  # keep a copy, but check it's current
    return resp


def inv(request: web.Request) -> Inventory:
    return request.app["inv"]


EVENT_PAGE = 150
EDITABLE = ("label", "group", "notes", "approved", "owner", "room", "via", "retired", "watch", "url", "own", "other")
PUBLIC_FIELDS = ("mac", "ip", "online", "first_seen", "last_seen", "vendor", "random_mac", "conn", "label",
                 "notes", "approved", "group_manual", "auto", "model", "name", "mesh_parent", "mesh_node",
                 "is_router", "is_self", "maybe_same", "owner", "room", "via", "retired", "active_mac",
                 "poor_name", "suggest", "noun", "indirect", "watch", "down", "url", "own")


def device_json(i: Inventory, d: dict, full: bool = False) -> dict:
    out = {k: d.get(k) for k in PUBLIC_FIELDS}
    out["group"] = i.group_of(d)
    out["other_net"] = i.other_network(d)
    out["page"] = i.web_page(d)
    out["can_wake"] = bool(i.can_wake(d)) and not d.get("is_router") and not d.get("is_self")
    out["merged"] = [{"mac": m, "name": s.get("name")} for m, s in (d.get("merged") or {}).items()]
    r = (d.get("signals") or {}).get("router") or {}
    out.update(rssi=r.get("rssi"), link_tx=r.get("link_tx"), link_rx=r.get("link_rx"),
               guest=bool(r.get("guest")), seen=d.get("seen") or {})
    now = time.time()
    out["fix"] = fixes.brief(d, now)
    if full:
        out["wifi"] = fixes.full(i, d, now)
        out["signals"] = d.get("signals") or {}
        out["ips"] = i.store.ip_history(i.macs_of(d))
        out["events"] = i.store.events(30, i.macs_of(d))
    return out


FILE_FIELDS = ("id", "name", "type", "size", "added")


def files_json(i: Inventory) -> dict[str, list[dict]]:
    """Receipts by what they belong to."""
    out: dict[str, list[dict]] = {}
    for f in i.store.files():
        out.setdefault(f["ref"], []).append({k: f[k] for k in FILE_FIELDS})
    return out


def item_json(it: dict) -> dict:
    return {**{k: it.get(k) for k in ("name", "category", "owner", "room", "notes", "own", "created")}, "ref": f"item-{it['id']}"}


def router_json(i: Inventory) -> dict:
    r = dict(i.rstate)
    r["url"] = CFG["router_url"]
    r["model"] = i.info.get("productid")
    fw = ".".join(x for x in (i.info.get("firmver"), i.info.get("buildno")) if x)
    r["firmware"] = (fw + ("_" + i.info["extendno"] if i.info.get("extendno") else "")) or None
    r["cert"] = fmt_fp(i.router.pin) if i.router.pin else None
    r["cert_pending"] = fmt_fp(r["cert_pending"]) if r["cert_pending"] else None
    r["cert_fixed"] = bool(i.router.pin_fixed)
    r["paused"] = time.time() < r["paused_until"]
    return r


async def h_state(request: web.Request):
    i = inv(request)
    since = request.query.get("v")
    if since and since == str(i.version):
        return web.json_response({"version": i.version, "unchanged": True,
                                  "router": router_json(i), "scan": i.sstate})
    devs = [device_json(i, d) for d in i.devices.values()]
    return web.json_response({
        "version": i.version,
        "now": time.time(),
        "groups": [{"id": g, "label": l, "color": c, "icon": ic} for g, l, c, ic in GROUPS],
        "devices": devs,
        "items": [item_json(it) for it in i.store.items()],
        "files": files_json(i),
        "router": router_json(i),
        "scan": i.sstate,
        "baseline": i.baseline,
        "events": {"all": i.store.events(EVENT_PAGE), "important": i.store.events(EVENT_PAGE, kinds=IMPORTANT)},
        "settings": {k: i.cfg[k] for k in ("scan_seconds", "clients_seconds", "offline_after", "port_probe",
                                         "mdns", "ssdp", "netbios", "device_traffic", "live_seconds")}
                    | {k: i.cfg[k] for k in ("alert_new", "alert_watch", "currency", "line_monitor")}
                    # the address itself stays on the server: for ntfy, Slack and Discord it works like a password
                    | {"alerts": urlsplit(i.cfg["alert_webhook"]).hostname or None, "alert_state": i.alert_state,
                       "changed": sorted(i.saved), "currencies": CURRENCIES, "password": bool(CFG["app_password"])},
    })


async def h_events(request: web.Request):
    """Activity a page at a time: older than `before`, about one device (`mac`), or matching a search (`q`)."""
    i = inv(request)
    try:
        before = int(request.query["before"]) if "before" in request.query else None
    except ValueError:
        return web.json_response({"error": "before must be an event id"}, status=400)
    kinds = IMPORTANT if request.query.get("filter") == "important" else None
    macs = None
    if request.query.get("mac"):
        d = i.devices.get(i.resolve(request.query["mac"].upper()))
        if not d:
            return web.json_response({"error": "Unknown device"}, status=404)
        macs = i.macs_of(d)
    q = request.query.get("q", "").strip()[:80]
    evs = i.store.events(EVENT_PAGE, macs=macs, kinds=kinds, before=before, text=q, text_macs=i.find(q))
    return web.json_response({"events": evs, "more": len(evs) == EVENT_PAGE})


async def h_device(request: web.Request):
    i = inv(request)
    d = i.devices.get(request.match_info["mac"].upper())
    if not d:
        raise web.HTTPNotFound()
    return web.json_response(device_json(i, d, full=True))


async def _body(request: web.Request) -> dict:
    try:
        b = await request.json()
        return b if isinstance(b, dict) else {}
    except (ValueError, UnicodeDecodeError):
        return {}


async def h_update(request: web.Request):
    i = inv(request)
    mac = request.match_info["mac"].upper()
    if mac not in i.devices:
        raise web.HTTPNotFound()
    body = await _body(request)
    if "group" in body and body["group"] not in GROUP_IDS + [None, "", "auto"]:
        return web.json_response({"error": "Unknown group"}, status=400)
    try:
        d = i.update_device(mac, {k: v for k, v in body.items() if k in EDITABLE})
    except ValueError as e:
        return web.json_response({"error": str(e)}, status=400)
    return web.json_response(device_json(i, d, full=True))


async def h_merge(request: web.Request):
    """merge: this device is really `into`. split: undo that for one address of this device."""
    i = inv(request)
    mac = request.match_info["mac"].upper()
    if mac not in i.devices:
        raise web.HTTPNotFound()
    body = await _body(request)
    try:
        if request.match_info["action"] == "merge":
            d = i.merge(mac, str(body.get("into") or "").upper())
        else:
            d = i.split(mac, str(body.get("mac") or "").upper())
    except ValueError as e:
        return web.json_response({"error": str(e)}, status=400)
    return web.json_response(device_json(i, d, full=True))


async def h_settings(request: web.Request):
    i = inv(request)
    body = await _body(request)
    action = body.pop("action", None)
    if action == "test":
        if not i.cfg["alert_webhook"]:
            return web.json_response({"error": "Set an alert address first."}, status=400)
        error = await i._webhook("test", None, "Test alert from Home Network Inventory. Alerts are working.")
        return web.json_response({"error": error}, status=502) if error else web.json_response({"ok": True})
    try:
        i.reset_settings() if action == "reset" else i.change_settings(body)
    except ValueError as e:
        return web.json_response({"error": str(e)}, status=400)
    return web.json_response({"ok": True})


async def h_wake(request: web.Request):
    i = inv(request)
    mac = request.match_info["mac"].upper()
    if mac not in i.devices:
        raise web.HTTPNotFound()
    try:
        i.wake(mac)
    except ValueError as e:
        return web.json_response({"error": str(e)}, status=400)
    return web.json_response({"ok": True})


WEAK = -75  # dBm; the page uses the same limit


async def h_wifi(request: web.Request):
    """Every device's signal over the last 24 hours: average, lowest, share of the time it was weak, hourly points."""
    i = inv(request)
    now = time.time()
    out: dict[str, dict] = {}
    for r in i.store.signals(now - 86400, 900):
        mac = i.resolve(r["mac"])
        if mac not in i.devices:
            continue
        o = out.setdefault(mac, {"n": 0, "total": 0, "lo": 0, "weak": 0, "slots": 0, "hours": {}})
        o["n"] += r["n"]
        o["total"] += r["total"]
        o["lo"] = min(o["lo"], r["lo"])
        o["slots"] += 1
        o["weak"] += r["total"] / r["n"] <= WEAK
        h = o["hours"].setdefault(r["t"] // 3600 * 3600, [0, 0])
        h[0] += r["total"]
        h[1] += r["n"]
    return web.json_response({"now": now, "devices": {m: {
        "avg": round(o["total"] / o["n"]), "lo": o["lo"], "weak": round(o["weak"] / o["slots"], 3),
        "points": [[t, round(a / n)] for t, (a, n) in sorted(o["hours"].items())]} for m, o in out.items()}})


async def h_device_wifi(request: web.Request):
    i = inv(request)
    d = i.devices.get(request.match_info["mac"].upper())
    if not d:
        raise web.HTTPNotFound()
    days = {"1": 1, "7": 7, "30": 30}.get(request.query.get("days", "1"), 1)
    step = {1: 900, 7: 3600, 30: 4 * 3600}[days]
    now = time.time()
    slots: dict[int, dict] = {}
    for r in i.store.signals(now - days * 86400, step, i.macs_of(d)):
        o = slots.setdefault(r["t"], {"n": 0, "total": 0, "lo": 0, "hi": -200})
        o.update(n=o["n"] + r["n"], total=o["total"] + r["total"], lo=min(o["lo"], r["lo"]), hi=max(o["hi"], r["hi"]))
    return web.json_response({"now": now, "days": days, "step": step, "points": [
        [t, round(o["total"] / o["n"], 1), o["lo"], o["hi"]] for t, o in sorted(slots.items())]})


async def h_check(request: web.Request):
    """What's wrong? `mac` = one device, "home" = everything, nothing = the device that asks, if it is known."""
    i = inv(request)
    here = next((d["mac"] for d in i.devices.values() if d.get("online") and d.get("ip") == request.remote
                 and not d.get("is_router") and not d.get("is_self")), None)
    want = str((await _body(request)).get("mac") or "")
    mac = here if not want else None if want == "home" else i.resolve(want.upper())
    if mac and mac not in i.devices:
        return web.json_response({"error": "Unknown device"}, status=404)
    return web.json_response({**await request.app["doctor"].check(mac), "here": here})


async def h_fix(request: web.Request):
    """start: the person has done this fix, so measure it. cancel: stop measuring. seen: the result has been read."""
    i = inv(request)
    d = i.devices.get(request.match_info["mac"].upper())
    if not d:
        raise web.HTTPNotFound()
    body = await _body(request)
    try:
        if body.get("action") == "start":
            fixes.start(i, d, str(body.get("kind") or ""), time.time())
        elif body.get("action") == "cancel":
            fixes.cancel(i, d)
        elif body.get("action") == "seen":
            fixes.seen(i, d)
        else:
            raise ValueError("Unknown action")
    except ValueError as e:
        return web.json_response({"error": str(e)}, status=400)
    i.notify()
    return web.json_response(device_json(i, d, full=True))


async def h_forget(request: web.Request):
    i = inv(request)
    i.forget(request.match_info["mac"].upper())
    i.notify()
    return web.json_response({"ok": True})


async def h_probe(request: web.Request):
    i = inv(request)
    mac = request.match_info["mac"].upper()
    if mac not in i.devices:
        raise web.HTTPNotFound()
    ports = await i.probe_now(mac)
    i.notify()
    return web.json_response({"ports": ports})


async def h_approve_all(request: web.Request):
    i = inv(request)
    n = i.approve_all()
    i.notify()
    return web.json_response({"approved": n})


async def h_live(request: web.Request):
    i = inv(request)
    i.viewer_ts = time.time()
    return web.json_response({**i.live, "router_ok": i.rstate["ok"], "paused": time.time() < i.rstate["paused_until"]})


async def h_router(request: web.Request):
    i = inv(request)
    body = await _body(request)
    action = body.get("action")
    if action == "pause":
        i.pause_router(max(1, min(int(body.get("minutes") or 15), 240)))
    elif action == "resume":
        i.resume_router()
    elif action == "trust_cert":
        if not i.trust_cert():
            return web.json_response({"error": "No new certificate to trust (or it is fixed in .env)."}, status=400)
    elif action == "scan":
        if i.sstate["enabled"] and not i.sstate["running"]:
            asyncio.get_event_loop().create_task(_scan_now(i))
    else:
        return web.json_response({"error": "Unknown action"}, status=400)
    return web.json_response({"router": router_json(i), "scan": i.sstate})


async def _scan_now(i: Inventory) -> None:
    try:
        await i.scan_once()
        i.sstate["last_enrich"] = 0
        await i.enrich()
    finally:
        i.notify()


def known(i: Inventory, ref: str) -> str:
    """The device or item a ref names, in its stored spelling. 404 if there is none."""
    if ref.lower().startswith("item-"):
        if i.things.item(ref.lower()):
            return ref.lower()
    elif i.resolve(ref.upper()) in i.devices:
        return i.resolve(ref.upper())
    raise web.HTTPNotFound()


async def h_item(request: web.Request):
    """Create an item, change it, or delete it with its receipts."""
    i = inv(request)
    ref = request.match_info.get("ref")
    ref = known(i, ref) if ref else None
    if request.path.endswith("/delete"):
        i.things.delete_item(ref)
        i.notify()
        return web.json_response({"ok": True})
    try:
        it = i.things.save_item(ref, await _body(request))
    except ValueError as e:
        return web.json_response({"error": str(e)}, status=400)
    i.notify()
    return web.json_response(item_json(it))


async def h_add_file(request: web.Request):
    """The file is the whole request body; its name is in ?name="""
    i = inv(request)
    ref = known(i, request.match_info["ref"])
    data = bytearray()
    async for chunk in request.content.iter_chunked(64 * 1024):
        data += chunk
        if len(data) > MAX_FILE:
            return web.json_response({"error": f"That file is too big. The limit is {MAX_FILE // 1024 // 1024} MB."}, status=413)
    try:
        f = i.things.add_file(known(i, ref), request.query.get("name", ""), bytes(data))
    except ValueError as e:
        return web.json_response({"error": str(e)}, status=400)
    i.notify()
    return web.json_response({k: f[k] for k in FILE_FIELDS})


async def h_file(request: web.Request):
    i = inv(request)
    f = i.store.file(int(request.match_info["id"]))
    if not f:
        raise web.HTTPNotFound()
    if request.method == "POST":
        i.things.delete_file(f)
        i.notify()
        return web.json_response({"ok": True})
    path = i.things.file_path(f)
    if not path.is_file():
        raise web.HTTPNotFound()
    return web.FileResponse(path, headers={"Content-Type": f["type"],
                                           "Content-Disposition": f"inline; filename*=UTF-8''{quote(f['name'])}"})


async def h_qr(request: web.Request):
    """A QR code that opens this thing in the page, at the address the page is being used on."""
    ref = known(inv(request), request.match_info["ref"])
    out = io.BytesIO()
    segno.make(f"{request.scheme}://{request.host}/#{ref}", error="m", micro=False).save(
        out, kind="svg", scale=4, border=2, light="#fff", xmldecl=False, svgns=True)
    return web.Response(body=out.getvalue(), content_type="image/svg+xml")


def cell(v: object) -> str:
    s = "" if v is None else str(v)
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s  # stop spreadsheet formula injection


async def h_items_csv(request: web.Request):
    """Everything with purchase details, receipts, or that isn't on the network: a list to give an insurer."""
    i = inv(request)
    files = files_json(i)
    rows = [{**item_json(it), "kind": it["category"]} for it in i.store.items()]
    rows += [{"ref": d["mac"], "name": d.get("name"), "kind": (d.get("auto") or {}).get("kind"), "owner": d.get("owner"),
              "room": d.get("room"), "notes": d.get("notes"), "own": d.get("own")}
             for d in i.devices.values() if d.get("own") or d["mac"] in files]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["name", "type", "owner", "room", "maker", "model", "serial", "shop", "bought", "price", "currency",
                "warranty_until", "receipts", "notes", "id"])
    for r in sorted(rows, key=lambda r: (r["name"] or "").lower()):
        o = r.get("own") or {}
        price = o.get("price")
        w.writerow([cell(v) for v in (
            r["name"], r["kind"], r["owner"], r["room"], o.get("maker"), o.get("model"), o.get("serial"), o.get("shop"),
            o.get("bought"), None if price is None else f"{price:.2f}", None if price is None else i.cfg["currency"],
            o.get("warranty"), len(files.get(r["ref"], [])), r["notes"], r["ref"])])
    return web.Response(text="\ufeff" + buf.getvalue(), content_type="text/csv", charset="utf-8",
                        headers={"Content-Disposition": 'attachment; filename="belongings.csv"'})


CSV_COLS = ["name", "owner", "room", "group", "kind", "model", "ip", "mac", "random_mac", "vendor", "conn", "online",
            "approved", "retired", "first_seen", "last_seen", "notes"]


async def h_export(request: web.Request):
    i = inv(request)
    fmt = request.match_info["fmt"]
    devs = [device_json(i, d) for d in sorted(i.devices.values(), key=lambda d: (i.group_of(d), d.get("name") or ""))]
    if fmt == "json":
        return web.Response(text=json.dumps(devs, indent=2), content_type="application/json",
                            headers={"Content-Disposition": 'attachment; filename="network-inventory.json"'})
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(CSV_COLS)
    for d in devs:
        row = []
        for c in CSV_COLS:
            v = (d.get("auto") or {}).get("kind") if c == "kind" else d.get(c)
            if c in ("first_seen", "last_seen") and v:
                v = time.strftime("%Y-%m-%d %H:%M", time.localtime(v))
            row.append(cell(v))
        w.writerow(row)
    return web.Response(text=buf.getvalue(), content_type="text/csv",
                        headers={"Content-Disposition": 'attachment; filename="network-inventory.csv"'})


async def h_debug(request: web.Request):
    if not CFG["debug"]:
        raise web.HTTPNotFound()
    i = inv(request)
    what = request.query.get("hook", "get_clientlist()")
    try:
        text = await i.router.raw(what)
    except RouterError as e:
        return web.Response(text=str(e), status=502)
    return web.Response(text=text, content_type="text/plain")


def index_html() -> str:
    """The page, with its script and styles tagged by content, so an update never runs with a browser's old copy."""
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    for name in ("app.js", "style.css"):
        tag = hashlib.sha256((STATIC / name).read_bytes()).hexdigest()[:12]
        html = html.replace(f'"/{name}"', f'"/{name}?v={tag}"')
    return html


async def h_index(request: web.Request):
    return web.Response(text=request.app["index"], content_type="text/html", headers={"Cache-Control": "no-cache"})


async def h_health(_):
    return web.Response(text="ok")


async def on_start(app: web.Application):
    app["task"] = asyncio.create_task(app["inv"].run())


async def on_stop(app: web.Application):
    app["task"].cancel()
    await app["inv"].close()  # log out of the router so the admin session is free


def make_app() -> web.Application:
    if not CFG["router_password"]:
        log.warning("ROUTER_PASSWORD is not set; the router's client list and traffic won't be read.")
    app = web.Application(middlewares=[security], client_max_size=64 * 1024)
    app["inv"] = Inventory(Store(CFG["data"] / "inventory.db"), CFG)
    app["doctor"] = Doctor(app["inv"])
    app["index"] = index_html()
    r = app.router
    r.add_get("/", h_index)
    r.add_get("/healthz", h_health)
    r.add_get("/api/state", h_state)
    r.add_get("/api/live", h_live)
    r.add_get("/api/events", h_events)
    r.add_get("/api/device/{mac}", h_device)
    r.add_post("/api/device/{mac}/{action:merge|split}", h_merge)
    r.add_get("/api/device/{mac}/wifi", h_device_wifi)
    r.add_get("/api/wifi", h_wifi)
    r.add_post("/api/check", h_check)
    r.add_post("/api/device/{mac}/fix", h_fix)
    r.add_post("/api/settings", h_settings)
    r.add_post("/api/device/{mac}/wake", h_wake)
    r.add_post("/api/device/{mac}", h_update)
    r.add_post("/api/device/{mac}/forget", h_forget)
    r.add_post("/api/device/{mac}/probe", h_probe)
    r.add_post("/api/approve-all", h_approve_all)
    r.add_post("/api/router", h_router)
    r.add_post("/api/items", h_item)
    r.add_get("/api/items.csv", h_items_csv)
    r.add_post("/api/items/{ref}", h_item)
    r.add_post("/api/items/{ref}/delete", h_item)
    r.add_post("/api/files/{ref}", h_add_file)
    r.add_get(r"/api/file/{id:\d{1,9}}", h_file)
    r.add_post(r"/api/file/{id:\d{1,9}}/delete", h_file)
    r.add_get("/api/qr/{ref}", h_qr)
    r.add_get("/api/export.{fmt:csv|json}", h_export)
    r.add_get("/api/debug/router", h_debug)
    r.add_static("/", STATIC, show_index=False, append_version=False)
    return app


if __name__ == "__main__":
    log.info("Network Inventory on port %s, router %s", CFG["port"], CFG["router_url"])
    app = make_app()
    app.on_startup.append(on_start)
    app.on_cleanup.append(on_stop)
    web.run_app(app, port=CFG["port"], access_log=None)
