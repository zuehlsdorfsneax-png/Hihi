"""Version 2.7: Schutz in unbekannten Lagen – Kursprüfung gegen Datenfehler (und weitere Schutzregeln)."""
from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone

import pytest

from traid.config import AppConfig
from traid.engine import TradingEngine
from traid.factory import make_calendar, make_sim_broker
from traid.models import Bar
from traid.money import D
from traid.priceguard import PriceGuard, plausible
from traid.strategies import create_strategy

UTC = timezone.utc


def _closes(n=80, start=100.0, daily=0.01):
    return [start * math.exp(daily * math.sin(i)) for i in range(n)]


def test_plausible_accepts_normal_moves_and_rejects_glitches():
    closes = _closes()
    last = closes[-1]
    assert plausible(last * 1.3, closes) and plausible(last * 0.7, closes)      # normaler großer Tag
    assert not plausible(last * 10, closes) and not plausible(last * 0.1, closes)
    assert plausible(last * 10, closes[:10])                                     # zu wenig Geschichte: keine Prüfung


def test_guard_drops_glitch_and_confirms_real_new_level():
    closes = _closes()
    g = PriceGuard()
    assert g.check("X", closes[-1] * 10, closes) == "hold"                      # Ausreißer: zurückhalten
    assert g.check("X", closes[-1] * 1.01, closes) == "ok" and "X" not in g.held  # zurück: war ein Datenfehler
    assert g.check("X", closes[-1] * 0.3, closes) == "hold"                     # echter Absturz …
    assert g.check("X", closes[-1] * 0.32, closes) == "confirm"                 # … am nächsten Tag bestätigt


def _bars(symbol, n=300, glitch_at=None, factor=10):
    out, px = [], 100.0
    t0 = datetime(2024, 1, 1, tzinfo=UTC)
    for i in range(n):
        px *= 1.003 + 0.004 * math.sin(i / 3)                     # ruhiger Aufwärtstrend: Supertrend bleibt drin
        c = px * factor if i == glitch_at else px
        p, q = D(f"{px:.4f}"), D(f"{c:.4f}")
        out.append(Bar(symbol, t0 + timedelta(days=i), p, max(p, q) * D("1.01"), min(p, q) * D("0.99"), q, 1, True))
    return out


@pytest.mark.parametrize("check", [True, False])
def test_backtest_ignores_one_day_glitch(check):
    cfg = AppConfig(mode="backtest", symbols=["X-EUR"], market="24/7", interval="1d")
    cfg.risk.price_check = check
    cfg.risk.max_drawdown_pct = 1.0
    cal = make_calendar(cfg)
    eng = TradingEngine(cfg, make_sim_broker(cfg, cal), None, create_strategy("supertrend", {}), store=None,
                        calendar=cal)
    res = eng.run_backtest({"X-EUR": _bars("X-EUR", glitch_at=250, factor=0.1)})
    peak, dd = 0.0, 0.0
    for _, v in res.equity_curve:
        peak = max(peak, float(v))
        dd = max(dd, 1 - float(v) / peak)
    warned = any("unplausibel" in e.message for e in res.events)
    glitch_day = datetime(2024, 1, 1, tzinfo=UTC) + timedelta(days=250)
    sells = [f for f in res.fills if f.side.value == "sell" and glitch_day <= f.ts <= glitch_day + timedelta(days=5)]
    if check:
        assert warned and not sells and dd < 0.05                                   # Datenfehler nie gehandelt
    else:
        assert not warned and sells and dd > 0.5                                    # ohne Prüfung: verkauft


def test_price_check_does_not_change_old_hashes():
    assert AppConfig().legacy_hash() == "6d023d8e36e27018"


# ---------------------------------------------------------------- Selbstkontrolle
def test_self_check_automatic_only_where_measured_free():
    from traid.config import apply_risk_preset, effective_config
    for key, expected in (("clever", 200), ("riskant", 200), ("maximal", 0), ("turbo", 0), ("ausgewogen", 0)):
        c = AppConfig()
        apply_risk_preset(c.autopilot, key)
        assert effective_config(c).trading.self_check_days == expected, key
    c = AppConfig()
    apply_risk_preset(c.autopilot, "maximal")
    c.autopilot.self_check = "an"
    assert effective_config(c).trading.self_check_days == 200
    apply_risk_preset(c.autopilot, "clever")
    c.autopilot.self_check = "aus"
    assert effective_config(c).trading.self_check_days == 0
    assert AppConfig().legacy_hash() == "6d023d8e36e27018"


def test_self_check_halves_positions_when_depot_lags_and_reports_it():
    from traid.strategies.base import Signal
    cfg = AppConfig(mode="backtest", symbols=["X-EUR"], market="24/7", interval="1d")
    cfg.trading.self_check_days, cfg.trading.self_check_margin, cfg.trading.self_check_factor = 200, 0.05, 0.5
    cal = make_calendar(cfg)
    eng = TradingEngine(cfg, make_sim_broker(cfg, cal), None, create_strategy("supertrend", {}), store=None,
                        calendar=cal)
    t0 = datetime(2024, 1, 1, tzinfo=UTC)
    eng.equity_curve = [(t0 + timedelta(days=i), D("10000")) for i in range(250)]
    now = t0 + timedelta(days=250)
    assert eng._self_check(Signal(1.0, "Trend"), now).target == 1.0               # alles normal
    eng.equity_curve.append((now, D("9000")))                                      # 10 % unter dem Durchschnitt
    later = now + timedelta(hours=1)
    sig = eng._self_check(Signal(1.0, "Trend"), later)
    assert sig.target == 0.5 and "Selbstkontrolle" in sig.reason
    assert any("Selbstkontrolle aktiv" in e.message for e in eng.events)
    eng.equity_curve.append((later + timedelta(days=1), D("10100")))
    assert eng._self_check(Signal(1.0, "Trend"), later + timedelta(days=1)).target == 1.0
    assert any("Selbstkontrolle beendet" in e.message for e in eng.events)
