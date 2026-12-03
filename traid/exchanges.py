"""Handelsplätze je Wert – für die Anzeige „wo wird gehandelt“ und „ist die Börse gerade offen“.

Die Börse wird aus dem Kürzel abgeleitet (Yahoo-Schreibweise): „.DE“ = Xetra, ohne Endung = USA, „BTC-EUR“ = Krypto
rund um die Uhr usw. Für Xetra, USA und Krypto gelten die Handelskalender mit Feiertagen (traid/market_calendar.py);
für die übrigen Börsen nur Wochentage und Uhrzeiten (reine Anzeige – gehandelt wird dort noch nicht).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from .market_calendar import MarketCalendar, get_calendar, trades_around_the_clock

BERLIN = ZoneInfo("Europe/Berlin")


@dataclass(frozen=True)
class Venue:
    key: str          # eindeutiger Schlüssel (auch Kalender: XETRA, NYSE, 24/7, …)
    name: str         # „Xetra“
    country: str      # „Deutschland“
    tz: str
    open_time: time
    close_time: time
    always_open: bool = False

    @property
    def label(self) -> str:
        """„Xetra (Deutschland)“ bzw. „Krypto (rund um die Uhr)“."""
        return f"{self.name} ({self.country})"

    def calendar(self) -> MarketCalendar:
        if self.key in ("XETRA", "NYSE", "24/7"):
            return get_calendar(self.key)
        return MarketCalendar(self.key, self.name, self.tz, self.open_time, self.close_time, self.always_open)

    def hours_berlin(self, day: datetime | None = None) -> str:
        """Handelszeit in deutscher Zeit, z. B. „15:30–22:00 Uhr“ (Sommer-/Winterzeit berücksichtigt)."""
        if self.always_open:
            return "rund um die Uhr"
        day = (day or datetime.now(timezone.utc)).astimezone(ZoneInfo(self.tz)).date()
        zone = ZoneInfo(self.tz)
        start = datetime.combine(day, self.open_time, zone).astimezone(BERLIN)
        end = datetime.combine(day, self.close_time, zone).astimezone(BERLIN)
        return f"{start:%H:%M}–{end:%H:%M} Uhr"


VENUES: dict[str, Venue] = {
    "XETRA": Venue("XETRA", "Xetra", "Deutschland", "Europe/Berlin", time(9, 0), time(17, 30)),
    "FRA": Venue("FRA", "Börse Frankfurt", "Deutschland", "Europe/Berlin", time(8, 0), time(22, 0)),
    "NYSE": Venue("NYSE", "NYSE/Nasdaq", "USA", "America/New_York", time(9, 30), time(16, 0)),
    "LSE": Venue("LSE", "London", "Großbritannien", "Europe/London", time(8, 0), time(16, 30)),
    "EPA": Venue("EPA", "Euronext Paris", "Frankreich", "Europe/Paris", time(9, 0), time(17, 30)),
    "AMS": Venue("AMS", "Euronext Amsterdam", "Niederlande", "Europe/Amsterdam", time(9, 0), time(17, 30)),
    "MIL": Venue("MIL", "Borsa Italiana", "Italien", "Europe/Rome", time(9, 0), time(17, 30)),
    "SIX": Venue("SIX", "SIX Zürich", "Schweiz", "Europe/Zurich", time(9, 0), time(17, 30)),
    "TSE": Venue("TSE", "Tokio", "Japan", "Asia/Tokyo", time(9, 0), time(15, 30)),
    "HKEX": Venue("HKEX", "Hongkong", "China", "Asia/Hong_Kong", time(9, 30), time(16, 0)),
    "ASX": Venue("ASX", "Sydney", "Australien", "Australia/Sydney", time(10, 0), time(16, 0)),
    "TSX": Venue("TSX", "Toronto", "Kanada", "America/Toronto", time(9, 30), time(16, 0)),
    "24/7": Venue("24/7", "Krypto", "rund um die Uhr", "UTC", time(0, 0), time(0, 0), always_open=True),
}

SUFFIX = {".DE": "XETRA", ".F": "FRA", ".L": "LSE", ".PA": "EPA", ".AS": "AMS", ".MI": "MIL", ".SW": "SIX",
          ".T": "TSE", ".HK": "HKEX", ".AX": "ASX", ".TO": "TSX"}


def venue_of(symbol: str) -> Venue:
    """Handelsplatz eines Kürzels (Yahoo-Schreibweise)."""
    s = (symbol or "").upper()
    if trades_around_the_clock(s):
        return VENUES["24/7"]
    for suffix, key in SUFFIX.items():
        if s.endswith(suffix):
            return VENUES[key]
    return VENUES["NYSE"]


def status(venue: Venue, now: datetime | None = None) -> tuple[bool, str]:
    """(offen?, Text) – z. B. (True, „offen bis 17:30“) oder (False, „öffnet Mo 09:00“)."""
    now = now or datetime.now(timezone.utc)
    if venue.always_open:
        return True, "rund um die Uhr"
    cal = venue.calendar()
    if cal.is_open(now):
        _, end = cal.session_bounds(cal.local(now).date())
        return True, f"offen bis {end.astimezone(BERLIN):%H:%M}"
    try:
        nxt = cal.next_open(now).astimezone(BERLIN)
    except RuntimeError:
        return False, "geschlossen"
    today = now.astimezone(BERLIN).date()
    if nxt.date() == today:
        return False, f"öffnet {nxt:%H:%M}"
    if nxt.date() == today + timedelta(days=1):
        return False, f"öffnet morgen {nxt:%H:%M}"
    weekday = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")[nxt.weekday()]
    return False, f"öffnet {weekday} {nxt:%H:%M}"


def venues_for(symbols) -> list[Venue]:
    """Die Handelsplätze einer Werteliste – in fester Reihenfolge, ohne Doppelte."""
    order = list(VENUES)
    found = {venue_of(s).key for s in symbols}
    return [VENUES[k] for k in order if k in found]


def summary(symbols, now: datetime | None = None) -> list[tuple[str, bool, str]]:
    """Für die Kopfzeile: [(Name, offen?, „offen bis 17:30“), …]."""
    return [(v.name, *status(v, now)) for v in venues_for(symbols)]
