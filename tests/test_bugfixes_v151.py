"""Fehlersuche 1.5.1: Live-Simulation und Code-Review – je Befund ein Test, damit er nicht zurückkommt."""
from __future__ import annotations

import json as _json
import urllib.parse as _up
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

from test_extras_v14 import SECRET, FakeKraken
from test_live_and_autopilot import Feed

from traid.brokers.ibkr import IBKRBroker
from traid.brokers.kraken import KrakenBroker
from traid.config import AppConfig, RISK_PRESETS, drawdown_limit, effective_config
from traid.engine import TradingEngine
from traid.factory import make_calendar, make_sim_broker
from traid.models import Bar, Event, Order, OrderStatus, Side
from traid.money import D
from traid.net import HttpClient, HttpResponse
from traid.notify import Notifier
from traid.storage import Store
from traid.strategies import create_strategy
from traid.strategies.base import Signal
from traid.tax import TaxCalculator

UTC = timezone.utc


# ---------------------------------------------------------------- Live-Simulation: Drawdown-Sperre
def test_drawdown_lock_matches_risk_level_in_test_mode_only():
    cfg = AppConfig()
    p = RISK_PRESETS["riskant"]
    cfg.autopilot.assets = list(p["assets"])
    assert drawdown_limit(effective_config(cfg)) == 0.50            # „Auch mal Risiko“: −28 % sind normal
    cfg.autopilot.assets = ["geldmarkt", "anleihen"]
    assert drawdown_limit(effective_config(cfg)) == 0.25            # sicher: eigene Grenze bleibt
    cfg.autopilot.assets = list(p["assets"])
    cfg.mode = "live"
    cfg.broker, cfg.trading.capital_limit, cfg.risk.max_order_value = "ibkr", 100, 50
    assert drawdown_limit(cfg) == 0.25                               # echtes Geld: eigene Grenze
    # der Konfigurations-Hash bleibt gleich (laufende Testläufe bleiben fortsetzbar)
    assert effective_config(AppConfig()).legacy_hash() == "230b56ff1ed8ddf2"


# ---------------------------------------------------------------- Live-Simulation: Neustart verliert Zustand
def _paper_engine(store, clock, feed, strategy="autopilot", params=None):
    cfg = AppConfig(mode="paper", symbols=["A", "B", "C"], interval="1d", starting_cash=1000.0, fee_profile="zero",
                    market="XETRA")
    cfg.autopilot.enabled = False
    cal = make_calendar(cfg)
    return TradingEngine(cfg, make_sim_broker(cfg, cal), feed, create_strategy(strategy, params or {}), store=store,
                         calendar=cal, clock=lambda: clock["now"])


def test_resume_restores_autopilot_choice_risk_peak_and_lock():
    store = Store()
    clock = {"now": datetime(2026, 11, 26, 18, 0, tzinfo=UTC)}
    feed = Feed()
    feed.bars = []
    eng = _paper_engine(store, clock, feed)
    run = eng.start_run()
    eng.strategy._ensure(3)
    eng.strategy.selected = 1                                         # z. B. „Trendfilter“ gewählt
    eng.strategy.margin_adj = 0.3
    eng.risk.lock("drawdown", "Drawdown 30 % erreicht")
    store.add_equity(run, clock["now"] - timedelta(days=5), D("1500"), D("0"), 0, 0, 0)    # früherer Höchststand
    eng._persist_state()
    eng._do_stop(False, resumable=True)
    eng2 = _paper_engine(store, clock, feed)
    eng2.resume_run(run)
    eng2.warmup()                                                     # ohne Kurse: nur Wiederherstellung
    eng2.strategy._ensure(3)                                          # Kandidaten entstehen mit den ersten Kursen
    assert eng2.strategy.current_label == eng.strategy.current_label and eng2.strategy.margin_adj == 0.3
    assert eng2.risk.locked and eng2.risk.lock_kind == "drawdown"     # Sperre überlebt den Neustart
    assert eng2.risk.peak_equity == D("1500")                         # Höchststand nicht vergessen


# ---------------------------------------------------------------- Review: wartende Verkäufe bei altem Kurs
def test_pending_exit_is_not_held_back_by_stale_price():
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
    clock["now"] = datetime(2026, 11, 27, 8, 25, tzinfo=UTC)
    feed.bars.append(Bar("X", days[4], D(10), D(10), D(10), D(10), D(1), final=False))
    eng.live_tick()
    assert eng.broker.acct.position_qty("X") > 0
    # Ausstiegssignal über Nacht, am nächsten Morgen ist der Kurs noch alt -> Verkauf geht trotzdem raus
    eng._pending_signals["X"] = Signal(0.0, "Ausstieg")
    clock["now"] = datetime(2026, 11, 30, 8, 5, tzinfo=UTC)          # Montag, Kurs noch von Freitag
    eng.live_tick()
    assert eng.broker.acct.position_qty("X") == 0 and "X" not in eng._pending_signals


# ---------------------------------------------------------------- Review: Sparplan hebelt Schwelle nicht dauerhaft aus
def test_savings_budget_is_used_up():
    store = Store()
    cfg = AppConfig(mode="paper", symbols=["X"], interval="1d", starting_cash=1000.0, fee_profile="zero",
                    market="XETRA")
    cfg.autopilot.enabled = False
    cfg.savings.amount = 100
    cal = make_calendar(cfg)
    clock = {"now": datetime(2026, 12, 1, 9, tzinfo=UTC)}
    eng = TradingEngine(cfg, make_sim_broker(cfg, cal), None, create_strategy("manual"), store=store, calendar=cal,
                        clock=lambda: clock["now"])
    eng.start_run()
    eng._run_started = datetime(2026, 11, 1, tzinfo=UTC)
    assert not eng._topup_ok(D("50"))
    eng._maybe_savings(clock["now"])
    assert eng._savings_budget == D("100") and eng._topup_ok(D("50"))
    eng._savings_budget -= D("80")
    assert not eng._topup_ok(D("50"))                                # Rate fast verbraucht


# ---------------------------------------------------------------- Review: IBKR mit Symbolen ohne Endung
def test_ibkr_positions_keep_configured_symbol_names():
    br = IBKRBroker("h", 1, 1, live=False, managed=["SAP", "EUNL.DE"])
    sap = SimpleNamespace(symbol="SAP", primaryExchange="IBIS", currency="EUR", conId=5)
    eunl = SimpleNamespace(symbol="EUNL", primaryExchange="IBIS2", currency="EUR", conId=6)
    other = SimpleNamespace(symbol="BMW", primaryExchange="IBIS", currency="EUR", conId=7)
    assert br._traid_symbol(sap) == "SAP" and br._traid_symbol(eunl) == "EUNL.DE"
    assert br._traid_symbol(other) == "BMW.DE"


# ---------------------------------------------------------------- Review: Kraken
class KrakenWithFee(FakeKraken):
    def __init__(self, add_status=200):
        super().__init__()
        self.add_status = add_status

    def __call__(self, method, url, headers, body, timeout):
        path = url.split("api.kraken.com")[1].split("?")[0]
        if path == "/0/private/Balance":
            self.calls.append((path, {}, headers))
            return HttpResponse(200, _json.dumps({"error": [], "result": {
                "ZEUR": "100", "XXBT": "0.01", "KFEE": "500", "ZCAD": "20"}}).encode(), {})
        if path == "/0/public/Ticker" and "%2C" in url or (path == "/0/public/Ticker" and "," in url):
            return HttpResponse(200, b'{"error": ["EQuery:Unknown asset pair"]}', {})
        if path == "/0/private/AddOrder" and self.add_status != 200:
            form = dict(_up.parse_qsl(body.decode()))
            self.orders[int(form["userref"])] = "OGATEWAY-TIMEOUT"
            return HttpResponse(self.add_status, b"<html>Bad gateway</html>", {})
        return super().__call__(method, url, headers, body, timeout)


def test_kraken_account_survives_unknown_assets():
    br = KrakenBroker("KEY", SECRET, managed=["BTC-EUR"], http=HttpClient(KrakenWithFee()))
    snap = br.account()
    assert set(snap.positions) == {"BTC-EUR"} and snap.equity == D("600.00")     # 100 € + 0,01 × 50.000 €


def test_kraken_gateway_error_is_checked_not_rejected():
    fake = KrakenWithFee(add_status=502)
    br = KrakenBroker("KEY", SECRET, managed=["BTC-EUR"], http=HttpClient(fake))
    o = br.submit_order(Order("o5", "BTC-EUR", Side.BUY, D("0.001")))
    assert o.status is OrderStatus.OPEN and o.broker_order_id == "OGATEWAY-TIMEOUT"   # angekommen, verfolgt


# ---------------------------------------------------------------- Review: Vergleichsdepot nicht fortsetzbar
def test_compare_depot_starts_fresh_when_resume_fails(tmp_path, monkeypatch):
    monkeypatch.setenv("TRAID_HOME", str(tmp_path))
    from traid.controller import Controller
    from traid.factory import make_data
    store = Store(tmp_path / "c.db")
    ctl = Controller(config_path=tmp_path / "settings.json", store=store)
    ctl.cfg.extras.compare = ["sicher"]
    cfg = ctl.compare_config("sicher")
    data = make_data(cfg, make_calendar(cfg), "synthetic")
    ctl._start_compare(data)
    first = ctl.compare["sicher"][0].run_id
    ctl._stop_compare(resumable=True, timeout=30)
    # Buchung, die beim Fortsetzen nicht nachgerechnet werden kann -> Kassenbuch passt nicht
    store.add_ledger(first, datetime.now(UTC), "korrektur", D("5"), "kaputt", "unbekannte Buchung")
    ctl._start_compare(data)
    second = ctl.compare["sicher"][0].run_id
    assert second != first and store.get_run(first)["status"] == "abandoned"
    ctl._stop_compare(timeout=30)
    assert ctl.compare_snapshots() == []


# ---------------------------------------------------------------- Review: Steuer und Benachrichtigung
def test_latent_tax_uses_last_years_loss_carry_forward():
    t = lambda y, m=1: datetime(y, m, 2, 12, tzinfo=UTC)  # noqa: E731
    fills = [{"ts": t(2025).isoformat(), "symbol": "EUNH.DE", "side": "buy", "qty": "10", "price": "100", "fee": "0"},
             {"ts": t(2025, 6).isoformat(), "symbol": "EUNH.DE", "side": "sell", "qty": "10", "price": "20", "fee": "0"},
             {"ts": t(2025, 7).isoformat(), "symbol": "EUNH.DE", "side": "buy", "qty": "10", "price": "100", "fee": "0"}]
    r = TaxCalculator(allowance=0).compute(fills, [], {"EUNH.DE": Decimal("300")}, now=t(2026, 1))
    assert r.year(2025).verlust_sonst_rest == Decimal("800.00")
    assert r.latent == Decimal("316.50")           # (2.000 − 800) × 25 % + Soli, nicht 2.000 × 25 %


def test_dividend_is_not_announced_as_sale():
    cfg = AppConfig()
    cfg.notify.channel = "ntfy"
    n = Notifier(cfg, channel=SimpleNamespace(send=lambda m: None), start_thread=False)
    msg = n.message_for(Event(datetime(2026, 12, 1, tzinfo=UTC), "trade", "fill",
                              "Dividende iShares Core MSCI World: 2 × 1,60 = +3,20 € gutgeschrieben"))
    assert msg.title == "TRAID: Dividende"
    sale = n.message_for(Event(datetime(2026, 12, 1, tzinfo=UTC), "trade", "fill",
                               "Ausgeführt: Verkauf 1 SAP.DE @ 200 – Gebühr 1,00 €, realisiert +3 €"))
    assert sale.title == "TRAID: Verkauf"
