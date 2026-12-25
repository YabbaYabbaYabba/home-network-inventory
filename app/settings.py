"""Settings that can be changed from the page. They are kept in the database and win over .env."""

from __future__ import annotations

from urllib.parse import urlsplit

from .belongings import CURRENCIES

# whole numbers (seconds): lowest and highest value allowed
NUMBERS = {"scan_seconds": (60, 3600), "clients_seconds": (30, 900), "offline_after": (120, 7200)}
SWITCHES = ("mdns", "ssdp", "netbios", "port_probe", "alert_new", "alert_watch")


def web_url(value: object, what: str = "address") -> str:
    """A plain http(s) address, or "" for none. Anything else (javascript:, a user name in it, spaces) is refused."""
    s = str(value or "").strip()
    if not s:
        return ""
    try:
        u = urlsplit(s)
        ok = u.scheme in ("http", "https") and u.hostname and "@" not in u.netloc and (u.port is None or u.port > 0)
    except ValueError:
        ok = False
    if not ok or len(s) > 500 or any(c.isspace() or ord(c) < 32 or c in "\"'<>\\" for c in s):
        raise ValueError(f"That isn't a web {what}. It should start with http:// or https://")
    return s


def clean(changes: dict) -> dict:
    """The valid settings in `changes`. Raises ValueError with a message for the page."""
    out = {}
    for k, v in changes.items():
        if k in NUMBERS:
            lo, hi = NUMBERS[k]
            if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
                raise ValueError(f"{k} must be between {lo} and {hi} seconds.")
            out[k] = v
        elif k in SWITCHES:
            if not isinstance(v, bool):
                raise ValueError(f"{k} must be on or off.")
            out[k] = v
        elif k == "currency":
            if v not in CURRENCIES:
                raise ValueError("Unknown currency.")
            out[k] = v
        elif k == "alert_webhook":
            out[k] = web_url(v)
        elif k == "line_monitor":
            out[k] = web_url(v).rstrip("/")
        else:
            raise ValueError(f"Unknown setting: {str(k)[:40]}")
    return out
