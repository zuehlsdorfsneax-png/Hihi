"""Übersetzung zwischen TRAID-/Yahoo-Symbolen und Broker-Symbolen.

TRAID verwendet Yahoo-Schreibweise (``EUNL.DE`` = Xetra, ``AAPL`` = USA, ``BTC-EUR`` = Krypto).
Interactive Brokers kennt dasselbe Wertpapier als ``EUNL`` an der Börse ``IBIS`` (Xetra) bzw.
``IBIS2`` (Xetra-ETF-Segment), Kraken Bitcoin als ``XBT``.
"""
from __future__ import annotations

from dataclasses import dataclass

#: Yahoo-Endung -> (mögliche IBKR-Hauptbörsen, Währung)
IBKR_SUFFIX = {
    ".DE": (("IBIS", "IBIS2"), "EUR"),          # Xetra (Aktien, ETFs/ETCs)
    ".F": (("FWB", "FWB2"), "EUR"),             # Frankfurt
    ".SG": (("SWB", "SWB2"), "EUR"),            # Stuttgart
    ".AS": (("AEB",), "EUR"),                   # Amsterdam
    ".PA": (("SBF",), "EUR"),                   # Paris
    ".MI": (("BVME", "BVME.ETF"), "EUR"),       # Mailand
    ".L": (("LSE", "LSEETF"), "GBP"),           # London
    ".SW": (("EBS",), "CHF"),                   # Zürich
}
US_EXCHANGES = ("NASDAQ", "NYSE", "ARCA", "BATS", "AMEX")
#: Börse -> Yahoo-Endung (für die Rückübersetzung von Positionen und Ausführungen)
IBKR_REVERSE = {ex: suffix for suffix, (exs, _) in IBKR_SUFFIX.items() for ex in exs}


@dataclass(frozen=True)
class IBKRSymbol:
    symbol: str
    exchanges: tuple[str, ...]
    currency: str


def to_ibkr(symbol: str, default_exchange: str = "IBIS", default_currency: str = "EUR") -> IBKRSymbol:
    s = symbol.strip().upper()
    if s.endswith("-EUR") or s.endswith("-USD"):
        raise ValueError(f"{symbol}: Krypto-Direktanlagen handelt TRAID über Kraken, nicht über IBKR")
    if s.startswith("^"):
        raise ValueError(f"{symbol}: Indizes sind nicht handelbar – einen ETF darauf wählen")
    for suffix, (exchanges, ccy) in IBKR_SUFFIX.items():
        if s.endswith(suffix):
            base = s[: -len(suffix)]
            return IBKRSymbol(base.replace("-", " "), exchanges, ccy)
    if "." in s:
        raise ValueError(f"{symbol}: Börsenendung wird für IBKR nicht unterstützt")
    # ohne Endung: US-Wert (Yahoo) – oder ausdrücklich eingestellte Börse
    if default_currency == "USD" or default_exchange in US_EXCHANGES:
        return IBKRSymbol(s.replace("-", " "), (default_exchange,) + tuple(e for e in US_EXCHANGES
                                                                          if e != default_exchange), "USD")
    return IBKRSymbol(s, (default_exchange,), default_currency)


def from_ibkr(symbol: str, primary_exchange: str = "", currency: str = "") -> str:
    """IBKR-Kontrakt -> TRAID-Symbol (Yahoo-Schreibweise)."""
    suffix = IBKR_REVERSE.get((primary_exchange or "").upper())
    base = symbol.replace(" ", "-")
    if suffix:
        return base + suffix
    if currency == "EUR":
        return base + ".DE"
    return base


#: Kraken: Yahoo-Krypto-Symbol -> Kraken-Paar (REST-Namen)
KRAKEN_ASSETS = {"BTC": "XBT", "ETH": "ETH", "SOL": "SOL", "XRP": "XRP", "ADA": "ADA", "DOT": "DOT",
                 "LTC": "LTC", "LINK": "LINK", "DOGE": "XDG", "AVAX": "AVAX", "MATIC": "MATIC"}


def to_kraken(symbol: str) -> str:
    """``BTC-EUR`` -> ``XBTEUR`` (Kraken akzeptiert diese Kurzform für Abfragen und Aufträge)."""
    s = symbol.strip().upper()
    if "-" not in s:
        raise ValueError(f"{symbol}: Kraken-Werte bitte als BASIS-WÄHRUNG angeben, z. B. BTC-EUR")
    base, quote = s.split("-", 1)
    return KRAKEN_ASSETS.get(base, base) + quote


def from_kraken(pair: str, quote: str = "EUR") -> str:
    """``XBTEUR``/``XXBTZEUR`` -> ``BTC-EUR``."""
    p = pair.upper()
    if p.endswith("Z" + quote) and len(p) > 4 + len(quote):
        p = p[: -len(quote) - 1] + quote
    base = p[: -len(quote)] if p.endswith(quote) else p
    if len(base) == 4 and base[0] in "XZ" and base[1:] in ("XBT", "ETH", "XDG", "LTC", "XRP"):
        base = base[1:]
    reverse = {v: k for k, v in KRAKEN_ASSETS.items()}
    return f"{reverse.get(base, base)}-{quote}"
