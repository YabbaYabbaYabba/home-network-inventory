"""Wi-Fi fixes: what is suggested, and an honest before and after.

    python -m pytest tests
"""

import json
import time
from contextlib import contextmanager

import pytest

from app import doctor, fixes
from test_doctor import A, B, C, add, ask
from test_inventory import inventory

T = time.time() - 30 * 3600


@contextmanager
def weak(conn="5 GHz", group="media", rssi=-84):
    with inventory() as start:
        inv = start()
        inv._settle_until = 0
        d = add(inv, A, "Console", "Attic", rssi=rssi, conn=conn, group_manual=group)
        for q in range(1, 90):
            inv.store.add_signals([(A, rssi + (q % 3 - 1), conn)], T - q * 900)
        yield inv, d


def kinds(inv, d):
    return [o["kind"] for o in fixes.options(inv, d)]


def run(inv, d, rssi, hours=25, conn=None, every=300, frm=0):
    """Readings after the fix. rssi: a number, or a function of the reading's index."""
    if conn:
        d["conn"] = conn
    for n in range(int(hours * 3600 / every)):
        d["signals"]["router"]["rssi"] = rssi(n) if callable(rssi) else rssi
        fixes.reading(inv, d, T + frm + (n + 1) * every)


def last(d):
    return d["fixes"][-1]["result"]


def test_no_cable_for_smart_speakers():
    with weak() as (inv, d):
        d["group_manual"] = "media"
        for name in ("Echo Dot – Attic", "Old Echo", "Kitchen HomePod", "Google-Nest-Mini"):
            d["label"] = name
            assert "cable" not in kinds(inv, d), name
        for name in ("Games console", "Living room TV", "Sonos Beam"):
            d["label"] = name
            assert "cable" in kinds(inv, d), name


def test_suggestions_fit_the_device():
    with weak() as (inv, d):
        assert kinds(inv, d) == ["band", "move", "router", "point", "cable"]
        d["conn"] = "2.4 GHz"
        assert "band" not in kinds(inv, d)
        d["group_manual"] = "smarthome"
        assert "cable" not in kinds(inv, d)
        d["group_manual"] = "phones"  # goes everywhere: moving it isn't a fix
        assert kinds(inv, d) == ["router", "point"]
        add(inv, C, "Echo", "Attic", rssi=-88)
        assert "help Echo too" in fixes.options(inv, d)[-1]["do"]
        json.dumps(fixes.full(inv, d, T))


def test_it_worked():
    with weak() as (inv, d):
        fixes.start(inv, d, "band", T)
        assert d["fix"]["before"]["avg"] == -84 and d["fix"]["before"]["weak"] == 1
        assert fixes.brief(d, T)["result"] is None
        run(inv, d, -62, hours=.5, conn="2.4 GHz")
        b = fixes.brief(d, T + 1800)
        assert b["on"] and b["result"] == "fixed" and b["after"]["avg"] == -62  # so far
        run(inv, d, -62, hours=25, frm=1800)
        assert "fix" not in d and last(d) == "fixed"
        assert not fixes.full(inv, d, T + 91000)["needed"]
        d["signals"]["router"]["rssi"] = -80
        assert fixes.full(inv, d, T + 91000)["needed"]  # weak again
        assert "using 2.4 GHz worked" in inv.store.events(5)[0]["text"]
        assert fixes.brief(d, T)["result"] == "fixed"
        fixes.seen(inv, d)
        assert fixes.brief(d, T) is None


def test_other_results():
    for rssi, want in ((-83, "same"), (-81, "same"), (-78, "better"), (-91, "worse"), (-66, "fixed"),
                       (lambda n: -60 if n % 2 else -84, "better")):  # good on average, but weak half the time
        with weak() as (inv, d):
            fixes.start(inv, d, "move", T)
            run(inv, d, rssi)
            assert last(d) == want, (want, d["fixes"])
            assert ("move" in kinds(inv, d)) == (want == "fixed")  # what didn't do the job isn't suggested again


def test_a_fix_that_never_happened_is_not_judged():
    with weak() as (inv, d):
        fixes.start(inv, d, "band", T)
        run(inv, d, -84, hours=1)  # still on 5 GHz
        assert fixes.brief(d, T + 3600)["waiting"] == "band" and d["fix"]["n"] == 0
        run(inv, d, -60, hours=25)  # even a better signal isn't thanks to this
        assert last(d) == "undone" and "band" in kinds(inv, d)


def test_cable():
    with weak() as (inv, d):
        fixes.start(inv, d, "cable", T)
        run(inv, d, -84, hours=1)
        assert fixes.brief(d, T + 3600)["waiting"] == "cable"
        run(inv, d, None, hours=1, conn="wired")
        assert last(d) == "fixed"


def test_behind_an_extender_there_is_nothing_to_measure():
    with weak() as (inv, d):
        d["indirect"] = True
        fixes.start(inv, d, "point", T)
        run(inv, d, None, hours=1, conn="wired")
        assert fixes.brief(d, T + 3600)["waiting"] == "hidden"
        run(inv, d, None, hours=25)
        assert last(d) == "hidden"


def test_hardly_ever_on():
    with weak() as (inv, d):
        fixes.start(inv, d, "move", T)
        run(inv, d, -60, hours=.5)  # six readings, then it is switched off
        d["online"] = False
        run(inv, d, None, hours=30)
        assert "fix" in d  # a day has passed, but that isn't enough to say
        run(inv, d, None, hours=24 * 7)
        assert last(d) == "unknown"


def test_the_first_minutes_do_not_count():
    with weak() as (inv, d):
        fixes.start(inv, d, "move", T)
        fixes.reading(inv, d, T + 60)
        assert d["fix"]["n"] == 0
        fixes.reading(inv, d, T + 180)
        assert d["fix"]["n"] == 1


def test_one_at_a_time_and_only_what_is_suggested():
    with weak(conn="2.4 GHz") as (inv, d):
        for bad in ("band", "", "nonsense"):
            with pytest.raises(ValueError):
                fixes.start(inv, d, bad, T)
        fixes.start(inv, d, "move", T)
        with pytest.raises(ValueError):
            fixes.start(inv, d, "router", T)
        fixes.cancel(inv, d)
        assert "fix" not in d and not d.get("fixes")
        fixes.start(inv, d, "router", T)
    with inventory() as start:
        inv = start()
        d = add(inv, B, "TV", conn="wired")
        with pytest.raises(ValueError):  # nothing to compare with
            fixes.start(inv, d, "move", T)
        assert not fixes.full(inv, d, T)["needed"]


def test_it_survives_a_restart_and_a_merge():
    with inventory() as start:
        inv = start()
        add(inv, A, "Console", "Attic", rssi=-84)
        fixes.start(inv, inv.devices[A], "move", T)
        inv2 = start()
        assert inv2.devices[A]["fix"]["kind"] == "move"
        add(inv2, C, "Console cable", conn="wired")
        inv2.merge(C, A)
        assert inv2.devices[A]["fix"]["kind"] == "move"


def test_whats_wrong_uses_the_same_advice():
    def slow(i):
        i.devices[A]["signals"]["router"].update(rssi=-88)
    v = ask(slow, A)["verdict"]
    assert v["try_fix"] == A and "2.4 GHz" in v["fix"][0]

    def trying(i):
        slow(i)
        fixes.start(i, i.devices[A], "move", time.time())
    v = ask(trying, A)["verdict"]
    assert v["fix"] == ["You're trying this already: moving it. Its page shows whether it is helping."]
    assert doctor.WEAK == fixes.WEAK
