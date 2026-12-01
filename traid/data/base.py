"""Schnittstelle für Kursquellen."""
from __future__ import annotations

import hashlib
from abc import ABC, abstractmethod
from datetime import datetime, timedelta

from ..models import Bar, Quote

INTERVAL_SECONDS = {
    "1m": 60, "2m": 120, "5m": 300, "15m": 900, "30m": 1800, "1h": 3600, "1d": 86400,
}


def interval_delta(interval: str) -> timedelta:
    try:
        return timedelta(seconds=INTERVAL_SECONDS[interval])
    except KeyError as exc:
        raise ValueError(f"Unbekanntes Intervall: {interval}") from exc


class DataError(RuntimeError):
    pass


class DataProvider(ABC):
    name: str = "data"
    #: Kurze Lizenz-/Nutzungsnotiz für die Oberfläche
    notice: str = ""

    @abstractmethod
    def history(self, symbol: str, interval: str, start: datetime, end: datetime) -> list[Bar]:
        """Abgeschlossene Balken im Zeitraum [start, end]."""

    def recent(self, symbol: str, interval: str, count: int, now: datetime) -> list[Bar]:
        """Die letzten ``count`` Balken bis ``now`` (letzter Balken evtl. nicht final)."""
        span = interval_delta(interval) * count
        if interval == "1d":
            span = timedelta(days=int(count * 1.6) + 7)
        else:
            # kurze Abfragen im Live-Betrieb, längere für die Aufwärmphase (Wochenende überbrücken)
            span = max(span * 3, timedelta(days=4 if count <= 10 else 6))
        bars = self.history(symbol, interval, now - span, now)
        return bars[-count:]

    def latest_quote(self, symbol: str) -> Quote | None:
        return None

    def feed_time(self, symbol: str) -> datetime | None:
        """Datenstand der Quelle (None = unbekannt, dann gilt die Uhr)."""
        return None

    def corporate_actions(self, symbol: str) -> list:
        """Bekannte Dividenden/Splits (CorporateAction), sofern die Quelle sie liefert."""
        return []

    def display_name(self, symbol: str) -> str | None:
        """Klarname des Wertpapiers, falls die Quelle ihn kennt."""
        return None


def mark_final(bars: list[Bar], interval: str, now: datetime) -> list[Bar]:
    """Markiert Balken, deren Zeitraum noch nicht abgelaufen ist, als nicht final."""
    delta = interval_delta(interval)
    out = []
    for b in bars:
        final = b.ts + delta <= now
        out.append(b if b.final == final else Bar(b.symbol, b.ts, b.open, b.high, b.low, b.close, b.volume, final))
    return out


def data_hash(bars_by_symbol: dict[str, list[Bar]]) -> str:
    h = hashlib.sha256()
    for symbol in sorted(bars_by_symbol):
        for b in bars_by_symbol[symbol]:
            h.update(f"{symbol};{b.ts.isoformat()};{b.open};{b.high};{b.low};{b.close};{b.volume}\n".encode())
    return h.hexdigest()[:16]
