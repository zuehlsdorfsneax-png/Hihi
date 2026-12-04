"""Version 2.6: Stufe „Clever“ (Anteil im Risiko) und Zeitreise „wie im echten Leben“ (Zufallsabweichungen)."""
from __future__ import annotations

import time
from datetime import date, datetime, timezone

import pytest

import traid.data.sentiment as sentiment
from traid.config import (AppConfig, RISK_PRESETS, apply_risk_preset, effective_config, matching_preset,
                          risk_level)
from traid.data.replay import ReplayProvider
from traid.factory import make_calendar
from traid.fees import ExecutionModel
from traid.money import D
from traid.timetravel import RandomExecution, Realism, TimeTravel, apply_preset

from test_timetravel_v20 import WaveData

UTC = timezone.utc


@pytest.fixture(autouse=True)
def offline():
    old = sentiment.OFFLINE
    sentiment.OFFLINE = True
    yield
    sentiment.OFFLINE = old


# ---------------------------------------------------------------- Stufe „Clever“
def test_risk_share_still_works_for_own_selection_and_presets_are_recognised():
    """Seit 3.0 besteht Clever aus Bausteinen (tests/test_bausteine_v30.py); „Anteil im Risiko“ bleibt als
    Einstellung für eigene Auswahl."""
    cfg = AppConfig()
    apply_risk_preset(cfg.autopilot, "maximal")
    assert matching_preset(cfg.autopilot) == "maximal" and effective_config(cfg).trading.risk_share == 1.0
    stars_max = risk_level(cfg.autopilot)[0]
    cfg.autopilot.risk_share = 0.3                                                 # eigene Auswahl: 30 % im Risiko
    assert matching_preset(cfg.autopilot) is None
    assert effective_config(cfg).trading.risk_share == pytest.approx(0.3)
    assert risk_level(cfg.autopilot)[0] == stars_max - 2 == 3                    # „mittel“ statt „sehr hoch“
    for key in RISK_PRESETS:                                                       # jede Stufe wird wiedererkannt
        c = AppConfig()
        apply_risk_preset(c.autopilot, key)
        assert matching_preset(c.autopilot) == key


def test_old_hashes_unchanged_by_risk_share():
    assert AppConfig().legacy_hash() == "6d023d8e36e27018"
    assert effective_config(AppConfig()).legacy_hash() == "230b56ff1ed8ddf2"
    cfg = AppConfig()
    before = cfg.config_hash()
    cfg.autopilot.risk_share = 0.3
    assert cfg.config_hash() != before                                             # echte Änderung zählt


def test_risk_share_sizes_positions(tmp_home):
    from traid.engine import TradingEngine
    from traid.factory import make_sim_broker
    from traid.strategies import create_strategy
    sizes = {}
    for share in (1.0, 0.3):
        cfg = AppConfig(mode="backtest", symbols=["SAP.DE"], interval="1d")
        cfg.trading.risk_share = share
        cal = make_calendar(cfg)
        eng = TradingEngine(cfg, make_sim_broker(cfg, cal), None, create_strategy("buy_hold", {}), store=None,
                            calendar=cal)
        snap = eng._account()
        sizes[share] = eng._target_qty("SAP.DE", 1.0, D("100"), snap, 1.0)
    assert float(sizes[0.3]) == pytest.approx(float(sizes[1.0]) * 0.3, rel=0.02)


# ---------------------------------------------------------------- Zeitreise „wie im echten Leben“
def _bars():
    data = WaveData()
    t0, t1 = datetime(2024, 1, 1, tzinfo=UTC), datetime(2024, 3, 31, tzinfo=UTC)
    return {"BTC-EUR": data.history("BTC-EUR", "1d", t0, t1)}


def test_intraday_path_stays_inside_the_day_and_never_shows_close_early():
    bars = _bars()
    real = Realism(42)
    bar = bars["BTC-EUR"][40]
    path = real._path("BTC-EUR", bar)
    assert path[0] == pytest.approx(float(bar.open)) and path[-1] == pytest.approx(float(bar.close))
    assert all(float(bar.low) - 1e-9 <= x <= float(bar.high) + 1e-9 for x in path)
    assert Realism(42)._path("BTC-EUR", bar) == path != Realism(43)._path("BTC-EUR", bar)
    cals = {"de": make_calendar(AppConfig(market="XETRA")), "us": make_calendar(AppConfig(market="NYSE"))}
    clock = {"now": datetime(2024, 2, 10, 12, 0, tzinfo=UTC)}
    rp = ReplayProvider(bars, cals, lambda: clock["now"], intraday=real)
    today = rp.history("BTC-EUR", "1d", datetime(2024, 2, 1, tzinfo=UTC), clock["now"])[-1]
    assert not today.final and today.low <= today.close <= today.high
    assert all(b.ts <= clock["now"] for b in rp.history("BTC-EUR", "1d", datetime(2024, 1, 1, tzinfo=UTC),
                                                         clock["now"]))


def test_random_execution_varies_but_stays_close():
    ex = RandomExecution(ExecutionModel(), 7)
    prices = {ex.exec_price(True, D("100")) for _ in range(50)}
    assert len(prices) > 5 and all(D("100") < p < D("100.2") for p in prices)
    assert sorted(RandomExecution(ExecutionModel(), 7).exec_price(False, D("100")) for _ in range(5)) == \
        sorted(RandomExecution(ExecutionModel(), 7).exec_price(False, D("100")) for _ in range(5))


def test_tick_times_shift_but_keep_order():
    times = Realism(5).tick_times(date(2024, 3, 1))
    assert times == sorted(times) and len(times) == 5 and times[0].date() == date(2024, 3, 1)
    assert times != Realism(6).tick_times(date(2024, 3, 1))


def _end_value(**kw):
    cfg = apply_preset(AppConfig(), "turbo")
    tt = TimeTravel(cfg, date(2023, 6, 1), date(2023, 9, 30), cash=10000, seconds_per_day=0.0, data=WaveData(), **kw)
    tt.start()
    t0 = time.time()
    while tt.running and time.time() - t0 < 120:
        time.sleep(0.05)
    assert tt.state == "fertig", tt.message
    return tt.summary["end_value"]


def test_exact_replay_is_identical_and_realistic_runs_differ():
    assert _end_value() == _end_value()                                          # exakt wiederholbar
    a, b, a2 = _end_value(realistic=True, seed=1), _end_value(realistic=True, seed=2), \
        _end_value(realistic=True, seed=1)
    assert a == a2 and a != b                                                      # gleiche Startzahl = gleicher Lauf
    assert abs(a / b - 1) < 0.2                                                    # klein, kein anderes Spiel
