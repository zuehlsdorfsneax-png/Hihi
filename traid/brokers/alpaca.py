"""Alpaca Trading API v2 – Paper (Demo mit Live-Kursen) und Live (Echtgeld).

* Paper:  https://paper-api.alpaca.markets   (eigene Paper-Schlüssel)
* Live:   https://api.alpaca.markets         (Echtgeld-Schlüssel)

Unterstützt Long, Short (ganze Stücke, Konto mit Short-Freigabe), Margin
(Hebel laut Konto: 2x über Nacht, bis 4x intraday bei Pattern Day Trader),
Market/Limit/Stop/Stop-Limit, Tages- und GTC-Gültigkeit.

Sicherheit: Aufträge werden NIE automatisch wiederholt (POST ohne Retry);
jeder Auftrag trägt eine eindeutige ``client_order_id``, damit der Broker
Doppelaufträge erkennt.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from ..models import AccountSnapshot, Fill, Order, OrderStatus, OrderType, Position, Side, TimeInForce
from ..money import ZERO, D, cents, price
from ..net import HttpClient, HttpError
from .base import Broker, BrokerError

PAPER_URL = "https://paper-api.alpaca.markets"
LIVE_URL = "https://api.alpaca.markets"

STATUS_MAP = {
    "new": OrderStatus.OPEN, "accepted": OrderStatus.OPEN, "pending_new": OrderStatus.OPEN,
    "accepted_for_bidding": OrderStatus.OPEN, "held": OrderStatus.OPEN, "calculated": OrderStatus.OPEN,
    "pending_cancel": OrderStatus.OPEN, "pending_replace": OrderStatus.OPEN, "replaced": OrderStatus.CANCELED,
    "partially_filled": OrderStatus.PARTIALLY_FILLED, "filled": OrderStatus.FILLED, "done_for_day": OrderStatus.EXPIRED,
    "canceled": OrderStatus.CANCELED, "expired": OrderStatus.EXPIRED, "stopped": OrderStatus.OPEN,
    "rejected": OrderStatus.REJECTED, "suspended": OrderStatus.REJECTED,
}


def _parse_time(text: str | None) -> datetime | None:
    if not text:
        return None
    text = text.replace("Z", "+00:00")
    if "." in text:
        head, tail = text.split(".", 1)
        frac = "".join(ch for ch in tail if ch.isdigit())[:6]
        tz = tail[len("".join(ch for ch in tail if ch.isdigit())):]
        text = f"{head}.{frac}{tz}"
    return datetime.fromisoformat(text).astimezone(timezone.utc)


class AlpacaBroker(Broker):
    name = "alpaca"
    needs_prices = False
    qty_step = D("0.000001")          # Alpaca: Bruchstücke bis 9 Stellen, wir runden auf 6
    min_notional = D("1")             # Alpaca: Bruchstück-Orders ab 1 USD

    def __init__(self, key_id: str, secret: str, live: bool, http: HttpClient | None = None, clock=None):
        if not key_id or not secret:
            raise BrokerError("Alpaca: API-Key-ID und Secret fehlen (Einstellungen > API-Schlüssel)")
        self.live = live
        self.is_live_money = live
        self.base = LIVE_URL if live else PAPER_URL
        self.headers = {"APCA-API-KEY-ID": key_id, "APCA-API-SECRET-KEY": secret}
        self.http = http or HttpClient(timeout=15, retries=2)
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self._fills_after: datetime | None = None
        self._seen_fill_ids: set[str] = set()
        self._order_cache: dict[str, Order] = {}
        self._broker_to_client: dict[str, str] = {}
        self._start_equity = None
        self._account_info: dict = {}

    # ------------------------------------------------------------------ HTTP
    def _req(self, method: str, path: str, **kw):
        try:
            resp = self.http.request(method, self.base + path, headers=self.headers, **kw)
        except HttpError as exc:
            if exc.status in (401, 403):
                raise BrokerError(f"Alpaca: Zugang verweigert ({exc.status}) – Schlüssel/Modus prüfen") from exc
            raise BrokerError(f"Alpaca: {exc}") from exc
        return resp.json()

    # ------------------------------------------------------------------ Verbindung
    def connect(self) -> None:
        info = self._req("GET", "/v2/account")
        self._account_info = info or {}
        if info.get("trading_blocked") or info.get("account_blocked"):
            raise BrokerError("Alpaca: Konto ist für den Handel gesperrt")
        self._start_equity = D(info.get("equity", "0"))
        # nur Ausführungen ab jetzt abholen (alte Fills gehören nicht zu diesem Lauf)
        self._fills_after = self.clock() - timedelta(seconds=5)

    def is_paper_account(self) -> bool | None:
        num = str(self._account_info.get("account_number", ""))
        if num:
            return num.upper().startswith("PA")
        return not self.live

    def market_is_open(self, now: datetime) -> bool | None:
        try:
            return bool(self._req("GET", "/v2/clock").get("is_open"))
        except BrokerError:
            return None

    # ------------------------------------------------------------------ Konto
    def account(self) -> AccountSnapshot:
        info = self._req("GET", "/v2/account")
        self._account_info = info or {}
        positions = {}
        long_value = short_value = unreal = ZERO
        for p in self._req("GET", "/v2/positions") or []:
            qty = abs(D(p["qty"])) * (-1 if p.get("side") == "short" else 1)
            last = D(p.get("current_price") or p.get("avg_entry_price"))
            pos = Position(p["symbol"], qty, D(p["avg_entry_price"]), last)
            positions[p["symbol"]] = pos
            mv = D(p.get("market_value", qty * last))
            if qty > 0:
                long_value += abs(mv)
            else:
                short_value += abs(mv)
            unreal += D(p.get("unrealized_pl", "0"))
        equity = D(info.get("equity", "0"))
        start = self._start_equity if self._start_equity is not None else equity
        return AccountSnapshot(
            ts=self.clock(), currency=info.get("currency", "USD"), cash=cents(D(info.get("cash", "0"))),
            equity=cents(equity), long_value=cents(long_value), short_value=cents(short_value),
            realized_pnl=ZERO, unrealized_pnl=cents(unreal), fees_paid=ZERO, financing_paid=ZERO,
            deposits=cents(start), buying_power=cents(D(info.get("buying_power", "0"))), positions=positions,
            source="alpaca-live" if self.live else "alpaca-paper")

    # ------------------------------------------------------------------ Aufträge
    def submit_order(self, order: Order) -> Order:
        body = {
            "symbol": order.symbol,
            "qty": str(order.qty),
            "side": order.side.value,
            "type": order.type.value,
            "time_in_force": order.tif.value,
            "client_order_id": order.id,
        }
        if order.type in (OrderType.LIMIT, OrderType.STOP_LIMIT):
            body["limit_price"] = str(price(order.limit_price))
        if order.type in (OrderType.STOP, OrderType.STOP_LIMIT):
            body["stop_price"] = str(price(order.stop_price))
        if order.qty != order.qty.to_integral_value() and order.tif is not TimeInForce.DAY:
            body["time_in_force"] = "day"  # Bruchstücke nur als Tagesorder
        try:
            data = self._req("POST", "/v2/orders", json_body=body, retry=False)
        except BrokerError as exc:
            order.status = OrderStatus.REJECTED
            order.reason = str(exc)
            return order
        self._apply_remote(order, data)
        self._order_cache[order.id] = order
        return order

    def _apply_remote(self, order: Order, data: dict) -> None:
        order.broker_order_id = data.get("id", order.broker_order_id)
        if order.broker_order_id:
            self._broker_to_client[order.broker_order_id] = order.id
        order.status = STATUS_MAP.get(data.get("status", ""), OrderStatus.OPEN)
        order.filled_qty = D(data.get("filled_qty") or "0")
        if data.get("filled_avg_price"):
            order.avg_fill_price = D(data["filled_avg_price"])
        order.updated_at = _parse_time(data.get("updated_at")) or self.clock()

    def cancel_order(self, order_id: str) -> None:
        order = self._order_cache.get(order_id)
        broker_id = order.broker_order_id if order else None
        if not broker_id:
            try:
                data = self._req("GET", "/v2/orders:by_client_order_id", params={"client_order_id": order_id})
                broker_id = data.get("id")
            except BrokerError:
                return
        try:
            self._req("DELETE", f"/v2/orders/{broker_id}")
        except BrokerError as exc:
            if "422" not in str(exc):  # 422 = bereits ausgeführt/storniert
                raise

    def cancel_all(self) -> None:
        self._req("DELETE", "/v2/orders")

    def open_orders(self) -> list[Order]:
        out = []
        for data in self._req("GET", "/v2/orders", params={"status": "open", "limit": 500}) or []:
            cid = data.get("client_order_id") or data.get("id")
            order = self._order_cache.get(cid) or Order(
                id=cid, symbol=data["symbol"], side=Side(data["side"]), qty=D(data.get("qty") or "0"),
                type=OrderType(data.get("type", "market")) if data.get("type") in {t.value for t in OrderType} else OrderType.MARKET,
                limit_price=D(data["limit_price"]) if data.get("limit_price") else None,
                stop_price=D(data["stop_price"]) if data.get("stop_price") else None,
                tif=TimeInForce.GTC if data.get("time_in_force") == "gtc" else TimeInForce.DAY,
                created_at=_parse_time(data.get("created_at")) or self.clock(), tag="extern")
            self._apply_remote(order, data)
            out.append(order)
        return out

    def poll_order_updates(self) -> list[Order]:
        changed = []
        for cid, order in list(self._order_cache.items()):
            if order.status.is_final or not order.broker_order_id:
                continue
            try:
                data = self._req("GET", f"/v2/orders/{order.broker_order_id}")
            except BrokerError:
                continue
            before = (order.status, order.filled_qty)
            self._apply_remote(order, data)
            if data.get("status") in ("rejected", "canceled", "expired") and not order.reason:
                order.reason = f"Alpaca-Status: {data.get('status')}"
            if (order.status, order.filled_qty) != before:
                changed.append(order)
        return changed

    def poll_fills(self) -> list[Fill]:
        params = {"direction": "asc", "page_size": 100}
        if self._fills_after:
            params["after"] = self._fills_after.strftime("%Y-%m-%dT%H:%M:%SZ")
        data = self._req("GET", "/v2/account/activities/FILL", params=params) or []
        fills = []
        for a in data:
            fid = a.get("id")
            if not fid or fid in self._seen_fill_ids:
                continue
            self._seen_fill_ids.add(fid)
            ts = _parse_time(a.get("transaction_time")) or self.clock()
            broker_oid = a.get("order_id", "")
            fills.append(Fill(fill_id=f"alpaca-{fid}", order_id=self._broker_to_client.get(broker_oid, broker_oid),
                              symbol=a["symbol"], side=Side.BUY if a.get("side") == "buy" else Side.SELL,
                              qty=abs(D(a["qty"])), price=D(a["price"]), fee=ZERO, ts=ts))
            if self._fills_after is None or ts > self._fills_after:
                self._fills_after = ts - timedelta(seconds=1)
        return fills

    def close_all_positions(self) -> None:
        self._req("DELETE", "/v2/positions", params={"cancel_orders": "true"})
