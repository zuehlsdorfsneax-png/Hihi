"""Broker-Adapter mit simulierten Antworten (kein Netz, kein echtes Konto)."""
import json
from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest

from traid.brokers.alpaca import LIVE_URL, PAPER_URL, AlpacaBroker
from traid.brokers.base import BrokerError
from traid.brokers.ibkr import IBKRBroker, is_paper_account_id
from traid.models import Order, OrderStatus, OrderType, Side, TimeInForce
from traid.money import D
from traid.net import HttpClient, HttpResponse

UTC = timezone.utc
NOW = datetime(2026, 12, 1, 15, 0, tzinfo=UTC)


class FakeAlpaca:
    def __init__(self):
        self.requests = []
        self.orders = {}

    def __call__(self, method, url, headers, body, timeout):
        assert headers["APCA-API-KEY-ID"] == "KEY"
        self.requests.append((method, url, json.loads(body) if body else None))
        path = url.split(".markets", 1)[1].split("?")[0]
        if path == "/v2/account":
            return self._ok({"account_number": "PA123", "equity": "10000", "cash": "4000", "buying_power": "20000",
                             "currency": "USD", "trading_blocked": False})
        if path == "/v2/positions" and method == "GET":
            return self._ok([{"symbol": "AAPL", "qty": "10", "side": "long", "avg_entry_price": "150",
                              "current_price": "160", "market_value": "1600", "unrealized_pl": "100"},
                             {"symbol": "TSLA", "qty": "-5", "side": "short", "avg_entry_price": "200",
                              "current_price": "190", "market_value": "-950", "unrealized_pl": "50"}])
        if path == "/v2/orders" and method == "POST":
            data = json.loads(body)
            self.orders[data["client_order_id"]] = data
            return self._ok({"id": "b-1", "client_order_id": data["client_order_id"], "status": "accepted",
                             "filled_qty": "0", "symbol": data["symbol"]})
        if path == "/v2/orders/b-1":
            return self._ok({"id": "b-1", "status": "filled", "filled_qty": "3", "filled_avg_price": "161.5",
                             "updated_at": "2026-12-01T15:00:01.123456789Z"})
        if path == "/v2/account/activities/FILL":
            return self._ok([{"id": "act1", "order_id": "b-1", "symbol": "AAPL", "side": "buy", "qty": "3",
                              "price": "161.5", "transaction_time": "2026-12-01T15:00:01.5Z"}])
        if path == "/v2/clock":
            return self._ok({"is_open": True})
        if path == "/v2/positions" and method == "DELETE":
            return self._ok([])
        return HttpResponse(404, b"not found", {})

    @staticmethod
    def _ok(data):
        return HttpResponse(200, json.dumps(data).encode(), {})


def test_alpaca_paper_vs_live_urls():
    assert AlpacaBroker("KEY", "S", live=False).base == PAPER_URL
    live = AlpacaBroker("KEY", "S", live=True)
    assert live.base == LIVE_URL and live.is_live_money
    with pytest.raises(BrokerError):
        AlpacaBroker("", "", live=False)


def test_alpaca_account_positions_orders_and_fills():
    fake = FakeAlpaca()
    br = AlpacaBroker("KEY", "SECRET", live=False, http=HttpClient(fake), clock=lambda: NOW)
    br.connect()
    assert br.is_paper_account() is True
    snap = br.account()
    assert snap.equity == Decimal("10000") and snap.buying_power == Decimal("20000")
    assert snap.positions["AAPL"].qty == 10
    assert snap.positions["TSLA"].qty == -5            # Short korrekt mit Vorzeichen
    assert snap.short_value == Decimal("950")

    order = Order("run-00001", "AAPL", Side.BUY, D("3"), OrderType.LIMIT, limit_price=D("162"),
                  tif=TimeInForce.GTC)
    br.submit_order(order)
    sent = fake.orders["run-00001"]
    assert sent == {"symbol": "AAPL", "qty": "3", "side": "buy", "type": "limit", "time_in_force": "gtc",
                    "client_order_id": "run-00001", "limit_price": "162.0000"}
    assert order.status is OrderStatus.OPEN and order.broker_order_id == "b-1"
    updates = br.poll_order_updates()
    assert updates and order.status is OrderStatus.FILLED
    fills = br.poll_fills()
    assert len(fills) == 1 and fills[0].order_id == "run-00001" and fills[0].price == Decimal("161.5")
    assert br.poll_fills() == []                         # keine Doppel-Fills
    assert br.market_is_open(NOW) is True
    br.close_all_positions()
    assert fake.requests[-1][0] == "DELETE"


def test_alpaca_post_is_not_retried_on_error():
    calls = {"n": 0}

    def failing(method, url, headers, body, timeout):
        calls["n"] += 1
        return HttpResponse(500, b"boom", {})
    br = AlpacaBroker("KEY", "S", live=False, http=HttpClient(failing, sleep=lambda s: None))
    order = br.submit_order(Order("x", "AAPL", Side.BUY, D("1")))
    assert order.status is OrderStatus.REJECTED and calls["n"] == 1


def test_ibkr_paper_live_guard():
    assert is_paper_account_id("DU123456")
    assert not is_paper_account_id("U7654321")

    class FakeIB:
        def __init__(self, account):
            self.account = account
            self.disconnected = False

        def connect(self, *a, **kw):
            pass

        def managedAccounts(self):
            return [self.account]

        def accountSummary(self, acct):
            return [SimpleNamespace(tag="NetLiquidation", value="1000", currency="EUR")]

        def disconnect(self):
            self.disconnected = True

    mod = SimpleNamespace(IB=lambda: None)
    # Papier-Modus, aber Echtgeld-Konto -> Abbruch
    real = FakeIB("U1234567")
    with pytest.raises(BrokerError, match="ECHTGELD"):
        IBKRBroker("127.0.0.1", 7497, 1, live=False, ib=real, ib_module=mod).connect()
    assert real.disconnected
    # Echtgeld-Modus, aber Paper-Konto -> Abbruch
    with pytest.raises(BrokerError, match="PAPER"):
        IBKRBroker("127.0.0.1", 7496, 1, live=True, ib=FakeIB("DU1"), ib_module=mod).connect()
    ok = IBKRBroker("127.0.0.1", 7497, 1, live=False, ib=FakeIB("DU1"), ib_module=mod)
    ok.connect()
    assert ok.is_paper_account() is True
