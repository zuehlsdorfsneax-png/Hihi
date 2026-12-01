from decimal import Decimal

import pytest

from traid.fees import FEE_PROFILES, ExecutionModel, FinancingModel, affordable_notional, get_fee_profile
from traid.money import D, cents, fmt_money, fmt_pct, round_qty


def test_decimal_conversion_avoids_float_errors():
    assert D(0.1) + D(0.2) == Decimal("0.3")
    assert D("1.234,56") == Decimal("1234.56")
    assert cents("2.005") == Decimal("2.01")
    with pytest.raises(ValueError):
        D(float("nan"))
    with pytest.raises(ValueError):
        D("")


def test_round_qty_always_down_towards_zero():
    assert round_qty("3.99", fractional=False) == 3
    assert round_qty("-3.99", fractional=False) == -3
    assert round_qty("0.123456789", fractional=True) == Decimal("0.12345678")
    assert round_qty("0.123456", fractional=True, step=Decimal("0.0001")) == Decimal("0.1234")


def test_german_formatting():
    assert fmt_money(Decimal("1234.5")) == "1.234,50 €"
    assert fmt_money(Decimal("-2")) == "-2,00 €"
    assert fmt_money(Decimal("3"), signed=True) == "+3,00 €"
    assert fmt_pct(Decimal("0.1234")) == "12,34 %"


# Fahrplan Testfall C: Tarife und Stückschritte
@pytest.mark.parametrize("profile,notional,expected", [
    ("zero", "100", "0.00"),
    ("trade_republic", "100", "1.00"),
    ("scalable_free", "100", "0.99"),
    ("scalable_prime", "100", "0.99"),
    ("scalable_prime", "250", "0.00"),
    ("comdirect", "100", "9.90"),          # 4,90 + 0,25 € -> Minimum 9,90
    ("comdirect", "10000", "29.90"),       # 4,90 + 25,00
    ("comdirect", "100000", "59.90"),      # Maximum
    ("ibkr_tiered", "100", "1.25"),        # 0,05 % = 0,05 € -> Minimum 1,25 € (Fahrplan-Beispiel)
    ("ibkr_fixed", "10000", "5.00"),
])
def test_fee_profiles(profile, notional, expected):
    assert get_fee_profile(profile).fee(D(notional)) == Decimal(expected)


def test_fee_zero_notional_is_free():
    for p in FEE_PROFILES.values():
        assert p.fee(0) == 0


def test_affordable_notional_matches_roadmap_example():
    # Fahrplan S. 9: 10 € Start, 1 € Kauf, 1 € Verkaufsreserve -> für 8 € kaufen
    assert affordable_notional(D("10"), get_fee_profile("trade_republic")) == Decimal("8.00")
    assert affordable_notional(D("10"), get_fee_profile("trade_republic"), sell_reserve=False) == Decimal("9.00")
    assert affordable_notional(D("1.50"), get_fee_profile("trade_republic")) == 0


def test_execution_model_spread_and_slippage():
    ex = ExecutionModel(D("3"), D("2"))
    assert ex.exec_price(True, D("100")) == Decimal("100.0500")
    assert ex.exec_price(False, D("100")) == Decimal("99.9500")
    assert ex.exec_price(True, D("100"), bid=D("99.9"), ask=D("100.1")) == Decimal("100.1200")


def test_financing_costs():
    fin = FinancingModel(D("0.072"), D("0.036"))
    interest, borrow = fin.daily_cost(D("-10000"), D("5000"), days=1)
    assert interest == Decimal("2.00")
    assert borrow == Decimal("0.50")
    assert fin.daily_cost(D("100"), D("0")) == (0, 0)
