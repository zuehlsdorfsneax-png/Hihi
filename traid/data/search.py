"""Wertpapiersuche: Name eintippen (z. B. „Apple“) → Symbol, Börse, Währung (Yahoo-Suche, ohne Schlüssel).

Bevorzugt werden Handelsplätze in Euro (Xetra ``.DE`` vor Frankfurt ``.F`` usw.), weil TRAID im
Testbetrieb und bei deutschen Brokern in Euro rechnet. Vor dem Übernehmen prüft :func:`check_symbol`,
ob es Kurse gibt und in welcher Währung.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from ..net import HttpClient, HttpError
from .base import DataError

SEARCH_URL = "https://query1.finance.yahoo.com/v1/finance/search"
CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/"
KINDS = {"EQUITY": "Aktie", "ETF": "ETF", "CRYPTOCURRENCY": "Krypto", "MUTUALFUND": "Fonds", "INDEX": "Index"}
#: Reihenfolge der bevorzugten Börsen (Euro zuerst)
EXCHANGE_RANK = {"GER": 0, "FRA": 1, "STU": 2, "MUN": 3, "DUS": 4, "HAM": 5, "BER": 6, "AMS": 7, "PAR": 8,
                 "MIL": 9, "CCC": 10, "NMS": 20, "NYQ": 21, "NGM": 22, "PCX": 23}


@dataclass
class SearchHit:
    symbol: str
    name: str
    exchange: str          # Anzeige, z. B. "XETRA"
    exchange_code: str     # Yahoo-Kürzel, z. B. "GER"
    kind: str              # Aktie | ETF | Krypto | Fonds

    @property
    def tax_kind(self) -> str:
        """Steuerliche Einordnung für den Steuer-Rechner (ETF: vorsichtig ohne Teilfreistellung)."""
        return {"Aktie": "aktie", "Krypto": "privat"}.get(self.kind, "fonds")


def search(query: str, http: HttpClient | None = None, limit: int = 12) -> list[SearchHit]:
    query = query.strip()
    if len(query) < 2:
        return []
    http = http or HttpClient(timeout=10, retries=1)
    try:
        data = http.get_json(SEARCH_URL, params={"q": query, "quotesCount": 20, "newsCount": 0,
                                                 "lang": "de-DE", "region": "DE"}) or {}
    except HttpError as exc:
        raise DataError(f"Suche fehlgeschlagen: {exc}") from exc
    hits = []
    for q in data.get("quotes", []):
        kind = KINDS.get(q.get("quoteType", ""))
        symbol = q.get("symbol")
        if not kind or kind == "Index" or not symbol:
            continue
        hits.append(SearchHit(symbol, (q.get("longname") or q.get("shortname") or symbol).strip(),
                              q.get("exchDisp") or q.get("exchange", ""), q.get("exchange", ""), kind))
    hits.sort(key=lambda h: (EXCHANGE_RANK.get(h.exchange_code, 50)))
    return hits[:limit]


def check_symbol(symbol: str, http: HttpClient | None = None) -> dict:
    """Prüft, ob es Tageskurse gibt. Rückgabe: {symbol, name, currency, last, days}."""
    http = http or HttpClient(timeout=10, retries=1)
    now = datetime.now(timezone.utc)
    try:
        data = http.get_json(CHART_URL + symbol, params={"interval": "1d", "period1": int((now - timedelta(days=400))
                                                                                        .timestamp()),
                                                         "period2": int(now.timestamp())}) or {}
    except HttpError as exc:
        raise DataError(f"{symbol}: keine Kurse ({exc})") from exc
    result = ((data.get("chart") or {}).get("result") or [None])[0]
    if not result:
        raise DataError(f"{symbol}: keine Kurse gefunden")
    meta = result.get("meta") or {}
    closes = [c for c in (((result.get("indicators") or {}).get("quote") or [{}])[0].get("close") or [])
              if c is not None]
    if not closes:
        raise DataError(f"{symbol}: keine Kurse gefunden")
    return {"symbol": symbol, "name": meta.get("longName") or meta.get("shortName") or symbol,
            "currency": meta.get("currency", ""), "last": closes[-1], "days": len(closes)}
