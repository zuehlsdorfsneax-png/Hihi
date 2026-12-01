from datetime import datetime, timezone
from decimal import Decimal

from traid.models import Fill, Side
from traid.money import D
from traid.portfolio import Account

T = datetime(2025, 1, 6, 9, 0, tzinfo=timezone.utc)


def fill(symbol, side, qty, price, fee="0", n=[0]):
    n[0] += 1
    return Fill(f"f{n[0]}", f"o{n[0]}", symbol, side, D(qty), D(price), D(fee), T)


def test_long_round_trip_with_fees_roadmap_case_A():
    # Fahrplan Testfall A: 10 € Start, 1 € Kauf, Kauf für 8 €, Verkauf zum gleichen Preis
    acct = Account(D("10"))
    acct.apply_fill(fill("X", Side.BUY, "1", "8", "1"))
    assert acct.cash == Decimal("1.00")
    acct.apply_fill(fill("X", Side.SELL, "1", "8", "1"))
    assert acct.cash == Decimal("0.00") + 8 - 0  # 1 + 8 - 1
    assert acct.cash == Decimal("8.00")
    assert acct.fees_paid == Decimal("2.00")
    assert acct.position_qty("X") == 0
    assert acct.equity == Decimal("8.00")


def test_short_sale_keeps_equity_and_profits_when_price_falls():
    acct = Account(D("1000"))
    acct.apply_fill(fill("S", Side.SELL, "10", "50"))
    assert acct.position_qty("S") == -10
    assert acct.cash == Decimal("1500")
    assert acct.equity == Decimal("1000")        # Short-Verbindlichkeit gleicht Erlös aus
    assert acct.short_value == Decimal("500")
    acct.mark("S", D("40"))
    assert acct.equity == Decimal("1100")
    assert acct.unrealized_pnl == Decimal("100")
    realized = acct.apply_fill(fill("S", Side.BUY, "10", "40"))
    assert realized == Decimal("100.00")
    assert acct.cash == Decimal("1100")
    assert acct.position_qty("S") == 0


def test_leveraged_long_borrows_cash():
    acct = Account(D("1000"))
    acct.apply_fill(fill("L", Side.BUY, "20", "100"))
    assert acct.cash == Decimal("-1000")
    assert acct.equity == Decimal("1000")
    assert acct.gross_exposure == Decimal("2000")
    snap = acct.snapshot(max_leverage=2)
    assert snap.leverage == Decimal("2")
    assert snap.buying_power == 0
    acct.mark("L", D("90"))                     # -10 % Kurs -> -20 % Eigenkapital bei 2x
    assert acct.equity == Decimal("800")


def test_flip_long_to_short_realizes_and_opens_rest():
    acct = Account(D("1000"))
    acct.apply_fill(fill("F", Side.BUY, "5", "10"))
    realized = acct.apply_fill(fill("F", Side.SELL, "8", "12"))
    assert realized == Decimal("10.00")         # 5 × (12 − 10)
    pos = acct.positions["F"]
    assert pos.qty == -3
    assert pos.avg_price == Decimal("12")


def test_partial_close_keeps_entry_price():
    acct = Account(D("1000"))
    acct.apply_fill(fill("P", Side.BUY, "10", "10"))
    acct.apply_fill(fill("P", Side.BUY, "10", "20"))
    assert acct.positions["P"].avg_price == Decimal("15")
    acct.apply_fill(fill("P", Side.SELL, "5", "30"))
    assert acct.positions["P"].avg_price == Decimal("15")
    assert acct.realized_pnl == Decimal("75.00")


def test_split_and_dividend_roadmap_case_E():
    acct = Account(D("100"))
    acct.apply_fill(fill("E", Side.BUY, "2", "20"))
    acct.mark("E", D("20"))
    value_before = acct.equity
    acct.apply_split("E", 2)                    # 2:1 Split
    assert acct.position_qty("E") == 4
    assert acct.positions["E"].avg_price == Decimal("10")
    assert acct.equity == value_before         # Wert bleibt 40 €
    assert acct.apply_dividend("E", D("0.25")) == Decimal("1.00")


def test_short_pays_dividend():
    acct = Account(D("1000"))
    acct.apply_fill(fill("D", Side.SELL, "10", "10"))
    assert acct.apply_dividend("D", D("0.5")) == Decimal("-5.00")
