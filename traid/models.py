"""Gemeinsame Datentypen für Kurse, Aufträge, Ausführungen und Konten."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum

from .money import ZERO


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Mode(str, Enum):
    BACKTEST = "backtest"          # historische Wiedergabe, lokaler Simulator
    PAPER = "paper"                # echte Live-Kurse, lokaler Simulator (kein Broker nötig)
    BROKER_PAPER = "broker_paper"  # Paper-/Demokonto des Brokers (Alpaca Paper, IBKR Paper)
    LIVE = "live"                  # ECHTES GELD über Broker-API

    @property
    def label(self) -> str:
        return {
            Mode.BACKTEST: "Backtest",
            Mode.PAPER: "Simulation (Live-Kurse)",
            Mode.BROKER_PAPER: "Broker-Papierkonto",
            Mode.LIVE: "ECHTGELD",
        }[self]

    @property
    def uses_real_money(self) -> bool:
        return self is Mode.LIVE


class Side(str, Enum):
    BUY = "buy"
    SELL = "sell"

    @property
    def sign(self) -> int:
        return 1 if self is Side.BUY else -1


class OrderType(str, Enum):
    MARKET = "market"
    LIMIT = "limit"
    STOP = "stop"
    STOP_LIMIT = "stop_limit"


class TimeInForce(str, Enum):
    DAY = "day"
    GTC = "gtc"


class OrderStatus(str, Enum):
    NEW = "new"
    OPEN = "open"
    PARTIALLY_FILLED = "partially_filled"
    FILLED = "filled"
    CANCELED = "canceled"
    REJECTED = "rejected"
    EXPIRED = "expired"

    @property
    def is_final(self) -> bool:
        return self in (OrderStatus.FILLED, OrderStatus.CANCELED,
                        OrderStatus.REJECTED, OrderStatus.EXPIRED)


@dataclass(frozen=True)
class Bar:
    """Ein Kursbalken. ts = Beginn des Balkens (UTC)."""
    symbol: str
    ts: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal | None = None
    final: bool = True

    def validate(self) -> None:
        for name in ("open", "high", "low", "close"):
            value = getattr(self, name)
            if not value.is_finite() or value <= 0:
                raise ValueError(f"{self.symbol} {self.ts}: {name}={value} ist kein gültiger Preis")
        if not (self.low <= self.open <= self.high and self.low <= self.close <= self.high):
            raise ValueError(f"{self.symbol} {self.ts}: Low/High passen nicht zu Open/Close")
        if self.ts.tzinfo is None:
            raise ValueError("Zeitstempel ohne Zeitzone")


@dataclass(frozen=True)
class Quote:
    symbol: str
    ts: datetime
    last: Decimal
    bid: Decimal | None = None
    ask: Decimal | None = None


@dataclass
class Order:
    id: str
    symbol: str
    side: Side
    qty: Decimal
    type: OrderType = OrderType.MARKET
    limit_price: Decimal | None = None
    stop_price: Decimal | None = None
    tif: TimeInForce = TimeInForce.DAY
    created_at: datetime = field(default_factory=utcnow)
    status: OrderStatus = OrderStatus.NEW
    filled_qty: Decimal = ZERO
    avg_fill_price: Decimal | None = None
    broker_order_id: str | None = None
    tag: str = ""
    reason: str = ""
    stop_triggered: bool = False
    updated_at: datetime | None = None
    ref_price: Decimal | None = None      # Kurs zum Entscheidungszeitpunkt (für Slippage-Auswertung)
    margin: bool = False                  # Short-Seite (eröffnen/aufstocken/eindecken) – Kraken: über Margin

    @property
    def remaining(self) -> Decimal:
        return self.qty - self.filled_qty

    @property
    def signed_remaining(self) -> Decimal:
        return self.remaining * self.side.sign

    def describe(self) -> str:
        what = {OrderType.MARKET: "Market", OrderType.LIMIT: f"Limit {self.limit_price}",
                OrderType.STOP: f"Stop {self.stop_price}",
                OrderType.STOP_LIMIT: f"Stop {self.stop_price} / Limit {self.limit_price}"}[self.type]
        side = "Kauf" if self.side is Side.BUY else "Verkauf"
        return f"{side} {self.qty} {self.symbol} ({what})"


@dataclass(frozen=True)
class Fill:
    fill_id: str
    order_id: str
    symbol: str
    side: Side
    qty: Decimal
    price: Decimal
    fee: Decimal
    ts: datetime
    tag: str = ""

    @property
    def signed_qty(self) -> Decimal:
        return self.qty * self.side.sign

    @property
    def notional(self) -> Decimal:
        return self.qty * self.price


@dataclass
class Position:
    symbol: str
    qty: Decimal = ZERO            # >0 Long, <0 Short
    avg_price: Decimal = ZERO
    last_price: Decimal | None = None
    realized_pnl: Decimal = ZERO
    opened_at: datetime | None = None

    @property
    def direction(self) -> str:
        if self.qty > 0:
            return "Long"
        if self.qty < 0:
            return "Short"
        return "Flat"

    @property
    def market_value(self) -> Decimal:
        price = self.last_price if self.last_price is not None else self.avg_price
        return self.qty * price

    @property
    def unrealized_pnl(self) -> Decimal:
        if self.last_price is None or self.qty == 0:
            return ZERO
        return (self.last_price - self.avg_price) * self.qty


@dataclass
class AccountSnapshot:
    ts: datetime
    currency: str
    cash: Decimal
    equity: Decimal
    long_value: Decimal
    short_value: Decimal          # positiver Betrag der Short-Positionen
    realized_pnl: Decimal
    unrealized_pnl: Decimal
    fees_paid: Decimal
    financing_paid: Decimal
    deposits: Decimal
    buying_power: Decimal
    positions: dict[str, Position] = field(default_factory=dict)
    source: str = "simulator"

    @property
    def gross_exposure(self) -> Decimal:
        return self.long_value + self.short_value

    @property
    def leverage(self) -> Decimal:
        if self.equity <= 0:
            return Decimal("Infinity") if self.gross_exposure > 0 else ZERO
        return self.gross_exposure / self.equity

    @property
    def net_pnl(self) -> Decimal:
        return self.equity - self.deposits

    @property
    def net_pnl_pct(self) -> Decimal:
        if self.deposits <= 0:
            return ZERO
        return self.net_pnl / self.deposits


@dataclass(frozen=True)
class CorporateAction:
    """Dividende (value = Betrag je Anteil) oder Split (value = Verhältnis, 2:1 -> 2)."""
    symbol: str
    ts: datetime
    kind: str          # dividend | split
    value: Decimal


@dataclass
class Event:
    ts: datetime
    level: str          # info | warn | error | trade
    category: str       # system | data | order | fill | risk | strategy
    message: str
    data: dict = field(default_factory=dict)
