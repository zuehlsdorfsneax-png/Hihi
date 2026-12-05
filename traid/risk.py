"""Risikoprüfung VOR jeder Order und laufende Überwachung.

Grundsatz: Risikoreduzierende Aufträge (Position verkleinern/schließen) sind
immer erlaubt – auch bei Sperre. Alles, was Risiko erhöht, muss sämtliche
Grenzen bestehen.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from .config import RiskConfig
from .fees import FeeProfile
from .market_calendar import MarketCalendar
from .models import AccountSnapshot, Event, Order, OrderStatus, Side
from .money import ZERO, D, fmt_money, fmt_pct, sign


@dataclass
class RiskDecision:
    ok: bool
    reason: str = ""

    def __bool__(self) -> bool:
        return self.ok


#: Version 4.0 – Schutzregeln nach ESMA RTS 6 Art. 15 und FIA-Empfehlungen für automatischen Handel:
#: Wiederholungsbremse: mehr als so viele Aufträge für denselben Wert in REPEAT_WINDOW Sekunden deuten auf eine
#: Schleife (z. B. Ausführungen werden nicht erkannt) – dann keine weiteren risikoerhöhenden Aufträge für den Wert.
#: Normal sind höchstens wenige je Tag (Aufteilen großer Aufträge: bis zu 4 Teile auf einmal).
REPEAT_LIMIT = 8
REPEAT_WINDOW = 3600
#: Preisband: Ein Limit, das so weit über (Kauf) bzw. unter (Verkauf) dem aktuellen Kurs liegt, ist sehr
#: wahrscheinlich ein Tippfehler (z. B. Komma verrutscht) und würde zu einem schlechten Preis ausgeführt.
PRICE_BAND = Decimal("0.15")


def is_risk_reducing(pos_before: Decimal, delta: Decimal) -> bool:
    after = pos_before + delta
    if pos_before == 0:
        return False
    if after == 0:
        return True
    return sign(after) == sign(pos_before) and abs(after) < abs(pos_before)


class RiskManager:
    def __init__(self, cfg: RiskConfig, fee_profile: FeeProfile, calendar: MarketCalendar,
                 allow_short: bool, allow_fractional: bool, min_order_value: float = 1.0,
                 sell_fee_reserve: bool = True, enforce_hours: bool = True,
                 capital_limit: Decimal | None = None, managed_symbols: list[str] | None = None,
                 always_open_symbols: set[str] | None = None):
        self.cfg = cfg
        #: Budget-Deckel: so viel Kapital (vor Hebel) darf TRAID in seinen Werten einsetzen
        self.capital_limit = capital_limit if capital_limit and capital_limit > 0 else None
        self.managed_symbols = set(managed_symbols or [])
        self.fees = fee_profile
        self.calendar = calendar
        self.allow_short = allow_short
        self.allow_fractional = allow_fractional
        self.min_order_value = D(str(min_order_value))
        self.sell_fee_reserve = sell_fee_reserve
        self.enforce_hours = enforce_hours and cfg.trading_hours_only
        self.max_leverage = D(str(cfg.max_leverage))
        #: Werte, die rund um die Uhr handelbar sind (Krypto), auch wenn der Kalender eine Börse ist
        self.always_open_symbols = set(always_open_symbols or ())

        self.day: date | None = None
        self.day_start_equity: Decimal | None = None
        self.peak_equity: Decimal | None = None
        self.orders_today = 0
        self.lock_reason: str | None = None
        self.lock_kind: str | None = None        # daily | drawdown | kill | margin | manual
        self.opened_today: dict[str, date] = {}
        self.day_trades: deque[tuple[date, str]] = deque()
        self.last_drawdown = ZERO
        self.last_daily_pnl_pct = ZERO
        self.recent_orders: deque[tuple[datetime, str]] = deque()   # für die Wiederholungsbremse

    # ------------------------------------------------------------------ Status
    @property
    def locked(self) -> bool:
        return self.lock_reason is not None

    def lock(self, kind: str, reason: str) -> None:
        self.lock_kind = kind
        self.lock_reason = reason

    def adjust_for_cash_flow(self, amount: Decimal) -> None:
        """Ein-/Auszahlungen sind kein Gewinn/Verlust: Bezugsgrößen mitverschieben."""
        if self.day_start_equity is not None:
            self.day_start_equity += amount
        if self.peak_equity is not None:
            self.peak_equity += amount

    def reset_lock(self) -> None:
        self.lock_kind = None
        self.lock_reason = None
        self.peak_equity = None

    def status(self) -> dict:
        return {
            "locked": self.locked,
            "lock_reason": self.lock_reason,
            "day": self.day.isoformat() if self.day else None,
            "day_start_equity": self.day_start_equity,
            "peak_equity": self.peak_equity,
            "drawdown": self.last_drawdown,
            "daily_pnl_pct": self.last_daily_pnl_pct,
            "orders_today": self.orders_today,
            "day_trades_5d": len(self.day_trades),
        }

    # ------------------------------------------------------------------ Überwachung
    def update(self, snap: AccountSnapshot, now: datetime) -> list[Event]:
        """Tageswechsel, Tagesverlust und Drawdown prüfen. Liefert neue Ereignisse."""
        events: list[Event] = []
        today = self.calendar.session_date(now)
        if self.day != today:
            self.day = today
            self.day_start_equity = snap.equity
            self.orders_today = 0
            if self.lock_kind == "daily":
                events.append(Event(now, "info", "risk", "Neuer Handelstag – Tagesverlust-Sperre aufgehoben"))
                self.lock_kind = None
                self.lock_reason = None
            while self.day_trades and (today - self.day_trades[0][0]).days > 7:
                self.day_trades.popleft()
        if self.peak_equity is None or snap.equity > self.peak_equity:
            self.peak_equity = snap.equity

        if self.peak_equity and self.peak_equity > 0:
            self.last_drawdown = (self.peak_equity - snap.equity) / self.peak_equity
        if self.day_start_equity and self.day_start_equity > 0:
            self.last_daily_pnl_pct = (snap.equity - self.day_start_equity) / self.day_start_equity

        if self.lock_kind not in ("kill", "drawdown", "margin"):
            if -self.last_daily_pnl_pct >= D(str(self.cfg.max_daily_loss_pct)):
                reason = (f"Tagesverlust {fmt_pct(-self.last_daily_pnl_pct)} erreicht die Grenze "
                          f"{fmt_pct(D(str(self.cfg.max_daily_loss_pct)))} – keine neuen Risiken bis morgen")
                if self.lock_kind != "daily":
                    events.append(Event(now, "warn", "risk", reason))
                self.lock("daily", reason)
            if self.last_drawdown >= D(str(self.cfg.max_drawdown_pct)):
                reason = (f"Drawdown {fmt_pct(self.last_drawdown)} erreicht die Grenze "
                          f"{fmt_pct(D(str(self.cfg.max_drawdown_pct)))} – Sperre bis manueller Freigabe")
                events.append(Event(now, "warn", "risk", reason))
                self.lock("drawdown", reason)
        return events

    def on_fill(self, symbol: str, pos_before: Decimal, pos_after: Decimal, now: datetime) -> None:
        today = self.calendar.session_date(now)
        if pos_before == 0 and pos_after != 0:
            self.opened_today[symbol] = today
        elif pos_after == 0 or sign(pos_after) != sign(pos_before):
            if self.opened_today.get(symbol) == today:
                self.day_trades.append((today, symbol))
            if pos_after != 0:
                self.opened_today[symbol] = today
            else:
                self.opened_today.pop(symbol, None)

    def _day_trades_last_5(self, today: date) -> int:
        trading_days: list[date] = []
        day = today
        while len(trading_days) < 5:
            if self.calendar.is_trading_day(day):
                trading_days.append(day)
            day = date.fromordinal(day.toordinal() - 1)
        oldest = trading_days[-1]
        return sum(1 for d, _ in self.day_trades if d >= oldest)

    def reserved_cash(self, open_orders: list[Order], prices: dict[str, Decimal], default_price=None) -> Decimal:
        """Für offene Kaufaufträge reserviertes Cash inkl. Kauf- und Verkaufsgebühr."""
        total = ZERO
        for o in open_orders:
            if o.side is not Side.BUY or o.status.is_final:
                continue
            px = o.limit_price or prices.get(o.symbol) or default_price
            if px is None:
                continue
            value = o.remaining * px
            total += value + self.fees.fee(value) * (2 if self.sell_fee_reserve else 1)
        return total

    # ------------------------------------------------------------------ Prüfung
    def check(self, order: Order, ref_price: Decimal, snap: AccountSnapshot,
              open_orders: list[Order], now: datetime, price_ts: datetime | None = None,
              count_order: bool = True, prices: dict[str, Decimal] | None = None) -> RiskDecision:
        if order.qty <= 0:
            return RiskDecision(False, "Menge muss größer als 0 sein")
        if ref_price is None or ref_price <= 0:
            return RiskDecision(False, f"Kein gültiger Kurs für {order.symbol}")
        pos_before = snap.positions[order.symbol].qty if order.symbol in snap.positions else ZERO
        pending = sum((o.signed_remaining for o in open_orders
                       if o.symbol == order.symbol and not o.status.is_final), ZERO)
        delta = order.qty * order.side.sign
        base = pos_before + pending
        reducing = is_risk_reducing(base, delta)

        if not self.allow_fractional and order.qty != order.qty.to_integral_value():
            return RiskDecision(False, "Bruchstücke sind für dieses Konto nicht erlaubt")

        if self.enforce_hours and order.symbol not in self.always_open_symbols and not self.calendar.is_open(now):
            return RiskDecision(False, f"Markt {self.calendar.name} ist geschlossen")

        if price_ts is not None and self.cfg.max_data_age_seconds > 0:
            age = (now - price_ts).total_seconds()
            if age > self.cfg.max_data_age_seconds and not reducing:
                return RiskDecision(False, f"Kurs ist {int(age)} s alt (Grenze {self.cfg.max_data_age_seconds} s)")

        if order.limit_price is not None and order.limit_price > 0:
            deviation = order.limit_price / ref_price - 1
            if (order.side is Side.BUY and deviation > PRICE_BAND) or \
                    (order.side is Side.SELL and deviation < -PRICE_BAND):
                return RiskDecision(False, f"Limit {order.limit_price} weicht {fmt_pct(deviation, True, 0)} vom aktuellen "
                                           f"Kurs ab – Tippfehler? (Preisband ±{fmt_pct(PRICE_BAND, digits=0)})")

        recent = self._recent_count(order.symbol, now)
        if reducing:
            if count_order:
                self.orders_today += 1
                self.recent_orders.append((now, order.symbol))
            return RiskDecision(True, "risikoreduzierend")
        if recent >= REPEAT_LIMIT:
            return RiskDecision(False, f"Wiederholungsbremse: schon {recent} Aufträge für {order.symbol} in der letzten "
                                       "Stunde – möglicher Fehler, keine weiteren Käufe für diesen Wert. Verkaufen bleibt "
                                       "erlaubt.")

        if self.locked:
            return RiskDecision(False, f"Gesperrt: {self.lock_reason}")

        after = base + delta
        if after < 0 and not self.allow_short:
            return RiskDecision(False, "Leerverkäufe (Short) sind deaktiviert")

        notional = order.qty * ref_price
        if notional < self.min_order_value:
            return RiskDecision(False, f"Orderwert {fmt_money(notional, snap.currency)} unter Mindestwert "
                                       f"{fmt_money(self.min_order_value, snap.currency)}")
        if self.cfg.max_order_value > 0 and notional > D(str(self.cfg.max_order_value)):
            return RiskDecision(False, f"Orderwert {fmt_money(notional, snap.currency)} über Grenze "
                                       f"{fmt_money(D(str(self.cfg.max_order_value)), snap.currency)}")

        equity = snap.equity
        if equity <= 0:
            return RiskDecision(False, "Depotwert ist nicht positiv – keine neuen Positionen")

        position_limit = equity * D(str(self.cfg.max_position_pct))
        if abs(after) * ref_price > position_limit * D("1.0001"):
            return RiskDecision(False, f"Position {order.symbol} wäre {fmt_money(abs(after) * ref_price, snap.currency)} "
                                       f"> Grenze {fmt_money(position_limit, snap.currency)}")

        # Brutto-Exposure inkl. offener Aufträge: je Symbol projizierte Position × eigener Kurs
        prices = dict(prices or {})
        projected: dict[str, Decimal] = {s: p.qty for s, p in snap.positions.items()}
        for s, p in snap.positions.items():
            if s not in prices:
                prices[s] = p.last_price or p.avg_price
        for o in open_orders:
            if not o.status.is_final:
                projected[o.symbol] = projected.get(o.symbol, ZERO) + o.signed_remaining
                prices.setdefault(o.symbol, o.limit_price or o.stop_price or ref_price)
        gross_after = abs(after) * ref_price + sum(
            (abs(q) * prices.get(s, ref_price) for s, q in projected.items() if s != order.symbol), ZERO)
        leverage_limit = equity * self.max_leverage
        # reines Long-Cash-Konto: die Cash-Prüfung unten genügt (Rundung von Spread/Gebühren egal)
        cash_only_long = self.max_leverage <= 1 and after >= 0 and all(
            q >= 0 for s, q in projected.items() if s != order.symbol)
        if not cash_only_long and gross_after > leverage_limit * D("1.0001"):
            return RiskDecision(False, f"Hebel wäre {gross_after / equity:.2f}x > erlaubt "
                                       f"{self.max_leverage:.2f}x")
        if self.capital_limit is not None:
            managed = self.managed_symbols | {order.symbol}
            used = abs(after) * ref_price + sum((abs(q) * prices.get(s, ref_price) for s, q in projected.items()
                                                 if s != order.symbol and s in managed), ZERO)
            cap = self.capital_limit * self.max_leverage
            if used > cap * D("1.0001"):
                return RiskDecision(False, f"Budget-Deckel: TRAID würde {fmt_money(used, snap.currency)} einsetzen, "
                                           f"erlaubt sind {fmt_money(cap, snap.currency)}")

        if self.max_leverage <= 1 and order.side is Side.BUY:
            fee = self.fees.fee(notional)
            reserve = self.fees.fee(notional) if self.sell_fee_reserve else ZERO
            available = snap.cash - self.reserved_cash(open_orders, prices, ref_price)
            if notional + fee + reserve > available:
                return RiskDecision(False, f"Nicht genug Cash: benötigt {fmt_money(notional + fee + reserve, snap.currency)}"
                                           f" (inkl. Gebühren/Reserve), verfügbar {fmt_money(available, snap.currency)}")

        if self.orders_today >= self.cfg.max_orders_per_day:
            return RiskDecision(False, f"Max. {self.cfg.max_orders_per_day} Orders pro Tag erreicht")

        if self.cfg.pdt_protection and equity < D("25000"):
            today = self.calendar.session_date(now)
            if self._day_trades_last_5(today) >= 3:
                return RiskDecision(False, "PDT-Schutz: 3 Daytrades in 5 Tagen bei < 25.000 USD erreicht")

        if count_order:
            self.orders_today += 1
            self.recent_orders.append((now, order.symbol))
        return RiskDecision(True)

    def _recent_count(self, symbol: str, now: datetime) -> int:
        while self.recent_orders and (now - self.recent_orders[0][0]).total_seconds() > REPEAT_WINDOW:
            self.recent_orders.popleft()
        return sum(1 for _, s in self.recent_orders if s == symbol)


def open_order_list(orders) -> list[Order]:
    return [o for o in orders if o.status in (OrderStatus.NEW, OrderStatus.OPEN, OrderStatus.PARTIALLY_FILLED)]
