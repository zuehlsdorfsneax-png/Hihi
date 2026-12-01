from datetime import datetime, timedelta, timezone
from decimal import Decimal

from traid.config import RiskConfig
from traid.fees import get_fee_profile
from traid.market_calendar import get_calendar
from traid.models import AccountSnapshot, Order, OrderStatus, Position, Side
from traid.money import D, ZERO
from traid.risk import RiskManager, is_risk_reducing

UTC = timezone.utc
NOW = datetime(2025, 1, 6, 10, 0, tzinfo=UTC)  # Montag 11:00 Berlin, Xetra offen


def snap(cash="1000", equity=None, positions=None):
    positions = positions or {}
    long_v = sum((p.market_value for p in positions.values() if p.qty > 0), ZERO)
    short_v = sum((-p.market_value for p in positions.values() if p.qty < 0), ZERO)
    cash = D(cash)
    eq = D(equity) if equity is not None else cash + long_v - short_v
    return AccountSnapshot(NOW, "EUR", cash, eq, long_v, short_v, ZERO, ZERO, ZERO, ZERO, eq, eq, positions)


def rm(**kw):
    allow_short = kw.pop("allow_short", True)
    cfg = RiskConfig(**kw)
    return RiskManager(cfg, get_fee_profile("trade_republic"), get_calendar("XETRA"), allow_short=allow_short,
                       allow_fractional=True)


def o(side, qty, symbol="X", oid="o"):
    return Order(oid, symbol, side, D(qty), created_at=NOW)


def test_risk_reducing_detection():
    assert is_risk_reducing(D(10), D(-5))
    assert is_risk_reducing(D(10), D(-10))
    assert not is_risk_reducing(D(10), D(-15))   # Drehung erhöht Risiko
    assert not is_risk_reducing(D(0), D(-1))
    assert is_risk_reducing(D(-4), D(4))


def test_cash_account_requires_fees_and_sell_reserve():
    r = rm(max_leverage=1.0)
    # 10 € Cash: Kauf für 8 € + 1 € Gebühr + 1 € Reserve passt genau
    assert r.check(o(Side.BUY, "1"), D("8"), snap("10"), [], NOW)
    assert not r.check(o(Side.BUY, "1"), D("8.01"), snap("10"), [], NOW)


def test_roadmap_case_K_two_signals_together_over_limit():
    r = rm(max_leverage=1.0)
    first = o(Side.BUY, "5", "A", "a")
    assert r.check(first, D("100"), snap("800"), [], NOW)       # 500 + 1 Gebühr + 1 Reserve
    first.status = OrderStatus.OPEN
    # zweiter Kauf allein finanzierbar, zusammen nicht
    second = o(Side.BUY, "5", "B", "b")
    assert r.check(second, D("100"), snap("800"), [], NOW, count_order=False)
    decision = r.check(second, D("100"), snap("800"), [first], NOW, prices={"A": D("100")})
    assert not decision and "Cash" in decision.reason


def test_leverage_limit_and_short_permission():
    r = rm(max_leverage=2.0, max_position_pct=3.0)
    assert r.check(o(Side.BUY, "19"), D("100"), snap("1000"), [], NOW)
    d = r.check(o(Side.BUY, "21"), D("100"), snap("1000"), [], NOW)
    assert not d and "Hebel" in d.reason
    r2 = rm(max_leverage=2.0, allow_short=False)
    d2 = r2.check(o(Side.SELL, "1"), D("100"), snap("1000"), [], NOW)
    assert not d2 and "Short" in d2.reason


def test_daily_loss_lock_blocks_new_risk_but_allows_closing():
    r = rm(max_leverage=2.0, max_daily_loss_pct=0.05, max_position_pct=2.0)
    r.update(snap("1000"), NOW)
    events = r.update(snap("940"), NOW + timedelta(minutes=5))
    assert r.locked and events
    assert not r.check(o(Side.BUY, "1"), D("10"), snap("940"), [], NOW)
    pos = {"X": Position("X", D("10"), D("10"), D("10"))}
    assert r.check(o(Side.SELL, "10"), D("10"), snap("840", positions=pos), [], NOW)
    # nächster Handelstag hebt Tagessperre auf
    r.update(snap("940"), NOW + timedelta(days=1))
    assert not r.locked


def test_drawdown_lock_needs_manual_reset():
    r = rm(max_drawdown_pct=0.10, max_daily_loss_pct=0.5)
    r.update(snap("1000"), NOW)
    r.update(snap("1200"), NOW + timedelta(days=1))
    r.update(snap("1070"), NOW + timedelta(days=2))
    assert r.locked and r.lock_kind == "drawdown"
    r.update(snap("1070"), NOW + timedelta(days=3))
    assert r.locked
    r.reset_lock()
    assert not r.locked


def test_market_hours_and_data_age():
    r = rm()
    saturday = datetime(2025, 1, 11, 10, 0, tzinfo=UTC)
    d = r.check(o(Side.BUY, "1"), D("10"), snap(), [], saturday)
    assert not d and "geschlossen" in d.reason
    old = r.check(o(Side.BUY, "1"), D("10"), snap(), [], NOW, price_ts=NOW - timedelta(hours=2))
    assert not old and "alt" in old.reason


def test_max_order_value_and_orders_per_day():
    r = rm(max_order_value=50, max_orders_per_day=2)
    assert not r.check(o(Side.BUY, "6"), D("10"), snap(), [], NOW)
    assert r.check(o(Side.BUY, "1"), D("10"), snap(), [], NOW)
    assert r.check(o(Side.BUY, "1"), D("10"), snap(), [], NOW)
    d = r.check(o(Side.BUY, "1"), D("10"), snap(), [], NOW)
    assert not d and "Orders pro Tag" in d.reason


def test_pdt_protection():
    r = rm(pdt_protection=True, max_leverage=2.0)
    for i in range(3):
        r.on_fill("X", D(0), D(1), NOW)
        r.on_fill("X", D(1), D(0), NOW + timedelta(minutes=1))
    d = r.check(o(Side.BUY, "1"), D("10"), snap("1000"), [], NOW)
    assert not d and "PDT" in d.reason


def test_capital_limit_caps_traid_budget_on_big_account():
    """Brokerkonto mit 10.000 €, TRAID darf nur 50 € nutzen."""
    r = RiskManager(RiskConfig(max_leverage=1.0), get_fee_profile("zero"), get_calendar("XETRA"), allow_short=False,
                    allow_fractional=True, min_order_value=0.01, capital_limit=D("50"), managed_symbols=["X", "Y"])
    assert r.check(o(Side.BUY, "4"), D("10"), snap("10000"), [], NOW)          # 40 € ok
    d = r.check(o(Side.BUY, "6"), D("10"), snap("10000"), [], NOW)
    assert not d and "Budget-Deckel" in d.reason                              # 60 € > 50 €
    # fremde Positionen des Nutzers zählen nicht gegen den Deckel
    other = {"FREMD": Position("FREMD", D("100"), D("50"), D("50"))}
    assert r.check(o(Side.BUY, "4"), D("10"), snap("5000", positions=other), [], NOW)
