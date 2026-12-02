"""Echtes Geld mit kleinem Budget (10 €): eigene Bestände, Mindestmengen, Testauftrag."""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from test_extras_v14 import SECRET, FakeKraken

from traid.brokers.base import Broker
from traid.brokers.kraken import KrakenBroker
from traid.config import AppConfig, effective_config
from traid.engine import TradingEngine
from traid.factory import make_calendar
from traid.models import AccountSnapshot, Fill, OrderStatus, Position, Side
from traid.money import D
from traid.net import HttpClient
from traid.storage import Store
from traid.strategies import create_strategy
from traid.strategies.base import Signal

UTC = timezone.utc
NOW = datetime(2026, 12, 2, 12, tzinfo=UTC)


class FakeExchange(Broker):
    """Echtgeld-Broker-Attrappe: Konto mit eigenem (fremdem) Bitcoin-Bestand, sofortige Ausführung."""
    name = "kraken"
    is_live_money = False

    def __init__(self, btc=D("0.1"), cash=D("100")):
        self.positions = {"BTC-EUR": btc}
        self.cash = cash
        self.price = D("50000")
        self.sent = []
        self._fills = []
        self.minq = D("0.00006")

    def is_paper_account(self):
        return True

    def account(self):
        pos = {s: Position(s, q, self.price, self.price) for s, q in self.positions.items() if q}
        value = sum((q * self.price for q in self.positions.values()), D(0))
        return AccountSnapshot(NOW, "EUR", self.cash, self.cash + value, value, D(0), D(0), D(0), D(0), D(0),
                               self.cash + value, self.cash, pos, "fake")

    def submit_order(self, order):
        self.sent.append(order)
        sign = 1 if order.side is Side.BUY else -1
        self.positions[order.symbol] = self.positions.get(order.symbol, D(0)) + sign * order.qty
        self.cash -= sign * order.qty * self.price
        order.status, order.filled_qty, order.avg_fill_price = OrderStatus.FILLED, order.qty, self.price
        self._fills.append(Fill(f"f{len(self.sent)}", order.id, order.symbol, order.side, order.qty, self.price,
                                D("0.02"), NOW))
        return order

    def cancel_order(self, order_id):
        pass

    def cancel_all(self):
        raise AssertionError("cancel_all würde auch fremde Aufträge stornieren")

    def open_orders(self):
        return []

    def poll_fills(self):
        out, self._fills = self._fills, []
        return out

    def close_all_positions(self):
        raise AssertionError("close_all_positions würde den ganzen Bestand verkaufen")

    def min_qty(self, symbol):
        return self.minq


def _engine(broker, store):
    cfg = AppConfig(mode="broker_paper", broker="kraken", market="24/7", symbols=["BTC-EUR", "ETH-EUR"],
                    interval="1d", fee_profile="kraken")
    cfg.autopilot.enabled = False
    cfg.trading.capital_limit = 10.0
    cfg.risk.max_order_value = 10.0
    cal = make_calendar(cfg)
    eng = TradingEngine(cfg, broker, None, create_strategy("manual"), store=store, calendar=cal, clock=lambda: NOW)
    eng.last_prices = {"BTC-EUR": (broker.price, NOW), "ETH-EUR": (D("1500"), NOW)}
    return eng


def test_own_holdings_are_never_touched():
    store = Store()
    broker = FakeExchange()
    eng = _engine(broker, store)
    eng.start_run()
    assert eng._pos("BTC-EUR") == 0                                       # 0,1 BTC gehören dir, nicht TRAID
    assert any("bleiben unberührt" in e.message for e in eng.events)
    eng._rebalance("BTC-EUR", 1.0, "Test", NOW, broker.price, NOW, "strategie:test")
    eng._collect_fills()
    bought = eng._pos("BTC-EUR")
    assert D("0.00009") <= bought <= D("0.0001")                          # 5 € Budget je Wert
    eng._rebalance("BTC-EUR", 0.0, "Ausstieg", NOW, broker.price, NOW, "strategie:test")
    eng._collect_fills()
    assert broker.sent[-1].qty == bought and broker.positions["BTC-EUR"] == D("0.1")   # nur das Eigene verkauft


def test_kill_switch_sells_only_traid_holdings_across_restarts():
    store = Store()
    broker = FakeExchange()
    eng = _engine(broker, store)
    eng.start_run()
    eng._rebalance("BTC-EUR", 1.0, "Test", NOW, broker.price, NOW, "strategie:test")
    eng._collect_fills()
    mine = eng._pos("BTC-EUR")
    eng._do_stop(False)
    eng2 = _engine(broker, store)                                         # Neustart: neuer Lauf
    eng2.start_run()
    assert eng2._pos("BTC-EUR") == mine                                   # eigener Teil aus gespeicherten Ausführungen
    eng2._do_kill("Test")
    assert broker.sent[-1].side is Side.SELL and broker.sent[-1].qty == mine
    assert broker.positions["BTC-EUR"] == D("0.1")


def test_minimum_quantity_and_dust():
    store = Store()
    broker = FakeExchange(btc=D("0"))
    broker.minq = D("0.001")                                              # 50 € Mindestauftrag
    eng = _engine(broker, store)
    eng.start_run()
    eng._rebalance("BTC-EUR", 1.0, "Test", NOW, broker.price, NOW, "strategie:test")
    assert not broker.sent and any("Budget zu klein" in e.message for e in eng.events)


def test_foreign_trades_are_not_counted():
    store = Store()
    broker = FakeExchange()
    eng = _engine(broker, store)
    eng.start_run()
    broker._fills.append(Fill("x1", "kraken-OFREMD", "BTC-EUR", Side.BUY, D("0.5"), broker.price, D("1"), NOW))
    eng._collect_fills()
    assert eng._pos("BTC-EUR") == 0 and any("fremde Ausführung" in e.message for e in eng.events)


def test_kraken_test_order_uses_validate():
    fake = FakeKraken()
    br = KrakenBroker("KEY", SECRET, managed=["BTC-EUR"], http=HttpClient(fake))
    ok, msg = br.test_order("BTC-EUR", "buy", D("0.0001"))
    form = [c[1] for c in fake.calls if c[0] == "/0/private/AddOrder"][-1]
    assert form["validate"] == "true" and ok and "nicht ausgeführt" in msg
    ok, msg = br.test_order("BTC-EUR", "buy", D("0.00001"))
    assert not ok and "Mindestmenge" in msg


def test_kraken_config_uses_supertrend_and_kraken_fees():
    cfg = AppConfig(mode="live", broker="kraken", market="24/7")
    cfg.trading.capital_limit, cfg.risk.max_order_value = 10.0, 10.0
    eff = effective_config(cfg)
    assert eff.strategy.name == "supertrend" and eff.fee_profile == "kraken" and eff.symbols == ["BTC-EUR", "ETH-EUR"]
    assert eff.validate() == []


def test_display_and_risk_limits_use_traid_share_only():
    store = Store()
    broker = FakeExchange()
    eng = _engine(broker, store)
    eng.start_run()
    eng._rebalance("BTC-EUR", 1.0, "Test", NOW, broker.price, NOW, "strategie:test")
    eng._collect_fills()
    eng._publish()
    shown = eng.snapshot().account
    assert shown.equity < D("10.01") and "TRAID-Anteil" in shown.source       # nicht 5.100 € Gesamtkonto
    broker.price = D("40000")                                                 # dein Bitcoin −20 %
    eng.last_prices["BTC-EUR"] = (broker.price, NOW)
    eng._after_prices(NOW, live=True)
    assert not eng.risk.locked                                                # TRAIDs 10 € verlieren nur ~1 €


def test_crypto_trades_on_weekend_in_xetra_basket():
    from test_live_and_autopilot import Feed
    from traid.models import Bar
    from traid.factory import make_sim_broker
    cfg = AppConfig(mode="paper", symbols=["EUNL.DE", "BTC-EUR"], interval="1d", starting_cash=1000.0,
                    fee_profile="zero", market="XETRA")
    cfg.autopilot.enabled = False
    cfg.trading.style = "swing"
    cal = make_calendar(cfg)
    class SymbolFeed(Feed):
        def history(self, symbol, interval, start, end):
            return [b for b in self.bars if b.symbol == symbol and start <= b.ts <= end]

        def latest_quote(self, symbol):
            return None
    feed = SymbolFeed()
    sat = datetime(2026, 12, 5, 0, 0, tzinfo=UTC)                          # Samstag
    feed.bars = [Bar("BTC-EUR", sat, D(100), D(100), D(100), D(100), D(1), final=False),
                 Bar("EUNL.DE", datetime(2026, 12, 4, 8, tzinfo=UTC), D(10), D(10), D(10), D(10), D(1))]
    clock = {"now": datetime(2026, 12, 5, 12, 0, tzinfo=UTC)}
    eng = TradingEngine(cfg, make_sim_broker(cfg, cal), feed, create_strategy("manual"), store=Store(),
                        calendar=cal, clock=lambda: clock["now"])
    eng.start_run()
    eng._pending_signals = {"BTC-EUR": Signal(1.0, "Kauf"), "EUNL.DE": Signal(1.0, "Kauf")}
    eng.live_tick()
    assert eng.broker.acct.position_qty("BTC-EUR") > 0                    # Krypto: sofort, auch am Samstag
    assert eng.broker.acct.position_qty("EUNL.DE") == 0 and "EUNL.DE" in eng._pending_signals   # ETF wartet


def test_tax_hold_postpones_profitable_crypto_sale_before_one_year():
    from datetime import timedelta
    from traid.factory import make_sim_broker
    cfg = AppConfig(mode="paper", symbols=["BTC-EUR"], interval="1d", starting_cash=1000.0, fee_profile="zero",
                    market="24/7")
    cfg.autopilot.enabled = False
    cfg.tax.hold_for_tax_free = True
    cal = make_calendar(cfg)
    clock = {"now": NOW - timedelta(days=330)}
    eng = TradingEngine(cfg, make_sim_broker(cfg, cal), None, create_strategy("manual"), store=Store(), calendar=cal,
                        clock=lambda: clock["now"])
    eng.start_run()
    eng.broker.acct.apply_fill(Fill("b1", "o", "BTC-EUR", Side.BUY, D("0.01"), D("30000"), D(0), clock["now"]))
    eng._seen_pos["BTC-EUR"] = D("0.01")
    clock["now"] = NOW
    eng.last_prices["BTC-EUR"] = (D("50000"), NOW)
    assert eng._tax_hold("BTC-EUR", Signal(0.0, "Ausstieg"), 0.0, NOW, D("50000"))        # 330 Tage, im Gewinn
    assert not eng._tax_hold("BTC-EUR", Signal(0.0, "Ausstieg"), 0.0, NOW, D("29000"))    # im Verlust: verkaufen
    assert not eng._tax_hold("BTC-EUR", Signal(0.0, "Ausstieg"), 0.0, NOW + timedelta(days=40), D("50000"))
    cfg.tax.hold_for_tax_free = False
    assert not eng._tax_hold("BTC-EUR", Signal(0.0, "Ausstieg"), 0.0, NOW, D("50000"))
