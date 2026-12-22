"""Things you own: purchase details and receipts for devices, and items that aren't on the network at all.

A "ref" names one thing: a device's MAC address, or "item-7" for an item. Receipts are files in the
data folder; the database only holds their details.
"""

from __future__ import annotations

import math
import re
import secrets
import time
from datetime import date
from pathlib import Path

from .store import Store

CATEGORIES = ["appliance", "electronics", "furniture", "tools", "kitchen", "garden", "sport", "valuables", "other"]
CURRENCIES = ["EUR", "GBP", "USD", "CAD", "AUD", "NZD", "CHF", "SEK", "NOK", "DKK", "PLN"]
TEXTS = {"maker": 60, "model": 80, "serial": 80, "shop": 80}
DATES = ("bought", "warranty")
MAX_FILE = 12 * 1024 * 1024
MAX_FILES = 20  # for one thing
ITEM_REF = re.compile(r"item-(\d{1,9})\Z")


def _text(v: object, limit: int) -> str | None:
    return " ".join(str(v or "").split())[:limit] or None


def clean_own(changes: object) -> dict:
    """Valid purchase details from `changes`. Raises ValueError with a message for the page."""
    if not isinstance(changes, dict):
        raise ValueError("Those purchase details can't be read.")
    out: dict = {}
    for k, v in changes.items():
        if k in TEXTS:
            out[k] = _text(v, TEXTS[k])
        elif k in DATES:
            try:
                out[k] = date.fromisoformat(str(v)).isoformat() if v else None
            except ValueError:
                raise ValueError("That isn't a date.") from None
        elif k == "price":
            if v is None or v == "":
                out[k] = None
            elif isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not 0 <= v <= 10_000_000:
                raise ValueError("The price should be a number, such as 249.99")
            else:
                out[k] = round(float(v), 2)
        else:
            raise ValueError(f"Unknown detail: {str(k)[:40]}")
    return out


def merge_own(old: dict | None, changes: dict) -> dict:
    """`changes` over `old`, without the empty ones."""
    return {k: v for k, v in {**(old or {}), **changes}.items() if v is not None}


def file_type(data: bytes) -> tuple[str, str] | None:
    """(type, extension), told from the content. The name and type a browser sends aren't trusted."""
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg", "jpg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png", "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp", "webp"
    if data[:5] == b"%PDF-":
        return "application/pdf", "pdf"
    return None


class Belongings:
    def __init__(self, store: Store, folder: Path):
        self.store, self.folder = store, folder

    # items that aren't on the network
    def item(self, ref: str) -> dict | None:
        m = ITEM_REF.match(ref)
        return self.store.item(int(m[1])) if m else None

    def save_item(self, ref: str | None, changes: dict) -> dict:
        """Create an item (ref None) or change one."""
        it = {"name": None} if ref is None else self.item(ref)
        if it is None:
            raise KeyError(ref)
        for k, limit in (("name", 80), ("owner", 40), ("room", 40)):
            if k in changes:
                it[k] = _text(changes[k], limit)
        if "notes" in changes:
            it["notes"] = str(changes["notes"] or "")[:2000]
        if "category" in changes or ref is None:
            c = changes.get("category") or "other"
            if c not in CATEGORIES:
                raise ValueError("Unknown category.")
            it["category"] = c
        if "own" in changes:
            it["own"] = merge_own(it.get("own"), clean_own(changes["own"]))
        if not it.get("name"):
            raise ValueError("Give the item a name.")
        return self.store.save_item(it)

    def delete_item(self, ref: str) -> None:
        it = self.item(ref)
        if it:
            self.delete_files(ref)
            self.store.delete_item(it["id"])

    # receipts, manuals and photos
    def add_file(self, ref: str, name: str, data: bytes) -> dict:
        kind = file_type(data)
        if kind is None:
            raise ValueError("Use a photo (JPEG, PNG or WebP) or a PDF.")
        if len(data) > MAX_FILE:
            raise ValueError(f"That file is too big. The limit is {MAX_FILE // 1024 // 1024} MB.")
        if len(self.store.files(ref)) >= MAX_FILES:
            raise ValueError(f"There are already {MAX_FILES} files here. Remove one first.")
        stem = _text(re.sub(r"[\x00-\x1f\x7f/\\\"<>:|?*]", " ", name).rsplit(".", 1)[0], 80) or "Receipt"
        self.folder.mkdir(parents=True, exist_ok=True)
        path = f"{secrets.token_hex(12)}.{kind[1]}"  # never built from what was sent
        tmp = self.folder / (path + ".tmp")
        try:
            tmp.write_bytes(data)
            tmp.replace(self.folder / path)
        except OSError as e:
            tmp.unlink(missing_ok=True)
            raise ValueError(f"The file couldn't be saved: {e.strerror or e}") from None
        return self.store.add_file(ref, f"{stem}.{kind[1]}", kind[0], len(data), path, time.time())

    def file_path(self, f: dict) -> Path:
        return self.folder / f["path"]

    def delete_file(self, f: dict) -> None:
        self.store.delete_file(f["id"])  # first: a leftover file is harmless, a broken entry isn't
        self.file_path(f).unlink(missing_ok=True)

    def delete_files(self, ref: str) -> None:
        for f in self.store.files(ref):
            self.delete_file(f)
