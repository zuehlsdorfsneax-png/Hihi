"""Stimmung und Aufmerksamkeit im Internet als Tageswerte – „Buzz“ messbar gemacht.

* **Krypto-Angst-und-Gier-Index** (alternative.me): 0 = extreme Angst … 100 = extreme Gier. Er fasst
  Social-Media-Erwähnungen, Google-Suchtrends, Schwankung, Momentum und Bitcoin-Dominanz zusammen.
  Täglich seit 01.02.2018, kostenlos, ohne Schlüssel.
* **Wikipedia-Seitenaufrufe** (Wikimedia): wie viele Menschen einen Artikel (z. B. „Bitcoin“) aufrufen – ein Maß
  für Aufmerksamkeit/Hype. Täglich seit 01.07.2015, kostenlos, ohne Schlüssel.

Anders als Schlagzeilen haben beide eine lange, frei verfügbare Vergangenheit – deshalb lassen sich Regeln
damit im Backtest prüfen. Werte werden nur bis einschließlich des Vortags bzw. des Tages verwendet, an dem sie
schon veröffentlicht waren (kein Blick in die Zukunft).
"""
from __future__ import annotations

import csv
import json
import logging
import threading
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

log = logging.getLogger(__name__)

UA = {"User-Agent": "TRAID/1.9 (open-source trading tool)"}
FNG = "FNG"
#: Wikipedia-Artikel je Krypto-Kürzel (englische Wikipedia hat die meisten Aufrufe)
WIKI_ARTICLES = {"BTC": "Bitcoin", "ETH": "Ethereum", "SOL": "Solana_(blockchain_platform)"}
#: Xetra-ETNs, die einem Kryptowert folgen (IBKR)
ETN_BASE = {"VBTC.DE": "BTC", "ZETH.DE": "ETH"}


def base_asset(symbol: str) -> str | None:
    """BTC-EUR -> BTC, VBTC.DE -> BTC; sonst None."""
    s = symbol.upper()
    if s in ETN_BASE:
        return ETN_BASE[s]
    if "-" in s and s.rsplit("-", 1)[1] in ("EUR", "USD", "USDT", "USDC", "GBP", "CHF"):
        return s.rsplit("-", 1)[0]
    return None


def wiki_series(symbol: str) -> str | None:
    base = base_asset(symbol)
    return f"WIKI_{base}" if base in WIKI_ARTICLES else None


class SentimentStore:
    """Tageswerte je Reihe (z. B. FNG, WIKI_BTC) im Speicher."""

    def __init__(self):
        self._series: dict[str, dict[date, float]] = {}
        self._sorted: dict[str, list[date]] = {}
        self._lock = threading.Lock()

    def set(self, name: str, values: dict[date, float]) -> None:
        with self._lock:
            self._series[name] = dict(values)
            self._sorted[name] = sorted(values)

    def has(self, name: str) -> bool:
        return bool(self._series.get(name))

    def last_day(self, name: str) -> date | None:
        days = self._sorted.get(name)
        return days[-1] if days else None

    def value(self, name: str, day: date, max_age_days: int = 3) -> float | None:
        """Letzter Wert an oder vor ``day`` (höchstens ``max_age_days`` alt)."""
        values = self._series.get(name)
        if not values:
            return None
        for back in range(max_age_days + 1):
            v = values.get(day - timedelta(days=back))
            if v is not None:
                return v
        return None

    def mean(self, name: str, day: date, days: int) -> float | None:
        """Durchschnitt der letzten ``days`` Tage bis einschließlich ``day`` (None bei zu wenig Daten)."""
        values = self._series.get(name)
        if not values:
            return None
        got = [values[d] for d in (day - timedelta(days=i) for i in range(days)) if d in values]
        if len(got) < days * 0.8:
            return None
        return sum(got) / len(got)

    def clear(self) -> None:
        with self._lock:
            self._series.clear()
            self._sorted.clear()


#: gemeinsamer Speicher für Strategien (Backtest und Live)
SENTIMENT = SentimentStore()
#: Forschung/Wiederholung: nur vorhandene Werte nutzen, nichts aus dem Netz nachladen
OFFLINE = False


# ---------------------------------------------------------------------------------------------- Dateien
def read_csv(path: Path) -> dict[date, float]:
    out: dict[date, float] = {}
    with open(path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            key = "value" if "value" in row else "views"
            try:
                out[date.fromisoformat(row["date"])] = float(row[key])
            except (KeyError, ValueError):
                continue
    return out


def write_csv(path: Path, values: dict[date, float], column: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["date", column])
        for d in sorted(values):
            w.writerow([d.isoformat(), int(values[d]) if float(values[d]).is_integer() else values[d]])
    tmp.replace(path)


def load_folder(folder: Path, store: SentimentStore = SENTIMENT) -> list[str]:
    """FNG.csv und WIKI_<Kürzel>.csv aus einem Ordner laden (Forschung, Cache)."""
    loaded = []
    folder = Path(folder)
    if (folder / "FNG.csv").exists():
        store.set(FNG, read_csv(folder / "FNG.csv"))
        loaded.append(FNG)
    for base, article in WIKI_ARTICLES.items():
        for name in (f"WIKI_{base}.csv", f"WIKI_{article.split('_')[0]}.csv"):
            if (folder / name).exists():
                store.set(f"WIKI_{base}", read_csv(folder / name))
                loaded.append(f"WIKI_{base}")
                break
    return loaded


# ---------------------------------------------------------------------------------------------- Abruf
def _get_json(url: str, opener=None, timeout: float = 30):
    if opener is not None:
        return opener(url)
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as resp:
        return json.load(resp)


def fetch_fng(opener=None) -> dict[date, float]:
    data = _get_json("https://api.alternative.me/fng/?limit=0&format=json", opener)["data"]
    return {datetime.fromtimestamp(int(d["timestamp"]), timezone.utc).date(): float(d["value"]) for d in data}


def fetch_wiki(article: str, start: date, end: date, opener=None) -> dict[date, float]:
    url = ("https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user/"
           f"{article}/daily/{start:%Y%m%d}/{end:%Y%m%d}")
    items = _get_json(url, opener).get("items", [])
    out = {}
    for it in items:
        ts = it["timestamp"]
        out[date(int(ts[:4]), int(ts[4:6]), int(ts[6:8]))] = float(it["views"])
    return out


def refresh(cache_dir: Path, symbols: list[str], store: SentimentStore = SENTIMENT, opener=None,
            today: date | None = None, wiki: bool = True) -> tuple[list[str], list[str]]:
    """Cache laden und fehlende Tage nachladen. Liefert (geladene Reihen, Fehlermeldungen).

    Netzfehler sind nicht schlimm: Strategien behandeln fehlende Werte als „neutral“."""
    if OFFLINE:
        return [n for n in [FNG, *(f"WIKI_{b}" for b in WIKI_ARTICLES)] if store.has(n)], []
    cache_dir = Path(cache_dir)
    today = today or datetime.now(timezone.utc).date()
    errors: list[str] = []
    if not store.has(FNG):
        load_folder(cache_dir, store)
    if store.last_day(FNG) is None or store.last_day(FNG) < today - timedelta(days=1):
        try:
            values = fetch_fng(opener)
            if values:
                write_csv(cache_dir / "FNG.csv", values, "value")
                store.set(FNG, values)
        except Exception as exc:
            errors.append(f"Angst-und-Gier-Index nicht abrufbar ({exc})")
    for base in sorted({b for b in (base_asset(s) for s in symbols) if b in WIKI_ARTICLES}) if wiki else []:
        name = f"WIKI_{base}"
        last = store.last_day(name)
        if last is not None and last >= today - timedelta(days=2):
            continue
        start = (last + timedelta(days=1)) if last else date(2015, 7, 1)
        try:
            new = fetch_wiki(WIKI_ARTICLES[base], start, today, opener)
            merged = {**(store._series.get(name) or {}), **new}
            if merged:
                write_csv(cache_dir / f"{name}.csv", merged, "views")
                store.set(name, merged)
        except Exception as exc:
            errors.append(f"Wikipedia-Aufrufe {WIKI_ARTICLES[base]} nicht abrufbar ({exc})")
    loaded = [n for n in [FNG, *(f"WIKI_{b}" for b in WIKI_ARTICLES)] if store.has(n)]
    return loaded, errors
