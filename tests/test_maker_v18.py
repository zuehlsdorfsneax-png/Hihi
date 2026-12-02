"""Kraken „Limit zuerst“ (Maker 0,25 % statt 0,40 %): Rest nach Wartezeit als Market, Notfälle sofort Market."""
from __future__ import annotations

import json as _json
import urllib.parse as _up
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from test_extras_v14 import SECRET

from traid.brokers.kraken import KrakenBroker, sign, userref_for
from traid.models import Order, OrderStatus, Side
from traid.money import D
from traid.net import HttpClient, HttpResponse

UTC = timezone.utc
T0 = datetime(2026, 12, 3, 10, tzinfo=UTC)


class BookKraken:
    """Kraken-Attrappe mit Orderbuch-Zuständen je Auftragsnummer."""

    def __init__(self):
        self.calls = []
        self.sent = []                     # AddOrder-Formulare (ohne validate)
        self.state: dict[str, dict] = {}   # txid -> QueryOrders-Antwort
        self.canceled = []

    def __call__(self, method, url, headers, body, timeout):
        path = url.split("api.kraken.com")[1].split("?")[0]
        form = dict(_up.parse_qsl(body.decode())) if body else {}
        self.calls.append((path, form))
        if path.startswith("/0/private/"):
            assert headers["API-Sign"] == sign(path, form, SECRET)

        def ok(result):
            return HttpResponse(200, _json.dumps({"error": [], "result": result}).encode(), {})
        if path == "/0/public/AssetPairs":
            return ok({"XXBTZEUR": {"lot_decimals": 8, "pair_decimals": 1, "ordermin": "0.00005"}})
        if path == "/0/private/Balance":
            return ok({"ZEUR": "20.0"})
        if path == "/0/public/Ticker":
            return ok({"XXBTZEUR": {"c": ["50000.0", "1"], "b": ["49990.04", "1", "1"], "a": ["50010.06", "1", "1"]}})
        if path == "/0/private/AddOrder":
            txid = f"O{len(self.sent) + 1:05d}-AAAAA-BBBBBB"
            self.sent.append(form)
            self.state[txid] = {"status": "open", "vol": form["volume"], "vol_exec": "0", "price": "0"}
            return ok({"descr": {"order": "x"}, "txid": [txid]})
        if path == "/0/private/QueryOrders":
            return ok({t: self.state[t] for t in form["txid"].split(",") if t in self.state})
        if path == "/0/private/CancelOrder":
            self.canceled.append(form["txid"])
            if self.state[form["txid"]]["status"] == "open":
                self.state[form["txid"]]["status"] = "canceled"
            return ok({"count": 1})
        return HttpResponse(404, b"{}", {})


def _broker(fake, clock):
    return KrakenBroker("KEY", SECRET, managed=["BTC-EUR"], http=HttpClient(fake), clock=lambda: clock["now"],
                        maker_first=True, maker_wait_s=300)


def test_strategy_order_goes_post_only_at_best_price_then_rest_as_market():
    fake, clock = BookKraken(), {"now": T0}
    br = _broker(fake, clock)
    o = br.submit_order(Order("o1", "BTC-EUR", Side.BUY, D("0.001"), tag="strategie:supertrend"))
    first = fake.sent[0]
    assert o.status is OrderStatus.OPEN and first["ordertype"] == "limit" and first["oflags"] == "post"
    assert first["price"] == "49990.0"                                    # bester Geldkurs, abgerundet
    br.poll_order_updates()
    assert len(fake.sent) == 1                                            # Frist läuft noch: warten
    fake.state["O00001-AAAAA-BBBBBB"].update(vol_exec="0.0004", price="49990.0")
    br.poll_order_updates()
    assert o.status is OrderStatus.PARTIALLY_FILLED and o.filled_qty == D("0.0004")
    clock["now"] = T0 + timedelta(minutes=6)                              # Frist vorbei
    br.poll_order_updates()
    assert fake.canceled == ["O00001-AAAAA-BBBBBB"]
    rest = fake.sent[1]
    assert rest["ordertype"] == "market" and rest["volume"] == "0.00060000" and "oflags" not in rest
    assert int(rest["userref"]) == userref_for("o1-m")
    fake.state["O00002-AAAAA-BBBBBB"].update(status="closed", vol_exec="0.0006", price="50010.0")
    br.poll_order_updates()
    assert o.status is OrderStatus.FILLED and o.filled_qty == D("0.001")
    assert o.avg_fill_price == (D("0.0004") * D("49990.0") + D("0.0006") * D("50010.0")) / D("0.001")


def test_fully_filled_as_maker_needs_no_market_order():
    fake, clock = BookKraken(), {"now": T0}
    br = _broker(fake, clock)
    o = br.submit_order(Order("o1", "BTC-EUR", Side.SELL, D("0.001"), tag="strategie:supertrend"))
    assert fake.sent[0]["price"] == "50010.1"                             # bester Briefkurs, aufgerundet
    fake.state["O00001-AAAAA-BBBBBB"].update(status="closed", vol_exec="0.001", price="50010.1")
    br.poll_order_updates()
    clock["now"] = T0 + timedelta(minutes=10)
    br.poll_order_updates()
    assert o.status is OrderStatus.FILLED and len(fake.sent) == 1


def test_post_only_rejected_by_kraken_falls_back_to_market_at_once():
    fake, clock = BookKraken(), {"now": T0}
    br = _broker(fake, clock)
    o = br.submit_order(Order("o1", "BTC-EUR", Side.BUY, D("0.001"), tag="strategie:supertrend"))
    fake.state["O00001-AAAAA-BBBBBB"].update(status="canceled", reason="Post only order")
    br.poll_order_updates()                                               # noch vor der Frist
    assert fake.sent[1]["ordertype"] == "market" and fake.sent[1]["volume"] == "0.00100000"
    assert o.status is OrderStatus.OPEN


def test_emergency_and_manual_orders_go_straight_to_market():
    fake, clock = BookKraken(), {"now": T0}
    br = _broker(fake, clock)
    for i, tag in enumerate(("notaus", "flatten", "stop_loss", "manuell")):
        br.submit_order(Order(f"x{i}", "BTC-EUR", Side.SELL, D("0.001"), tag=tag))
    assert [f["ordertype"] for f in fake.sent] == ["market"] * 4


def test_cancel_during_limit_phase_sends_no_market_rest():
    fake, clock = BookKraken(), {"now": T0}
    br = _broker(fake, clock)
    o = br.submit_order(Order("o1", "BTC-EUR", Side.BUY, D("0.001"), tag="strategie:supertrend"))
    br.cancel_order("o1")
    clock["now"] = T0 + timedelta(minutes=10)
    br.poll_order_updates()
    assert len(fake.sent) == 1 and fake.canceled == ["O00001-AAAAA-BBBBBB"]
    assert o.status is OrderStatus.CANCELED


def test_short_cover_keeps_margin_flags_in_both_legs():
    fake, clock = BookKraken(), {"now": T0}
    br = KrakenBroker("KEY", SECRET, managed=["BTC-EUR"], http=HttpClient(fake), clock=lambda: clock["now"],
                      maker_first=True, allow_short=True)
    br.submit_order(Order("o1", "BTC-EUR", Side.BUY, D("0.001"), tag="strategie:supertrend", margin=True))
    clock["now"] = T0 + timedelta(minutes=6)
    br.poll_order_updates()
    for form in fake.sent:
        assert form["leverage"] == "2" and form["reduce_only"] == "true"


def test_maker_first_off_sends_market():
    fake, clock = BookKraken(), {"now": T0}
    br = KrakenBroker("KEY", SECRET, http=HttpClient(fake), clock=lambda: clock["now"])
    br.submit_order(Order("o1", "BTC-EUR", Side.BUY, D("0.001"), tag="strategie:supertrend"))
    assert fake.sent[0]["ordertype"] == "market"
    assert isinstance(D("1"), Decimal)


# ---------------------------------------------------------------- F: echte Margin-Kosten, Abgleich; H: Auszahlrecht
class LedgerKraken(BookKraken):
    def __init__(self, withdraw=False, ledger_ok=True):
        super().__init__()
        self.withdraw, self.ledger_ok = withdraw, ledger_ok

    def __call__(self, method, url, headers, body, timeout):
        path = url.split("api.kraken.com")[1].split("?")[0]

        def resp(payload):
            self.calls.append((path, {}))
            return HttpResponse(200, _json.dumps(payload).encode(), {})
        if path == "/0/private/WithdrawMethods":
            return resp({"error": [], "result": [{"method": "Bitcoin"}]} if self.withdraw else
                        {"error": ["EGeneral:Permission denied"]})
        if path == "/0/private/Ledgers":
            if not self.ledger_ok:
                return resp({"error": ["EGeneral:Permission denied"]})
            return resp({"error": [], "result": {"count": 3, "ledger": {
                "L1": {"type": "rollover", "asset": "ZEUR", "amount": "0.0000", "fee": "0.0020"},
                "L2": {"type": "rollover", "asset": "ZEUR", "amount": "-0.0030", "fee": "0.0000"},
                "L3": {"type": "rollover", "asset": "XXBT", "amount": "0", "fee": "0.0000002"}}}})
        return super().__call__(method, url, headers, body, timeout)


def test_withdraw_permission_is_detected():
    assert KrakenBroker("KEY", SECRET, http=HttpClient(LedgerKraken(withdraw=True))).can_withdraw() is True
    assert KrakenBroker("KEY", SECRET, http=HttpClient(LedgerKraken(withdraw=False))).can_withdraw() is False


def test_rollover_fees_from_kraken_ledger():
    br = KrakenBroker("KEY", SECRET, http=HttpClient(LedgerKraken()), allow_short=True)
    # 0,002 € + 0,003 € + 0,0000002 BTC × 50.000 € = 0,015 €
    assert br.financing_costs(T0) == D("0.02")
    br_no = KrakenBroker("KEY", SECRET, http=HttpClient(LedgerKraken(ledger_ok=False)), allow_short=True)
    assert br_no.financing_costs(T0) is None                                   # ohne Recht: schätzen
    assert KrakenBroker("KEY", SECRET, http=HttpClient(LedgerKraken())).financing_costs(T0) is None


def _own_engine(broker):
    from test_short_v17 import _engine as short_engine
    from traid.storage import Store
    eng = short_engine(broker, Store())
    eng.start_run()
    return eng


def test_reconcile_takes_over_short_closed_outside_traid():
    from test_short_v17 import MarginExchange
    broker = MarginExchange()
    eng = _own_engine(broker)
    eng._rebalance("BTC-EUR", -1.0, "Test", broker_now(), broker.price, broker_now(), "strategie:test")
    eng._collect_fills()
    assert eng._pos("BTC-EUR") < 0
    broker.shorts.clear()                                                      # Kraken hat zwangsweise geschlossen
    broker.price = D("55000")
    eng.last_prices["BTC-EUR"] = (broker.price, broker_now())
    eng._reconcile_own(broker_now())
    assert eng._pos("BTC-EUR") == 0
    assert any("außerhalb von TRAID geschlossen" in e.message for e in eng.events)
    assert eng._budget_account().realized_pnl < 0                              # Verlust des Shorts verbucht
    eng._reconcile_own(broker_now())                                           # zweiter Abgleich: nichts mehr


def test_reconcile_long_sold_by_hand():
    from test_short_v17 import MarginExchange
    broker = MarginExchange()
    broker.positions["BTC-EUR"] = D("0")
    eng = _own_engine(broker)
    eng._rebalance("BTC-EUR", 1.0, "Test", broker_now(), broker.price, broker_now(), "strategie:test")
    eng._collect_fills()
    assert eng._pos("BTC-EUR") > 0
    broker.positions["BTC-EUR"] = D("0")                                       # von Hand verkauft
    eng._reconcile_own(broker_now())
    assert eng._pos("BTC-EUR") == 0


def test_actual_margin_costs_replace_estimate():
    from test_short_v17 import MarginExchange
    broker = MarginExchange()
    costs = {"v": D("0.05")}
    broker.financing_costs = lambda since: costs["v"]
    eng = _own_engine(broker)
    eng._rebalance("BTC-EUR", -1.0, "Test", broker_now(), broker.price, broker_now(), "strategie:test")
    eng._collect_fills()
    eng._charge_own_borrow(1, broker_now())
    assert eng._budget_account().financing_paid == D("0.05")
    costs["v"] = D("0.08")
    eng._charge_own_borrow(1, broker_now())
    assert eng._budget_account().financing_paid == D("0.08")                   # nur die Differenz dazu


def broker_now():
    from test_real_money_v16 import NOW
    return NOW


# ---------------------------------------------------------------- E: Probehandel
def test_trial_trade_buys_minimum_and_sells_it_again(monkeypatch, tmp_path):
    import traid.controller as ctl_mod
    from traid.config import AppConfig
    from traid.controller import Controller
    from traid.storage import Store

    class TradeKraken(BookKraken):
        def __call__(self, method, url, headers, body, timeout):
            path = url.split("api.kraken.com")[1].split("?")[0]
            if path == "/0/private/AddOrder":
                out = super().__call__(method, url, headers, body, timeout)
                txid = f"O{len(self.sent):05d}-AAAAA-BBBBBB"
                px = "50010.0" if self.sent[-1]["type"] == "buy" else "49990.0"
                self.state[txid].update(status="closed", vol_exec=self.sent[-1]["volume"], price=px)
                return out
            if path == "/0/private/Balance":
                self.calls.append((path, {}))
                vol = self.sent[0]["volume"] if self.sent else "0"
                return HttpResponse(200, _json.dumps({"error": [], "result": {"ZEUR": "20", "XXBT": vol}}).encode(),
                                    {})
            if path == "/0/private/TradesHistory":
                self.calls.append((path, {}))
                trades = {f"T{i}": {"ordertxid": f"O{i:05d}-AAAAA-BBBBBB", "pair": "XXBTZEUR", "time": 1764756000 + i,
                                    "type": f["type"], "price": "50000", "fee": "0.01", "vol": f["volume"]}
                          for i, f in enumerate(self.sent, 1)}
                return HttpResponse(200, _json.dumps({"error": [], "result": {"trades": trades}}).encode(), {})
            return super().__call__(method, url, headers, body, timeout)

    fake = TradeKraken()
    monkeypatch.setattr(ctl_mod, "make_broker", lambda eff, cal: KrakenBroker("KEY", SECRET, http=HttpClient(fake)))
    ctl = Controller(config_path=tmp_path / "settings.json", store=Store())
    cfg = AppConfig(mode="live", broker="kraken", market="24/7")
    cfg.trading.capital_limit, cfg.risk.max_order_value = 10.0, 10.0
    ok, msg = ctl.trial_trade(cfg, sleep=lambda s: None)
    assert ok, msg
    buy, sell = fake.sent
    assert buy["type"] == "buy" and sell["type"] == "sell" and buy["ordertype"] == sell["ordertype"] == "market"
    assert D(buy["volume"]) >= D("0.00005") and sell["volume"] == buy["volume"]
    assert "Gebühren 0,02 €" in msg and "erfolgreich" in msg


def test_trial_trade_refused_when_budget_too_small(monkeypatch, tmp_path):
    import traid.controller as ctl_mod
    from traid.config import AppConfig
    from traid.controller import Controller
    from traid.storage import Store
    fake = BookKraken()
    monkeypatch.setattr(ctl_mod, "make_broker", lambda eff, cal: KrakenBroker("KEY", SECRET, http=HttpClient(fake)))
    ctl = Controller(config_path=tmp_path / "settings.json", store=Store())
    cfg = AppConfig(mode="live", broker="kraken", market="24/7")
    cfg.trading.capital_limit, cfg.risk.max_order_value = 2.0, 2.0
    ok, msg = ctl.trial_trade(cfg, sleep=lambda s: None)
    assert not ok and "Budget" in msg and not fake.sent


# ---------------------------------------------------------------- G: Dauerbetrieb
def test_error_pause_resumes_by_itself_but_manual_pause_stays():
    from test_short_v17 import MarginExchange
    from traid.engine import EngineState
    eng = _own_engine(MarginExchange())
    eng._do_pause()
    eng._error_paused = True                                                   # wie nach 5 Fehlern in Folge
    eng._auto_resume_after_errors()
    assert eng.state is EngineState.PAUSED                                     # eine gute Abfrage reicht nicht
    eng._auto_resume_after_errors()
    assert eng.state is EngineState.RUNNING
    assert any("automatisch weiter" in e.message for e in eng.events)
    eng._do_pause()                                                            # von Hand pausiert
    eng._error_paused = False
    for _ in range(5):
        eng._auto_resume_after_errors()
    assert eng.state is EngineState.PAUSED


def test_keep_awake_is_harmless_off_windows():
    from traid.keepawake import keep_awake
    assert keep_awake() in (True, False)


# ---------------------------------------------------------------- J: Steuer auf kurzfristige Krypto-Gewinne
def _crypto_rows(buy, sell, days):
    t0 = datetime(2026, 1, 5, tzinfo=UTC)
    return [{"ts": t0.isoformat(), "symbol": "BTC-EUR", "side": "buy", "qty": "1", "price": str(buy), "fee": "0"},
            {"ts": (t0 + timedelta(days=days)).isoformat(), "symbol": "BTC-EUR", "side": "sell", "qty": "1",
             "price": str(sell), "fee": "0"}]


def test_short_term_crypto_gain_taxed_at_personal_rate_with_exemption_limit():
    from traid.tax import TaxCalculator
    calc = TaxCalculator(personal_rate=0.30)
    y = calc.compute(_crypto_rows(10000, 12000, 100), []).year(2026)
    assert y.privat_kurzfristig == D("2000") and y.privat_steuer == D("600.00") and y.gesamt == D("600.00")
    small = calc.compute(_crypto_rows(10000, 10900, 100), []).year(2026)
    assert small.privat_kurzfristig == D("900") and small.privat_steuer == 0            # unter 1.000 € Freigrenze
    held = calc.compute(_crypto_rows(10000, 12000, 400), []).year(2027)
    assert held.privat_steuerfrei == D("2000") and held.gesamt == 0                      # > 1 Jahr: steuerfrei


# ---------------------------------------------------------------- I: Vorwärtstest im Monatsbericht
def test_forward_check_simulates_the_same_month_and_report_shows_it():
    from datetime import date
    from traid.config import AppConfig, StrategyConfig
    from traid.engine import TradingEngine
    from traid.factory import make_calendar, make_sim_broker
    from traid.models import Bar
    from traid.report_period import forward_html, forward_verdict
    from traid.strategies import create_strategy
    cfg = AppConfig(mode="paper", symbols=["BTC-EUR"], interval="1d", market="24/7", fee_profile="kraken")
    cfg.autopilot.enabled = False
    cfg.strategy = StrategyConfig("supertrend", {})
    cal = make_calendar(cfg)
    eng = TradingEngine(cfg, make_sim_broker(cfg, cal), None, create_strategy("supertrend", {}), calendar=cal)
    t0 = datetime(2026, 7, 1, tzinfo=UTC)
    for i in range(150):                                                   # Juli–November, stetig steigend
        px = D(str(100 + i))
        eng.history["BTC-EUR"].append(Bar("BTC-EUR", t0 + timedelta(days=i), px, px * D("1.01"), px * D("0.99"),
                                          px, 1, True))
    fw = eng._forward_check(date(2026, 10, 31))
    assert fw is not None and fw["sim_return"] > 0                          # Simulation war im Oktober im Plus
    assert eng._forward_check(date(2027, 3, 31)) is None                     # keine Kurse für den Monat
    html = forward_html({"forward": {"sim_return": 0.05}, "return": D("0.045")})
    assert "Vorwärtstest" in html and "passt gut" in html
    assert forward_verdict(0.10, 0.02)[1].startswith("deutliche")
