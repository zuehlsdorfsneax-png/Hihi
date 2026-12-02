"""Nachrichten-Radar: Schlagzeilen aus dem Internet nach Schlagwörtern („Buzzwords“) durchsuchen.

Quellen sind öffentliche RSS-Feeds (Google News, Cointelegraph, CoinDesk – in den Einstellungen änderbar). Je
Wert (Bitcoin, Ether, …) zählt TRAID die Schlagzeilen der letzten Stunden und sucht
* **Alarm-Wörter** (Hack, Klage, Verbot, Insolvenz …) – Warnung aufs Handy und auf Wunsch 24 Stunden keine
  Neukäufe dieses Werts (Verkaufen bleibt immer erlaubt),
* **Hype-Wörter** (ETF-Zulassung, Rekordhoch, Zuflüsse …) und **Häufungen** (viel mehr Meldungen als sonst) –
  Hinweis.

Warum Schlagzeilen nicht automatisch kaufen: Für Schlagzeilen gibt es keine frei verfügbare Vergangenheit zum
Testen, und wenn eine Meldung im Feed steht, ist der Kurs meist schon gesprungen. Messbare Internet-Signale
(Angst-und-Gier-Index, Wikipedia-Aufmerksamkeit) stehen in ``traid/data/sentiment.py``.
"""
from __future__ import annotations

import logging
import re
import threading
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

log = logging.getLogger(__name__)

UA = {"User-Agent": "TRAID/1.9 (open-source trading tool)"}
MAX_BYTES = 2_000_000

#: Suchbegriffe je Wert (Kleinschreibung, ganze Wörter)
ASSET_WORDS = {
    "BTC": ("bitcoin", "btc"),
    "ETH": ("ethereum", "ether", "eth"),
    "SOL": ("solana",),
    "NDX": ("nasdaq", "nasdaq-100", "nasdaq 100"),
}
#: harte Alarm-Wörter (Sicherheit, Recht, Pleite). Kursbeschreibungen wie „crash“ oder „outflows“ zählen nicht –
#: die sieht die Trendregel ohnehin, und sie stehen in fast jeder Marktmeldung.
DEFAULT_ALARM = ("hack", "hacked", "hacker", "exploit", "exploited", "gehackt", "ban", "banned", "verbot", "verboten",
                 "lawsuit", "sues", "sued", "klage", "verklagt", "insolvency", "insolvent", "insolvenz", "bankruptcy",
                 "bankrott", "pleite", "fraud", "betrug", "delisting", "delisted", "sanction", "sanktion",
                 "crackdown", "seized", "beschlagnahmt", "rug pull", "drained")
DEFAULT_HYPE = ("etf approval", "etf approved", "approves etf", "etf-zulassung", "zugelassen", "all-time high",
                "record high", "rekordhoch", "allzeithoch", "inflows", "zuflüsse", "adoption", "partnership",
                "rally", "surge", "soars", "breakout", "upgrade", "halving", "strategic reserve", "reserve")
DEFAULT_FEEDS = (
    "https://news.google.com/rss/search?q=bitcoin+OR+ethereum+OR+krypto&hl=de&gl=DE&ceid=DE:de",
    "https://news.google.com/rss/search?q=bitcoin+OR+ethereum+OR+crypto&hl=en-US&gl=US&ceid=US:en",
    "https://cointelegraph.com/rss",
    "https://www.coindesk.com/arc/outboundfeeds/rss/",
)


def news_asset(symbol: str) -> str | None:
    """Handelssymbol -> Kürzel im Radar (BTC-EUR/VBTC.DE -> BTC, Nasdaq-ETFs -> NDX)."""
    from .data.sentiment import base_asset
    base = base_asset(symbol)
    if base:
        return base
    s = symbol.upper()
    if s in ("SXRV.DE", "EQQQ.DE", "QQQ", "CNDX.L", "EQQQ.PA"):
        return "NDX"
    return None


@dataclass(frozen=True)
class Headline:
    title: str
    link: str
    source: str
    ts: datetime
    assets: tuple[str, ...]
    alarm: tuple[str, ...]
    hype: tuple[str, ...]

    @property
    def mood(self) -> str:
        if self.alarm and not self.hype:
            return "alarm"
        if self.hype and not self.alarm:
            return "hype"
        return "neutral" if not self.alarm else "gemischt"


def _words_regex(words) -> re.Pattern | None:
    words = [w.strip().lower() for w in words if w and w.strip()]
    if not words:
        return None
    parts = sorted({re.escape(w) for w in words}, key=len, reverse=True)
    return re.compile(r"(?<![\w-])(" + "|".join(parts) + r")(?![\w-])", re.IGNORECASE)


def parse_feed(xml_bytes: bytes, source: str) -> list[tuple[str, str, datetime | None]]:
    """RSS 2.0 oder Atom -> (Titel, Link, Zeit)."""
    root = ET.fromstring(xml_bytes)
    out = []
    for item in root.iter():
        tag = item.tag.rsplit("}", 1)[-1]
        if tag not in ("item", "entry"):
            continue
        title = link = ""
        ts = None
        for child in item:
            ctag = child.tag.rsplit("}", 1)[-1]
            if ctag == "title":
                title = (child.text or "").strip()
            elif ctag == "link":
                link = (child.text or child.get("href") or "").strip()
            elif ctag in ("pubDate", "published", "updated") and ts is None:
                text = (child.text or "").strip()
                try:
                    ts = parsedate_to_datetime(text) if ctag == "pubDate" else datetime.fromisoformat(
                        text.replace("Z", "+00:00"))
                    if ts.tzinfo is None:
                        ts = ts.replace(tzinfo=timezone.utc)
                except (TypeError, ValueError):
                    ts = None
        if title:
            out.append((title, link, ts))
    return out


class NewsRadar:
    """Liest die Feeds (im Hintergrund), merkt sich die Schlagzeilen der letzten 3 Tage und bewertet je Wert."""

    def __init__(self, feeds=DEFAULT_FEEDS, alarm_words=DEFAULT_ALARM, hype_words=DEFAULT_HYPE,
                 extra_assets: dict[str, tuple[str, ...]] | None = None, opener=None, clock=None):
        self.feeds = [f for f in feeds if f]
        self.alarm_re = _words_regex(alarm_words)
        self.hype_re = _words_regex(hype_words)
        self.asset_res = {a: _words_regex(w) for a, w in {**ASSET_WORDS, **(extra_assets or {})}.items()}
        self.opener = opener
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.headlines: deque[Headline] = deque(maxlen=3000)
        self._seen: set[str] = set()
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self.last_poll: datetime | None = None
        self.first_poll: datetime | None = None
        self.errors: list[str] = []

    # -------------------------------------------------------------------------------- Abruf
    def _fetch(self, url: str) -> bytes:
        if self.opener is not None:
            return self.opener(url)
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.read(MAX_BYTES)

    def classify(self, title: str, link: str, source: str, ts: datetime) -> Headline:
        text = title.lower()
        assets = tuple(a for a, rx in self.asset_res.items() if rx and rx.search(text))
        alarm = tuple(sorted({m.lower() for m in self.alarm_re.findall(text)})) if self.alarm_re else ()
        hype = tuple(sorted({m.lower() for m in self.hype_re.findall(text)})) if self.hype_re else ()
        return Headline(title, link, source, ts, assets, alarm, hype)

    def poll(self) -> list[Headline]:
        """Alle Feeds einmal abrufen. Liefert die NEUEN Schlagzeilen (bereits bekannte werden übersprungen)."""
        now = self.clock()
        new: list[Headline] = []
        errors = []
        for url in self.feeds:
            source = urllib.parse.urlparse(url).netloc
            try:
                items = parse_feed(self._fetch(url), source)
            except Exception as exc:
                errors.append(f"{source}: {exc}")
                continue
            for title, link, ts in items:
                key = (link or title).strip().lower()
                if not key or key in self._seen:
                    continue
                self._seen.add(key)
                ts = ts or now
                if ts > now + timedelta(minutes=5):
                    ts = now
                if now - ts > timedelta(days=3):
                    continue
                new.append(self.classify(title, link, source, ts))
        with self._lock:
            self.headlines.extend(sorted(new, key=lambda h: h.ts))
            cutoff = now - timedelta(days=3)
            while self.headlines and self.headlines[0].ts < cutoff:
                self.headlines.popleft()
        if len(self._seen) > 20000:
            self._seen = {(h.link or h.title).strip().lower() for h in self.headlines}
        self.errors = errors
        self.last_poll = now
        self.first_poll = self.first_poll or now
        return new

    def poll_async(self, callback=None) -> bool:
        """Im Hintergrund abrufen (blockiert den Handel nie). False = Abruf läuft schon."""
        if self._thread is not None and self._thread.is_alive():
            return False

        def work():
            try:
                found = self.poll()
                if callback:
                    callback(found)
            except Exception:                         # Radar darf den Handel nie stören
                log.exception("Nachrichten-Radar fehlgeschlagen")
        self._thread = threading.Thread(target=work, name="news-radar", daemon=True)
        self._thread.start()
        return True

    # -------------------------------------------------------------------------------- Auswertung
    def recent(self, hours: float = 24, asset: str | None = None) -> list[Headline]:
        cutoff = self.clock() - timedelta(hours=hours)
        with self._lock:
            items = [h for h in self.headlines if h.ts >= cutoff and (asset is None or asset in h.assets)]
        return sorted(items, key=lambda h: h.ts, reverse=True)

    def summary(self, asset: str, hours: float = 6) -> dict:
        """Meldungen, Alarm- und Hype-Treffer der letzten ``hours`` Stunden; „Häufung“ = Meldungen pro Stunde im
        Vergleich zum Schnitt der letzten 3 Tage."""
        now = self.clock()
        with self._lock:
            mine = [h for h in self.headlines if asset in h.assets]
        recent = [h for h in mine if h.ts >= now - timedelta(hours=hours)]
        span = max((now - min((h.ts for h in mine), default=now)).total_seconds() / 3600, hours)
        per_hour_now = len(recent) / hours
        # Häufung erst nach einem Tag Radar-Verlauf (beim ersten Abruf liefern die Feeds nur Frisches)
        history_ok = self.first_poll is not None and now - self.first_poll >= timedelta(hours=24)
        per_hour_avg = len(mine) / span if mine and history_ok else 0.0
        return {"asset": asset, "count": len(recent), "alarm": sum(1 for h in recent if h.alarm),
                "hype": sum(1 for h in recent if h.hype),
                "spike": (per_hour_now / per_hour_avg) if per_hour_avg > 0 else 0.0,
                "alarm_words": sorted({w for h in recent for w in h.alarm}),
                "hype_words": sorted({w for h in recent for w in h.hype})}
