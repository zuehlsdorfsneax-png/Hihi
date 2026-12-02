"""Geteilte Kursquelle mit kurzem Zwischenspeicher – für mehrere Depots, die dieselben Werte abfragen.

Mehrere Vergleichsdepots fragen alle paar Minuten dieselben Symbole ab. Statt jede Anfrage an die
Kursquelle zu schicken, merkt sich :class:`SharedProvider` die letzte Antwort je Symbol/Intervall und
liefert Teilbereiche daraus, solange sie frisch genug ist. Thread-sicher.
"""
from __future__ import annotations

import threading
import time
from datetime import datetime, timedelta

from ..models import Bar
from .base import DataProvider, interval_delta


class SharedProvider(DataProvider):
    def __init__(self, inner: DataProvider, ttl: float = 60.0, clock=time.monotonic):
        self.inner = inner
        self.name = inner.name
        self.notice = inner.notice
        self.ttl = ttl
        self.clock = clock
        self._lock = threading.Lock()
        self._cache: dict[tuple[str, str], tuple[float, datetime, datetime, list[Bar]]] = {}
        self.hits = 0
        self.misses = 0

    def history(self, symbol: str, interval: str, start: datetime, end: datetime) -> list[Bar]:
        key = (symbol, interval)
        slack = max(interval_delta(interval), timedelta(minutes=5))
        with self._lock:
            entry = self._cache.get(key)
            if entry is not None:
                fetched, c_start, c_end, bars = entry
                fresh = self.clock() - fetched < self.ttl
                if fresh and c_start <= start + slack and end <= c_end + timedelta(seconds=self.ttl):
                    self.hits += 1
                    return [b for b in bars if start <= b.ts <= end]
            self.misses += 1
        bars = self.inner.history(symbol, interval, start, end)
        with self._lock:
            old = self._cache.get(key)
            # den größeren Zeitraum behalten, wenn die alte Antwort noch frisch ist und früher beginnt
            if old is not None and self.clock() - old[0] < self.ttl and old[1] < start and bars:
                merged = {b.ts: b for b in old[3]}
                merged.update({b.ts: b for b in bars})
                self._cache[key] = (self.clock(), old[1], end, [merged[t] for t in sorted(merged)])
            else:
                self._cache[key] = (self.clock(), start, end, list(bars))
        return bars

    # alles andere unverändert von der eigentlichen Quelle
    def latest_quote(self, symbol):
        return self.inner.latest_quote(symbol)

    def feed_time(self, symbol):
        return self.inner.feed_time(symbol)

    def corporate_actions(self, symbol):
        return self.inner.corporate_actions(symbol)

    def display_name(self, symbol):
        return self.inner.display_name(symbol)
