"""Kraken (Krypto, echtes Geld) über die offizielle REST-API – rund um die Uhr.

Einrichten: Kraken-Konto → Einstellungen → API → neuen Schlüssel erzeugen mit den Rechten
„Guthaben abfragen“, „Offene/geschlossene Aufträge abfragen“, „Trades abfragen“, „Aufträge erstellen
und ändern“, „Aufträge stornieren“. **Niemals** „Auszahlen“ (Withdraw) erlauben. Schlüssel in TRAID
speichern (Windows-Anmeldeinformationsverwaltung, nie in einer Datei).

Wichtig
-------
* Kraken hat **kein Demokonto** für Spot-Handel – üben bitte im Testbetrieb (virtuelles Geld) mit
  Kraken- oder Yahoo-Kursen. Kraken nur im Modus „Echtes Geld“ mit Budget-Deckel.
* Long über Spot (kaufen/verkaufen), kein Hebel. Market- und Limit-Aufträge.
* Short (nur wenn „Auf fallende Kurse setzen“ angekreuzt ist) über **Kraken-Margin**: Verkauf mit
  ``leverage=2`` eröffnet eine Short-Position, Eindecken mit ``reduce_only``. TRAID shortet höchstens so viel wie
  sein Budget (effektiv 1x) – der Parameter 2 ist nur Krakens kleinste Margin-Stufe. Die Short-Position liegt
  getrennt von Spot-Beständen: eigene Bitcoin im Konto werden dafür nie verkauft. Voraussetzung: Konto für
  Margin freigeschaltet (Kraken prüft Wohnsitz und Verifizierung). Leihgebühr laut Kraken 0,01–0,02 % je 4 Stunden.
* **Limit zuerst (Maker):** Strategie-Aufträge gehen erst als „post-only“-Limit zum besten Geld-/Briefkurs ins
  Orderbuch (Maker-Gebühr 0,25 % statt 0,40 %). Ist nach der Wartezeit (Standard 5 Minuten) nicht alles
  ausgeführt, storniert TRAID den Rest und schickt ihn als Market-Auftrag. Not-Aus, Glattstellen, Stop-Loss und
  manuelle Aufträge gehen immer sofort als Market-Auftrag.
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
from decimal import ROUND_DOWN, ROUND_UP, Decimal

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
#: Kleinste Kraken-Margin-Stufe – TRAID begrenzt die Short-Größe selbst auf das Budget (effektiv 1x)
MARGIN_LEVERAGE = "2"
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
                 http: HttpClient | None = None, clock=None, allow_short: bool = False, maker_first: bool = False,
                 maker_wait_s: int = 300):
        if not key or not secret:
            raise BrokerError("Kraken: API-Schlüssel fehlen (Einstellungen → API-Schlüssel → Kraken)")
        self.key, self.secret = key, secret
        self.quote = quote.upper()
        self.managed = [s for s in (managed or []) if "-" in s]
        self.allow_short = allow_short
        self._shorts: dict[str, Decimal] = {}
        self.maker_first = maker_first
        self.maker_wait = timedelta(seconds=max(int(maker_wait_s), 30))
        #: Aufträge mit „Limit zuerst“: Phase, Frist und Ergebnis der bereits abgeschlossenen Teile
        self._legs: dict[str, dict] = {}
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
        #: Aufträge mit unklarer Antwort (Netz/5xx), die bei der Sofort-Prüfung noch nicht zu finden waren:
        #: noch 15 Minuten nachsehen – kommt einer verspätet an, zählt er als TRAIDs eigener (nie „fremd“)
        self._unconfirmed: dict[int, dict] = {}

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

    def _margin_positions(self) -> dict[str, tuple[Decimal, Decimal]]:
        """Offene Margin-Positionen je Symbol: (Menge mit Vorzeichen, Einstandswert mit Vorzeichen) in der Kontowährung."""
        if not self.allow_short:
            return {}
        out: dict[str, tuple[Decimal, Decimal]] = {}
        for pos in (self._private("OpenPositions") or {}).values():
            if pos.get("posstatus", "open") != "open":
                continue
            vol, closed = D(pos.get("vol", "0")), D(pos.get("vol_closed", "0"))
            remaining = vol - closed
            if vol <= 0 or remaining <= 0:
                continue
            symbol = from_kraken(pos.get("pair", ""), self.quote)
            sgn = -1 if pos.get("type") == "sell" else 1
            cost = D(pos.get("cost", "0")) * remaining / vol
            qty, basis = out.get(symbol, (ZERO, ZERO))
            out[symbol] = (qty + sgn * remaining, basis + sgn * cost)
        return out

    def financing_costs(self, since: datetime) -> Decimal | None:
        """Rollover-Gebühren (Margin) laut Kraken-Kontobuch seit ``since``. Braucht das Schlüsselrecht
        „Ledger-Einträge abfragen“; fehlt es, gibt es None und TRAID schätzt die Leihgebühr."""
        if not self.allow_short:
            return None
        total, offset, entries = ZERO, 0, {}
        while True:
            try:
                result = self._private("Ledgers", {"type": "rollover", "start": int(since.timestamp()),
                                                   "ofs": offset})
            except BrokerError:
                return None
            page = result.get("ledger") or {}
            entries.update(page)
            offset += len(page)
            if not page or offset >= int(result.get("count", 0) or 0) or offset > 5000:
                break
        prices: dict[str, Decimal] = {}
        for entry in entries.values():
            cost = D(entry.get("fee", "0")) + max(-D(entry.get("amount", "0")), ZERO)
            if cost <= 0:
                continue
            asset = str(entry.get("asset", "")).upper()
            if FIAT.get(asset) == self.quote:
                total += cost
                continue
            symbol = asset_to_symbol(asset, self.quote)
            if symbol is None:
                continue
            if symbol not in prices:
                prices.update(self._prices([symbol]))
            if symbol in prices:
                total += cost * prices[symbol]
        return cents(total)

    def can_withdraw(self) -> bool | None:
        """Kraken verlangt für „WithdrawMethods“ die Rechte Guthaben abfragen UND Auszahlen – nur lesend, es wird
        nichts ausgezahlt. Klappt die Abfrage, darf der Schlüssel auszahlen (gefährlich)."""
        try:
            self._private("WithdrawMethods", {"asset": "XBT"})
            return True
        except BrokerError as exc:
            if "Permission denied" in str(exc) or "Zugang verweigert" in str(exc):
                return False
            return None

    def short_positions(self) -> dict[str, Decimal] | None:
        """Margin-Shorts getrennt von Spot-Beständen – TRAID zählt sie nicht gegen eigene Bitcoin im Konto auf."""
        if not self.allow_short:
            return None
        return {s: -q for s, (q, _) in self._margin_positions().items() if q < 0}

    def account(self) -> AccountSnapshot:
        balances = self._balances()
        cash = sum((v for k, v in balances.items() if FIAT.get(k.upper()) == self.quote), ZERO)
        holdings = {}
        for asset, qty in balances.items():
            symbol = asset_to_symbol(asset, self.quote)
            if symbol and qty > 0:
                holdings[symbol] = holdings.get(symbol, ZERO) + qty
        margin = self._margin_positions()
        prices = {}
        try:
            prices = self._prices(list(dict.fromkeys([*holdings, *margin])))
        except BrokerError:
            pass                               # unbekanntes Paar: ohne Bewertung weiter
        positions, long_value, short_value = {}, ZERO, ZERO
        for symbol in dict.fromkeys([*holdings, *margin]):
            last = prices.get(symbol)
            if last is None:
                continue
            spot = holdings.get(symbol, ZERO)
            mqty, basis = margin.get(symbol, (ZERO, ZERO))
            # Margin-Short: Erlös zählt wie beim Leerverkauf zum Cash, die offene Menge ist eine Verbindlichkeit
            cash -= basis
            long_value += spot * last + max(mqty, ZERO) * last
            short_value += max(-mqty, ZERO) * last
            net = spot + mqty
            if net != 0:
                avg = abs(basis / mqty) if mqty and not spot else last
                positions[symbol] = Position(symbol, net, avg, last)
        self._shorts = {s: -q for s, (q, _) in margin.items() if q < 0}
        equity = cash + long_value - short_value
        start = self._start_equity if self._start_equity is not None else equity
        free = sum((v for k, v in balances.items() if FIAT.get(k.upper()) == self.quote), ZERO)
        return AccountSnapshot(ts=self.clock(), currency=self.quote, cash=cents(cash), equity=cents(equity),
                               long_value=cents(long_value), short_value=cents(short_value), realized_pnl=ZERO,
                               unrealized_pnl=ZERO, fees_paid=ZERO, financing_paid=ZERO, deposits=cents(start),
                               buying_power=cents(free), positions=positions, source="kraken-live")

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

    def test_order(self, symbol: str, side: str, qty: Decimal, margin: bool = False) -> tuple[bool, str]:
        """Auftrag von Kraken nur PRÜFEN lassen (validate=true): Schlüssel, Handelsrecht, Mindestmenge, Genauigkeit.
        Mit ``margin`` als Short über Kraken-Margin. Es wird nichts gekauft oder verkauft."""
        try:
            info = self._pair_info(symbol)
        except (BrokerError, ValueError) as exc:
            return False, str(exc)
        step = Decimal(1).scaleb(-int(info.get("lot_decimals", 8)))
        volume = D(qty).quantize(step, rounding=ROUND_DOWN)
        ordermin = D(info.get("ordermin", "0"))
        if volume < ordermin:
            return False, f"Menge {volume} unter Kraken-Mindestmenge {ordermin} {symbol.split('-')[0]}"
        data = {"pair": to_kraken(symbol), "type": side, "ordertype": "market", "volume": str(volume),
                "validate": "true"}
        if margin:
            if not info.get("leverage_sell"):
                return False, f"Kraken: {symbol} lässt sich nicht über Margin shorten"
            data["leverage"] = MARGIN_LEVERAGE
        try:
            result = self._private_raw("AddOrder", data)
        except (BrokerError, HttpError) as exc:
            hint = " – ist das Konto für Margin-Handel freigeschaltet?" if margin else ""
            return False, f"{exc}{hint}"
        descr = (result.get("descr") or {}).get("order", "")
        if result.get("txid"):
            return False, "ACHTUNG: Kraken meldet eine Auftragsnummer – bitte Konto prüfen"
        kind = "Short-Testauftrag (Margin)" if margin else "Testauftrag"
        return True, (f"Kraken hat den {kind} akzeptiert (nicht ausgeführt): {descr or f'{side} {volume} {symbol}'}"
                      + (". Hinweis: Ob dein Konto Margin nutzen darf, prüft Kraken erst beim echten Auftrag."
                         if margin else ""))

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
        if order.margin and not self.allow_short:
            order.status = OrderStatus.REJECTED
            order.reason = "Kraken: Short ist ausgeschaltet („Auf fallende Kurse setzen“ ankreuzen)"
            return order
        data = self._order_data(order, volume, order.type.value)
        if order.type is OrderType.LIMIT:
            dec = int(info.get("pair_decimals", 2))
            data["price"] = str(D(order.limit_price).quantize(Decimal(1).scaleb(-dec)))
        self._orders[order.id] = order
        order.qty = volume
        if self.maker_first and order.type is OrderType.MARKET and order.tag.startswith("strategie"):
            limit = self._maker_price(order, info)
            if limit is not None:
                maker = {**data, "ordertype": "limit", "price": str(limit), "oflags": "post"}
                ok, txid, reason = self._send(order, maker, userref_for(order.id))
                if ok:
                    self._legs[order.id] = {"phase": "maker", "deadline": self.clock() + self.maker_wait,
                                            "filled": ZERO, "cost": ZERO}
                    order.status, order.updated_at = OrderStatus.OPEN, self.clock()
                    order.reason = f"Limit zuerst {limit} (Maker)"
                    return order
                if txid is None and "nicht bestätigt" in reason:
                    order.status, order.reason = OrderStatus.REJECTED, reason
                    return order
                # Limit abgelehnt (z. B. Kurs gerade gesprungen): gleich als Market
                data["userref"] = userref_for(order.id + "-m")
        ok, txid, reason = self._send(order, data, data["userref"])
        if not ok:
            order.status, order.reason = OrderStatus.REJECTED, reason
            return order
        order.status = OrderStatus.OPEN
        order.updated_at = self.clock()
        return order

    def _order_data(self, order: Order, volume: Decimal, ordertype: str) -> dict:
        data = {"pair": to_kraken(order.symbol), "type": order.side.value, "ordertype": ordertype,
                "volume": str(volume), "userref": userref_for(order.id)}
        if order.margin:
            data["leverage"] = MARGIN_LEVERAGE
            if order.side is Side.BUY:
                data["reduce_only"] = "true"         # Eindecken: schließt nur den Short, eröffnet nie einen Hebel-Kauf
        return data

    def _send(self, order: Order, data: dict, ref: int) -> tuple[bool, str | None, str]:
        """AddOrder senden. Bei unklarer Antwort (Netz, 5xx) per Kennung prüfen, ob er angekommen ist – nie doppelt."""
        try:
            result = self._private("AddOrder", data)
        except HttpError as exc:
            found = self._find_by_userref(ref)
            if found:
                self._bind(order, found)
                return True, found, ""
            self._unconfirmed[ref] = {"order_id": order.id, "until": self.clock() + timedelta(minutes=15),
                                      "leg": self._legs.get(order.id)}
            return False, None, f"Kraken: nicht bestätigt ({exc}) – nicht gesendet"
        except BrokerError as exc:
            return False, None, str(exc)
        txids = result.get("txid") or []
        if txids:
            self._bind(order, txids[0])
        return True, (txids[0] if txids else None), ""

    def _maker_price(self, order: Order, info: dict) -> Decimal | None:
        """Bester Geldkurs (Kauf) bzw. Briefkurs (Verkauf) – dort liegt ein Limit als Maker im Orderbuch."""
        try:
            result = self._public("Ticker", {"pair": to_kraken(order.symbol)})
            t = next(iter(result.values()))
            raw = D(t["b"][0]) if order.side is Side.BUY else D(t["a"][0])
        except (BrokerError, ValueError, KeyError, StopIteration, IndexError):
            return None
        if raw <= 0:
            return None
        q = Decimal(1).scaleb(-int(info.get("pair_decimals", 2)))
        return raw.quantize(q, rounding=ROUND_DOWN if order.side is Side.BUY else ROUND_UP)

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
        self._legs.pop(order_id, None)                # kein Market-Nachschub nach dem Storno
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

    def _resolve_unconfirmed(self) -> list[Order]:
        """Unklare Aufträge nachprüfen: Ist einer verspätet bei Kraken angekommen, wird er TRAIDs Auftrag zugeordnet
        (seine Ausführungen zählen dann zum eigenen Bestand und zum Budget) – sonst nach 15 Minuten vergessen."""
        found = []
        now = self.clock()
        for ref, info in list(self._unconfirmed.items()):
            txid = self._find_by_userref(ref)
            order = self._orders.get(info["order_id"])
            if txid and order is not None:
                self._bind(order, txid)
                if info.get("leg"):
                    info["leg"]["phase"] = "market"
                    self._legs[order.id] = info["leg"]
                order.status = OrderStatus.PARTIALLY_FILLED if order.filled_qty > 0 else OrderStatus.OPEN
                order.reason = "Kraken: Auftrag kam trotz Netzfehler an – wird als TRAIDs eigener gezählt"
                order.updated_at = now
                found.append(order)
                del self._unconfirmed[ref]
            elif now > info["until"]:
                del self._unconfirmed[ref]
        return found

    def poll_order_updates(self) -> list[Order]:
        late = self._resolve_unconfirmed() if self._unconfirmed else []
        pending = {o.broker_order_id: o for o in self._orders.values()
                   if o.broker_order_id and not o.status.is_final}
        if not pending:
            return late
        result = self._private("QueryOrders", {"txid": ",".join(list(pending)[:50])})
        changed = []
        now = self.clock()
        for txid, data in result.items():
            order = pending.get(txid)
            if order is None:
                continue
            before = (order.status, order.filled_qty)
            leg = self._legs.get(order.id)
            if leg and leg["phase"] == "maker":
                self._maker_step(order, txid, data, leg, now)
            else:
                self._apply_leg(order, data, leg)
                if order.status.is_final:
                    self._legs.pop(order.id, None)
            order.updated_at = now
            if (order.status, order.filled_qty) != before:
                changed.append(order)
        return late + [o for o in changed if o not in late]

    def _apply_leg(self, order: Order, data: dict, leg: dict | None) -> None:
        """Stand eines Kraken-Auftrags übernehmen – bei „Limit zuerst“ plus die schon ausgeführten Teile."""
        base_qty = leg["filled"] if leg else ZERO
        base_cost = leg["cost"] if leg else ZERO
        status = STATUS_MAP.get(data.get("status", ""), OrderStatus.OPEN)
        vol_exec = D(data.get("vol_exec", "0"))
        price = D(data.get("price", "0"))
        order.filled_qty = base_qty + vol_exec
        if order.filled_qty > 0 and (price > 0 or base_qty > 0):
            order.avg_fill_price = (base_cost + vol_exec * price) / order.filled_qty
        order.status = status
        if status is OrderStatus.OPEN and 0 < order.filled_qty < order.qty:
            order.status = OrderStatus.PARTIALLY_FILLED
        if status is OrderStatus.CANCELED and order.filled_qty > 0:
            order.status = OrderStatus.FILLED if order.filled_qty >= order.qty else OrderStatus.CANCELED
        if data.get("reason") and order.status in (OrderStatus.CANCELED, OrderStatus.EXPIRED):
            order.reason = f"Kraken: {data['reason']}"

    def _maker_step(self, order: Order, txid: str, data: dict, leg: dict, now: datetime) -> None:
        """Limit-Teil prüfen: ganz ausgeführt -> fertig; Frist vorbei oder von Kraken storniert (post-only wäre
        sofort ausgeführt worden) -> Rest stornieren und als Market schicken."""
        status = data.get("status", "")
        if status == "closed":
            self._apply_leg(order, data, leg)
            self._legs.pop(order.id, None)
            return
        if status in ("open", "pending"):
            if now < leg["deadline"]:
                self._apply_leg(order, data, leg)
                return
            try:
                self._private("CancelOrder", {"txid": txid})
            except BrokerError as exc:
                if "Unknown order" not in str(exc):
                    return                                 # nächste Runde erneut versuchen
            try:
                data = self._private("QueryOrders", {"txid": txid}).get(txid, data)
            except BrokerError:
                return
            if data.get("status") == "closed":             # inzwischen doch ganz ausgeführt
                self._apply_leg(order, data, leg)
                self._legs.pop(order.id, None)
                return
        vol_exec = D(data.get("vol_exec", "0"))
        leg["filled"] += vol_exec
        leg["cost"] += vol_exec * D(data.get("price", "0"))
        info = self._pair_info(order.symbol)
        step = Decimal(1).scaleb(-int(info.get("lot_decimals", 8)))
        remaining = (order.qty - leg["filled"]).quantize(step, rounding=ROUND_DOWN)
        order.filled_qty = leg["filled"]
        if leg["filled"] > 0:
            order.avg_fill_price = leg["cost"] / leg["filled"]
        if remaining <= 0 or remaining < D(info.get("ordermin", "0")):
            order.status = OrderStatus.FILLED if leg["filled"] > 0 else OrderStatus.CANCELED
            if remaining > 0:
                order.reason = f"Rest {remaining} unter Kraken-Mindestmenge – nicht nachgekauft"
            self._legs.pop(order.id, None)
            return
        leg["phase"] = "market"
        ref = userref_for(order.id + "-m")
        market = {**self._order_data(order, remaining, "market"), "userref": ref}
        ok, _, reason = self._send(order, market, ref)
        if not ok:
            order.status = OrderStatus.CANCELED if leg["filled"] > 0 else OrderStatus.REJECTED
            order.reason = f"Limit nicht (ganz) ausgeführt, Market-Rest fehlgeschlagen: {reason}"
            self._legs.pop(order.id, None)
            return
        order.status = OrderStatus.PARTIALLY_FILLED if leg["filled"] > 0 else OrderStatus.OPEN
        order.reason = "Limit nicht (ganz) ausgeführt – Rest als Market"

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
        """Not-Aus: alle offenen Aufträge stornieren, die von TRAID verwalteten Werte verkaufen und Shorts eindecken."""
        self.cancel_all()
        snap = self.account()
        shorts = dict(self._shorts)
        for symbol, pos in snap.positions.items():
            if self.managed and symbol not in self.managed:
                continue                       # fremde Bestände im Konto nicht anfassen
            spot = pos.qty + shorts.get(symbol, ZERO)
            if spot > 0:
                self.submit_order(Order(id=f"traid-flatten-{symbol}-{int(time.time())}", symbol=symbol,
                                        side=Side.SELL, qty=spot, tag="notaus"))
        for symbol, qty in shorts.items():
            if self.managed and symbol not in self.managed:
                continue
            self.submit_order(Order(id=f"traid-cover-{symbol}-{int(time.time())}", symbol=symbol, side=Side.BUY,
                                    qty=qty, tag="notaus", margin=True))
