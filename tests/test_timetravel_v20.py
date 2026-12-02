"""Version 2.0: Zeitreise (echter Programmablauf mit künstlicher Uhr), Wiedergabe ohne Blick in die Zukunft,
Werte-Tabelle."""
from __future__ import annotations

import math
import time
from datetime import date, datetime, timedelta, timezone

import pytest

import traid.data.sentiment as sentiment
from traid.config import AppConfig
from traid.data.base import DataProvider
from traid.data.replay import ReplayProvider
from traid.factory import make_calendar
from traid.models import Bar
from traid.money import D
from traid.timetravel import TimeTravel, apply_preset

UTC = timezone.utc


class WaveData(DataProvider):
    """Tageskerzen für jedes Symbol: erst steigend, dann fallend, dann wieder steigend."""

    def history(self, symbol, interval, start, end):
        out = []
        day = start.replace(hour=0, minute=0, second=0, microsecond=0)
        crypto = "-" in symbol
        while day <= end:
            if crypto or day.weekday() < 5:
                i = (day.date() - date(2023, 1, 1)).days
                px = 200 + 60 * math.sin(i / 37.0) + 0.05 * i                         # immer positiv
                ts = day if crypto else day.replace(hour=8)
                p = D(str(round(px, 2)))
                out.append(Bar(symbol, ts, p, p * D("1.01"), p * D("0.99"), p, 1, True))
            day += timedelta(days=1)
        return out


@pytest.fixture(autouse=True)
def offline():
    old = sentiment.OFFLINE
    sentiment.OFFLINE = True
    yield
    sentiment.OFFLINE = old


def test_replay_never_shows_the_future():
    clock = {"now": datetime(2024, 3, 5, 8, 20, tzinfo=UTC)}
    data = WaveData()
    t0, t1 = datetime(2024, 1, 1, tzinfo=UTC), datetime(2024, 3, 31, tzinfo=UTC)
    bars = {"BTC-EUR": data.history("BTC-EUR", "1d", t0, t1), "EUNL.DE": data.history("EUNL.DE", "1d", t0, t1)}
    cals = {"de": make_calendar(AppConfig(market="XETRA")), "us": make_calendar(AppConfig(market="NYSE"))}
    rp = ReplayProvider(bars, cals, lambda: clock["now"])
    btc = rp.history("BTC-EUR", "1d", t0, t1)
    assert btc[-1].ts.date() == date(2024, 3, 5) and not btc[-1].final            # heute: nur Eröffnung bekannt
    assert btc[-1].close == btc[-1].open and btc[-2].final
    assert all(b.ts <= clock["now"] for b in btc)
    clock["now"] = datetime(2024, 3, 5, 7, 30, tzinfo=UTC)                         # vor der Xetra-Eröffnung
    assert rp.history("EUNL.DE", "1d", t0, t1)[-1].ts.date() == date(2024, 3, 4)
    clock["now"] = datetime(2024, 3, 5, 8, 20, tzinfo=UTC)                         # offen: nur Eröffnungskurs
    today = rp.history("EUNL.DE", "1d", t0, t1)[-1]
    assert today.ts.date() == date(2024, 3, 5) and not today.final and today.close == today.open
    clock["now"] = datetime(2024, 3, 5, 16, 45, tzinfo=UTC)
    assert rp.history("EUNL.DE", "1d", t0, t1)[-1].final                            # nach Börsenschluss fertig


def _run(tt: TimeTravel, timeout=120):
    tt.start()
    t0 = time.time()
    while tt.running and time.time() - t0 < timeout:
        time.sleep(0.05)
    assert not tt.running


def test_time_travel_runs_real_engine_separately_and_summarises():
    cfg = apply_preset(AppConfig(), "turbo")
    tt = TimeTravel(cfg, date(2023, 6, 1), date(2023, 9, 30), cash=10000, seconds_per_day=0.0, data=WaveData())
    _run(tt)
    assert tt.state == "fertig", tt.message
    snap = tt.snapshot()
    assert snap is not None and snap.mode.value == "paper"
    assert tt.engine.store.path == ":memory:"                                       # nie das echte Depot
    assert not tt.engine.reports_enabled
    assert tt.benchmark and tt.summary["trades"] > 0
    assert {"end_value", "return", "max_drawdown", "benchmark", "costs"} <= set(tt.summary)
    assert tt.progress() == pytest.approx(1.0, abs=0.02)
    assert any(e.category == "fill" for e in tt.events)
    from traid.ui.components import holding_rows
    rows = holding_rows(snap)
    assert rows and {"symbol", "chips", "price", "day_pct"} <= set(rows[0])
    assert rows[0]["qty"] or all(not r["qty"] for r in rows)                        # Gehaltenes zuerst


def test_time_travel_pause_resume_and_stop():
    cfg = apply_preset(AppConfig(), "ausgewogen")
    tt = TimeTravel(cfg, date(2023, 6, 1), date(2023, 12, 31), cash=5000, seconds_per_day=0.05, data=WaveData())
    tt.start()
    t0 = time.time()
    while tt.state != "läuft" and time.time() - t0 < 60:
        time.sleep(0.02)
    tt.pause()
    assert tt.state == "pausiert"
    day = tt.sim_now
    time.sleep(0.3)
    assert tt.sim_now - day <= timedelta(hours=10)                                  # steht (höchstens 1 Abfrage)
    tt.resume()
    assert tt.state == "läuft"
    tt.set_speed(0.0)
    tt.stop()
    tt.wait(30)
    assert tt.state == "gestoppt" and not tt.running


def test_time_travel_rejects_wrong_dates():
    with pytest.raises(ValueError):
        TimeTravel(AppConfig(), date(2024, 5, 1), date(2024, 4, 1))


def test_display_quotes_only_while_running():
    from traid.controller import Controller
    from traid.storage import Store
    ctl = Controller(store=Store())
    assert ctl.quotes_for_display(None) == {}
