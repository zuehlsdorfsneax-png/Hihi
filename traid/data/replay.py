"""Wiedergabe-Kursquelle für die Zeitreise und die Live-Simulation: gibt zu jedem (künstlichen) Zeitpunkt nur das
heraus, was damals schon bekannt war.

* Tageskerzen sind erst nach Sitzungsende fertig – während der Sitzung gibt es nur den Eröffnungskurs.
* Xetra-Kurse kommen wie bei Yahoo ~15 Minuten verzögert.
* Krypto: Tageskerze 00:00–24:00 UTC.
* Optional (Zeitreise „wie im echten Leben“): ein zufälliger, aber zur Tageskerze passender Kursverlauf innerhalb
  des Tages – von der Eröffnung zum Schluss, nie über Tageshoch oder unter Tagestief.

So entscheidet TRAID in der Zeitreise genau wie im Live-Betrieb – ohne Blick in die Zukunft.
"""
from __future__ import annotations

import bisect
from datetime import datetime, timedelta

from ..models import Bar
from .base import DataProvider


class ReplayProvider(DataProvider):
    name = "replay"
    notice = "Zeitreise: historische Kurse, Tag für Tag freigegeben"

    def __init__(self, bars: dict[str, list[Bar]], calendars: dict, clock, names: dict[str, str] | None = None,
                 intraday=None):
        self.bars = bars
        self.ts = {s: [b.ts for b in v] for s, v in bars.items()}
        self.cal = calendars
        self.clock = clock
        self.names = names or {}
        #: optional (Zeitreise „wie im echten Leben“): Kursverlauf innerhalb des Tages statt nur Eröffnungskurs
        self.intraday = intraday

    def _session(self, symbol: str, bar: Bar) -> tuple[datetime, datetime]:
        if "-" in symbol:
            return bar.ts, bar.ts + timedelta(days=1)
        cal = self.cal["us" if bar.ts.hour >= 12 else "de"]
        return cal.session_bounds(cal.session_date(bar.ts))

    def _running(self, symbol: str, b: Bar, asof: datetime) -> Bar:
        """Laufende Sitzung: ohne Tagesverlauf nur der Eröffnungskurs, sonst der Kurs zu diesem Moment."""
        if self.intraday is None:
            return Bar(symbol, b.ts, b.open, b.open, b.open, b.open, b.volume, final=False)
        start, end = self._session(symbol, b)
        frac = (asof - start).total_seconds() / max((end - start).total_seconds(), 1.0)
        price, high, low = self.intraday.at(symbol, b, frac)
        return Bar(symbol, b.ts, b.open, high, low, price, b.volume, final=False)

    def _session_end(self, symbol: str, bar: Bar) -> datetime:
        if "-" in symbol:                                   # Krypto: Tageskerze 00:00–24:00 UTC
            return bar.ts + timedelta(days=1)
        cal = self.cal["us" if bar.ts.hour >= 12 else "de"]
        return cal.session_bounds(cal.session_date(bar.ts))[1]

    def feed_time(self, symbol):
        now = self.clock()
        return now - timedelta(minutes=15) if symbol.endswith(".DE") else now

    def history(self, symbol, interval, start, end):
        if symbol not in self.bars:
            return []
        now = min(end, self.clock())
        asof = self.feed_time(symbol)
        series = self.bars[symbol]
        i0 = bisect.bisect_left(self.ts[symbol], start)
        out = []
        for b in series[i0:]:
            if b.ts > now:
                break
            if b.ts > asof:                                 # Kursquelle hängt hinterher (Xetra ~15 Min.)
                break
            if self._session_end(symbol, b) <= asof:
                out.append(b)
            else:                                           # laufende Sitzung (Eröffnungs- bzw. aktueller Kurs)
                out.append(self._running(symbol, b, asof))
        return out

    def last_close(self, symbol: str) -> float | None:
        """Letzter bekannter Schlusskurs (für den Vergleich „einfach halten“)."""
        bars = self.history(symbol, "1d", self.clock() - timedelta(days=10), self.clock())
        final = [b for b in bars if b.final]
        return float(final[-1].close) if final else None

    def display_name(self, symbol: str) -> str | None:
        return self.names.get(symbol)
