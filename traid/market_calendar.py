"""Handelskalender für Xetra, NYSE/Nasdaq und 24/7-Märkte (Krypto).

Feiertage werden regelbasiert berechnet (Ostern, US-Bundesfeiertage mit
Ersatztagen). Zusätzliche Schließtage lassen sich in den Einstellungen
eintragen. Bei Broker-Betrieb hat die Uhr des Brokers Vorrang.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from functools import lru_cache
from zoneinfo import ZoneInfo


def easter_sunday(year: int) -> date:
    """Gaußsche Osterformel (gregorianisch, anonymer Algorithmus)."""
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = ((h + l - 7 * m + 114) % 31) + 1
    return date(year, month, day)


def _nth_weekday(year: int, month: int, weekday: int, n: int) -> date:
    first = date(year, month, 1)
    offset = (weekday - first.weekday()) % 7
    return first + timedelta(days=offset + 7 * (n - 1))


def _last_weekday(year: int, month: int, weekday: int) -> date:
    nxt = date(year + (month == 12), month % 12 + 1, 1)
    last = nxt - timedelta(days=1)
    return last - timedelta(days=(last.weekday() - weekday) % 7)


def _observed(day: date) -> date:
    if day.weekday() == 5:
        return day - timedelta(days=1)
    if day.weekday() == 6:
        return day + timedelta(days=1)
    return day


@lru_cache(maxsize=64)
def xetra_holidays(year: int) -> frozenset[date]:
    easter = easter_sunday(year)
    return frozenset({
        date(year, 1, 1),
        easter - timedelta(days=2),   # Karfreitag
        easter + timedelta(days=1),   # Ostermontag
        date(year, 5, 1),
        date(year, 12, 24),
        date(year, 12, 25),
        date(year, 12, 26),
        date(year, 12, 31),
    })


@lru_cache(maxsize=64)
def nyse_holidays(year: int) -> frozenset[date]:
    days = {
        _nth_weekday(year, 1, 0, 3),            # Martin Luther King Jr. Day
        _nth_weekday(year, 2, 0, 3),            # Presidents' Day
        easter_sunday(year) - timedelta(days=2),  # Good Friday
        _last_weekday(year, 5, 0),              # Memorial Day
        _observed(date(year, 7, 4)),            # Independence Day
        _nth_weekday(year, 9, 0, 1),            # Labor Day
        _nth_weekday(year, 11, 3, 4),           # Thanksgiving
        _observed(date(year, 12, 25)),          # Christmas
    }
    new_year = date(year, 1, 1)
    if new_year.weekday() != 5:                 # Samstag wird nicht nachgeholt
        days.add(_observed(new_year))
    if year >= 2022:
        days.add(_observed(date(year, 6, 19)))  # Juneteenth
    return frozenset(days)


@dataclass
class MarketCalendar:
    key: str
    name: str
    tz: str
    open_time: time
    close_time: time
    always_open: bool = False
    extra_holidays: set[date] = field(default_factory=set)

    @property
    def zone(self) -> ZoneInfo:
        return ZoneInfo(self.tz)

    def local(self, ts: datetime) -> datetime:
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        return ts.astimezone(self.zone)

    def session_date(self, ts: datetime) -> date:
        return self.local(ts).date()

    def is_holiday(self, day: date) -> bool:
        if day in self.extra_holidays:
            return True
        if self.key == "XETRA":
            return day in xetra_holidays(day.year)
        if self.key == "NYSE":
            return day in nyse_holidays(day.year)
        return False

    def is_trading_day(self, day: date) -> bool:
        if self.always_open:
            return True
        return day.weekday() < 5 and not self.is_holiday(day)

    def session_bounds(self, day: date) -> tuple[datetime, datetime]:
        zone = self.zone
        if self.always_open:
            start = datetime.combine(day, time(0, 0), zone)
            return start, start + timedelta(days=1)
        return (datetime.combine(day, self.open_time, zone),
                datetime.combine(day, self.close_time, zone))

    def is_open(self, ts: datetime) -> bool:
        if self.always_open:
            return True
        local = self.local(ts)
        if not self.is_trading_day(local.date()):
            return False
        start, end = self.session_bounds(local.date())
        return start <= local < end

    def minutes_to_close(self, ts: datetime) -> float | None:
        """Minuten bis Handelsschluss der laufenden Sitzung (None = geschlossen/24/7)."""
        if self.always_open or not self.is_open(ts):
            return None
        _, end = self.session_bounds(self.local(ts).date())
        return (end - self.local(ts)).total_seconds() / 60

    def next_open(self, ts: datetime) -> datetime:
        if self.always_open:
            return ts
        local = self.local(ts)
        day = local.date()
        for _ in range(15):
            if self.is_trading_day(day):
                start, _ = self.session_bounds(day)
                if local < start:
                    return start.astimezone(timezone.utc)
            day += timedelta(days=1)
            local = datetime.combine(day, time(0, 0), self.zone)
        raise RuntimeError("Keine Handelssitzung in den nächsten 15 Tagen gefunden")


MARKETS: dict[str, MarketCalendar] = {
    "XETRA": MarketCalendar("XETRA", "Xetra (Frankfurt)", "Europe/Berlin", time(9, 0), time(17, 30)),
    "NYSE": MarketCalendar("NYSE", "NYSE / Nasdaq", "America/New_York", time(9, 30), time(16, 0)),
    "24/7": MarketCalendar("24/7", "Rund um die Uhr (Krypto)", "UTC", time(0, 0), time(0, 0), always_open=True),
}


def get_calendar(key: str, extra_holidays: list[str] | None = None) -> MarketCalendar:
    try:
        base = MARKETS[key]
    except KeyError as exc:
        raise ValueError(f"Unbekannter Markt: {key}") from exc
    cal = MarketCalendar(base.key, base.name, base.tz, base.open_time, base.close_time, base.always_open)
    for text in extra_holidays or []:
        cal.extra_holidays.add(date.fromisoformat(text))
    return cal


def trades_around_the_clock(symbol: str) -> bool:
    """Krypto (z. B. BTC-EUR, ETH-USD) wird rund um die Uhr gehandelt – unabhängig von Börsenzeiten."""
    s = symbol.upper()
    return "-" in s and s.rsplit("-", 1)[1] in ("EUR", "USD", "USDT", "USDC", "GBP", "CHF")
