"""Yahoo-Finance-Chartdaten (inoffizielle, öffentliche Schnittstelle, kein Schlüssel nötig).

* Deutsche Aktien auf Xetra: Symbol mit ``.DE`` (z. B. ``SAP.DE``, ``BMW.DE``),
  US-Aktien ohne Endung (``AAPL``), Krypto ``BTC-EUR``.
* Kurse können je Börse verzögert sein. Die Schnittstelle ist nicht offiziell
  dokumentiert und darf nur im Rahmen der Yahoo-Nutzungsbedingungen (privat)
  verwendet werden. Für Echtgeld besser die Kurse des Brokers verwenden.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from ..models import Bar, Quote
from ..money import D, price
from ..net import HttpClient, HttpError
from .base import DataError, DataProvider, interval_delta, mark_final

BASE = "https://query1.finance.yahoo.com/v8/finance/chart/"
YAHOO_INTERVAL = {"1m": "1m", "2m": "2m", "5m": "5m", "15m": "15m", "30m": "30m", "1h": "60m", "1d": "1d"}
MAX_LOOKBACK = {"1m": 29, "2m": 59, "5m": 59, "15m": 59, "30m": 59, "1h": 729, "1d": 365 * 30}
MAX_SPAN = {"1m": 7}


class YahooProvider(DataProvider):
    name = "yahoo"
    notice = ("Yahoo Finance (inoffiziell, kostenlos, teils verzögert) – nur privat nutzen, "
              "Nutzungsbedingungen beachten.")

    def __init__(self, http: HttpClient | None = None, clock=None):
        self.http = http or HttpClient(timeout=15, retries=2)
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self._quotes: dict[str, Quote] = {}

    def _fetch(self, symbol: str, interval: str, start: datetime, end: datetime) -> list[Bar]:
        params = {
            "interval": YAHOO_INTERVAL[interval],
            "period1": int(start.timestamp()),
            "period2": int(end.timestamp()),
            "includePrePost": "false",
            "events": "div,splits",
        }
        try:
            data = self.http.get_json(BASE + symbol, params=params)
        except HttpError as exc:
            raise DataError(f"Yahoo {symbol}: {exc}") from exc
        chart = (data or {}).get("chart") or {}
        if chart.get("error"):
            raise DataError(f"Yahoo {symbol}: {chart['error'].get('description', chart['error'])}")
        results = chart.get("result") or []
        if not results:
            return []
        res = results[0]
        meta = res.get("meta") or {}
        if meta.get("regularMarketPrice") and meta.get("regularMarketTime"):
            self._quotes[symbol] = Quote(symbol, datetime.fromtimestamp(meta["regularMarketTime"], timezone.utc),
                                         price(D(meta["regularMarketPrice"])))
        stamps = res.get("timestamp") or []
        quote = ((res.get("indicators") or {}).get("quote") or [{}])[0]
        bars: list[Bar] = []
        for i, t in enumerate(stamps):
            try:
                o, h, l, c = (quote.get(k, [None] * len(stamps))[i] for k in ("open", "high", "low", "close"))
                if None in (o, h, l, c):
                    continue
                o, h, l, c = (price(D(float(x))) for x in (o, h, l, c))
                if min(o, h, l, c) <= 0:
                    continue
                # Rundungsungenauigkeiten der Quelle glätten
                h = max(h, o, c)
                l = min(l, o, c)
                v = quote.get("volume", [None] * len(stamps))[i]
                ts = datetime.fromtimestamp(int(t), timezone.utc)
                bars.append(Bar(symbol, ts, o, h, l, c, D(int(v)) if v is not None else None))
            except (TypeError, ValueError, IndexError):
                continue
        # Doppelte Zeitstempel (Yahoo liefert den laufenden Balken manchmal doppelt)
        dedup: dict[datetime, Bar] = {}
        for b in bars:
            dedup[b.ts] = b
        return [dedup[k] for k in sorted(dedup)]

    def history(self, symbol: str, interval: str, start: datetime, end: datetime) -> list[Bar]:
        now = self.clock()
        oldest = now - timedelta(days=MAX_LOOKBACK[interval])
        start = max(start, oldest)
        if start >= end:
            return []
        span = timedelta(days=MAX_SPAN.get(interval, 100000))
        bars: list[Bar] = []
        cursor = start
        while cursor < end:
            chunk_end = min(cursor + span, end)
            bars.extend(self._fetch(symbol, interval, cursor, chunk_end))
            cursor = chunk_end
        dedup = {b.ts: b for b in bars}
        out = [dedup[k] for k in sorted(dedup)]
        return mark_final(out, interval, min(now, end + interval_delta(interval)))

    def latest_quote(self, symbol: str) -> Quote | None:
        return self._quotes.get(symbol)
