from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from conftest import make_bars

from traid.config import AppConfig
from traid.data.base import DataProvider
from traid.engine import EngineState, ManualOrderRequest, TradingEngine
from traid.factory import load_backtest_bars, make_calendar, make_sim_broker
from traid.models import Bar, Mode, OrderStatus, Quote
from traid.money import D
from traid.storage import Store
from traid.strategies import create_strategy
from traid.strategies.base import Signal, Strategy

UTC = timezone.utc


def cfg_for(**kw) -> AppConfig:
    cfg = AppConfig(mode="backtest", data_provider="synthetic", symbols=["X"], interval="1d",
                    starting_cash=1000.0, fee_profile="zero", market="XETRA")
    cfg.execution.half_spread_bps = 0
    cfg.execution.slippage_bps = 0
    for key, value in kw.items():
        section, _, name = key.partition("__")
        if name:
            setattr(getattr(cfg, section), name, value)
        else:
            setattr(cfg, key, value)
    return cfg


def engine(cfg, strategy, store=None, data=None, clock=None, live_confirmed=False):
    cal = make_calendar(cfg)
    return TradingEngine(cfg, make_sim_broker(cfg, cal), data, strategy, store=store or Store(),
                         calendar=cal, clock=clock, live_confirmed=live_confirmed)


class Scripted(Strategy):
    """Liefert vorgegebene Ziele je Balkennummer – für exakt nachrechenbare Tests."""
    key = "scripted"
    title = "Skript"

    def __init__(self, targets):
        super().__init__()
        self.targets = targets

    @property
    def warmup_bars(self):
        return 1

    def on_bar(self, ctx, bars):
        i = len(bars) - 1
        return Signal(self.targets[i] if i < len(self.targets) else None, f"#{i}")


def weekdays(n, start=datetime(2025, 1, 6, 8, 0, tzinfo=UTC)):
    days, d = [], start
    while len(days) < n:
        if d.weekday() < 5:
            days.append(d)
        d += timedelta(days=1)
    return days


def bars_on(days, closes, opens=None):
    return [Bar("X", ts, D(opens[i] if opens else c), D(max(c, opens[i] if opens else c)),
                D(min(c, opens[i] if opens else c)), D(c), D(1000)) for i, (ts, c) in enumerate(zip(days, closes))]


def test_signal_executes_at_next_open_no_lookahead():
    cfg = cfg_for(backtest__liquidate_at_end=False)
    days = weekdays(3)
    bars = bars_on(days, [10, 20, 30], opens=[10, 12, 25])
    eng = engine(cfg, Scripted([1.0, None, None]))
    res = eng.run_backtest({"X": bars})
    fills = res.fills
    assert len(fills) == 1
    assert fills[0].price == Decimal("12")        # Eröffnung des Folgetags, nicht Schluss 10
    assert fills[0].ts == days[1]


def test_roadmap_paper_and_pen_10_euro():
    """Fahrplan S. 9: 10 € Start, 1 € Kauf, 1 € Verkaufsreserve -> 8 € investiert, Ende 8 € Cash, 2 € Kosten."""
    cfg = cfg_for(starting_cash=10.0, fee_profile="trade_republic", backtest__liquidate_at_end=False)
    days = weekdays(4)
    bars = bars_on(days, [8, 8, 8, 8])
    eng = engine(cfg, Scripted([1.0, None, 0.0, None]))
    res = eng.run_backtest({"X": bars})
    assert [f.side.value for f in res.fills] == ["buy", "sell"]
    assert res.fills[0].qty * res.fills[0].price == Decimal("8")
    snap = eng.broker.account()
    assert snap.cash == Decimal("8.00")
    assert snap.fees_paid == Decimal("2.00")
    assert res.metrics["end_value"] == 8.0


def test_backtest_is_deterministic_roadmap_case_D():
    def run():
        cfg = cfg_for(symbols=["A", "B"], interval="1d", trading__allow_short=True,
                      backtest__days=200, fee_profile="trade_republic")
        cfg.execution.half_spread_bps = 3
        cfg.execution.slippage_bps = 2
        cal = make_calendar(cfg)
        bars, h, _ = load_backtest_bars(cfg, cal, now=datetime(2025, 6, 1, tzinfo=UTC))
        eng = engine(cfg, create_strategy("trend_sma", {"fast": 5, "slow": 20}))
        res = eng.run_backtest(bars, h)
        return [(f.ts, f.symbol, f.side, f.qty, f.price, f.fee) for f in res.fills], res.metrics["end_value"], h
    a, b = run(), run()
    assert a == b
    assert a[0]  # es wurde gehandelt


def test_changing_future_price_does_not_change_past_bookings():
    cfg = cfg_for(backtest__liquidate_at_end=False)
    days = weekdays(30)
    closes = [100 + (i % 7) * 3 for i in range(30)]
    strat = lambda: create_strategy("trend_sma", {"fast": 3, "slow": 8})
    res1 = engine(cfg, strat()).run_backtest({"X": bars_on(days, closes)})
    changed = closes[:]
    changed[25] = 500
    res2 = engine(cfg, strat()).run_backtest({"X": bars_on(days, changed)})
    cut = days[25]
    before1 = [(f.ts, f.qty, f.price) for f in res1.fills if f.ts <= cut]
    before2 = [(f.ts, f.qty, f.price) for f in res2.fills if f.ts <= cut]
    assert before1 == before2


def test_short_and_leverage_in_backtest():
    cfg = cfg_for(trading__allow_short=True, trading__leverage=2.0, risk__max_leverage=2.0,
                  risk__max_position_pct=2.0, backtest__liquidate_at_end=True)
    days = weekdays(5)
    bars = bars_on(days, [100, 100, 90, 90, 90])
    eng = engine(cfg, Scripted([-1.0, None, None, None, None]))
    res = eng.run_backtest({"X": bars})
    first = res.fills[0]
    assert first.side.value == "sell" and first.qty == 19   # 1000 × 2 × 0,98 / 100 -> 19 ganze Stücke
    assert res.metrics["end_value"] > 1000                   # Short-Gewinn bei fallendem Kurs
    assert eng.broker.account().positions == {}


def test_daytrading_flattens_before_close():
    cfg = cfg_for(interval="30m", trading__style="daytrade", trading__intraday_flatten_minutes=30,
                  trading__no_new_entries_minutes=60, backtest__liquidate_at_end=False)
    start = datetime(2025, 1, 6, 8, 0, tzinfo=UTC)  # 09:00 Berlin
    bars = make_bars("X", [10] * 17, start=start, step=timedelta(minutes=30))
    eng = engine(cfg, Scripted([1.0] * 17))
    res = eng.run_backtest({"X": bars})
    assert res.fills[0].side.value == "buy"
    assert res.fills[-1].side.value == "sell"
    assert eng.broker.acct.position_qty("X") == 0
    berlin_close = datetime(2025, 1, 6, 16, 30, tzinfo=UTC)
    assert res.fills[-1].ts < berlin_close


def test_stop_loss_closes_and_blocks_reentry():
    cfg = cfg_for(trading__use_stop_loss=True, trading__stop_loss_pct=0.05, backtest__liquidate_at_end=False)
    days = weekdays(6)
    bars = bars_on(days, [100, 100, 90, 90, 90, 90])
    eng = engine(cfg, Scripted([1.0] * 6))
    res = eng.run_backtest({"X": bars})
    sides = [f.side.value for f in res.fills]
    assert sides == ["buy", "sell"]
    assert any("Stop-Loss" in e.message for e in res.events)


def test_live_mode_requires_confirmation():
    cfg = cfg_for(mode="live")
    with pytest.raises(PermissionError):
        engine(cfg, create_strategy("cash"))


def test_paper_mode_refuses_live_money_broker():
    cfg = cfg_for(mode="paper")
    cal = make_calendar(cfg)
    broker = make_sim_broker(cfg, cal)
    broker.is_live_money = True
    with pytest.raises(PermissionError):
        TradingEngine(cfg, broker, None, create_strategy("cash"), calendar=cal)


class FakeLive(DataProvider):
    name = "fake"

    def __init__(self, bars):
        self.bars = bars
        self.now = None

    def history(self, symbol, interval, start, end):
        return [b for b in self.bars if start <= b.ts <= end and b.ts + timedelta(minutes=5) <= end]

    def latest_quote(self, symbol):
        return None


def test_live_paper_tick_trades_only_new_bars_and_fills_at_current_price():
    cfg = cfg_for(mode="paper", interval="5m", trading__poll_seconds=5)
    start = datetime(2025, 1, 6, 9, 0, tzinfo=UTC)  # 10:00 Berlin
    bars = make_bars("X", [10 + i * 0.1 for i in range(40)], start=start, step=timedelta(minutes=5))
    data = FakeLive(bars)
    clock_box = {"now": start + timedelta(minutes=5 * 30)}
    eng = engine(cfg, create_strategy("buy_hold"), data=data, clock=lambda: clock_box["now"])
    eng.start_run()
    eng.warmup()
    assert eng.broker.acct.positions == {}          # Aufwärmphase handelt nicht
    clock_box["now"] += timedelta(minutes=5)
    eng.live_tick()
    snap = eng.broker.account()
    assert "X" in snap.positions and snap.positions["X"].qty > 0
    # Kein Doppelkauf bei erneutem Tick ohne neuen Balken
    qty = snap.positions["X"].qty
    eng.live_tick()
    assert eng.broker.account().positions["X"].qty == qty


def test_manual_orders_pause_and_kill():
    cfg = cfg_for(mode="paper", interval="5m", trading__allow_short=True, risk__max_leverage=2.0,
                  trading__leverage=1.0)
    start = datetime(2025, 1, 6, 9, 0, tzinfo=UTC)
    bars = make_bars("X", [50] * 20, start=start, step=timedelta(minutes=5))
    now = {"t": start + timedelta(minutes=100)}
    eng = engine(cfg, create_strategy("manual"), data=FakeLive(bars), clock=lambda: now["t"])
    eng.start_run()
    eng.warmup()
    eng.live_tick()
    ok, msg = eng._do_manual(ManualOrderRequest("X", "short", qty=D("4")))
    assert ok, msg
    assert eng.broker.acct.position_qty("X") == -4
    ok, msg = eng._do_manual(ManualOrderRequest("X", "buy", qty=D("1")))
    assert not ok and "Eindecken" in msg
    ok, _ = eng._do_manual(ManualOrderRequest("X", "cover", qty=D("10")))
    assert ok and eng.broker.acct.position_qty("X") == 0   # auf vorhandene Menge begrenzt
    eng._do_pause()
    assert eng.state is EngineState.PAUSED
    ok, msg = eng._do_manual(ManualOrderRequest("X", "buy", qty=D("1")))   # 4.2: Pause hält nur den Autopiloten an
    assert ok, msg
    assert eng.broker.acct.position_qty("X") == 1
    eng._do_resume()
    ok, _ = eng._do_manual(ManualOrderRequest("X", "buy", amount=D("100")))
    assert ok and eng.broker.acct.position_qty("X") == 3
    eng._do_kill("Test")
    assert eng.state is EngineState.STOPPED
    assert eng.broker.acct.position_qty("X") == 0
    assert eng.risk.locked
    ok, msg = eng._do_manual(ManualOrderRequest("X", "buy", qty=D("1")))   # nach Not-Aus: nichts mehr
    assert not ok and "Gestoppt" in msg


def test_run_is_persisted_with_ledger_matching_cash(tmp_path):
    store = Store(tmp_path / "t.db")
    cfg = cfg_for(fee_profile="trade_republic", symbols=["A"], backtest__days=120, trading__allow_short=True)
    cal = make_calendar(cfg)
    bars, h, _ = load_backtest_bars(cfg, cal, now=datetime(2025, 6, 1, tzinfo=UTC))
    eng = engine(cfg, create_strategy("trend_sma", {"fast": 5, "slow": 20}), store=store)
    res = eng.run_backtest(bars, h)
    assert store.ledger_balance(res.run_id) == eng.broker.acct.cash
    run = store.get_run(res.run_id)
    assert run["status"] == "finished" and run["data_hash"] == h
    assert len(store.fills(res.run_id)) == len(res.fills)
    assert store.integrity_ok()


def test_resume_paper_run_after_crash_roadmap_case_H(tmp_path):
    """Lauf abbrechen, neu starten: gleiche Positionen, gleiches Cash, Start pausiert, keine Doppelbuchung."""
    store = Store(tmp_path / "crash.db")
    cfg = cfg_for(mode="paper", interval="5m", trading__allow_short=True, fee_profile="trade_republic")
    start = datetime(2025, 1, 6, 9, 0, tzinfo=UTC)
    bars = make_bars("X", [50] * 20, start=start, step=timedelta(minutes=5))
    now = {"t": start + timedelta(minutes=100)}
    eng = engine(cfg, create_strategy("manual"), store=store, data=FakeLive(bars), clock=lambda: now["t"])
    run_id = eng.start_run()
    eng.warmup()
    eng.live_tick()
    assert eng._do_manual(ManualOrderRequest("X", "short", qty=D("3")))[0]
    assert eng._do_manual(ManualOrderRequest("X", "cover", qty=D("1")))[0]
    cash_before = eng.broker.acct.cash
    # "Absturz": neue Engine mit frischem Simulator auf derselben Datenbank
    eng2 = engine(cfg, create_strategy("manual"), store=store, data=FakeLive(bars), clock=lambda: now["t"])
    eng2.resume_run(run_id)
    assert eng2.state is EngineState.PAUSED
    assert eng2.broker.acct.position_qty("X") == -2
    assert eng2.broker.acct.cash == cash_before
    eng2._do_resume()
    eng2.live_tick()
    ok, _ = eng2._do_manual(ManualOrderRequest("X", "cover", qty=D("2")))
    assert ok and eng2.broker.acct.position_qty("X") == 0
    ids = [o.id for o in store.orders(run_id)]
    assert len(ids) == len(set(ids)) == 3          # fortlaufende, eindeutige Auftragsnummern
    assert store.ledger_balance(run_id) == eng2.broker.acct.cash
