from datetime import datetime, timedelta, timezone
from decimal import Decimal

from conftest import make_bars

from traid.brokers.simulator import SimBroker
from traid.fees import ExecutionModel, FinancingModel, get_fee_profile
from traid.market_calendar import get_calendar
from traid.models import Order, OrderStatus, OrderType, Side, TimeInForce
from traid.money import D

UTC = timezone.utc
T0 = datetime(2025, 1, 6, 8, 0, tzinfo=UTC)
NO_COST = ExecutionModel(D("0"), D("0"))


def sim(cash="1000", fees="zero", lev=1, short=False, frac=True, ex=NO_COST, cal=None):
    return SimBroker(D(cash), fee_profile=get_fee_profile(fees), execution=ex, max_leverage=lev,
                     allow_short=short, allow_fractional=frac, calendar=cal)


def order(oid, side, qty, typ=OrderType.MARKET, limit=None, stop=None, at=T0, tif=TimeInForce.GTC):
    return Order(oid, "X", side, D(qty), typ, D(limit) if limit else None, D(stop) if stop else None,
                 tif=tif, created_at=at)


def test_market_order_fills_at_next_bar_open_not_signal_close():
    b = sim()
    bars = make_bars("X", [10, 11], opens=[10, 10.5], start=T0)
    b.submit_order(order("o1", Side.BUY, "10", at=bars[0].ts + timedelta(days=1)))
    assert b.process_bar(bars[0]) == []            # Signalbalken: keine Ausführung
    fills = b.process_bar(bars[1])
    assert len(fills) == 1 and fills[0].price == Decimal("10.5000")


def test_roadmap_case_A_fees_in_euro():
    b = sim(cash="10", fees="trade_republic")
    bars = make_bars("X", [8, 8, 8], start=T0)
    b.submit_order(order("buy", Side.BUY, "1", at=bars[0].ts))
    b.process_bar(bars[0])
    assert b.acct.cash == Decimal("1.00")
    b.submit_order(order("sell", Side.SELL, "1", at=bars[1].ts))
    b.process_bar(bars[1])
    assert b.acct.cash == Decimal("8.00")
    assert b.acct.fees_paid == Decimal("2.00")
    assert b.acct.position_qty("X") == 0


def test_roadmap_case_B_no_whole_share_for_10_euro():
    b = sim(cash="10", fees="zero", frac=False)
    bars = make_bars("X", [30, 30], start=T0)
    o = b.submit_order(order("o", Side.BUY, "1", at=bars[0].ts))
    b.process_bar(bars[0])
    assert o.status is OrderStatus.REJECTED
    assert b.acct.cash == Decimal("10")            # abgelehnte Orders buchen nichts
    frac = b.submit_order(order("f", Side.BUY, "0.5", at=bars[0].ts))
    assert frac.status is OrderStatus.REJECTED and "Bruchstücke" in frac.reason


def test_short_rejected_without_permission_and_allowed_with():
    b = sim(short=False)
    o = b.submit_order(order("s", Side.SELL, "1"))
    assert o.status is OrderStatus.REJECTED
    b2 = sim(short=True)
    bars = make_bars("X", [10, 10], start=T0)
    o2 = b2.submit_order(order("s", Side.SELL, "5", at=bars[0].ts))
    b2.process_bar(bars[0])
    assert o2.status is OrderStatus.FILLED
    assert b2.acct.position_qty("X") == -5


def test_limit_buy_fills_only_when_price_reaches_limit():
    b = sim()
    bars = make_bars("X", [10, 10, 9], opens=[10, 10, 10], start=T0)
    o = b.submit_order(order("l", Side.BUY, "1", OrderType.LIMIT, limit="9.5", at=bars[0].ts - timedelta(hours=1)))
    assert b.process_bar(bars[0]) == []
    assert b.process_bar(bars[1]) == []
    fills = b.process_bar(bars[2])
    assert fills[0].price == Decimal("9.5") and o.status is OrderStatus.FILLED


def test_stop_sell_triggers_with_gap_at_open():
    b = sim()
    bars = make_bars("X", [10, 8], opens=[10, 8.5], start=T0)
    b.submit_order(order("b", Side.BUY, "1", at=bars[0].ts - timedelta(hours=1)))
    b.process_bar(bars[0])
    b.submit_order(order("s", Side.SELL, "1", OrderType.STOP, stop="9", at=bars[0].ts))
    fills = b.process_bar(bars[1])
    assert fills[0].price == Decimal("8.5")        # Kurslücke: Ausführung zum Eröffnungskurs, nicht 9


def test_cash_account_reduces_quantity_on_gap_instead_of_overdraft():
    b = sim(cash="100")
    bars = make_bars("X", [10, 12], opens=[10, 12], start=T0)
    o = b.submit_order(order("b", Side.BUY, "10", at=bars[0].ts))
    b.process_bar(bars[0])
    b.process_bar(bars[1])  # Order bereits zum ersten Balken ausgeführt
    assert b.acct.cash >= 0
    b2 = sim(cash="100", frac=False)
    o2 = b2.submit_order(order("b", Side.BUY, "10", at=bars[0].ts - timedelta(days=1)))
    b2.process_bar(bars[1])                         # Eröffnung 12 statt 10
    assert o2.status is OrderStatus.FILLED and o2.filled_qty == 8
    assert b2.acct.cash == Decimal("4")


def test_leverage_limit_enforced_at_fill():
    b = sim(cash="1000", lev=2)
    bars = make_bars("X", [100], start=T0)
    ok = b.submit_order(order("ok", Side.BUY, "19", at=bars[0].ts - timedelta(hours=1)))
    b.process_bar(bars[0])
    assert ok.status is OrderStatus.FILLED
    assert b.acct.cash == Decimal("-900")
    assert b.account().leverage < 2


def test_margin_call_liquidates():
    b = sim(cash="1000", lev=4)
    b.financing = FinancingModel(maintenance_margin=D("0.25"))
    bars = make_bars("X", [100, 100, 70], start=T0)
    b.submit_order(order("b", Side.BUY, "38", at=bars[0].ts - timedelta(hours=1)))
    b.process_bar(bars[0])
    assert b.check_margin(bars[0].ts) == []
    b.process_bar(bars[2])                          # -30 % -> Eigenkapital 1000 - 1140 < 0
    fills = b.check_margin(bars[2].ts)
    assert fills and b.acct.position_qty("X") == 0
    assert any("MARGIN CALL" in e.message for e in b.pop_events())


def test_financing_charged_per_day():
    b = sim(cash="1000", lev=2, short=True)
    bars = make_bars("X", [100], start=T0)
    b.submit_order(order("b", Side.BUY, "15", at=bars[0].ts - timedelta(hours=1)))
    b.process_bar(bars[0])
    b.accrue_financing(T0.date(), T0)
    interest, borrow = b.accrue_financing(T0.date() + timedelta(days=3), T0)
    assert interest == Decimal("0.29")  # 500 € Kredit × 7 % × 3/360 = 0,2917
    assert borrow == 0


def test_day_order_expires_after_first_session():
    cal = get_calendar("XETRA")
    b = sim(cal=cal)
    bars = make_bars("X", [10, 10], opens=[10, 10], start=T0)
    o = b.submit_order(order("d", Side.BUY, "1", OrderType.LIMIT, limit="5", at=T0 - timedelta(hours=1),
                             tif=TimeInForce.DAY))
    b.process_bar(bars[0])
    assert o.status is OrderStatus.OPEN
    b.process_bar(bars[1])
    assert o.status is OrderStatus.EXPIRED


def test_live_price_processing_uses_bid_ask():
    b = sim(ex=ExecutionModel(D("3"), D("0")))
    b.submit_order(order("m", Side.BUY, "1"))
    fills = b.process_price("X", D("100"), T0, bid=D("99.9"), ask=D("100.1"))
    assert fills[0].price == Decimal("100.1")


def test_close_all_positions():
    b = sim(short=True)
    b.submit_order(order("l", Side.SELL, "3"))
    b.process_price("X", D("10"), T0)
    assert b.acct.position_qty("X") == -3
    b.close_all_positions(T0)
    assert b.acct.position_qty("X") == 0
