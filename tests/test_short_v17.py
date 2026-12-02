"""Short (Version 1.7): Kraken-Margin, eigene Bestände, Strategie-Filter, kein Aufstocken."""
from __future__ import annotations

import json as _json
from datetime import datetime, timedelta, timezone

from test_extras_v14 import SECRET, FakeKraken
from test_real_money_v16 import NOW, FakeExchange

from traid.brokers.kraken import KrakenBroker
from traid.config import CRYPTO_BORROW_PA, SHORT_PARAMS, AppConfig, effective_config
from traid.engine import TradingEngine
from traid.factory import make_calendar
from traid.models import AccountSnapshot, Bar, Order, OrderStatus, Position, Side
from traid.money import D
from traid.net import HttpClient, HttpResponse
from traid.storage import Store
from traid.strategies import create_strategy
from traid.strategies.base import StrategyContext

UTC = timezone.utc


# ---------------------------------------------------------------- Kraken-Margin (HTTP-Attrappe)
class MarginKraken(FakeKraken):
    """Wie FakeKraken, dazu eine offene Margin-Short-Position: 0,0002 BTC, eröffnet bei 45.000 €."""

    def __call__(self, method, url, headers, body, timeout):
        if url.endswith("/0/private/OpenPositions"):
            super().__call__(method, url, headers, body, timeout)          # Signatur prüfen, Aufruf merken
            result = {"TF5GVO-T7ZZ2-6NBKBI": {"ordertxid": "OQCLML-BW3P3-BUCMWZ", "posstatus": "open",
                                              "pair": "XXBTZEUR", "type": "sell", "ordertype": "market",
                                              "cost": "9.00", "fee": "0.02", "vol": "0.00020000",
                                              "vol_closed": "0.00000000", "margin": "4.50"}}
            return HttpResponse(200, _json.dumps({"error": [], "result": result}).encode(), {})
        return super().__call__(method, url, headers, body, timeout)


def _orders_sent(fake):
    return [c[1] for c in fake.calls if c[0] == "/0/private/AddOrder" and c[1].get("validate") != "true"]


def test_kraken_short_uses_margin_and_cover_is_reduce_only():
    fake = MarginKraken()
    br = KrakenBroker("KEY", SECRET, managed=["BTC-EUR"], http=HttpClient(fake), allow_short=True)
    br.submit_order(Order("s1", "BTC-EUR", Side.SELL, D("0.0002"), margin=True))
    br.submit_order(Order("c1", "BTC-EUR", Side.BUY, D("0.0002"), margin=True))
    br.submit_order(Order("b1", "BTC-EUR", Side.BUY, D("0.0002")))
    short, cover, spot = _orders_sent(fake)
    assert short["type"] == "sell" and short["leverage"] == "2" and "reduce_only" not in short
    assert cover["type"] == "buy" and cover["leverage"] == "2" and cover["reduce_only"] == "true"
    assert "leverage" not in spot                                          # normaler Kauf bleibt Spot


def test_kraken_refuses_margin_when_short_is_off():
    fake = MarginKraken()
    br = KrakenBroker("KEY", SECRET, managed=["BTC-EUR"], http=HttpClient(fake))
    o = br.submit_order(Order("s1", "BTC-EUR", Side.SELL, D("0.0002"), margin=True))
    assert o.status is OrderStatus.REJECTED and "Short" in o.reason and not _orders_sent(fake)
    assert br.short_positions() is None
    assert not any(c[0] == "/0/private/OpenPositions" for c in fake.calls)  # ohne Short keine Margin-Abfrage


def test_kraken_account_counts_margin_short_separately_from_spot():
    fake = MarginKraken()
    br = KrakenBroker("KEY", SECRET, managed=["BTC-EUR"], http=HttpClient(fake), allow_short=True)
    snap = br.account()
    # Spot: 100,50 € + 0,01 BTC (500 €) + 0,5 ETH (1000 €); Short 0,0002 BTC: Einstand 9 €, jetzt 10 € -> −1 €
    assert snap.short_value == D("10.00") and snap.long_value == D("1500.00")
    assert snap.equity == D("100.50") + D("1500") - D("1.00")
    assert snap.positions["BTC-EUR"].qty == D("0.0098")                    # netto
    assert br.short_positions() == {"BTC-EUR": D("0.0002")}                # aber getrennt abrufbar


def test_kraken_kill_covers_short_and_sells_only_managed_spot():
    fake = MarginKraken()
    br = KrakenBroker("KEY", SECRET, managed=["BTC-EUR"], http=HttpClient(fake), allow_short=True)
    br.close_all_positions()
    sent = _orders_sent(fake)
    assert [(s["type"], s["pair"], s["volume"]) for s in sent] == [("sell", "XBTEUR", "0.01000000"),
                                                                   ("buy", "XBTEUR", "0.00020000")]
    assert sent[1]["reduce_only"] == "true" and "leverage" not in sent[0]


def test_kraken_short_test_order_validates_margin():
    fake = MarginKraken()
    br = KrakenBroker("KEY", SECRET, managed=["BTC-EUR"], http=HttpClient(fake), allow_short=True)
    br._pairs["XBTEUR"] = {"lot_decimals": 8, "ordermin": "0.00005", "leverage_sell": [2, 3]}
    ok, msg = br.test_order("BTC-EUR", "sell", D("0.0001"), margin=True)
    form = [c[1] for c in fake.calls if c[0] == "/0/private/AddOrder"][-1]
    assert ok and form["validate"] == "true" and form["leverage"] == "2" and "Margin" in msg
    br._pairs["XBTEUR"] = {"lot_decimals": 8, "ordermin": "0.00005"}
    ok, msg = br.test_order("BTC-EUR", "sell", D("0.0001"), margin=True)
    assert not ok and "nicht über Margin" in msg


# ---------------------------------------------------------------- Engine mit eigenen Beständen
class MarginExchange(FakeExchange):
    """Konto mit 0,1 eigenem BTC (Spot) – Shorts liegen getrennt als Margin-Position (wie Kraken)."""

    def __init__(self):
        super().__init__(btc=D("0.1"))
        self.shorts: dict[str, D] = {}

    def submit_order(self, order):
        if not order.margin:
            return super().submit_order(order)
        self.sent.append(order)
        delta = order.qty if order.side is Side.SELL else -order.qty
        self.shorts[order.symbol] = self.shorts.get(order.symbol, D(0)) + delta
        order.status, order.filled_qty, order.avg_fill_price = OrderStatus.FILLED, order.qty, self.price
        from traid.models import Fill
        self._fills.append(Fill(f"f{len(self.sent)}", order.id, order.symbol, order.side, order.qty, self.price,
                                D("0.02"), NOW))
        return order

    def account(self):
        spot = super().account()
        pos = dict(spot.positions)
        short_value = D(0)
        for s, q in self.shorts.items():
            if q:
                net = (pos[s].qty if s in pos else D(0)) - q
                pos[s] = Position(s, net, self.price, self.price)
                short_value += q * self.price
        return AccountSnapshot(NOW, "EUR", spot.cash + short_value, spot.equity, spot.long_value, short_value,
                               D(0), D(0), D(0), D(0), spot.deposits, spot.cash, pos, "fake")

    def short_positions(self):
        return {s: q for s, q in self.shorts.items() if q}


def _engine(broker, store):
    cfg = AppConfig(mode="broker_paper", broker="kraken", market="24/7", symbols=["BTC-EUR", "ETH-EUR"],
                    interval="1d", fee_profile="kraken")
    cfg.autopilot.enabled = False
    cfg.trading.capital_limit = 10.0
    cfg.trading.allow_short = True
    cfg.risk.max_order_value = 10.0
    eng = TradingEngine(cfg, broker, None, create_strategy("manual"), store=store, calendar=make_calendar(cfg),
                        clock=lambda: NOW)
    eng.last_prices = {"BTC-EUR": (broker.price, NOW), "ETH-EUR": (D("1500"), NOW)}
    return eng


def test_short_with_own_bitcoin_in_account_uses_margin_and_survives_restart():
    store = Store()
    broker = MarginExchange()
    eng = _engine(broker, store)
    eng.start_run()
    eng._rebalance("BTC-EUR", -1.0, "Test", NOW, broker.price, NOW, "strategie:test")
    eng._collect_fills()
    order = broker.sent[-1]
    assert order.margin and order.side is Side.SELL                       # Margin-Short, nicht dein Bitcoin
    mine = eng._pos("BTC-EUR")
    assert D("-0.0001") <= mine < 0                                        # Bruchteil statt ganzer Bitcoin
    assert broker.positions["BTC-EUR"] == D("0.1")                         # Spot-Bestand unverändert
    eng._do_stop(False)
    eng2 = _engine(broker, store)                                          # Neustart
    eng2.start_run()
    assert eng2._pos("BTC-EUR") == mine                                    # Short erkannt, nicht mit 0,1 BTC verrechnet
    eng2._do_kill("Test")
    cover = broker.sent[-1]
    assert cover.side is Side.BUY and cover.margin and cover.qty == -mine
    assert broker.positions["BTC-EUR"] == D("0.1") and not broker.short_positions()


def test_own_coins_do_not_block_traid_short_or_buy():
    store = Store()
    broker = MarginExchange()
    broker.positions["ETH-EUR"] = D("0.5")                                 # weitere eigene Coins (viel mehr als Budget)
    eng = _engine(broker, store)
    eng.start_run()
    eng._rebalance("BTC-EUR", -1.0, "Test", NOW, broker.price, NOW, "strategie:test")
    eng._collect_fills()
    assert D("-0.0001") <= eng._pos("BTC-EUR") < 0                         # Short trotz fremder Bestände
    eng._rebalance("ETH-EUR", 1.0, "Test", NOW, D("1500"), NOW, "strategie:test")
    eng._collect_fills()
    assert eng._pos("ETH-EUR") > 0 and broker.sent[-1].side is Side.BUY and not broker.sent[-1].margin


def test_short_is_never_increased_after_a_drop_but_reduced_after_a_rise():
    store = Store()
    broker = MarginExchange()
    eng = _engine(broker, store)
    eng.start_run()
    eng._rebalance("BTC-EUR", -1.0, "Test", NOW, broker.price, NOW, "strategie:test")
    eng._collect_fills()
    n = len(broker.sent)
    broker.price = D("35000")                                              # Kurs −30 %: Short im Gewinn
    eng.last_prices["BTC-EUR"] = (broker.price, NOW)
    eng._rebalance("BTC-EUR", -1.0, "Test", NOW, broker.price, NOW, "strategie:test")
    assert len(broker.sent) == n                                           # nicht nachverkaufen
    broker.price = D("80000")                                              # Kurs stark gestiegen: Short zu groß
    eng.last_prices["BTC-EUR"] = (broker.price, NOW)
    eng._rebalance("BTC-EUR", -1.0, "Test", NOW, broker.price, NOW, "strategie:test")
    assert len(broker.sent) == n + 1 and broker.sent[-1].side is Side.BUY and broker.sent[-1].margin


def test_own_borrow_fee_is_estimated_for_traid_shorts():
    store = Store()
    broker = MarginExchange()
    eng = _engine(broker, store)
    eng.cfg.financing.borrow_rate_pa = 0.36
    eng.start_run()
    eng._rebalance("BTC-EUR", -1.0, "Test", NOW, broker.price, NOW, "strategie:test")
    eng._collect_fills()
    before = eng._budget_account().financing_paid
    eng._charge_own_borrow(10)
    paid = eng._budget_account().financing_paid - before
    short_value = -eng._pos("BTC-EUR") * broker.price
    assert paid == (short_value * D("0.36") * 10 / 360).quantize(D("0.01"))
    assert paid > 0


# ---------------------------------------------------------------- Einstellungen
def test_kraken_with_short_checkbox_is_valid_and_uses_filtered_short():
    cfg = AppConfig(mode="live", broker="kraken", market="24/7")
    cfg.trading.capital_limit, cfg.risk.max_order_value = 10.0, 10.0
    cfg.autopilot.allow_short = True
    eff = effective_config(cfg)
    assert eff.trading.allow_short and eff.strategy.name == "supertrend" and eff.strategy.params == SHORT_PARAMS
    assert eff.financing.borrow_rate_pa == CRYPTO_BORROW_PA and eff.validate() == []
    cfg.autopilot.allow_short = False
    eff = effective_config(cfg)
    assert not eff.trading.allow_short and eff.strategy.params == {}


def test_short_without_crypto_keeps_stock_borrow_rate():
    cfg = AppConfig()
    cfg.autopilot.assets = ["anleihen", "aktien_etf"]
    cfg.autopilot.allow_short = True
    eff = effective_config(cfg)
    assert eff.trading.allow_short and eff.financing.borrow_rate_pa == 0.03


def test_kraken_leverage_still_refused():
    cfg = AppConfig(mode="live", broker="kraken", market="24/7", symbols=["BTC-EUR"])
    cfg.autopilot.enabled = False
    cfg.trading.capital_limit, cfg.risk.max_order_value = 10.0, 10.0
    cfg.trading.allow_short = True
    assert cfg.validate() == []
    cfg.trading.leverage = 2.0
    assert any("ohne Hebel" in e for e in cfg.validate())


# ---------------------------------------------------------------- Strategie
def _bars(symbol, closes, start=datetime(2024, 1, 1, tzinfo=UTC)):
    return [Bar(symbol, start + timedelta(days=i), D(str(c)), D(str(c * 1.01)), D(str(c * 0.99)), D(str(c)), 1, True)
            for i, c in enumerate(closes)]


def _targets(symbol, closes, params, allow_short=True):
    st = create_strategy("supertrend", params)
    bars = _bars(symbol, closes)
    state: dict = {}
    out = []
    for i in range(1, len(bars) + 1):
        ctx = StrategyContext(symbol, bars[i - 1].ts, D(0), allow_short, False, state=state)
        out.append(st.on_bar(ctx, bars[:i]).target)
    return out


def test_short_only_below_the_price_of_a_year_ago():
    # 400 Tage Anstieg 100 -> 300, dann Absturz bis 120 (über dem Kurs von vor einem Jahr) und weiter bis 60
    up = [100 + 200 * i / 399 for i in range(400)]
    down = [300 - 3 * i for i in range(1, 81)]                              # 297 … 60
    t = _targets("BTC-EUR", up + down, SHORT_PARAMS)
    closes = up + down
    for i, target in enumerate(t):
        if target is not None and target < 0:
            assert closes[i] < closes[i - 365] if i >= 365 else False       # nur unter dem Vorjahreskurs
    assert min(x for x in t if x is not None) == -1.0                      # im Abwärtsjahr wirklich short
    plain = _targets("BTC-EUR", up + down, {})
    first_plain = next(i for i, x in enumerate(plain) if x is not None and x < 0)
    first_filtered = next(i for i, x in enumerate(t) if x is not None and x < 0)
    assert first_filtered > first_plain                                    # Filter hält länger zurück


def test_short_crypto_only_never_shorts_etfs():
    closes = [100 + i for i in range(400)] + [500 - 4 * i for i in range(1, 100)]
    assert all(x is None or x >= 0 for x in _targets("EUNL.DE", closes, SHORT_PARAMS))
    assert any(x is not None and x < 0 for x in _targets("BTC-EUR", closes, SHORT_PARAMS))


def test_supertrend_without_short_params_behaves_as_before():
    closes = [100 + i for i in range(200)] + [300 - 3 * i for i in range(1, 60)]
    with_short = _targets("BTC-EUR", closes, {})
    without = _targets("BTC-EUR", closes, {}, allow_short=False)
    for x, y in zip(with_short, without):
        if x is None:
            assert y is None
        elif x < 0:
            assert x == -1.0 and y == 0.0                                  # ohne Filter: im Abwärtstrend voll short
        else:
            assert x == y
    assert any(x is not None and x < 0 for x in with_short)
