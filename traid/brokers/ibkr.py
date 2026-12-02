"""Interactive Brokers über TWS bzw. IB Gateway (Bibliothek ``ib_async``).

Voraussetzungen
---------------
1. ``pip install ib_async``
2. TWS oder IB Gateway läuft und ist eingeloggt, API-Zugriff aktiviert
   (Konfiguration > API > Einstellungen > "ActiveX- und Socket-Clients aktivieren").
3. Ports: TWS Paper 7497 · TWS Live 7496 · Gateway Paper 4002 · Gateway Live 4001

Schutz vor Verwechslung: Paper-Konten beginnen mit "DU". Ist der Modus
"Broker-Papier", aber das verbundene Konto ein Echtgeld-Konto (oder
umgekehrt), bricht TRAID die Verbindung ab.

Hinweis: Dieser Adapter wurde gegen die dokumentierte ib_async-API
geschrieben. Vor Echtgeld unbedingt mit dem IBKR-Paper-Konto testen.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

from ..models import AccountSnapshot, Fill, Order, OrderStatus, OrderType, Position, Side, TimeInForce
from ..money import ZERO, D, cents
from .base import Broker, BrokerError
from .symbols import from_ibkr, to_ibkr

STATUS_MAP = {
    "PendingSubmit": OrderStatus.OPEN, "ApiPending": OrderStatus.OPEN, "PreSubmitted": OrderStatus.OPEN,
    "Submitted": OrderStatus.OPEN, "PendingCancel": OrderStatus.OPEN, "Filled": OrderStatus.FILLED,
    "Cancelled": OrderStatus.CANCELED, "ApiCancelled": OrderStatus.CANCELED, "Inactive": OrderStatus.REJECTED,
}


def is_paper_account_id(account_id: str) -> bool:
    return account_id.upper().startswith("DU")


def qualify_stock(ib, mod, symbol: str, exchange: str, primary_exchange: str, currency: str):
    """Sucht den passenden IBKR-Kontrakt; probiert bei Xetra auch das ETF-Segment (IBIS2)."""
    try:
        target = to_ibkr(symbol, primary_exchange, currency)
    except ValueError as exc:
        raise BrokerError(f"IBKR: {exc}") from exc
    tried = []
    for primary in target.exchanges:
        contract = mod.Stock(target.symbol, exchange or "SMART", target.currency, primaryExchange=primary)
        tried.append(primary)
        try:
            qualified = ib.qualifyContracts(contract)
        except Exception:
            qualified = []
        if qualified:
            return qualified[0]
    raise BrokerError(f"IBKR: Wertpapier {symbol} nicht gefunden (als {target.symbol} an {', '.join(tried)} in "
                      f"{target.currency}). Handelsberechtigung/Marktdaten prüfen.")


class IBKRBroker(Broker):
    name = "ibkr"
    needs_prices = False
    qty_step = D("0.0001")            # IBKR: Bruchstücke (wo erlaubt) bis 4 Stellen
    min_notional = D("1")

    def __init__(self, host: str, port: int, client_id: int, live: bool, exchange: str = "SMART",
                 primary_exchange: str = "IBIS", currency: str = "EUR", ib=None, ib_module=None, clock=None,
                 managed: list[str] | None = None):
        self.host, self.port, self.client_id = host, port, client_id
        self.live = live
        self.is_live_money = live
        self.exchange, self.primary_exchange, self.currency = exchange, primary_exchange, currency
        self.ib = ib
        self._mod = ib_module
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.account_id = ""
        self._contracts: dict = {}
        self._by_conid: dict[int, str] = {}     # IBKR-Kontrakt -> TRAID-Symbol (z. B. EUNL -> EUNL.DE)
        self.managed = [s.upper() for s in (managed or [])]
        self._trades: dict[str, object] = {}
        self._seen_exec: set[str] = set()
        self._since: datetime | None = None
        self._start_equity = None

    # ------------------------------------------------------------------ Verbindung
    def _load(self):
        if self._mod is None:
            try:
                import ib_async  # type: ignore
            except ImportError as exc:
                raise BrokerError("Interactive Brokers: Paket fehlt – 'pip install ib_async' ausführen "
                                  "und TWS/IB Gateway starten") from exc
            self._mod = ib_async
        return self._mod

    def connect(self) -> None:
        mod = self._load()
        # ib_async braucht eine Ereignisschleife im aufrufenden Thread (Engine- bzw. Test-Thread)
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        if self.ib is None:
            self.ib = mod.IB()
        try:
            self.ib.connect(self.host, self.port, clientId=self.client_id, timeout=15)
        except Exception as exc:
            raise BrokerError(f"IBKR: Verbindung zu {self.host}:{self.port} fehlgeschlagen ({exc}). "
                              "Läuft TWS/IB Gateway mit aktivierter API?") from exc
        accounts = list(self.ib.managedAccounts())
        if not accounts:
            raise BrokerError("IBKR: kein Konto gemeldet")
        self.account_id = accounts[0]
        paper = is_paper_account_id(self.account_id)
        if self.live and paper:
            self.close()
            raise BrokerError(f"IBKR: Konto {self.account_id} ist ein PAPER-Konto, Modus ist Echtgeld. "
                              "Modus 'Broker-Papier' wählen oder Live-Port verwenden.")
        if not self.live and not paper:
            self.close()
            raise BrokerError(f"IBKR: Konto {self.account_id} ist ein ECHTGELD-Konto, Modus ist Papier – "
                              "Abbruch zum Schutz. Paper-Port (7497/4002) verwenden.")
        self._since = self.clock() - timedelta(seconds=5)
        self._start_equity = self._summary().get("NetLiquidation", ZERO)

    def close(self) -> None:
        if self.ib is not None:
            try:
                self.ib.disconnect()
            except Exception:
                pass
        loop = getattr(self, "_loop", None)
        if loop is not None and not loop.is_running():
            loop.close()
            self._loop = None

    def is_paper_account(self) -> bool | None:
        return is_paper_account_id(self.account_id) if self.account_id else None

    # ------------------------------------------------------------------ Konto
    def _summary(self) -> dict:
        out = {}
        for v in self.ib.accountSummary(self.account_id):
            if v.tag in ("NetLiquidation", "TotalCashValue", "BuyingPower", "GrossPositionValue",
                         "RealizedPnL", "UnrealizedPnL") and v.currency in (self.currency, "BASE", ""):
                try:
                    out[v.tag] = D(str(v.value))
                except ValueError:
                    pass
        return out

    def account(self) -> AccountSnapshot:
        s = self._summary()
        positions = {}
        long_value = short_value = ZERO
        for item in self.ib.portfolio(self.account_id):
            qty = D(str(item.position))
            if qty == 0:
                continue
            symbol = self._traid_symbol(item.contract)
            last = D(str(item.marketPrice)) if item.marketPrice else None
            avg = D(str(item.averageCost))
            positions[symbol] = Position(symbol, qty, avg, last)
            mv = abs(D(str(item.marketValue)))
            if qty > 0:
                long_value += mv
            else:
                short_value += mv
        equity = s.get("NetLiquidation", ZERO)
        start = self._start_equity if self._start_equity else equity
        return AccountSnapshot(
            ts=self.clock(), currency=self.currency, cash=cents(s.get("TotalCashValue", ZERO)), equity=cents(equity),
            long_value=cents(long_value), short_value=cents(short_value),
            realized_pnl=cents(s.get("RealizedPnL", ZERO)), unrealized_pnl=cents(s.get("UnrealizedPnL", ZERO)),
            fees_paid=ZERO, financing_paid=ZERO, deposits=cents(start),
            buying_power=cents(s.get("BuyingPower", ZERO)), positions=positions,
            source="ibkr-live" if self.live else "ibkr-paper")

    # ------------------------------------------------------------------ Aufträge
    def _contract(self, symbol: str):
        """TRAID-Symbol (Yahoo-Schreibweise, z. B. EUNL.DE) -> qualifizierter IBKR-Kontrakt."""
        if symbol not in self._contracts:
            self._contracts[symbol] = qualify_stock(self.ib, self._load(), symbol, self.exchange,
                                                    self.primary_exchange, self.currency)
            self._by_conid[getattr(self._contracts[symbol], "conId", 0)] = symbol
        return self._contracts[symbol]

    def _traid_symbol(self, contract) -> str:
        """IBKR-Kontrakt -> Symbol, wie es in den Einstellungen steht (z. B. 'SAP' ODER 'SAP.DE')."""
        known = self._by_conid.get(getattr(contract, "conId", 0))
        if known:
            return known
        mapped = from_ibkr(contract.symbol, getattr(contract, "primaryExchange", "") or
                           getattr(contract, "exchange", ""), getattr(contract, "currency", ""))
        bare = contract.symbol.replace(" ", "-")
        for candidate in (mapped, bare):
            if candidate.upper() in self.managed:
                return candidate
        return mapped

    def test_order(self, symbol: str, side: str, qty: Decimal, margin: bool = False) -> tuple[bool, str]:
        """IBKR „What-If“: berechnet Gebühr und Margin-Wirkung, ohne den Auftrag zu senden."""
        mod = self._load()
        try:
            contract = self._contract(symbol)
            order = mod.MarketOrder("BUY" if side == "buy" else "SELL", float(qty))
            order.account = self.account_id
            state = self.ib.whatIfOrder(contract, order)
        except Exception as exc:
            return False, f"IBKR: Testauftrag nicht möglich ({exc})"
        fee = getattr(state, "commission", None)
        fee_text = f", Gebühr ca. {fee:.2f} {self.currency}" if isinstance(fee, (int, float)) and fee < 1e8 else ""
        return True, (f"IBKR hat den Testauftrag geprüft (nicht gesendet): {side} {qty} {symbol}{fee_text}, "
                      f"Marginänderung {getattr(state, 'initMarginChange', '?')}")

    def submit_order(self, order: Order) -> Order:
        mod = self._load()
        action = "BUY" if order.side is Side.BUY else "SELL"
        qty = float(order.qty)
        if order.type is OrderType.MARKET:
            ib_order = mod.MarketOrder(action, qty)
        elif order.type is OrderType.LIMIT:
            ib_order = mod.LimitOrder(action, qty, float(order.limit_price))
        elif order.type is OrderType.STOP:
            ib_order = mod.StopOrder(action, qty, float(order.stop_price))
        else:
            ib_order = mod.StopLimitOrder(action, qty, float(order.limit_price), float(order.stop_price))
        ib_order.tif = "GTC" if order.tif is TimeInForce.GTC else "DAY"
        ib_order.orderRef = order.id
        ib_order.account = self.account_id
        try:
            trade = self.ib.placeOrder(self._contract(order.symbol), ib_order)
            self.ib.sleep(0.5)
        except BrokerError as exc:
            order.status, order.reason = OrderStatus.REJECTED, str(exc)
            return order
        except Exception as exc:
            order.status, order.reason = OrderStatus.REJECTED, f"IBKR: {exc}"
            return order
        self._trades[order.id] = (trade, order)
        self._apply(order, trade)
        return order

    def _apply(self, order: Order, trade) -> None:
        order.broker_order_id = str(trade.order.orderId)
        status = trade.orderStatus.status
        order.status = STATUS_MAP.get(status, OrderStatus.OPEN)
        filled = D(str(trade.orderStatus.filled or 0))
        if order.status is OrderStatus.OPEN and 0 < filled < order.qty:
            order.status = OrderStatus.PARTIALLY_FILLED
        order.filled_qty = filled
        if trade.orderStatus.avgFillPrice:
            order.avg_fill_price = D(str(trade.orderStatus.avgFillPrice))
        if order.status is OrderStatus.REJECTED and trade.log:
            order.reason = str(trade.log[-1].message)
        order.updated_at = self.clock()

    def cancel_order(self, order_id: str) -> None:
        entry = self._trades.get(order_id)
        if entry:
            self.ib.cancelOrder(entry[0].order)

    def cancel_all(self) -> None:
        self.ib.reqGlobalCancel()

    def open_orders(self) -> list[Order]:
        out = []
        for trade in self.ib.openTrades():
            ref = trade.order.orderRef or str(trade.order.orderId)
            entry = self._trades.get(ref)
            if entry:
                out.append(entry[1])
            else:
                o = Order(id=ref, symbol=self._traid_symbol(trade.contract),
                          side=Side.BUY if trade.order.action == "BUY" else Side.SELL,
                          qty=D(str(trade.order.totalQuantity)), tag="extern")
                self._apply(o, trade)
                out.append(o)
        return out

    def poll_order_updates(self) -> list[Order]:
        self.ib.sleep(0)
        changed = []
        for trade, order in self._trades.values():
            if order.status.is_final:
                continue
            before = (order.status, order.filled_qty)
            self._apply(order, trade)
            if (order.status, order.filled_qty) != before:
                changed.append(order)
        return changed

    def poll_fills(self) -> list[Fill]:
        self.ib.sleep(0)
        out = []
        now = self.clock()
        for f in self.ib.fills():
            ex = f.execution
            if ex.execId in self._seen_exec:
                continue
            ts = f.time if isinstance(f.time, datetime) else now
            if self._since and ts < self._since:
                self._seen_exec.add(ex.execId)
                continue
            report = f.commissionReport
            has_commission = report is not None and getattr(report, "execId", "")
            if not has_commission and (now - ts).total_seconds() < 15:
                continue  # Provisionsmeldung abwarten
            self._seen_exec.add(ex.execId)
            fee = D(str(report.commission)) if has_commission and report.commission < 1e8 else ZERO
            out.append(Fill(fill_id=f"ibkr-{ex.execId}", order_id=ex.orderRef or str(ex.orderId),
                            symbol=self._traid_symbol(f.contract), side=Side.BUY if ex.side == "BOT" else Side.SELL,
                            qty=D(str(ex.shares)), price=D(str(ex.price)), fee=cents(abs(fee)), ts=ts))
        return out

    def close_all_positions(self) -> None:
        mod = self._load()
        self.ib.reqGlobalCancel()
        for item in self.ib.portfolio(self.account_id):
            qty = float(item.position)
            if qty == 0:
                continue
            order = mod.MarketOrder("SELL" if qty > 0 else "BUY", abs(qty))
            order.orderRef = "traid-flatten"
            order.account = self.account_id
            contract = item.contract
            if not contract.exchange:
                contract.exchange = self.exchange
            self.ib.placeOrder(contract, order)
        self.ib.sleep(1)
