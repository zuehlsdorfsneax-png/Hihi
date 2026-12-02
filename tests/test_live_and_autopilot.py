"""Live-Datenlogik (verzögerte Kurse, laufende Balken), robuste Strategien und Autopilot."""
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import numpy as np
from conftest import make_bars

from traid.config import AppConfig, effective_config
from traid.data.base import DataProvider
from traid.data.yahoo import YahooProvider
from traid.engine import EngineState, TradingEngine
from traid.factory import make_calendar, make_sim_broker
from traid.models import Bar, Quote
from traid.money import D
from traid.net import HttpClient, HttpResponse
from traid.storage import Store
from traid.strategies import create_strategy
from traid.strategies.base import StrategyContext

UTC = timezone.utc


# ---------------------------------------------------------------- Yahoo: Datenstand statt Uhr
def yahoo_payload(stamps, closes, market_time, start, end):
    return json.dumps({"chart": {"error": None, "result": [{
        "meta": {"regularMarketPrice": closes[-1], "regularMarketTime": market_time, "longName": "Test AG",
                 "currentTradingPeriod": {"regular": {"start": start, "end": end}}},
        "timestamp": stamps,
        "indicators": {"quote": [{"open": closes, "high": closes, "low": closes, "close": closes,
                                  "volume": [100] * len(closes)}]}}]}}).encode()


def test_yahoo_delayed_feed_and_partial_bar():
    # Xetra-Sitzung 08:00–16:30 UTC; Uhr 13:54, Datenstand der Quelle 13:39:22 (15 Min. verzögert)
    day = datetime(2026, 12, 1, tzinfo=UTC)
    sess_start, sess_end = int((day + timedelta(hours=8)).timestamp()), int((day + timedelta(hours=16, minutes=30)).timestamp())
    t = lambda h, m, s=0: int((day + timedelta(hours=h, minutes=m, seconds=s)).timestamp())
    stamps = [t(13, 25), t(13, 30), t(13, 35), t(13, 39, 22)]
    payload = yahoo_payload(stamps, [189.1, 189.2, 189.0, 189.0], t(13, 39, 22), sess_start, sess_end)
    now = day + timedelta(hours=13, minutes=54)
    yp = YahooProvider(HttpClient(lambda *a: HttpResponse(200, payload, {})), clock=lambda: now)
    bars = yp.history("SAP.DE", "5m", now - timedelta(hours=1), now)
    finals = [(b.ts.strftime("%H:%M"), b.final) for b in bars]
    # 13:35-Balken ist im verzögerten Datenstrom NICHT fertig (Ende 13:40 > Datenstand 13:39:22),
    # 13:39:22 ist der laufende Balken mit "krummem" Zeitstempel
    assert finals == [("13:25", True), ("13:30", True), ("13:35", False), ("13:39", False)]
    assert yp.display_name("SAP.DE") == "Test AG"
    assert yp.feed_time("SAP.DE") == datetime.fromtimestamp(t(13, 39, 22), UTC)


def test_yahoo_daily_bar_final_only_after_session():
    day = datetime(2026, 12, 1, tzinfo=UTC)
    sess_start, sess_end = int((day + timedelta(hours=8)).timestamp()), int((day + timedelta(hours=16, minutes=30)).timestamp())
    stamps = [int((day - timedelta(days=1, hours=-8)).timestamp()), sess_start]
    payload = yahoo_payload(stamps, [100.0, 101.0], sess_start + 3600, sess_start, sess_end)
    now = day + timedelta(hours=12)
    yp = YahooProvider(HttpClient(lambda *a: HttpResponse(200, payload, {})), clock=lambda: now)
    bars = yp.history("X", "1d", now - timedelta(days=5), now)
    assert [b.final for b in bars] == [True, False]


# ---------------------------------------------------------------- Strategien
def ctx(symbol="X", universe=None, short=False):
    return StrategyContext(symbol, datetime(2025, 1, 1, tzinfo=UTC), D(0), short, universe=universe or {})


def test_trend_filter_checks_monthly_and_scales_by_volatility():
    up = make_bars("X", [100 + i * 0.5 for i in range(260)])
    s = create_strategy("trend_filter", {"sma": 50})
    c = ctx()
    assert s.on_bar(c, up).target == 1.0
    # gleiche Monatsperiode -> gleiche Entscheidung, auch wenn der letzte Kurs stark fällt
    crash = up[:-1] + make_bars("X", [10], start=up[-1].ts)
    assert s.on_bar(c, crash).target == 1.0
    noisy = make_bars("X", list(100 + np.cumsum(np.random.default_rng(1).normal(0.3, 3, 260))))
    sv = create_strategy("trend_filter", {"sma": 50, "vol_target": 0.05})
    sig = sv.on_bar(ctx(), noisy)
    assert sig.target is not None and 0 <= sig.target < 1.0      # hohe Schwankung -> kleinere Position


def test_momentum_rotation_picks_strongest_with_weights():
    n = 300
    uni = {
        "A": make_bars("A", [100 * 1.002 ** i for i in range(n)]),
        "B": make_bars("B", [100 * 1.001 ** i for i in range(n)]),
        "C": make_bars("C", [100 * 0.999 ** i for i in range(n)]),
    }
    s = create_strategy("momentum_rotation", {"top": 2, "inverse_vol": 0})
    sigs = {k: s.on_bar(ctx(k, uni), v) for k, v in uni.items()}
    assert sigs["A"].target == 1.0 and sigs["B"].target == 1.0
    assert sigs["C"].target == 0.0                                  # negativer Trend -> nicht investiert
    assert abs(sigs["A"].weight + sigs["B"].weight - 1.0) < 1e-9


def run_autopilot(bars, profile=1):
    cfg = AppConfig(mode="backtest", symbols=list(bars), interval="1d", starting_cash=10000.0,
                    fee_profile="trade_republic", market="NYSE")
    cfg.autopilot.enabled = False
    cfg.risk.max_drawdown_pct = 1.0
    cfg.risk.max_daily_loss_pct = 1.0
    cfg.backtest.liquidate_at_end = False
    cal = make_calendar(cfg)
    strat = create_strategy("autopilot", {"profile": profile, "window": 120, "min_history": 60})
    eng = TradingEngine(cfg, make_sim_broker(cfg, cal), None, strat, store=Store(), calendar=cal)
    return eng.run_backtest(bars), strat


def synthetic_universe(n=700, seed=3, future_shock_at=None):
    rng = np.random.default_rng(seed)
    out = {}
    for k, drift in (("A", 0.0004), ("B", 0.0001), ("C", -0.0002)):
        r = rng.normal(drift, 0.01, n)
        if future_shock_at is not None:
            r[future_shock_at:] -= 0.02
        out[k] = make_bars(k, [round(float(x), 2) for x in 100 * np.exp(np.cumsum(r))])
    return out


def test_autopilot_has_no_lookahead():
    cut = 600
    base, _ = run_autopilot(synthetic_universe())
    shocked, _ = run_autopilot(synthetic_universe(future_shock_at=cut))
    t_cut = synthetic_universe()["A"][cut].ts
    a = [(f.ts, f.symbol, f.qty) for f in base.fills if f.ts <= t_cut]
    b = [(f.ts, f.symbol, f.qty) for f in shocked.fills if f.ts <= t_cut]
    assert a and a == b                     # Zukunft verändert keine vergangene Entscheidung


def test_autopilot_trades_and_explains():
    result, strat = run_autopilot(synthetic_universe())
    assert result.fills
    assert "Aktive Strategie" in strat.explain()
    assert result.metrics["end_value"] > 0


def test_effective_config_for_autopilot():
    cfg = AppConfig()
    eff = effective_config(cfg)
    assert eff.strategy.name == "autopilot" and eff.interval == "1d" and len(eff.symbols) == 4
    cfg.broker = "alpaca"
    assert effective_config(cfg).market == "NYSE"
    cfg.autopilot.enabled = False
    assert effective_config(cfg).strategy.name == cfg.strategy.name


# ---------------------------------------------------------------- Signal nach Börsenschluss
class Feed(DataProvider):
    name = "feed"

    def __init__(self):
        self.bars: list[Bar] = []

    def history(self, symbol, interval, start, end):
        return [b for b in self.bars if start <= b.ts <= end]

    def latest_quote(self, symbol):
        return Quote(symbol, self.bars[-1].ts, self.bars[-1].close) if self.bars else None


def test_signal_after_close_executes_at_next_open():
    cfg = AppConfig(mode="paper", symbols=["X"], interval="1d", starting_cash=1000.0, fee_profile="zero",
                    market="XETRA")
    cfg.autopilot.enabled = False
    cfg.trading.style = "swing"
    cal = make_calendar(cfg)
    feed = Feed()
    days = [datetime(2026, 11, 23 + i, 8, 0, tzinfo=UTC) for i in range(5)]   # Mo–Fr
    feed.bars = [Bar("X", d, D(10), D(10), D(10), D(10), D(1)) for d in days[:3]]
    clock = {"now": datetime(2026, 11, 25, 18, 0, tzinfo=UTC)}                # Mittwoch nach Schluss
    strat = create_strategy("cash")
    eng = TradingEngine(cfg, make_sim_broker(cfg, cal), feed, strat, store=Store(), calendar=cal,
                        clock=lambda: clock["now"])
    eng.start_run()
    eng.warmup()
    eng._pending_signals.clear()
    eng.strategy = create_strategy("buy_hold")
    feed.bars.append(Bar("X", days[3], D(10), D(10), D(10), D(11), D(1)))   # Do-Kerze fertig, Markt zu
    clock["now"] = datetime(2026, 11, 26, 18, 0, tzinfo=UTC)
    eng.live_tick()
    assert "X" in eng._pending_signals and eng.broker.acct.position_qty("X") == 0
    clock["now"] = datetime(2026, 11, 27, 8, 5, tzinfo=UTC)                  # Freitag nach Eröffnung
    feed.bars.append(Bar("X", days[4], D(11), D(11), D(11), D(11), D(1), final=False))
    eng.live_tick()
    assert eng.broker.acct.position_qty("X") > 0                               # zur Eröffnung gekauft
    assert eng.state is EngineState.RUNNING


# ---------------------------------------------------------------- Kleinstbeträge und variable Testbeträge
def test_micro_amounts_5_cent_positions():
    from conftest import make_bars as mb
    cfg = AppConfig(mode="backtest", symbols=["A", "B"], interval="1d", starting_cash=0.10, fee_profile="zero",
                    market="NYSE")
    cfg.autopilot.enabled = False
    cfg.execution.half_spread_bps = 0
    cfg.execution.slippage_bps = 0
    cfg.backtest.liquidate_at_end = False
    cal = make_calendar(cfg)
    eng = TradingEngine(cfg, make_sim_broker(cfg, cal), None, create_strategy("buy_hold"), store=Store(), calendar=cal)
    bars = {"A": mb("A", [129.33] * 4), "B": mb("B", [55640.0] * 4)}
    res = eng.run_backtest(bars)
    snap = eng.broker.account()
    assert set(snap.positions) == {"A", "B"}                    # 5 Cent je Wert, auch bei 55.640 € Stückpreis
    for pos in snap.positions.values():
        assert D("0.04") <= pos.qty * pos.last_price <= D("0.05")
    assert snap.cash >= 0 and snap.equity == D("0.10")


def test_virtual_deposit_and_withdrawal_do_not_count_as_profit():
    cfg = AppConfig(mode="paper", symbols=["X"], interval="1d", starting_cash=10.0, fee_profile="zero", market="XETRA")
    cfg.autopilot.enabled = False
    cal = make_calendar(cfg)
    store = Store()
    eng = TradingEngine(cfg, make_sim_broker(cfg, cal), None, create_strategy("manual"), store=store, calendar=cal,
                        clock=lambda: datetime(2026, 12, 1, 10, 0, tzinfo=UTC))
    run = eng.start_run()
    eng.risk.update(eng.broker.account(), datetime(2026, 12, 1, 10, 0, tzinfo=UTC))
    assert eng._do_cash(D("5.50"))[0]
    assert not eng._do_cash(D("-100"))[0]                          # mehr als frei verfügbar
    assert eng._do_cash(D("-0.50"))[0]
    snap = eng.broker.account()
    assert snap.deposits == D("15.00") and snap.equity == D("15.00") and snap.net_pnl == 0
    assert eng.risk.day_start_equity == D("15.00")                  # keine falsche Tagesverlust-Sperre
    assert store.ledger_balance(run) == D("15.00")


def test_autopilot_learns_from_bad_switches():
    ap = create_strategy("autopilot", {"profile": 1})
    ap._ensure(3)
    base = ap.effective_margin
    for _ in range(4):                                   # vier Wechsel, die sich nicht gelohnt haben
        ap.evaluated.append({"hit": False})
        ap._learn()
    assert ap.effective_margin > base                    # wird vorsichtiger
    for _ in range(6):
        ap.evaluated.append({"hit": True})
        ap._learn()
    assert ap.effective_margin < base + 0.4              # und bei Erfolg wieder mutiger
    assert "Strategiewechseln" in ap.learning_summary()["text"]


def test_risk_checkboxes_map_to_symbols_and_permissions():
    from traid.config import RISK_PRESETS, risk_level
    cfg = AppConfig()
    for key, preset in RISK_PRESETS.items():
        for field_name in ("assets", "allow_short", "allow_leverage", "short_term"):
            setattr(cfg.autopilot, field_name, preset[field_name])
        eff = effective_config(cfg)
        assert eff.validate() == []
        assert eff.symbols
    assert risk_level(cfg.autopilot)[0] == 5             # zuletzt: "Turbo" (mit Hebel)
    riskant = RISK_PRESETS["riskant"]
    for field_name in ("assets", "allow_short", "allow_leverage", "short_term"):
        setattr(cfg.autopilot, field_name, riskant[field_name])
    assert risk_level(cfg.autopilot)[0] == 4             # "Auch mal Risiko" (ohne Hebel/Short)
    cfg.autopilot.allow_leverage = True
    assert risk_level(cfg.autopilot)[0] == 5
    cfg.autopilot.assets, cfg.autopilot.allow_short, cfg.autopilot.allow_leverage = ["geldmarkt", "anleihen"], False, False
    cfg.autopilot.short_term = False
    eff = effective_config(cfg)
    assert eff.symbols == ["XEON.DE", "EUNH.DE"] and eff.strategy.params["profile"] == 0
    assert risk_level(cfg.autopilot)[0] <= 2


def test_pending_order_waits_for_fresh_price_after_open():
    """Yahoo liefert Xetra ~15 Min. verzögert: zur Eröffnung ist der Kurs noch vom Vortag. Der Auftrag muss
    warten statt abgelehnt zu werden und bis zum nächsten Tag verloren zu gehen."""
    cfg = AppConfig(mode="paper", symbols=["X"], interval="1d", starting_cash=1000.0, fee_profile="zero",
                    market="XETRA")
    cfg.autopilot.enabled = False
    cfg.trading.style = "swing"
    cal = make_calendar(cfg)
    feed = Feed()
    days = [datetime(2026, 11, 23 + i, 8, 0, tzinfo=UTC) for i in range(5)]
    feed.bars = [Bar("X", d, D(10), D(10), D(10), D(10), D(1)) for d in days[:4]]
    clock = {"now": datetime(2026, 11, 26, 18, 0, tzinfo=UTC)}
    eng = TradingEngine(cfg, make_sim_broker(cfg, cal), feed, create_strategy("buy_hold"), store=Store(),
                        calendar=cal, clock=lambda: clock["now"])
    eng.start_run()
    eng.warmup()
    assert "X" in eng._pending_signals                                   # Startaufstellung wartet
    clock["now"] = datetime(2026, 11, 27, 8, 5, tzinfo=UTC)              # Börse offen, Kurs noch von gestern
    eng.live_tick()
    assert "X" in eng._pending_signals and eng.broker.acct.position_qty("X") == 0
    clock["now"] = datetime(2026, 11, 27, 8, 25, tzinfo=UTC)             # erster aktueller Kurs ist da
    feed.bars.append(Bar("X", days[4], D(10), D(10), D(10), D(10), D(1), final=False))
    eng.live_tick()
    assert eng.broker.acct.position_qty("X") > 0 and "X" not in eng._pending_signals
