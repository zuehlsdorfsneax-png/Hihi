"""Synthetische Kurse (geometrische Brownsche Bewegung) – für Demo, Offline-Betrieb und Tests.

Die Kurse sind deterministisch: gleicher Seed + gleiches Symbol + gleicher
Zeitpunkt ergeben immer denselben Kurs. Dadurch passen Aufwärmphase und
Live-Abfragen zusammen. ACHTUNG: Das sind keine echten Marktdaten.
"""
from __future__ import annotations

import math
import zlib
from datetime import date, datetime, timedelta, timezone

import numpy as np

from ..market_calendar import MarketCalendar
from ..models import Bar
from ..money import D, price
from .base import DataProvider, interval_delta

ANCHOR = date(2015, 1, 1)
HORIZON_DAYS = 365 * 30


class SyntheticProvider(DataProvider):
    name = "synthetic"
    notice = "Synthetische Demo-Kurse – keine echten Marktdaten."

    def __init__(self, calendar: MarketCalendar, seed: int = 173, start_price: float = 100.0,
                 annual_vol: float = 0.25, annual_drift: float = 0.06):
        self.calendar = calendar
        self.seed = seed
        self.start_price = start_price
        self.annual_vol = annual_vol
        self.annual_drift = annual_drift
        self._daily_cache: dict[str, np.ndarray] = {}
        self._bar_cache: dict[tuple, list[Bar]] = {}

    def _sym_seed(self, symbol: str) -> int:
        return (zlib.crc32(symbol.encode()) ^ (self.seed * 2654435761)) & 0xFFFFFFFF

    def _daily_opens(self, symbol: str) -> np.ndarray:
        cached = self._daily_cache.get(symbol)
        if cached is not None:
            return cached
        rng = np.random.default_rng(self._sym_seed(symbol))
        sigma = self.annual_vol / math.sqrt(365)
        mu = self.annual_drift / 365 - 0.5 * sigma ** 2
        # Regimewechsel: Trendphasen und Seitwärtsphasen
        regime = np.repeat(rng.normal(0, 0.0005, HORIZON_DAYS // 60 + 1), 60)[:HORIZON_DAYS]
        returns = rng.normal(mu, sigma, HORIZON_DAYS) + regime
        start = self.start_price * (0.5 + (self._sym_seed(symbol) % 1000) / 500)
        opens = start * np.exp(np.cumsum(returns))
        self._daily_cache[symbol] = opens
        return opens

    def _open_for(self, symbol: str, day: date) -> float:
        idx = (day - ANCHOR).days
        opens = self._daily_opens(symbol)
        idx = max(0, min(idx, len(opens) - 1))
        return float(opens[idx])

    def _day_bars(self, symbol: str, day: date, interval: str) -> list[Bar]:
        start, end = self.calendar.session_bounds(day)
        start_utc, end_utc = start.astimezone(timezone.utc), end.astimezone(timezone.utc)
        o0 = self._open_for(symbol, day)
        rng = np.random.default_rng(self._sym_seed(symbol) + day.toordinal() * 7919)
        daily_sigma = self.annual_vol / math.sqrt(252)
        if interval == "1d":
            steps = 26
        else:
            steps = max(1, int((end_utc - start_utc) / interval_delta(interval)))
        sub = 4  # Unterschritte für High/Low
        step_sigma = daily_sigma / math.sqrt(steps * sub)
        path = o0 * np.exp(np.cumsum(rng.normal(0, step_sigma, steps * sub)))
        path = np.concatenate([[o0], path])
        bars = []
        if interval == "1d":
            o, c = path[0], path[-1]
            bars.append(self._bar(symbol, start_utc, o, path.max(), path.min(), c, rng))
            return bars
        delta = interval_delta(interval)
        for i in range(steps):
            seg = path[i * sub:(i + 1) * sub + 1]
            ts = start_utc + delta * i
            bars.append(self._bar(symbol, ts, seg[0], seg.max(), seg.min(), seg[-1], rng))
        return bars

    @staticmethod
    def _bar(symbol, ts, o, h, l, c, rng) -> Bar:
        o, h, l, c = price(D(float(o))), price(D(float(h))), price(D(float(l))), price(D(float(c)))
        h = max(h, o, c)
        l = min(l, o, c)
        vol = D(int(rng.integers(1_000, 50_000)))
        return Bar(symbol, ts, o, h, l, c, vol)

    def history(self, symbol: str, interval: str, start: datetime, end: datetime) -> list[Bar]:
        delta = interval_delta(interval)
        bars: list[Bar] = []
        day = self.calendar.session_date(start) - timedelta(days=1)
        last_day = self.calendar.session_date(end)
        while day <= last_day:
            if self.calendar.is_trading_day(day):
                key = (symbol, day, interval)
                if key not in self._bar_cache:
                    if len(self._bar_cache) > 64:
                        self._bar_cache.pop(next(iter(self._bar_cache)))
                    self._bar_cache[key] = self._day_bars(symbol, day, interval)
                for b in self._bar_cache[key]:
                    if b.ts >= start and b.ts + delta <= end + timedelta(seconds=1):
                        bars.append(b)
                    elif b.ts >= start and b.ts <= end:
                        # laufender Balken
                        bars.append(Bar(b.symbol, b.ts, b.open, b.high, b.low, b.close, b.volume, final=False))
            day += timedelta(days=1)
        return bars
