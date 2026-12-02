"""Kraken (Krypto, echtes Geld) über die offizielle REST-API – rund um die Uhr.

Einrichten: Kraken-Konto → Einstellungen → API → neuen Schlüssel erzeugen mit den Rechten
„Guthaben abfragen“, „Offene/geschlossene Aufträge abfragen“, „Trades abfragen“, „Aufträge erstellen
und ändern“, „Aufträge stornieren“. **Niemals** „Auszahlen“ (Withdraw) erlauben. Schlüssel in TRAID
speichern (Windows-Anmeldeinformationsverwaltung, nie in einer Datei).

Wichtig
-------
* Kraken hat **kein Demokonto** für Spot-Handel – üben bitte im Testbetrieb (virtuelles Geld) mit
  Kraken- oder Yahoo-Kursen. Kraken nur im Modus „Echtes Geld“ mit Budget-Deckel.
* Nur Long (kaufen/verkaufen), kein Hebel. Market- und Limit-Aufträge.
* Aufträge werden nie automatisch wiederholt. Jeder trägt eine Kennung (``userref``); nach einem
  Netzfehler prüft TRAID, ob der Auftrag trotzdem angekommen ist, statt ihn doppelt zu senden.
* Not-Aus verkauft nur die Werte, die TRAID verwaltet (Symbole aus den Einstellungen) – andere
  Kryptowerte im Konto bleiben unberührt.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import threading
import time
import urllib.parse
import zlib
from datetime import datetime, timedelta, timezone
from decimal import ROUND_DOWN, Decimal

from ..models import AccountSnapshot, Fill, Order, OrderStatus, OrderType, Position, Side
from ..money import ZERO, D, cents
from ..net import HttpClient, HttpError
from .base import Broker, BrokerError
from .symbols import KRAKEN_ASSETS, from_kraken, to_kraken

API = "https://api.kraken.com"
STATUS_MAP = {"pending": OrderStatus.OPEN, "open": OrderStatus.OPEN, "closed": OrderStatus.FILLED,
              "canceled": OrderStatus.CANCELED, "expired": OrderStatus.EXPIRED}
#: Kraken-Kontowährungen -> ISO
FIAT = {"ZEUR": "EUR", "EUR": "EUR", "ZUSD": "USD", "USD": "USD", "ZGBP": "GBP", "GBP": "GBP", "CHF": "CHF",
        "ZCAD": "CAD", "CAD": "CAD", "ZJPY": "JPY", "JPY": "JPY", "ZAUD": "AUD", "AUD": "AUD"}
#: Guthaben, die keine handelbaren Werte sind (Gebühren-Gutschriften, Stablecoins zählen nicht als Euro-Cash)
NOT_TRADABLE = {"KFEE", "USDT", "USDC", "DAI", "EURT", "PYUSD"}


def sign(path: str, data: dict, secret_b64: str) -> str:
    """API-Sign laut Kraken-Doku: HMAC-SHA512(Pfad + SHA256(nonce + Formulardaten), base64-Secret)."""
    postdata = urllib.parse.urlencode(data)
    message = path.encode() + hashlib.sha256((str(data["nonce"]) + postdata).encode()).digest()
    mac = hmac.new(base64.b64decode(secret_b64), message, hashlib.sha512)
    return base64.b64encode(mac.digest()).decode()


def userref_for(order_id: str) -> int:
    return zlib.crc32(order_id.encode()) & 0x7FFFFFFF


def asset_to_symbol(asset: str, quote: str) -> str | None:
    """Kontosaldo-Kürzel (XXBT, XETH, SOL …) -> TRAID-Symbol (BTC-EUR …). Fiat/Staking -> None."""
    a = asset.upper()
    if a in FIAT or a in NOT_TRADABLE or "." in a:
        return None
    if len(a) == 4 and a[0] == "X" and a[1:] in ("XBT", "ETH", "XDG", "LTC", "XRP", "ETC", "XLM"):
        a = a[1:]
    reverse = {v: k for k, v in KRAKEN_ASSETS.items()}
    return f"{reverse.get(a, a)}-{quote}"


class KrakenBroker(Broker):
    name = "kraken"
    needs_prices = False
    is_live_money = True
    qty_step = D("0.00000001")
    min_notional = D("1")

    def __init__(self, key: str | None, secret: str | None, quote: str = "EUR", managed: list[str] | None = None,
                 http: HttpClient | None = None, clock=None):
        if not key or not secret:
            raise BrokerError("Kraken: API-Schlüssel fehlen (Einstellungen → API-Schlüssel → Kraken)")
        self.key, self.secret = key, secret
        self.quote = quote.upper()
        self.managed = [s for s in (managed or []) if "-" in s]
        self.http = http or HttpClient(timeout=20, retries=2)
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self._nonce = 0
        self._nonce_lock = threading.Lock()
        self._orders: dict[str, Order] = {}           # TRAID-ID -> Auftrag
        self._txid_to_order: dict[str, str] = {}
        self._seen_trades: set[str] = set()
        self._fills_after: datetime | None = None
        self._pairs: dict[str, dict] = {}
        self._start_equity: Decimal | None = None

    # ------------------------------------------------------------------ HTTP
    def _next_nonce(self) -> int:
        with self._nonce_lock:
            self._nonce = max(self._nonce + 1, time.time_ns() // 1000)
            return self._nonce

    def _private(self, method: str, data: dict | None = None) -> dict:
        """Private Abfrage. Unklare Antworten (Netz, 5xx) melden sich nur bei AddOrder als HttpError –
        dort entscheidet die Doppelprüfung; überall sonst als BrokerError (Engine wiederholt später)."""
        try:
            return self._private_raw(method, data)
        except HttpError as exc:
            if method == "AddOrder":
                raise
            raise BrokerError(str(exc)) from exc

    def _private_raw(self, method: str, data: dict | None = None) -> dict:
        path = f"/0/private/{method}"
        payload = {"nonce": self._next_nonce(), **(data or {})}
        headers = {"API-Key": self.key, "API-Sign": sign(path, payload, self.secret),
                   "Content-Type": "application/x-www-form-urlencoded; charset=utf-8"}
        body = urllib.parse.urlencode(payload).encode()
        try:
            resp = self.http.transport("POST", API + path, {**headers, "User-Agent": "TRAID",
                                                            "Accept": "application/json"}, body, self.http.timeout)
        except OSError as exc:
            raise HttpError(0, f"Netzwerkfehler: {exc}") from exc
        if resp.status == 429 or resp.status >= 500:
            # Antwort unklar (Überlastung/Gateway): Auftrag kann trotzdem angekommen sein -> nicht als abgelehnt werten
            raise HttpError(resp.status, f"Kraken: HTTP {resp.status} (Antwort unklar)")
        if resp.status >= 400:
            raise BrokerError(f"Kraken: HTTP {resp.status}")
        try:
            out = resp.json() or {}
        except ValueError as exc:
            raise HttpError(resp.status, f"Kraken: unlesbare Antwort ({exc})") from exc
        errors = out.get("error") or []
        if errors:
            text = "; ".join(errors)
            if "Invalid key" in text or "Invalid signature" in text or "Permission denied" in text:
                raise BrokerError(f"Kraken: Zugang verweigert ({text}) – Schlüssel und Rechte prüfen")
            raise BrokerError(f"Kraken: {text}")
        return out.get("result") or {}

    def _public(self, method: str, params: dict | None = None) -> dict:
        try:
            out = self.http.get_json(f"{API}/0/public/{method}", params=params) or {}
        except HttpError as exc:
            raise BrokerError(f"Kraken: {exc}") from exc
        if out.get("error"):
            raise BrokerError("Kraken: " + "; ".join(out["error"]))
        return out.get("result") or {}

    # ------------------------------------------------------------------ Verbindung und Konto
    def connect(self) -> None:
        self._balances()                    # prüft Schlüssel und Rechte
        self._fills_after = self.clock() - timedelta(seconds=5)
        self._start_equity = self.account().equity

    def is_paper_account(self) -> bool | None:
        return False                          # Kraken-Spot hat kein Demokonto

    def market_is_open(self, now: datetime) -> bool | None:
        return True

    def _balances(self) -> dict[str, Decimal]:
        return {k: D(v) for k, v in self._private("Balance").items()}

    def _pair_info(self, symbol: str) -> dict:
        pair = to_kraken(symbol)
        if pair not in self._pairs:
            result = self._public("AssetPairs", {"pair": pair})
            if not result:
                raise BrokerError(f"Kraken: Handelspaar {pair} unbekannt")
            self._pairs[pair] = next(iter(result.values()))
        return self._pairs[pair]

    def _prices(self, symbols: list[str]) -> dict[str, Decimal]:
        """Letzter Kurs je Symbol. Kraken lehnt eine Sammelabfrage ab, wenn EIN Paar unbekannt ist –
        dann einzeln nachfragen und unbekannte Paare überspringen."""
        if not symbols:
            return {}
        try:
            pairs = {to_kraken(s): s for s in symbols}
            result = self._public("Ticker", {"pair": ",".join(pairs)})
            return {(pairs.get(name) or from_kraken(name, self.quote)): D(t["c"][0]) for name, t in result.items()}
        except (BrokerError, ValueError):
            pass
        out = {}
        for symbol in symbols:
            try:
                result = self._public("Ticker", {"pair": to_kraken(symbol)})
            except (BrokerError, ValueError):
                continue
            for t in result.values():
                out[symbol] = D(t["c"][0])
        return out

    def account(self) -> AccountSnapshot:
        balances = self._balances()
        cash = sum((v for k, v in balances.items() if FIAT.get(k.upper()) == self.quote), ZERO)
        holdings = {}
        for asset, qty in balances.items():
            symbol = asset_to_symbol(asset, self.quote)
            if symbol and qty > 0:
                holdings[symbol] = holdings.get(symbol, ZERO) + qty
        prices = {}
        try:
            prices = self._prices(list(holdings))
        except BrokerError:
            pass                               # unbekanntes Paar: ohne Bewertung weiter
        positions, long_value = {}, ZERO
        for symbol, qty in holdings.items():
            last = prices.get(symbol)
            if last is None:
                continue
            positions[symbol] = Position(symbol, qty, last, last)
            long_value += qty * last
        equity = cash + long_value
        start = self._start_equity if self._start_equity is not None else equity
        return AccountSnapshot(ts=self.clock(), currency=self.quote, cash=cents(cash), equity=cents(equity),
                               long_value=cents(long_value), short_value=ZERO, realized_pnl=ZERO,
                               unrealized_pnl=ZERO, fees_paid=ZERO, financing_paid=ZERO, deposits=cents(start),
                               buying_power=cents(cash), positions=positions, source="kraken-live")

    def min_qty(self, symbol: str) -> Decimal | None:
        """Kraken-Mindestmenge (ordermin) – kleinere Aufträge lehnt Kraken ab."""
        return D(self._pair_info(symbol).get("ordermin", "0")) or None

    def min_value(self, symbol: str) -> Decimal | None:
        """Mindestauftrag in Euro zum aktuellen Kurs (Mindestmenge × Kurs, mindestens costmin)."""
        info = self._pair_info(symbol)
        price = self._prices([symbol]).get(symbol)
        if price is None:
            return None
        return max(D(info.get("ordermin", "0")) * price, D(info.get("costmin", "0")))

    def test_order(self, symbol: str, side: str, qty: Decimal) -> tuple[bool, str]:
        """Auftrag von Kraken nur PRÜFEN lassen (validate=true): Schlüssel, Handelsrecht, Mindestmenge, Genauigkeit.
        Es wird nichts gekauft oder verkauft."""
        try:
            info = self._pair_info(symbol)
        except (BrokerError, ValueError) as exc:
            return False, str(exc)
        step = Decimal(1).scaleb(-int(info.get("lot_decimals", 8)))
        volume = D(qty).quantize(step, rounding=ROUND_DOWN)
        ordermin = D(info.get("ordermin", "0"))
        if volume < ordermin:
            return False, f"Menge {volume} unter Kraken-Mindestmenge {ordermin} {symbol.split('-')[0]}"
        try:
            result = self._private_raw("AddOrder", {"pair": to_kraken(symbol), "type": side, "ordertype": "market",
                                                    "volume": str(volume), "validate": "true"})
        except (BrokerError, HttpError) as exc:
            return False, str(exc)
        descr = (result.get("descr") or {}).get("order", "")
        if result.get("txid"):
            return False, "ACHTUNG: Kraken meldet eine Auftragsnummer – bitte Konto prüfen"
        return True, f"Kraken hat den Testauftrag akzeptiert (nicht ausgeführt): {descr or f'{side} {volume} {symbol}'}"

    # ------------------------------------------------------------------ Aufträge
    def submit_order(self, order: Order) -> Order:
        if order.type not in (OrderType.MARKET, OrderType.LIMIT):
            order.status, order.reason = OrderStatus.REJECTED, "Kraken: TRAID nutzt nur Market- und Limit-Aufträge"
            return order
        try:
            info = self._pair_info(order.symbol)
        except (BrokerError, ValueError) as exc:
            order.status, order.reason = OrderStatus.REJECTED, str(exc)
            return order
        step = Decimal(1).scaleb(-int(info.get("lot_decimals", 8)))
        volume = order.qty.quantize(step, rounding=ROUND_DOWN)
        ordermin = D(info.get("ordermin", "0"))
        if volume <= 0 or volume < ordermin:
            order.status = OrderStatus.REJECTED
            order.reason = (f"Kraken: Menge {volume} unter Mindestmenge {ordermin} "
                            f"{order.symbol.split('-')[0]} – Order zu klein")
            return order
        data = {"pair": to_kraken(order.symbol), "type": order.side.value, "ordertype": order.type.value,
                "volume": str(volume), "userref": userref_for(order.id)}
        if order.type is OrderType.LIMIT:
            dec = int(info.get("pair_decimals", 2))
            data["price"] = str(D(order.limit_price).quantize(Decimal(1).scaleb(-dec)))
        self._orders[order.id] = order
        try:
            result = self._private("AddOrder", data)
        except HttpError as exc:
            # Netzfehler: ist der Auftrag trotzdem angekommen? Nicht doppelt senden.
            found = self._find_by_userref(userref_for(order.id))
            if found:
                self._bind(order, found)
                order.status = OrderStatus.OPEN
                return order
            order.status, order.reason = OrderStatus.REJECTED, f"Kraken: nicht bestätigt ({exc}) – nicht gesendet"
            return order
        except BrokerError as exc:
            order.status, order.reason = OrderStatus.REJECTED, str(exc)
            return order
        txids = result.get("txid") or []
        if txids:
            self._bind(order, txids[0])
        order.status = OrderStatus.OPEN
        order.qty = volume
        order.updated_at = self.clock()
        return order

    def _bind(self, order: Order, txid: str) -> None:
        order.broker_order_id = txid
        self._txid_to_order[txid] = order.id

    def _find_by_userref(self, ref: int) -> str | None:
        for method, key in (("OpenOrders", "open"), ("ClosedOrders", "closed")):
            try:
                result = self._private(method, {"userref": ref})
            except (BrokerError, HttpError):
                continue
            for txid in (result.get(key) or {}):
                return txid
        return None

    def cancel_order(self, order_id: str) -> None:
        order = self._orders.get(order_id)
        if order and order.broker_order_id:
            try:
                self._private("CancelOrder", {"txid": order.broker_order_id})
            except BrokerError as exc:
                if "Unknown order" not in str(exc):
                    raise

    def cancel_all(self) -> None:
        self._private("CancelAll")

    def open_orders(self) -> list[Order]:
        out = []
        for txid, data in (self._private("OpenOrders").get("open") or {}).items():
            oid = self._txid_to_order.get(txid)
            if oid and oid in self._orders:
                out.append(self._orders[oid])
                continue
            descr = data.get("descr") or {}
            out.append(Order(id=f"kraken-{txid}", symbol=from_kraken(descr.get("pair", ""), self.quote),
                             side=Side.BUY if descr.get("type") == "buy" else Side.SELL, qty=D(data.get("vol", "0")),
                             status=OrderStatus.OPEN, broker_order_id=txid, tag="extern"))
        return out

    def poll_order_updates(self) -> list[Order]:
        pending = {o.broker_order_id: o for o in self._orders.values()
                   if o.broker_order_id and not o.status.is_final}
        if not pending:
            return []
        result = self._private("QueryOrders", {"txid": ",".join(list(pending)[:50])})
        changed = []
        for txid, data in result.items():
            order = pending.get(txid)
            if order is None:
                continue
            before = (order.status, order.filled_qty)
            order.status = STATUS_MAP.get(data.get("status", ""), OrderStatus.OPEN)
            order.filled_qty = D(data.get("vol_exec", "0"))
            if order.status is OrderStatus.OPEN and 0 < order.filled_qty < order.qty:
                order.status = OrderStatus.PARTIALLY_FILLED
            if order.status is OrderStatus.CANCELED and order.filled_qty > 0:
                order.status = OrderStatus.FILLED if order.filled_qty >= order.qty else OrderStatus.CANCELED
            if D(data.get("price", "0")) > 0:
                order.avg_fill_price = D(data["price"])
            if data.get("reason") and order.status in (OrderStatus.CANCELED, OrderStatus.EXPIRED):
                order.reason = f"Kraken: {data['reason']}"
            order.updated_at = self.clock()
            if (order.status, order.filled_qty) != before:
                changed.append(order)
        return changed

    def poll_fills(self) -> list[Fill]:
        params = {}
        if self._fills_after:
            params["start"] = int(self._fills_after.timestamp())
        trades = (self._private("TradesHistory", params).get("trades") or {})
        out = []
        for tid, t in sorted(trades.items(), key=lambda kv: float(kv[1].get("time", 0))):
            if tid in self._seen_trades:
                continue
            self._seen_trades.add(tid)
            ts = datetime.fromtimestamp(float(t["time"]), timezone.utc)
            order_id = self._txid_to_order.get(t.get("ordertxid", ""), f"kraken-{t.get('ordertxid', '')}")
            out.append(Fill(fill_id=f"kraken-{tid}", order_id=order_id,
                            symbol=from_kraken(t.get("pair", ""), self.quote),
                            side=Side.BUY if t.get("type") == "buy" else Side.SELL, qty=D(t["vol"]),
                            price=D(t["price"]), fee=cents(D(t.get("fee", "0"))), ts=ts))
        return out

    def close_all_positions(self) -> None:
        """Not-Aus: alle offenen Aufträge stornieren und die von TRAID verwalteten Werte verkaufen."""
        self.cancel_all()
        snap = self.account()
        for symbol, pos in snap.positions.items():
            if self.managed and symbol not in self.managed:
                continue                       # fremde Bestände im Konto nicht anfassen
            order = Order(id=f"traid-flatten-{symbol}-{int(time.time())}", symbol=symbol, side=Side.SELL,
                          qty=pos.qty, tag="notaus")
            self.submit_order(order)
