"""Spotting names that don't help ("Nintendo Co Ltd", "dhcpcd-6 8 2 Linux...") and suggesting better ones."""

from __future__ import annotations

import re

GENERIC = r"(iphone|ipad|ipod|watch|phone|tablet|android|galaxy|macbook|printer|unknown|private|echo|tv)"
POOR = re.compile(rf"^({GENERIC}([ \u00b7-]+[0-9a-f]{{4}})?|dhcpcd.*|android-(dhcp.*|[0-9a-f]{{6,}})|"
                  r"(esp|amazon|wlan\d?)[-_][0-9a-f]{5,}|[0-9a-f]{12}|([0-9a-f]{2}[:-]){5}[0-9a-f]{2})$", re.I)


# What software calls itself, not what the device is: service names, serials, hex ids, "none-2", "amazon #0000"
JUNK = re.compile(r"^((spotify ?connect|none|linux|localhost|macsamba|amazon|unknown|default)([ #_-]*\d+)?|"
                  r"[0-9a-f]{12,}|br[nw][0-9a-f]{12}|[a-z]\d{3}[a-z]{0,3}ap)$", re.I)

LONG_ID = re.compile(r"[0-9a-f-]{16,}|[^\s]{28,}", re.I)  # a UUID or key anywhere in it


def _norm(s: str | None) -> str:
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def _brand(d: dict) -> str:
    words = re.split(r"[\s,]+", (d.get("vendor") or "").strip())
    return words[0] if words[0].lower() not in ("", "private", "unknown", "the", "shenzhen", "hangzhou", "chengdu", "hon") else ""


def _is_vendor(d: dict, n: str) -> bool:
    """n (from _norm) is only the maker's name, or the start of it."""
    vendors = [_norm(d.get("vendor")), _norm(((d.get("signals") or {}).get("router") or {}).get("vendor"))]
    return any(v and (v.startswith(n) or n.startswith(v)) for v in vendors)


def is_poor(d: dict, name: str) -> bool:
    """The name is only a maker, a chip or a generic word, so it doesn't say which device this is."""
    if d.get("label"):
        return False
    base = name.split(" \u00b7")[0].strip()
    if POOR.match(name) or POOR.match(base):
        return True
    n = _norm(base)
    if not n:
        return True
    return _is_vendor(d, n)


def own_names(d: dict) -> set[str]:
    """What the device calls itself. Not its DNS name: that belongs to the IP address and can be the previous user's."""
    sig = d.get("signals") or {}
    r = sig.get("router") or {}
    # router_name: the "name" is the nickname you gave it in the router, if there is one
    found = (r.get("name"), r.get("router_name"), sig.get("netbios"), (sig.get("mdns") or {}).get("hostname"))
    return {re.sub(r"\.local\.?$", "", n.strip().lower()) for n in found
            if n and _norm(n) and not _is_vendor(d, _norm(n)) and not JUNK.match(n.strip())}


# "Sams-iPhone", "Robin-s-S25", "Alex's laptop": a person's name first, and not a maker's or product's that looks like one
OWNER = re.compile(r"^(?!(asus|nexus|windows|oneplus|galaxy|samsung|moto|vivo|oppo|xiaomi|redmi|realme|honor|huawei|nokia|lenovo|"
                   r"pixel|poco|mi|note|tab|plus|pro|iphone|ipad|android|phone|tablet)\b)[^\W\d_]{2,}"
                   r"(['\u2019]s?[ _-]+\w|[ _-]s[ _-]+\w|s[ _-]+(iphone|ipad|ipod|mbp|mba|macbook|imac|mac|air|apple|watch|phone|"
                   r"tablet|galaxy|pixel|laptop|pc)\b)", re.I)


def has_owner(name: str) -> bool:
    """It says whose it is, so a visitor's phone won't have the same name. A model name proves nothing."""
    return bool(OWNER.match(name))


def is_distinct(name: str) -> bool:
    """Good enough for two ports with consecutive addresses: "NAS1A2B3C", not "desktop"."""
    return not POOR.match(name) and len(_norm(name)) >= 6 and name not in ("desktop", "laptop")


def noun(d: dict, name: str) -> str:
    """What to call it after an owner or room: "Sam's iPad", "Kitchen smart plug"."""
    if re.fullmatch(GENERIC, name, re.I) and name.lower() not in ("unknown", "private"):
        return name
    kind = (d.get("auto") or {}).get("kind") or ""
    brand = _brand(d)
    if kind in ("Phone/Tablet", "iPhone/iPad"):
        m = re.search(r"ipad|iphone|watch|tablet|\bpad\b", name, re.I)
        return {"ipad": "iPad", "iphone": "iPhone", "pad": "tablet"}.get(m[0].lower(), m[0].lower()) if m else "phone"
    if kind and kind != "Smart device" and "/" not in kind:
        return kind
    return f"{brand} device".strip() if brand else "device"


def suggestions(d: dict, name: str) -> list[str]:
    sig = d.get("signals") or {}
    md, sd = sig.get("mdns") or {}, sig.get("ssdp") or {}
    auto_kind = (d.get("auto") or {}).get("kind") or ""
    brand = _brand(d)
    found = [sd.get("friendlyName"), *(md.get("instances") or []), (sig.get("router") or {}).get("name"),
             sig.get("netbios"), md.get("hostname"), sig.get("ptr"), d.get("model")]
    if auto_kind and "/" not in auto_kind:
        found.append(auto_kind if not brand or brand.lower() in auto_kind.lower() else f"{brand} {auto_kind if auto_kind.isupper() else auto_kind.lower()}")
    out: list[str] = []
    for s in found:
        s = re.sub(r"\s*\(\d+(\.\d+){3}\)|^\[\w+\]\s*", "", s or "")  # "Hue Bridge (192.168.50.2)", "[TV] Samsung"
        s = re.sub(r"\s+", " ", s).strip()[:60]
        if s and not JUNK.match(s) and not LONG_ID.search(s) and _norm(s) != _norm(name) and _norm(s) not in map(_norm, out) and not is_poor({**d, "label": None}, s):
            out.append(s)
    return out[:3]
