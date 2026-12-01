"""Yahoo-Finance-Chartdaten (inoffizielle, öffentliche Schnittstelle, kein Schlüssel nötig).

* Deutsche Aktien auf Xetra: Symbol mit ``.DE`` (z. B. ``SAP.DE``, ``BMW.DE``),
  US-Aktien ohne Endung (``AAPL``), Krypto ``BTC-EUR``.
* Kurse können je Börse verzögert sein. Die Schnittstelle ist nicht offiziell
  dokumentiert und darf nur im Rahmen der Yahoo-Nutzungsbedingungen (privat)
  verwendet werden. Für Echtgeld besser die Kurse des Brokers verwenden.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from ..models import Bar, CorporateAction, Quote
from ..money import D, price
from ..net import HttpClient, HttpError
from .base import DataError, DataProvider, interval_delta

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
        # je Symbol: (Datenstand der Quelle, Beginn und Ende der aktuellen Handelssitzung)
        self._feed: dict[str, tuple[datetime | None, datetime | None, datetime | None]] = {}
        self._names: dict[str, str] = {}
        self._actions: dict[str, dict[tuple, CorporateAction]] = {}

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
        feed_time = None
        if meta.get("regularMarketPrice") and meta.get("regularMarketTime"):
            feed_time = datetime.fromtimestamp(meta["regularMarketTime"], timezone.utc)
            self._quotes[symbol] = Quote(symbol, feed_time, price(D(meta["regularMarketPrice"])))
        events = res.get("events") or {}
        book = self._actions.setdefault(symbol, {})
        for item in (events.get("dividends") or {}).values():
            try:
                ts = datetime.fromtimestamp(int(item["date"]), timezone.utc)
                book[("dividend", ts)] = CorporateAction(symbol, ts, "dividend", D(str(item["amount"])))
            except (KeyError, TypeError, ValueError):
                continue
        for item in (events.get("splits") or {}).values():
            try:
                ratio = D(str(item["numerator"])) / D(str(item["denominator"]))
                ts = datetime.fromtimestamp(int(item["date"]), timezone.utc)
                if ratio > 0 and ratio != 1:
                    book[("split", ts)] = CorporateAction(symbol, ts, "split", ratio)
            except (KeyError, TypeError, ValueError, ArithmeticError):
                continue
        name = meta.get("longName") or meta.get("shortName")
        if name:
            self._names[symbol] = str(name)
        regular = (meta.get("currentTradingPeriod") or {}).get("regular") or {}
        start_ts = datetime.fromtimestamp(regular["start"], timezone.utc) if regular.get("start") else None
        end_ts = datetime.fromtimestamp(regular["end"], timezone.utc) if regular.get("end") else None
        self._feed[symbol] = (feed_time, start_ts, end_ts)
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
        return self._finalize(symbol, interval, out, now)

    def _finalize(self, symbol: str, interval: str, bars: list[Bar], now: datetime) -> list[Bar]:
        """Markiert abgeschlossene Balken – gemessen am Datenstand der Quelle, nicht an der Uhr.

        * Yahoo liefert Xetra-Kurse ca. 15 Minuten verzögert: ein Balken ist erst fertig,
          wenn der Datenstand der Quelle sein Ende erreicht hat.
        * Der laufende Balken hat einen "krummen" Zeitstempel (z. B. 13:39 bei 5m) –
          er ist nie final und dient nur als aktueller Kurs.
        * Tageskerzen sind erst nach Ende der Handelssitzung final.
        """
        feed_time, sess_start, sess_end = self._feed.get(symbol, (None, None, None))
        in_session = sess_start is not None and sess_end is not None and sess_start <= now < sess_end
        asof = feed_time if (in_session and feed_time) else now
        delta = interval_delta(interval)
        step = int(delta.total_seconds())
        out = []
        for b in bars:
            if interval == "1d":
                if sess_start is not None and sess_end is not None:
                    # Kerze der laufenden (oder heute noch kommenden) Sitzung ist erst nach Sitzungsende fertig
                    final = not (b.ts >= sess_start - timedelta(hours=12) and now < sess_end)
                else:
                    final = b.ts + delta <= now
            else:
                aligned = int(b.ts.timestamp()) % step == 0
                final = aligned and b.ts + delta <= asof
            out.append(b if b.final == final else Bar(b.symbol, b.ts, b.open, b.high, b.low, b.close, b.volume, final))
        return out

    def display_name(self, symbol: str) -> str | None:
        return self._names.get(symbol)

    def corporate_actions(self, symbol: str) -> list[CorporateAction]:
        return sorted(self._actions.get(symbol, {}).values(), key=lambda a: a.ts)

    def feed_time(self, symbol: str) -> datetime | None:
        """Zeitpunkt des letzten Kurses laut Quelle (bei Xetra ca. 15 Min. hinter der Uhr)."""
        return self._feed.get(symbol, (None, None, None))[0]

    def latest_quote(self, symbol: str) -> Quote | None:
        return self._quotes.get(symbol)
