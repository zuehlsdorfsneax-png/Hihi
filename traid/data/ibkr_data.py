"""Kurse direkt von Interactive Brokers (TWS / IB Gateway) – Xetra in Echtzeit statt ~15 Min. verzögert.

Voraussetzungen: TWS oder IB Gateway läuft (wie für den Broker), API aktiv und ein Marktdaten-Abo für die
Börse (z. B. „Deutsche Börse Xetra“ im IBKR-Kundenportal; ohne Abo liefert IBKR keine oder nur
verzögerte Kurse – TRAID meldet das verständlich).

Die Kursquelle nutzt eine eigene API-Verbindung (Client-ID + 50), damit Broker und Kurse sich nicht
in die Quere kommen. Sie funktioniert auch im Testbetrieb mit virtuellem Geld.
"""
from __future__ import annotations

import asyncio
from datetime import date, datetime, time, timedelta, timezone

from ..brokers.base import BrokerError
from ..brokers.ibkr import qualify_stock
from ..models import Bar
from ..money import D, price
from .base import DataError, DataProvider, interval_delta, mark_final

BAR_SIZE = {"1m": "1 min", "2m": "2 mins", "5m": "5 mins", "15m": "15 mins", "30m": "30 mins", "1h": "1 hour",
            "1d": "1 day"}
#: IBKR-Fehlercodes ohne Marktdaten-Abo bzw. ohne Berechtigung
NO_DATA_HINT = ("IBKR liefert keine Kurse – meist fehlt das Marktdaten-Abo für diese Börse (Kundenportal → "
                "Einstellungen → Marktdaten-Abonnements, z. B. „Deutsche Börse Xetra“) oder TWS ist nicht verbunden.")


def duration_for(start: datetime, end: datetime, interval: str) -> str:
    """IBKR-Zeitraumangabe (``durationStr``) für [start, end]."""
    seconds = max(int((end - start).total_seconds()), 60)
    if interval != "1d" and seconds <= 86400:
        return f"{seconds} S"
    days = seconds // 86400 + 1
    if days <= 365:
        return f"{days} D"
    return f"{min(days // 365 + 1, 30)} Y"


class IBKRDataProvider(DataProvider):
    name = "ibkr"
    notice = "Interactive Brokers – Echtzeitkurse (Marktdaten-Abo nötig)"

    def __init__(self, host: str, port: int, client_id: int, calendar, exchange: str = "SMART",
                 primary_exchange: str = "IBIS", currency: str = "EUR", ib=None, ib_module=None, clock=None):
        self.host, self.port, self.client_id = host, port, client_id
        self.calendar = calendar
        self.exchange, self.primary_exchange, self.currency = exchange, primary_exchange, currency
        self.ib = ib
        self._mod = ib_module
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self._contracts: dict = {}
        self._names: dict[str, str] = {}
        self._feed: dict[str, datetime] = {}

    # ------------------------------------------------------------------ Verbindung
    def _connect(self):
        if self._mod is None:
            try:
                import ib_async  # type: ignore
            except ImportError as exc:
                raise DataError("IBKR-Kurse: Paket ib_async fehlt (in der EXE enthalten)") from exc
            self._mod = ib_async
        if self.ib is not None and self.ib.isConnected():
            return
        import warnings
        try:
            with warnings.catch_warnings():          # ib_async braucht eine Schleife in diesem Thread
                warnings.simplefilter("ignore", DeprecationWarning)
                loop = asyncio.get_event_loop()
            if loop.is_closed():
                raise RuntimeError
        except RuntimeError:
            asyncio.set_event_loop(asyncio.new_event_loop())
        if self.ib is None:
            self.ib = self._mod.IB()
        try:
            self.ib.connect(self.host, self.port, clientId=self.client_id, timeout=15, readonly=True)
            self.ib.reqMarketDataType(1)          # Echtzeit; ohne Abo meldet IBKR einen Fehler
        except Exception as exc:
            raise DataError(f"IBKR-Kurse: keine Verbindung zu {self.host}:{self.port} ({exc}). Läuft TWS/IB "
                            "Gateway mit aktivierter API?") from exc

    def close(self) -> None:
        if self.ib is not None:
            try:
                self.ib.disconnect()
            except Exception:
                pass

    def _contract(self, symbol: str):
        if symbol not in self._contracts:
            try:
                self._contracts[symbol] = qualify_stock(self.ib, self._mod, symbol, self.exchange,
                                                        self.primary_exchange, self.currency)
            except BrokerError as exc:
                raise DataError(str(exc)) from exc
        return self._contracts[symbol]

    # ------------------------------------------------------------------ Kurse
    def _bar_ts(self, raw) -> datetime:
        if isinstance(raw, datetime):
            return raw if raw.tzinfo else raw.replace(tzinfo=timezone.utc)
        if isinstance(raw, date):     # Tageskerze: Beginn der Handelssitzung
            if self.calendar is not None:
                return self.calendar.session_bounds(raw)[0].astimezone(timezone.utc)
            return datetime.combine(raw, time(0, 0), timezone.utc)
        return datetime.fromtimestamp(int(raw), timezone.utc)

    def history(self, symbol: str, interval: str, start: datetime, end: datetime) -> list[Bar]:
        if interval not in BAR_SIZE:
            raise DataError(f"IBKR: Intervall {interval} nicht unterstützt")
        self._connect()
        contract = self._contract(symbol)
        now = self.clock()
        try:
            raw = self.ib.reqHistoricalData(contract, endDateTime="" if end >= now - timedelta(minutes=1) else end,
                                            durationStr=duration_for(start, min(end, now), interval),
                                            barSizeSetting=BAR_SIZE[interval], whatToShow="TRADES", useRTH=True,
                                            formatDate=2, keepUpToDate=False)
        except Exception as exc:
            raise DataError(f"IBKR {symbol}: {exc}. {NO_DATA_HINT}") from exc
        if not raw:
            raise DataError(f"IBKR {symbol}: keine Kurse. {NO_DATA_HINT}")
        bars = []
        for b in raw:
            ts = self._bar_ts(b.date)
            if not (start <= ts <= end):
                continue
            o, h, low, c = (price(D(str(x))) for x in (b.open, b.high, b.low, b.close))
            if min(o, h, low, c) <= 0:
                continue
            bars.append(Bar(symbol, ts, o, h, low, c, int(max(float(b.volume or 0), 0))))
        if interval == "1d" and self.calendar is not None:
            out = []
            for b in bars:
                close = self.calendar.session_bounds(self.calendar.session_date(b.ts))[1]
                final = now >= close
                out.append(b if b.final == final else Bar(b.symbol, b.ts, b.open, b.high, b.low, b.close,
                                                          b.volume, final))
            bars = out
        else:
            bars = mark_final(bars, interval, now)
        if bars:
            self._feed[symbol] = now                    # Echtzeit: Datenstand = jetzt
        return bars

    def feed_time(self, symbol: str) -> datetime | None:
        return self._feed.get(symbol)

    def display_name(self, symbol: str) -> str | None:
        if symbol in self._names:
            return self._names[symbol]
        try:
            details = self.ib.reqContractDetails(self._contract(symbol)) if self.ib is not None else []
        except Exception:
            details = []
        name = getattr(details[0], "longName", "") if details else ""
        if name:
            self._names[symbol] = name
        return name or None
