"""Alpaca Market Data API v2 (US-Aktien). Kostenloser IEX-Feed mit API-Schlüssel."""
from __future__ import annotations

from datetime import datetime, timezone

from ..models import Bar, Quote
from ..money import D, price
from ..net import HttpClient, HttpError
from .base import DataError, DataProvider, mark_final

DATA_URL = "https://data.alpaca.markets"
TIMEFRAME = {"1m": "1Min", "2m": "2Min", "5m": "5Min", "15m": "15Min", "30m": "30Min",
             "1h": "1Hour", "1d": "1Day"}


def _parse_time(text: str) -> datetime:
    text = text.replace("Z", "+00:00")
    if "." in text:
        head, tail = text.split(".", 1)
        frac, _, tz = tail.partition("+")
        text = f"{head}.{frac[:6]}+{tz}" if tz else f"{head}.{frac[:6]}"
    return datetime.fromisoformat(text).astimezone(timezone.utc)


def _rfc3339(ts: datetime) -> str:
    return ts.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class AlpacaDataProvider(DataProvider):
    name = "alpaca"
    notice = "Alpaca Market Data (IEX-Feed kostenlos, SIP mit Abo)."

    def __init__(self, key_id: str, secret: str, feed: str = "iex", http: HttpClient | None = None,
                 clock=None):
        if not key_id or not secret:
            raise DataError("Alpaca-Datenzugang braucht API-Key-ID und Secret")
        self.headers = {"APCA-API-KEY-ID": key_id, "APCA-API-SECRET-KEY": secret}
        self.feed = feed
        self.http = http or HttpClient()
        self.clock = clock or (lambda: datetime.now(timezone.utc))

    def history(self, symbol: str, interval: str, start: datetime, end: datetime) -> list[Bar]:
        bars: list[Bar] = []
        token = None
        while True:
            params = {"timeframe": TIMEFRAME[interval], "start": _rfc3339(start), "end": _rfc3339(end),
                      "limit": 10000, "feed": self.feed, "adjustment": "raw", "page_token": token}
            try:
                data = self.http.get_json(f"{DATA_URL}/v2/stocks/{symbol}/bars", params=params,
                                          headers=self.headers) or {}
            except HttpError as exc:
                raise DataError(f"Alpaca-Daten {symbol}: {exc}") from exc
            for b in data.get("bars") or []:
                o, h, l, c = (price(D(b[k])) for k in ("o", "h", "l", "c"))
                bars.append(Bar(symbol, _parse_time(b["t"]), o, max(h, o, c), min(l, o, c), c,
                                D(b.get("v", 0))))
            token = data.get("next_page_token")
            if not token:
                break
        return mark_final(bars, interval, self.clock())

    def latest_quote(self, symbol: str) -> Quote | None:
        try:
            q = (self.http.get_json(f"{DATA_URL}/v2/stocks/{symbol}/quotes/latest",
                                    params={"feed": self.feed}, headers=self.headers) or {}).get("quote")
            t = (self.http.get_json(f"{DATA_URL}/v2/stocks/{symbol}/trades/latest",
                                    params={"feed": self.feed}, headers=self.headers) or {}).get("trade")
        except HttpError as exc:
            raise DataError(f"Alpaca-Quote {symbol}: {exc}") from exc
        if not t:
            return None
        bid = D(q["bp"]) if q and q.get("bp") else None
        ask = D(q["ap"]) if q and q.get("ap") else None
        return Quote(symbol, _parse_time(t["t"]), price(D(t["p"])), bid, ask)
