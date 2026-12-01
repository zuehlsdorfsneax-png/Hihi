"""Konto mit Kassenbuch: Long, Short und Hebel (Margin).

Konventionen
------------
* ``qty > 0`` = Long, ``qty < 0`` = Short.
* Ein Leerverkauf schreibt den Verkaufserlös dem Cash gut, die Position ist
  eine Verbindlichkeit (negativer Marktwert). Eigenkapital bleibt gleich.
* Ein gehebelter Kauf macht das Cash negativ (Kredit). Sollzinsen und
  Leihgebühren werden täglich über :meth:`charge` gebucht.
* Depotwert (Equity) = Cash + Summe(qty × Kurs).
"""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from decimal import Decimal

from .models import AccountSnapshot, Fill, Position, utcnow
from .money import AVG_STEP, ZERO, D, cents, sign


class Account:
    def __init__(self, starting_cash, currency: str = "EUR"):
        starting_cash = cents(starting_cash)
        if starting_cash < 0:
            raise ValueError("Startkapital darf nicht negativ sein")
        self.currency = currency
        self.cash: Decimal = starting_cash
        self.deposits: Decimal = starting_cash
        self.positions: dict[str, Position] = {}
        self.realized_pnl: Decimal = ZERO
        self.fees_paid: Decimal = ZERO
        self.financing_paid: Decimal = ZERO
        self.dividends: Decimal = ZERO
        self.last_ts: datetime | None = None

    # ------------------------------------------------------------------ Buchungen
    def apply_fill(self, fill: Fill) -> Decimal:
        """Bucht eine Ausführung. Gibt den realisierten G/V dieser Ausführung zurück."""
        if fill.qty <= 0:
            raise ValueError("Ausführungsmenge muss positiv sein")
        if fill.price <= 0:
            raise ValueError("Ausführungspreis muss positiv sein")
        delta = fill.signed_qty
        self.cash -= cents(delta * fill.price)
        self.cash -= fill.fee
        self.fees_paid += fill.fee

        pos = self.positions.get(fill.symbol) or Position(fill.symbol)
        realized = ZERO
        old_qty = pos.qty
        new_qty = old_qty + delta
        if old_qty == 0 or sign(old_qty) == sign(delta):
            # Position eröffnen oder ausbauen: gewichteter Einstand
            total_cost = pos.avg_price * abs(old_qty) + fill.price * abs(delta)
            pos.avg_price = (total_cost / abs(new_qty)).quantize(AVG_STEP)
            if old_qty == 0:
                pos.opened_at = fill.ts
        else:
            # Position reduzieren, schließen oder drehen
            closed = min(abs(old_qty), abs(delta))
            realized = cents((fill.price - pos.avg_price) * closed * sign(old_qty))
            if sign(new_qty) == sign(old_qty):
                pass  # Teilschließung: Einstand bleibt
            elif new_qty == 0:
                pos.avg_price = ZERO
                pos.opened_at = None
            else:
                # Drehung Long <-> Short: Rest eröffnet zum Ausführungspreis
                pos.avg_price = fill.price
                pos.opened_at = fill.ts
        pos.qty = new_qty
        pos.realized_pnl += realized
        pos.last_price = fill.price
        self.realized_pnl += realized
        self.positions[fill.symbol] = pos
        self.last_ts = fill.ts
        if pos.qty == 0:
            # flache Positionen behalten wir für den realisierten G/V-Verlauf
            pos.avg_price = ZERO
        return realized

    def charge(self, amount, kind: str = "interest") -> None:
        """Belastet Zinsen/Leihgebühren (positiver Betrag = Kosten)."""
        amount = cents(amount)
        if amount == 0:
            return
        self.cash -= amount
        if kind in ("interest", "borrow"):
            self.financing_paid += amount
        elif kind == "fee":
            self.fees_paid += amount

    def deposit(self, amount) -> None:
        amount = cents(amount)
        self.cash += amount
        self.deposits += amount

    def apply_split(self, symbol: str, ratio) -> None:
        """Aktiensplit: 2:1 -> ratio=2. Wert bleibt gleich (Fahrplan Testfall E)."""
        ratio = D(ratio)
        if ratio <= 0:
            raise ValueError("Split-Verhältnis muss positiv sein")
        pos = self.positions.get(symbol)
        if not pos or pos.qty == 0:
            return
        pos.qty = pos.qty * ratio
        pos.avg_price = (pos.avg_price / ratio).quantize(AVG_STEP)
        if pos.last_price is not None:
            pos.last_price = pos.last_price / ratio

    def credit_dividend(self, amount) -> None:
        """Bereits berechnete Dividende buchen (Wiederherstellung aus dem Kassenbuch)."""
        amount = cents(amount)
        self.cash += amount
        self.dividends += amount

    def apply_dividend(self, symbol: str, per_share) -> Decimal:
        """Dividende: Long bekommt sie gutgeschrieben, Short muss sie zahlen."""
        pos = self.positions.get(symbol)
        if not pos or pos.qty == 0:
            return ZERO
        amount = cents(pos.qty * D(per_share))
        self.cash += amount
        self.dividends += amount
        return amount

    # ------------------------------------------------------------------ Bewertung
    def mark(self, symbol: str, last_price, ts: datetime | None = None) -> None:
        pos = self.positions.get(symbol)
        if pos is not None:
            pos.last_price = D(last_price)
        if ts is not None:
            self.last_ts = ts

    def position_qty(self, symbol: str) -> Decimal:
        pos = self.positions.get(symbol)
        return pos.qty if pos else ZERO

    @property
    def long_value(self) -> Decimal:
        return sum((p.market_value for p in self.positions.values() if p.qty > 0), ZERO)

    @property
    def short_value(self) -> Decimal:
        return sum((-p.market_value for p in self.positions.values() if p.qty < 0), ZERO)

    @property
    def market_value(self) -> Decimal:
        return sum((p.market_value for p in self.positions.values()), ZERO)

    @property
    def equity(self) -> Decimal:
        return self.cash + self.market_value

    @property
    def gross_exposure(self) -> Decimal:
        return self.long_value + self.short_value

    @property
    def unrealized_pnl(self) -> Decimal:
        return sum((p.unrealized_pnl for p in self.positions.values()), ZERO)

    def buying_power(self, max_leverage) -> Decimal:
        bp = self.equity * D(max_leverage) - self.gross_exposure
        if D(max_leverage) <= 1:
            bp = min(bp, self.cash)
        return cents(max(bp, ZERO))

    def snapshot(self, max_leverage=1, ts: datetime | None = None, source: str = "simulator") -> AccountSnapshot:
        return AccountSnapshot(
            ts=ts or self.last_ts or utcnow(),
            currency=self.currency,
            cash=cents(self.cash),
            equity=cents(self.equity),
            long_value=cents(self.long_value),
            short_value=cents(self.short_value),
            realized_pnl=cents(self.realized_pnl),
            unrealized_pnl=cents(self.unrealized_pnl),
            fees_paid=cents(self.fees_paid),
            financing_paid=cents(self.financing_paid),
            deposits=cents(self.deposits),
            buying_power=self.buying_power(max_leverage),
            positions={s: replace(p) for s, p in self.positions.items() if p.qty != 0},
            source=source,
        )
