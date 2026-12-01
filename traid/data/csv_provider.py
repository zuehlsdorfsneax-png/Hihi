"""CSV-Import (Fahrplan S. 8) mit Prüfung und Quarantäne fehlerhafter Zeilen.

Akzeptierte Formate
-------------------
1. Fahrplan-Format (Semikolon):
   ``instrument_id;session_date;open;high;low;close;volume;currency``
2. Allgemeines Format (Komma oder Semikolon) mit Kopfzeile, z. B.
   ``Date,Open,High,Low,Close,Volume`` (Yahoo/Stooq-Export) oder
   ``timestamp;open;high;low;close;volume``. Das Symbol kommt dann aus dem
   Dateinamen oder dem Parameter ``symbol``.
"""
from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path

from ..market_calendar import MarketCalendar
from ..models import Bar
from ..money import D
from .base import DataProvider


@dataclass
class ImportResult:
    bars: dict[str, list[Bar]] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)       # Quarantäne: Zeile + Grund
    duplicates: int = 0
    currency: str | None = None

    @property
    def count(self) -> int:
        return sum(len(v) for v in self.bars.values())


ALIASES = {
    "symbol": ("instrument_id", "symbol", "ticker", "isin"),
    "ts": ("session_date", "date", "datetime", "timestamp", "time", "datum"),
    "open": ("open", "eröffnung", "eroeffnung"),
    "high": ("high", "hoch"),
    "low": ("low", "tief"),
    "close": ("close", "schluss", "adj_close_unused"),
    "volume": ("volume", "volumen"),
    "currency": ("currency", "währung", "waehrung"),
}


def _find(header: list[str], key: str) -> int | None:
    lower = [h.strip().lower() for h in header]
    for alias in ALIASES[key]:
        if alias in lower:
            return lower.index(alias)
    return None


def _parse_number(text: str, decimal_comma: bool):
    text = text.strip()
    if text in ("", "null", "NaN", "nan", "None", "-"):
        raise ValueError("leer/NaN")
    if decimal_comma:
        text = text.replace(".", "").replace(",", ".")
    value = D(text)
    if not value.is_finite():
        raise ValueError("unendlich")
    return value


def _parse_ts(text: str, calendar: MarketCalendar | None) -> datetime:
    text = text.strip()
    if len(text) == 10:
        day = date.fromisoformat(text)
        if calendar:
            start, _ = calendar.session_bounds(day)
            return start.astimezone(timezone.utc)
        return datetime(day.year, day.month, day.day, tzinfo=timezone.utc)
    if text.isdigit():
        return datetime.fromtimestamp(int(text), tz=timezone.utc)
    ts = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=calendar.zone if calendar else timezone.utc)
    return ts.astimezone(timezone.utc)


def parse_csv(text: str, symbol: str | None = None, calendar: MarketCalendar | None = None,
              expected_currency: str | None = None) -> ImportResult:
    result = ImportResult()
    first = text.splitlines()[0] if text.strip() else ""
    delimiter = ";" if first.count(";") >= first.count(",") and ";" in first else ","
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    try:
        header = next(reader)
    except StopIteration:
        result.errors.append("Datei ist leer")
        return result
    idx = {k: _find(header, k) for k in ALIASES}
    missing = [k for k in ("ts", "open", "high", "low", "close") if idx[k] is None]
    if missing:
        result.errors.append(f"Pflichtspalten fehlen: {', '.join(missing)} (Kopfzeile: {header})")
        return result
    if idx["symbol"] is None and not symbol:
        result.errors.append("Kein Symbol: Spalte instrument_id fehlt und kein Symbol angegeben")
        return result
    decimal_comma = delimiter == ";" and "," in text[len(first):len(first) + 2000]
    seen: set[tuple[str, datetime]] = set()
    for line_no, row in enumerate(reader, start=2):
        if not row or all(not c.strip() for c in row):
            continue
        try:
            sym = row[idx["symbol"]].strip() if idx["symbol"] is not None else symbol
            if not sym:
                raise ValueError("Symbol leer")
            ts = _parse_ts(row[idx["ts"]], calendar)
            o, h, l, c = (_parse_number(row[idx[k]], decimal_comma) for k in ("open", "high", "low", "close"))
            vol = None
            if idx["volume"] is not None and idx["volume"] < len(row):
                try:
                    vol = _parse_number(row[idx["volume"]], decimal_comma)
                except ValueError:
                    vol = None
            if idx["currency"] is not None and idx["currency"] < len(row):
                cur = row[idx["currency"]].strip()
                if expected_currency and cur and cur != expected_currency:
                    raise ValueError(f"Währung {cur} statt {expected_currency}")
                result.currency = result.currency or cur
            bar = Bar(sym, ts, o, h, l, c, vol)
            bar.validate()
        except (ValueError, IndexError) as exc:
            result.errors.append(f"Zeile {line_no}: {exc}")
            continue
        key = (sym, ts)
        if key in seen:
            result.duplicates += 1
            continue
        seen.add(key)
        result.bars.setdefault(sym, []).append(bar)
    for sym in result.bars:
        result.bars[sym].sort(key=lambda b: b.ts)
    return result


def load_csv(path: str | Path, symbol: str | None = None, calendar: MarketCalendar | None = None,
             expected_currency: str | None = None) -> ImportResult:
    path = Path(path)
    text = path.read_text(encoding="utf-8-sig")
    return parse_csv(text, symbol or path.stem.upper(), calendar, expected_currency)


class CSVProvider(DataProvider):
    name = "csv"
    notice = "Lokale CSV-Datei – Nutzungsrechte der Daten selbst prüfen."

    def __init__(self, path: str | Path, calendar: MarketCalendar | None = None, symbol: str | None = None):
        self.result = load_csv(path, symbol, calendar)

    def history(self, symbol: str, interval: str, start: datetime, end: datetime) -> list[Bar]:
        return [b for b in self.result.bars.get(symbol, []) if start <= b.ts <= end]

    def symbols(self) -> list[str]:
        return sorted(self.result.bars)
