"""Bekannte Strategien (Version 1.5) und das Turbo-Profil."""
from datetime import datetime, timezone

import numpy as np
import pytest
from conftest import make_bars

from traid.config import AppConfig, AutopilotConfig, RISK_PRESETS, effective_config, is_turbo, risk_level
from traid.factory import make_calendar, make_sim_broker
from traid.engine import TradingEngine
from traid.money import D
from traid.strategies import create_strategy
from traid.strategies.base import StrategyContext

UTC = timezone.utc
T = datetime(2025, 1, 1, tzinfo=UTC)
CLASSIC = ["dual_momentum", "accel_momentum", "haa", "turtle", "macd_trend", "rsi2", "supertrend", "tsmom", "lev_trend"]


def ctx(symbol="X", universe=None, short=False):
    return StrategyContext(symbol, T, D(0), short, universe=universe or {})


def run_all(strategy, bars, universe=None):
    """Signal je Balken – wie die Engine (nur Vergangenheit sichtbar)."""
    out = []
    st = {}
    for i in range(1, len(bars) + 1):
        uni = {k: v[:i] for k, v in (universe or {}).items()}
        c = StrategyContext(bars[0].symbol, bars[i - 1].ts, D(0), False, state=st, universe=uni)
        out.append(strategy.on_bar(c, bars[:i]))
    return out


def wave(n=600, seed=3):
    rng = np.random.default_rng(seed)
    return list(100 * np.exp(np.cumsum(rng.normal(0.0004, 0.015, n))))


@pytest.mark.parametrize("key", CLASSIC)
def test_no_lookahead(key):
    """Ein Signal zum Zeitpunkt t darf sich nicht ändern, wenn spätere Kurse bekannt werden."""
    prices = wave()
    bars = make_bars("X", prices)
    full = run_all(create_strategy(key), bars)
    cut = run_all(create_strategy(key), bars[:450])
    assert [s.target for s in full[:450]] == [s.target for s in cut]


def test_dual_momentum_picks_strongest_or_safe_haven():
    n = 300
    up = make_bars("AKTIE", [100 * 1.003 ** i for i in range(n)])
    flat = make_bars("GOLD", [100 * 1.0005 ** i for i in range(n)])
    bond = make_bars("EUNH.DE", [100 * 1.0002 ** i for i in range(n)])
    uni = {"AKTIE": up, "GOLD": flat, "EUNH.DE": bond}
    s = create_strategy("dual_momentum")
    assert s.on_bar(ctx("AKTIE", uni), up).weight == 1.0
    assert s.on_bar(ctx("GOLD", uni), flat).weight == 0.0
    down = make_bars("AKTIE", [100 * 0.998 ** i for i in range(n)])
    uni2 = {"AKTIE": down, "GOLD": make_bars("GOLD", [100 * 0.999 ** i for i in range(n)]), "EUNH.DE": bond}
    s2 = create_strategy("dual_momentum")
    assert s2.on_bar(ctx("EUNH.DE", uni2), bond).weight == 1.0     # alles schwach -> sicherer Hafen
    assert s2.on_bar(ctx("AKTIE", uni2), down).weight == 0.0


def test_turtle_breakout_and_exit():
    prices = [100.0] * 60 + [101 + i for i in range(10)] + [110 - 3 * i for i in range(15)]
    sigs = run_all(create_strategy("turtle"), make_bars("X", prices, spread=0.5))
    targets = [s.target for s in sigs]
    assert targets[61] == 1.0            # Ausbruch über das 55-Tage-Hoch
    assert targets[-1] == 0.0            # Bruch des 20-Tage-Tiefs -> raus
    assert 0 < sigs[61].weight <= 1.0


def test_rsi2_buys_dip_in_uptrend_and_sells_on_recovery():
    prices = [100 * 1.002 ** i for i in range(240)]
    prices += [prices[-1] * 0.97, prices[-1] * 0.94, prices[-1] * 0.99, prices[-1] * 1.02]
    sigs = [s.target for s in run_all(create_strategy("rsi2"), make_bars("X", prices))]
    assert sigs[-3] == 1.0 and sigs[-1] == 0.0


def test_supertrend_flips_on_trend_break():
    prices = [100 + i for i in range(60)] + [160 - 4 * i for i in range(20)]
    sigs = [s.target for s in run_all(create_strategy("supertrend"), make_bars("X", prices, spread=1.0))]
    assert sigs[55] == 1.0 and sigs[-1] == 0.0


def test_lev_trend_and_tsmom_follow_long_trend():
    up = make_bars("X", [100 * 1.001 ** i for i in range(300)])
    down = make_bars("X", [100 * 0.999 ** i for i in range(300)])
    assert create_strategy("lev_trend").on_bar(ctx(), up).target == 1.0
    assert create_strategy("lev_trend").on_bar(ctx(), down).target == 0.0
    assert create_strategy("tsmom").on_bar(ctx(), up).target > 0
    assert create_strategy("tsmom").on_bar(ctx(), down).target == 0.0       # ohne Short: Cash


def test_turbo_preset_maps_to_supertrend_with_leverage_and_protection():
    p = RISK_PRESETS["turbo"]
    cfg = AppConfig()
    cfg.autopilot.assets, cfg.autopilot.allow_leverage = list(p["assets"]), p["allow_leverage"]
    cfg.autopilot.profile, cfg.autopilot.protection = p["profile"], p["protection"]
    eff = effective_config(cfg)
    assert is_turbo(cfg.autopilot) and eff.strategy.name == "supertrend"
    assert eff.trading.leverage == 2.0 and eff.trading.protection == 0.3
    assert {"SXRV.DE", "BTC-EUR", "EUNH.DE"} <= set(eff.symbols)
    assert risk_level(cfg.autopilot)[0] == 5
    assert eff.validate() == []
    # Standard bleibt der Autopilot – und alte Läufe bleiben fortsetzbar (Hash unverändert)
    assert effective_config(AppConfig()).strategy.name == "autopilot"
    assert AppConfig().legacy_hash() == "6d023d8e36e27018"


def test_turbo_backtest_runs_with_leverage():
    cfg = AppConfig(mode="backtest", symbols=["A", "B"], interval="1d", starting_cash=1000.0, fee_profile="zero")
    cfg.autopilot.enabled = False
    cfg.trading.leverage = cfg.risk.max_leverage = cfg.risk.max_position_pct = 2.0
    cal = make_calendar(cfg)
    bars = {"A": make_bars("A", [100 * 1.004 ** i for i in range(120)], spread=0.5),
            "B": make_bars("B", [100 * 1.002 ** i for i in range(120)], spread=0.5)}
    eng = TradingEngine(cfg, make_sim_broker(cfg, cal), None, create_strategy("supertrend"), calendar=cal)
    r = eng.run_backtest(bars)
    assert r.fills and r.metrics["end_value"] > 1000
    # Hebel wurde genutzt: mehr als das Eigenkapital investiert
    assert max(f.qty * f.price for f in r.fills) > 600


def test_ibkr_rejects_crypto_symbols():
    cfg = AppConfig(mode="broker_paper", broker="ibkr", symbols=["EUNL.DE", "BTC-EUR"])
    cfg.autopilot.enabled = False
    assert any("Krypto" in e for e in cfg.validate())


def test_supertrend_needs_enough_history_and_converges():
    """Mit zu kurzer Vorgeschichte darf Supertrend kein (zufälliges) Signal geben; danach unabhängig vom Start."""
    prices = [200 * 0.995 ** i for i in range(300)]                      # lange Abwärtsbewegung
    bars = make_bars("X", prices, spread=1.0)
    short = run_all(create_strategy("supertrend"), bars[-15:])
    assert all(s.target is None for s in short)                         # früher: „aufwärts“ = Kauf im Abwärtstrend
    long_a = run_all(create_strategy("supertrend"), bars[-60:])[-1]
    long_b = run_all(create_strategy("supertrend"), bars)[-1]
    assert long_a.target == long_b.target == 0.0
