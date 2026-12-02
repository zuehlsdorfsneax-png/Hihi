"""Krypto-Kurse direkt von Kraken (öffentlich, ohne Schlüssel, Echtzeit, rund um die Uhr).

Kraken liefert je Abfrage höchstens die letzten 720 Kerzen (Tageskerzen ≈ 2 Jahre). Für ältere
Zeiträume – z. B. die mehrjährige Aufwärmphase des Autopiloten – ergänzt TRAID automatisch
Yahoo-Kurse (``BTC-EUR``), die bis auf kleine Abweichungen denselben Markt abbilden.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from ..brokers.symbols import to_kraken
from ..models import Bar, Quote
from ..money import D, price
from ..net import HttpClient, HttpError
from .base import DataError, DataProvider, mark_final

API = "https://api.kraken.com/0/public"
INTERVAL_MIN = {"1m": 1, "5m": 5, "15m": 15, "30m": 30, "1h": 60, "1d": 1440}


class KrakenDataProvider(DataProvider):
    name = "kraken"
    notice = "Kraken – Krypto-Kurse in Echtzeit (ältere Kurse ergänzt aus Yahoo)"

    def __init__(self, quote: str = "EUR", http: HttpClient | None = None, fallback: DataProvider | None = None,
                 clock=None, use_fallback: bool = True):
        self.quote = quote
        self.http = http or HttpClient(timeout=15, retries=2)
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self._fallback = fallback
        self._use_fallback = use_fallback
        self._feed: dict[str, datetime] = {}

    def _get(self, method: str, params: dict) -> dict:
        try:
            out = self.http.get_json(f"{API}/{method}", params=params) or {}
        except HttpError as exc:
            raise DataError(f"Kraken: {exc}") from exc
        if out.get("error"):
            raise DataError("Kraken: " + "; ".join(out["error"]))
        return out.get("result") or {}

    def _fallback_provider(self) -> DataProvider | None:
        if not self._use_fallback:
            return None
        if self._fallback is None:
            from .yahoo import YahooProvider
            self._fallback = YahooProvider()
        return self._fallback

    def history(self, symbol: str, interval: str, start: datetime, end: datetime) -> list[Bar]:
        if interval not in INTERVAL_MIN:
            raise DataError(f"Kraken: Intervall {interval} nicht verfügbar (1m, 5m, 15m, 30m, 1h, 1d)")
        try:
            pair = to_kraken(symbol)
        except ValueError as exc:
            raise DataError(str(exc)) from exc
        result = self._get("OHLC", {"pair": pair, "interval": INTERVAL_MIN[interval],
                                    "since": int((start - timedelta(seconds=1)).timestamp())})
        rows = next((v for k, v in result.items() if k != "last"), [])
        bars = []
        for r in rows:
            ts = datetime.fromtimestamp(int(r[0]), timezone.utc)
            if not (start <= ts <= end):
                continue
            o, h, low, c = (price(D(str(x))) for x in r[1:5])
            bars.append(Bar(symbol, ts, o, h, low, c, int(float(r[6]))))
        now = self.clock()
        bars = mark_final(bars, interval, now)
        if bars:
            self._feed[symbol] = now
        # ältere Kurse (Kraken liefert nur die letzten 720 Kerzen) aus Yahoo ergänzen
        first = bars[0].ts if bars else end
        fb = self._fallback_provider()
        if fb is not None and start < first - timedelta(days=1):
            try:
                older = [b for b in fb.history(symbol, interval, start, first) if b.ts < first and b.final]
            except DataError:
                older = []
            bars = older + bars
        return bars

    def latest_quote(self, symbol: str) -> Quote | None:
        try:
            result = self._get("Ticker", {"pair": to_kraken(symbol)})
        except (DataError, ValueError):
            return None
        t = next(iter(result.values()), None)
        if not t:
            return None
        return Quote(symbol, self.clock(), D(t["c"][0]), D(t["b"][0]), D(t["a"][0]))

    def feed_time(self, symbol: str) -> datetime | None:
        return self._feed.get(symbol)
