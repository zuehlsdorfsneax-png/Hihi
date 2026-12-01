"""Algorithmus 1.3: gestufter Trend, Mischung, Gewinnsicherung, Unterkonto beim Budget-Deckel, Guthabenzinsen."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from conftest import make_bars
from test_engine import Scripted, bars_on, cfg_for, engine, weekdays

from traid.config import AppConfig, effective_config
from traid.engine import TradingEngine
from traid.factory import make_calendar, make_sim_broker
from traid.models import Fill, Side
from traid.money import D
from traid.storage import Store
from traid.strategies import create_strategy
from traid.strategies.auto import _candidates
from traid.strategies.base import StrategyContext

UTC = timezone.utc
T = datetime(2025, 1, 1, tzinfo=UTC)


def test_autopilot_has_no_cash_candidate_anymore():
    for profile in (0, 1, 2):
        names = [c[0] for c in _candidates(profile, 4)]
        assert "Bargeld" not in names and "Halten" in names


def test_trend_multi_grades_exposure():
    up = make_bars("X", [100 * 1.002 ** i for i in range(300)])
    mixed = make_bars("X", [100 * 1.002 ** i for i in range(285)] + [100 * 1.002 ** 285 * 0.99 ** i for i in range(1, 16)])
    s = create_strategy("trend_multi", {"rebalance": 0})
    assert s.on_bar(StrategyContext("X", T, D(0), False), up).target == 1.0
    target = create_strategy("trend_multi", {"rebalance": 0}).on_bar(StrategyContext("X", T, D(0), False), mixed).target
    assert target == 0.5                              # 6 und 12 Monate im Plus, 1 und 3 Monate im Minus


def test_ensemble_blends_weights():
    n = 300
    uni = {"A": make_bars("A", [100 * 1.002 ** i for i in range(n)]),
           "B": make_bars("B", [100 * 1.001 ** i for i in range(n)]),
           "C": make_bars("C", [100 * 0.999 ** i for i in range(n)])}
    s = create_strategy("ensemble")
    weights = {k: s.on_bar(StrategyContext(k, T, D(0), False, universe=uni), v).weight for k, v in uni.items()}
    assert abs(sum(weights.values()) - 1.0) < 0.35    # grob voll investiert
    assert weights["A"] > weights["C"]                # starker Wert bekommt mehr


def test_protection_reduces_risk_after_drawdown_and_reinvests():
    cfg = cfg_for(backtest__liquidate_at_end=False, trading__protection=0.2, trading__protection_multiplier=9.0)
    days = weekdays(30)
    prices = [100] * 10 + [100 - 2 * i for i in range(1, 11)] + [80] * 10      # −20 % Einbruch
    eng = engine(cfg, Scripted([1.0] * 30))
    eng.run_backtest({"X": bars_on(days, prices)})
    acct = eng.broker.acct
    assert eng.protection_factor() < 0.5                # am Tief nur noch ein kleiner Teil riskant
    assert acct.equity > D("800")                       # Kurs −20 %, Depot bleibt innerhalb der 20-%-Grenze
    assert acct.positions["X"].qty * D(80) < acct.equity * D("0.5")
    assert acct.cash > 0                                # geschützter Teil liegt in Cash


def test_protection_with_extra_safe_asset_keeps_it_out_of_strategy():
    cfg = cfg_for(symbols=["X"], trading__protection=0.2, trading__protection_multiplier=9.0,
                  trading__safe_symbol="SAFE")
    eng = engine(cfg, create_strategy("buy_hold"))
    assert eng.symbols == ["X", "SAFE"] and eng.strategy_symbols == ["X"] and eng.safe_only == "SAFE"
    days = weekdays(30)
    prices = [100] * 10 + [100 - 2 * i for i in range(1, 11)] + [80] * 10
    eng.run_backtest({"X": bars_on(days, prices), "SAFE": bars_on(days, [50] * 30)})
    assert "SAFE" not in eng._universe()


def test_capital_limit_budget_shrinks_after_realized_losses():
    cfg = cfg_for(mode="paper", trading__capital_limit=50.0)
    eng = engine(cfg, create_strategy("manual"))
    eng.last_prices["X"] = (D(10), T)
    snap = eng.broker.account()
    assert eng._sizing_equity(snap) == D("50")
    # Kauf 4 @ 10, Verkauf 4 @ 5 -> 20 € realisierter Verlust + 2 € Gebühren
    eng._budget_account().apply_fill(Fill("a", "o", "X", Side.BUY, D(4), D(10), D(1), T))
    eng._budget_account().apply_fill(Fill("b", "o", "X", Side.SELL, D(4), D(5), D(1), T))
    assert eng._sizing_equity(eng.broker.account()) == D("28.00")


def test_cash_interest_is_credited_in_simulation():
    cfg = cfg_for(backtest__liquidate_at_end=False)
    cfg.financing.cash_rate_pa = 0.0365
    cal = make_calendar(cfg)
    eng = TradingEngine(cfg, make_sim_broker(cfg, cal), None, create_strategy("cash"), store=Store(), calendar=cal)
    days = weekdays(11)
    res = eng.run_backtest({"X": bars_on(days, [10] * 11)})
    assert eng.broker.acct.cash > D("1000")             # 1000 € × 3,65 % × Tage/365


def test_effective_config_maps_protection_choice():
    cfg = AppConfig()
    cfg.autopilot.protection = 0.2
    eff = effective_config(cfg)
    assert eff.trading.protection == 0.2 and eff.trading.protection_multiplier == 9.0 and eff.trading.safe_symbol == ""


def test_budget_result_survives_restart(tmp_path):
    """Echtgeld/Broker: Verluste vor einem Neustart verkleinern weiterhin den Einsatz."""
    store = Store(tmp_path / "budget.db")
    cfg = cfg_for(mode="broker_paper", trading__capital_limit=50.0)
    eng = engine(cfg, create_strategy("manual"), store=store)
    eng.start_run()
    eng.last_prices["X"] = (D(10), T)
    eng._budget_account().apply_fill(Fill("a", "o", "X", Side.BUY, D(4), D(10), D(1), T))
    eng._budget_account().apply_fill(Fill("b", "o", "X", Side.SELL, D(4), D(5), D(1), T))
    eng._persist_budget()
    assert eng._sizing_equity(eng.broker.account()) == D("28.00")
    # "Neustart": neue Engine, gleiche Datenbank -> Verlust ist nicht vergessen
    eng2 = engine(cfg, create_strategy("manual"), store=store)
    eng2.start_run()
    assert eng2._sizing_equity(eng2.broker.account()) == D("28.00")
