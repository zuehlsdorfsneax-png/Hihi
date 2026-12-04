"""Version 3.0: Bausteine – mehrere Regeln mit festen Anteilen in einem Depot (Clever 3.0), Umstellung alter
Clever-Simulationen."""
from __future__ import annotations

import json
import math
from datetime import datetime, timedelta, timezone

import pytest

from traid.config import (AppConfig, apply_risk_preset, effective_config, is_old_clever, load_config,
                          matching_preset, migrate_config, risk_level, save_config)
from traid.engine import TradingEngine
from traid.factory import make_calendar, make_sim_broker
from traid.models import Bar
from traid.money import D
from traid.strategies import create_strategy
from traid.strategies.base import Signal, StrategyContext

UTC = timezone.utc


def test_clever_is_thirty_percent_maximal_plus_seventy_percent_safe():
    cfg = AppConfig()
    apply_risk_preset(cfg.autopilot, "clever")
    eff = effective_config(cfg)
    assert matching_preset(cfg.autopilot) == "clever" and risk_level(cfg.autopilot) == (3, "mittel")
    assert eff.strategy.name == "bausteine" and eff.trading.leverage == 2.0
    sleeves = eff.strategy.params["sleeves"]
    assert [(s["preset"], s["share"], s["safe"]) for s in sleeves] == [("maximal", 0.3, False), ("sicher", 0.7, True)]
    assert sleeves[0]["params"]["fng_boost"] == 60 and sleeves[0]["leverage"] == 2.0
    assert set(sleeves[1]["symbols"]) == {"XEON.DE", "EUNH.DE", "4GLD.DE"} and sleeves[1]["leverage"] == 1.0
    assert set(eff.symbols) == set(sleeves[0]["symbols"]) | set(sleeves[1]["symbols"])
    assert eff.trading.self_check_days == 200                                       # Selbstkontrolle automatisch


def test_sleeve_signals_get_share_weight_and_own_leverage():
    st = create_strategy("bausteine", {"leverage": 2.0, "sleeves": [
        {"name": "Trend", "share": 0.3, "symbols": ["A", "B"], "strategy": "buy_hold", "params": {}, "leverage": 2.0,
         "short": True},
        {"name": "Sicher", "share": 0.7, "symbols": ["C"], "strategy": "buy_hold", "params": {}, "leverage": 1.0,
         "safe": True}]})
    t0 = datetime(2024, 1, 1, tzinfo=UTC)
    bars = [Bar("A", t0 + timedelta(days=i), D(100), D(101), D(99), D(100), 1, True) for i in range(60)]
    ctx = StrategyContext("A", t0, D(0), True, state=st.symbol_state("A"))
    sig = st.on_bar(ctx, bars)
    assert sig.weight == pytest.approx(0.15) and sig.target == pytest.approx(1.0) and not sig.safe
    ctx = StrategyContext("C", t0, D(0), True, state=st.symbol_state("C"))
    sig = st.on_bar(ctx, [Bar("C", b.ts, b.open, b.high, b.low, b.close, 1, True) for b in bars])
    assert sig.weight == pytest.approx(0.7) and sig.target == pytest.approx(0.5) and sig.safe  # 1× statt 2×: halbes Ziel
    with pytest.raises(ValueError):
        create_strategy("bausteine", {"sleeves": [{"share": 0.5, "symbols": ["A"], "strategy": "buy_hold"},
                                                  {"share": 0.5, "symbols": ["A"], "strategy": "buy_hold"}]})


def _bars(symbol, n, drift):
    t0 = datetime(2023, 1, 2, tzinfo=UTC)
    out, px = [], 100.0
    for i in range(n):
        px *= 1 + drift + 0.004 * math.sin(i / 4)
        p = D(f"{px:.4f}")
        out.append(Bar(symbol, t0 + timedelta(days=i), p, p * D("1.01"), p * D("0.99"), p, 1, True))
    return out


def test_engine_runs_clever_and_safe_part_never_borrows():
    cfg = AppConfig(mode="backtest", starting_cash=10000.0, interval="1d")
    apply_risk_preset(cfg.autopilot, "clever")
    eff = effective_config(cfg)
    eff.mode, eff.market = "backtest", "24/7"
    eff.risk.max_drawdown_pct = 1.0
    eff.backtest.liquidate_at_end = False                                           # Bestand am Ende ansehen
    cal = make_calendar(eff)
    strat = create_strategy(eff.strategy.name, eff.strategy.params)
    eng = TradingEngine(eff, make_sim_broker(eff, cal), None, strat, store=None, calendar=cal)
    bars = {s: _bars(s, 500, 0.002 if s in ("SXRV.DE", "BTC-EUR", "ETH-EUR") else 0.0003) for s in eff.symbols}
    res = eng.run_backtest(bars)
    assert res.metrics["trades"] > 0
    snap = eng._account()
    safe_value = sum(abs(p.qty) * p.last_price for s, p in snap.positions.items() if s in ("XEON.DE", "EUNH.DE",
                                                                                            "4GLD.DE"))
    assert safe_value > 0 and float(safe_value) <= float(snap.equity) * 0.75        # sicherer Teil ≈ 70 %, nie Kredit


def test_old_clever_simulation_is_migrated_but_real_money_is_not(tmp_path):
    old = AppConfig()
    old.autopilot.assets, old.autopilot.profile = ["tech", "krypto"], 4
    old.autopilot.allow_short = old.autopilot.allow_leverage = True
    old.autopilot.risk_share = 0.3
    assert is_old_clever(old.autopilot)
    path = tmp_path / "settings.json"
    save_config(old, path)
    cfg = load_config(path)
    assert matching_preset(cfg.autopilot) == "clever" and cfg._notes
    assert json.loads(path.read_text(encoding="utf-8"))["autopilot"]["risk_share"] == 1.0     # gleich gespeichert
    live = AppConfig(mode="live")
    live.autopilot = old.autopilot
    live.autopilot.risk_share = 0.3
    live.autopilot.assets = ["tech", "krypto"]
    assert migrate_config(live) == [] and sorted(live.autopilot.assets) == ["krypto", "tech"]
    assert Signal(1.0).safe is False
