"""Lokaler Simulator (Papierhandel) – brokerunabhängig.

Unterstützt Market-, Limit-, Stop- und Stop-Limit-Aufträge, Long und Short,
Hebel über ein Margin-Konto, Spread/Slippage, Gebührenprofile, Sollzinsen,
Leihgebühren und Zwangsliquidation bei Unterschreiten der Mindestmarge.

Ausführungsregeln (keine Zukunftsdaten):
* Backtest: Ein Auftrag wird frühestens mit dem NÄCHSTEN Balken ausgeführt
  (Eröffnungskurs), nie zum Schlusskurs des Signalbalkens.
* Live-Simulation: Ausführung zum aktuellen Kurs (Brief/Geld bzw. letzter
  Kurs ± halber Spread) plus Slippage.
"""
from __future__ import annotations

import itertools
from datetime import date, datetime
from decimal import Decimal

from ..fees import ExecutionModel, FeeProfile, FinancingModel
from ..market_calendar import MarketCalendar
from ..models import AccountSnapshot, Bar, Event, Fill, Order, OrderStatus, OrderType, Side, TimeInForce
from ..money import ZERO, D, cents, fmt_money, price, round_qty, sign
from ..portfolio import Account
from .base import Broker


class SimBroker(Broker):
    name = "simulator"
    is_live_money = False
    needs_prices = True

    def __init__(self, starting_cash, currency: str = "EUR", fee_profile: FeeProfile | None = None,
                 execution: ExecutionModel | None = None, financing: FinancingModel | None = None,
                 max_leverage=1, allow_short: bool = False, allow_fractional: bool = True,
                 calendar: MarketCalendar | None = None):
        from ..fees import FEE_PROFILES
        self.acct = Account(starting_cash, currency)
        self.fees = fee_profile or FEE_PROFILES["zero"]
        self.execution = execution or ExecutionModel()
        self.financing = financing or FinancingModel()
        self.max_leverage = D(str(max_leverage))
        self.allow_short = allow_short
        self.allow_fractional = allow_fractional
        self.calendar = calendar
        self._orders: dict[str, Order] = {}
        self._new_fills: list[Fill] = []
        self._updates: list[Order] = []
        self._fill_seq = itertools.count(1)
        self._last_finance_day: date | None = None
        self.events: list[Event] = []
        self.realized_by_fill: dict[str, Decimal] = {}
        self.last_prices: dict[str, tuple[Decimal, datetime]] = {}
        self._first_session: dict[str, date] = {}

    # ------------------------------------------------------------------ Broker-API
    def account(self) -> AccountSnapshot:
        return self.acct.snapshot(self.max_leverage, source="simulator")

    def submit_order(self, order: Order) -> Order:
        problem = self._validate(order)
        if problem:
            order.status = OrderStatus.REJECTED
            order.reason = problem
        else:
            order.status = OrderStatus.OPEN
        order.updated_at = order.created_at
        self._orders[order.id] = order
        self._updates.append(order)
        return order

    def cancel_order(self, order_id: str) -> None:
        order = self._orders.get(order_id)
        if order and not order.status.is_final:
            order.status = OrderStatus.CANCELED
            order.reason = order.reason or "storniert"
            self._updates.append(order)

    def open_orders(self) -> list[Order]:
        return [o for o in self._orders.values() if not o.status.is_final]

    def poll_fills(self) -> list[Fill]:
        fills, self._new_fills = self._new_fills, []
        return fills

    def poll_order_updates(self) -> list[Order]:
        updates, self._updates = self._updates, []
        seen: dict[str, Order] = {}
        for o in updates:
            seen[o.id] = o
        return list(seen.values())

    def close_all_positions(self, ts: datetime | None = None, reason: str = "Alles schließen") -> list[Fill]:
        """Schließt alle Positionen sofort zum letzten bekannten Kurs."""
        fills = []
        for order in self.open_orders():
            self.cancel_order(order.id)
        for symbol, pos in list(self.acct.positions.items()):
            if pos.qty == 0:
                continue
            last = self.last_prices.get(symbol)
            ref = last[0] if last else pos.last_price or pos.avg_price
            when = ts or (last[1] if last else None) or self.acct.last_ts
            side = Side.SELL if pos.qty > 0 else Side.BUY
            order = Order(id=f"flat-{symbol}-{next(self._fill_seq)}", symbol=symbol, side=side,
                          qty=abs(pos.qty), created_at=when, tag="liquidation", reason=reason)
            order.status = OrderStatus.OPEN
            self._orders[order.id] = order
            fill = self._fill(order, self.execution.exec_price(side is Side.BUY, ref), when, force=True)
            if fill:
                fills.append(fill)
        return fills

    # ------------------------------------------------------------------ Validierung
    def _validate(self, order: Order) -> str:
        if order.qty <= 0:
            return "Menge muss größer als 0 sein"
        if not self.allow_fractional and order.qty != order.qty.to_integral_value():
            return "Bruchstücke nicht erlaubt"
        if order.type in (OrderType.LIMIT, OrderType.STOP_LIMIT) and (order.limit_price is None or order.limit_price <= 0):
            return "Limit-Preis fehlt"
        if order.type in (OrderType.STOP, OrderType.STOP_LIMIT) and (order.stop_price is None or order.stop_price <= 0):
            return "Stop-Preis fehlt"
        pos = self.acct.position_qty(order.symbol)
        pending = sum((o.signed_remaining for o in self.open_orders() if o.symbol == order.symbol), ZERO)
        if pos + pending + order.qty * order.side.sign < 0 and not self.allow_short:
            return "Leerverkauf nicht erlaubt (Konto ohne Short-Freigabe)"
        return ""

    def _margin_ok(self, order: Order, fill_price: Decimal, fee: Decimal) -> str:
        """Prüfung zum Ausführungszeitpunkt (Kurs kann sich seit Auftrag bewegt haben)."""
        pos_before = self.acct.position_qty(order.symbol)
        delta = order.remaining * order.side.sign
        pos_after = pos_before + delta
        increasing = abs(pos_after) > abs(pos_before) or sign(pos_after) != sign(pos_before) and pos_after != 0
        if not increasing:
            return ""
        if pos_after < 0 and not self.allow_short:
            return "Leerverkauf nicht erlaubt"
        cash_after = self.acct.cash - delta * fill_price - fee
        if self.max_leverage <= 1 and cash_after < 0:
            return f"Nicht genug Cash bei Ausführung (fehlen {fmt_money(-cash_after, self.acct.currency)})"
        cur = self.acct.positions.get(order.symbol)
        cur_mv = cur.market_value if cur else ZERO
        gross_after = self.acct.gross_exposure - abs(cur_mv) + abs(pos_after) * fill_price
        equity_after = cash_after + (self.acct.market_value - cur_mv) + pos_after * fill_price
        if equity_after <= 0:
            return "Eigenkapital wäre nach Ausführung nicht positiv"
        if gross_after > equity_after * self.max_leverage * D("1.0001"):
            return (f"Kaufkraft überschritten bei Ausführung (Hebel {gross_after / max(equity_after, D('0.01')):.2f}x"
                    f" > {self.max_leverage}x)")
        return ""

    # ------------------------------------------------------------------ Ausführung
    def _fit_qty(self, order: Order, fill_price: Decimal) -> Decimal:
        """Größte Menge <= Restmenge, die zum Ausführungskurs noch Cash/Marge-konform ist."""
        full = order.remaining
        lo, hi = ZERO, full
        original = order.qty, order.filled_qty
        try:
            for _ in range(30):
                mid = round_qty((lo + hi) / 2, self.allow_fractional, self.qty_step)
                if mid <= lo:
                    break
                order.qty, order.filled_qty = original[1] + mid, original[1]
                if self._margin_ok(order, fill_price, self.fees.fee(mid * fill_price)):
                    hi = mid
                else:
                    lo = mid
            step = round_qty(hi, self.allow_fractional, self.qty_step)
            order.qty, order.filled_qty = original[1] + step, original[1]
            if step > 0 and not self._margin_ok(order, fill_price, self.fees.fee(step * fill_price)):
                return step
            return lo
        finally:
            order.qty, order.filled_qty = original

    def _fill(self, order: Order, fill_price: Decimal, ts: datetime, force: bool = False) -> Fill | None:
        qty = order.remaining
        fee = self.fees.fee(qty * fill_price)
        if not force:
            problem = self._margin_ok(order, fill_price, fee)
            if problem:
                # Kurslücke: Menge auf das noch Bezahlbare reduzieren statt ganz abzulehnen
                fitted = self._fit_qty(order, fill_price)
                if fitted <= 0 or fitted * fill_price < self.min_notional:
                    order.status = OrderStatus.REJECTED
                    order.reason = problem
                    order.updated_at = ts
                    self._updates.append(order)
                    self.events.append(Event(ts, "warn", "order", f"{order.describe()} abgelehnt: {problem}"))
                    return None
                self.events.append(Event(ts, "info", "order",
                                         f"{order.describe()}: Menge wegen Kursbewegung auf {fitted} reduziert"))
                order.reason = f"Menge reduziert ({problem})"
                order.qty = order.filled_qty + fitted
                qty = fitted
                fee = self.fees.fee(qty * fill_price)
        fill = Fill(fill_id=f"{order.id}-f{next(self._fill_seq)}", order_id=order.id, symbol=order.symbol,
                    side=order.side, qty=qty, price=price(fill_price), fee=fee, ts=ts, tag=order.tag)
        realized = self.acct.apply_fill(fill)
        self.realized_by_fill[fill.fill_id] = realized
        order.filled_qty += qty
        order.avg_fill_price = fill.price
        order.status = OrderStatus.FILLED
        order.updated_at = ts
        self._updates.append(order)
        self._new_fills.append(fill)
        return fill

    def _expire_day_orders(self, symbol: str, ts: datetime) -> None:
        """Tagesorders verfallen nach Ende der ersten Sitzung, in der sie handelbar waren."""
        if not self.calendar:
            return
        today = self.calendar.session_date(ts)
        for order in self.open_orders():
            if order.symbol != symbol or order.tif is not TimeInForce.DAY:
                continue
            first = self._first_session.get(order.id)
            if first is not None and first < today:
                order.status = OrderStatus.EXPIRED
                order.reason = "Tagesgültigkeit abgelaufen"
                order.updated_at = ts
                self._updates.append(order)

    def _mark_session(self, order: Order, ts: datetime) -> None:
        if self.calendar and order.id not in self._first_session:
            self._first_session[order.id] = self.calendar.session_date(ts)

    def process_bar(self, bar: Bar) -> list[Fill]:
        """Backtest: offene Aufträge gegen diesen Balken prüfen, dann bewerten."""
        self._expire_day_orders(bar.symbol, bar.ts)
        fills = []
        for order in sorted(self.open_orders(), key=lambda o: o.created_at):
            # Nur Aufträge, die vor Beginn dieses Balkens entstanden sind (keine Zukunftsdaten)
            if order.symbol != bar.symbol or order.created_at > bar.ts:
                continue
            self._mark_session(order, bar.ts)
            fill_price = self._match_bar(order, bar)
            if fill_price is not None:
                fill = self._fill(order, fill_price, bar.ts)
                if fill:
                    fills.append(fill)
        self.mark(bar.symbol, bar.close, bar.ts)
        return fills

    def _match_bar(self, order: Order, bar: Bar) -> Decimal | None:
        is_buy = order.side is Side.BUY
        ex = self.execution
        if order.type is OrderType.MARKET:
            return ex.exec_price(is_buy, bar.open)
        if order.type in (OrderType.STOP, OrderType.STOP_LIMIT) and not order.stop_triggered:
            stop = order.stop_price
            if is_buy and bar.high >= stop or not is_buy and bar.low <= stop:
                order.stop_triggered = True
                trigger_ref = max(bar.open, stop) if is_buy else min(bar.open, stop)
                if order.type is OrderType.STOP:
                    return ex.exec_price(is_buy, trigger_ref)
                # Stop-Limit: im Auslösebalken nur bei Eröffnungslücke innerhalb des Limits,
                # sonst ab dem nächsten Balken als normales Limit (konservativ).
                limit = order.limit_price
                if is_buy and stop <= bar.open <= limit:
                    return min(ex.exec_price(True, bar.open), limit)
                if not is_buy and limit <= bar.open <= stop:
                    return max(ex.exec_price(False, bar.open), limit)
                return None
            return None
        # Limit (oder ausgelöstes Stop-Limit)
        limit = order.limit_price
        if is_buy:
            if bar.open <= limit:
                return min(ex.exec_price(True, bar.open), limit)
            if bar.low <= limit:
                return limit
        else:
            if bar.open >= limit:
                return max(ex.exec_price(False, bar.open), limit)
            if bar.high >= limit:
                return limit
        return None

    def process_price(self, symbol: str, last, ts: datetime, bid=None, ask=None) -> list[Fill]:
        """Live-Simulation: offene Aufträge gegen den aktuellen Kurs prüfen."""
        last = D(last)
        self._expire_day_orders(symbol, ts)
        fills = []
        ex = self.execution
        for order in sorted(self.open_orders(), key=lambda o: o.created_at):
            if order.symbol != symbol:
                continue
            self._mark_session(order, ts)
            is_buy = order.side is Side.BUY
            fill_price = None
            if order.type is OrderType.MARKET:
                fill_price = ex.exec_price(is_buy, last, bid, ask)
            else:
                if order.type in (OrderType.STOP, OrderType.STOP_LIMIT) and not order.stop_triggered:
                    if is_buy and last >= order.stop_price or not is_buy and last <= order.stop_price:
                        order.stop_triggered = True
                        if order.type is OrderType.STOP:
                            fill_price = ex.exec_price(is_buy, last, bid, ask)
                if fill_price is None and order.type in (OrderType.LIMIT, OrderType.STOP_LIMIT) and \
                        (order.type is OrderType.LIMIT or order.stop_triggered):
                    exec_p = ex.exec_price(is_buy, last, bid, ask)
                    if is_buy and exec_p <= order.limit_price or not is_buy and exec_p >= order.limit_price:
                        fill_price = exec_p
            if fill_price is not None:
                fill = self._fill(order, fill_price, ts)
                if fill:
                    fills.append(fill)
        self.mark(symbol, last, ts)
        return fills

    # ------------------------------------------------------------------ Bewertung & Kosten
    def mark(self, symbol: str, last, ts: datetime) -> None:
        self.last_prices[symbol] = (D(last), ts)
        self.acct.mark(symbol, last, ts)

    def accrue_financing(self, day: date, ts: datetime) -> tuple[Decimal, Decimal]:
        """Bucht Sollzinsen (negatives Cash) und Leihgebühren (Short) je Kalendertag."""
        if self._last_finance_day is None:
            self._last_finance_day = day
            return ZERO, ZERO
        days = (day - self._last_finance_day).days
        if days <= 0:
            return ZERO, ZERO
        self._last_finance_day = day
        interest, borrow = self.financing.daily_cost(self.acct.cash, self.acct.short_value, days)
        if interest:
            self.acct.charge(interest, "interest")
        if borrow:
            self.acct.charge(borrow, "borrow")
        return interest, borrow

    def check_margin(self, ts: datetime) -> list[Fill]:
        """Zwangsliquidation, wenn Eigenkapital < Mindestmarge × Brutto-Exposure."""
        gross = self.acct.gross_exposure
        if gross <= 0:
            return []
        equity = self.acct.equity
        required = gross * self.financing.maintenance_margin
        if self.max_leverage <= 1 and not any(p.qty < 0 for p in self.acct.positions.values()):
            return []  # reines Cash-Konto ohne Kredit: keine Margin
        if equity >= required:
            return []
        msg = (f"MARGIN CALL: Eigenkapital {fmt_money(equity, self.acct.currency)} < Mindestmarge "
               f"{fmt_money(required, self.acct.currency)} – Zwangsliquidation aller Positionen")
        self.events.append(Event(ts, "error", "risk", msg))
        return self.close_all_positions(ts, reason="Margin Call")

    def prune(self, keep: int = 500) -> None:
        """Begrenzt den Arbeitsspeicher im Dauerbetrieb (die Datenbank behält alles)."""
        final = [oid for oid, o in self._orders.items() if o.status.is_final]
        for oid in final[:-keep] if len(final) > keep else []:
            del self._orders[oid]
            self._first_session.pop(oid, None)
        if len(self.realized_by_fill) > keep * 4:
            for fid in list(self.realized_by_fill)[:-keep * 2]:
                del self.realized_by_fill[fid]

    def pop_events(self) -> list[Event]:
        events, self.events = self.events, []
        return events

    def round_qty(self, qty) -> Decimal:
        return round_qty(qty, self.allow_fractional, self.qty_step)

    def cash_ledger_check(self) -> Decimal:
        """Hilfswert für Tests: Cash muss Startkapital + Summe aller Buchungen sein."""
        return cents(self.acct.cash)
