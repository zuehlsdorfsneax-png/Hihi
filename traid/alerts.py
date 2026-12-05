"""Alarme (Version 4.0): TRAID meldet sich, wenn eine selbst gesetzte Grenze erreicht ist.

Arten:
* ``depot_unter`` / ``depot_ueber`` – Depotwert fällt unter / steigt über einen Betrag;
* ``tagesverlust`` – Depot hat heute mehr als x % verloren (gilt jeden Tag neu);
* ``kurs_unter`` / ``kurs_ueber`` – Kurs eines Werts fällt unter / steigt über einen Preis.

Ein Alarm meldet sich einmal (Fenster, Windows-Hinweis und – falls eingerichtet – Handy) und ist dann erledigt;
„Tagesverlust“ wird am nächsten Tag wieder scharf. Welche Alarme schon ausgelöst haben, steht in ``alarme.json`` im
Kontoordner – so meldet sich ein Alarm auch nach einem Neustart nicht doppelt. Alarme handeln nie selbst."""
from __future__ import annotations

import json
import logging
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from .money import fmt_money, fmt_pct, fmt_price

log = logging.getLogger(__name__)

KINDS = {
    "depot_unter": "Depotwert fällt unter {v}",
    "depot_ueber": "Depotwert steigt über {v}",
    "tagesverlust": "Tagesverlust größer als {p}",
    "kurs_unter": "{s} fällt unter {v}",
    "kurs_ueber": "{s} steigt über {v}",
}
MAX_ALERTS = 20


def key_of(alert: dict) -> str:
    return f"{alert['kind']}|{alert.get('symbol', '')}|{alert['value']}"


def label_of(alert: dict, ccy: str = "EUR") -> str:
    kind, value = alert["kind"], float(alert["value"])
    return KINDS[kind].format(v=fmt_money(value, ccy) if kind.startswith("depot") else fmt_price(Decimal(str(value))),
                              p=fmt_pct(value / 100, digits=1), s=alert.get("symbol", ""))


def clean_alerts(raw) -> list[dict]:
    """Eingaben der Oberfläche prüfen. Fehler → ValueError mit verständlichem Text."""
    if not isinstance(raw, list):
        raise ValueError("Alarme: Liste erwartet")
    out, seen = [], set()
    for item in raw:
        if not isinstance(item, dict):
            raise ValueError("Alarme: ungültiger Eintrag")
        kind = str(item.get("kind", ""))
        if kind not in KINDS:
            raise ValueError(f"Unbekannte Alarm-Art: {kind}")
        try:
            value = float(item.get("value"))
        except (TypeError, ValueError):
            raise ValueError("Bitte eine Zahl als Grenze eingeben.") from None
        if not 0 < value < 1e12 or (kind == "tagesverlust" and value >= 100):
            raise ValueError("Die Grenze muss größer als 0 sein (Tagesverlust: unter 100 %).")
        symbol = str(item.get("symbol", "") or "").strip().upper() if kind.startswith("kurs") else ""
        if kind.startswith("kurs") and not symbol:
            raise ValueError("Bei Kurs-Alarmen bitte einen Wert wählen.")
        alert = {"kind": kind, "value": round(value, 6), "symbol": symbol}
        if key_of(alert) in seen:
            continue
        seen.add(key_of(alert))
        alert["label"] = label_of(alert)
        out.append(alert)
    if len(out) > MAX_ALERTS:
        raise ValueError(f"Höchstens {MAX_ALERTS} Alarme.")
    return out


class AlertWatch:
    """Prüft die Alarme eines Kontos und merkt sich, was schon gemeldet wurde."""

    def __init__(self, path: Path | None):
        self.path = path
        self.fired: dict[str, str] = {}
        if path is not None:
            try:
                self.fired = {str(k): str(v) for k, v in json.loads(path.read_text(encoding="utf-8")).items()}
            except (OSError, ValueError, AttributeError):
                self.fired = {}

    def _save(self) -> None:
        if self.path is None:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.fired, ensure_ascii=False, indent=1), encoding="utf-8")
        except OSError:
            log.warning("Alarm-Zustand konnte nicht gespeichert werden", exc_info=True)

    def check(self, alerts: list[dict], equity, day_start, prices: dict, now: datetime, ccy: str = "EUR",
              names: dict | None = None) -> list[tuple[dict, str]]:
        """Neu ausgelöste Alarme als [(Alarm, Meldung)]."""
        today = now.astimezone().date().isoformat()
        out = []
        changed = False
        for alert in alerts or []:
            try:
                kind, limit = alert["kind"], float(alert["value"])
            except (KeyError, TypeError, ValueError):
                continue
            key = key_of(alert)
            done = self.fired.get(key)
            if done and (kind != "tagesverlust" or done == today):
                continue
            text = None
            if kind == "depot_unter" and equity is not None and float(equity) < limit:
                text = f"Depotwert {fmt_money(equity, ccy)} – unter deiner Grenze {fmt_money(limit, ccy)}."
            elif kind == "depot_ueber" and equity is not None and float(equity) > limit:
                text = f"Depotwert {fmt_money(equity, ccy)} – über deiner Grenze {fmt_money(limit, ccy)}."
            elif kind == "tagesverlust" and equity is not None and day_start:
                loss = 1 - float(equity) / float(day_start)
                if loss * 100 > limit:
                    text = (f"Heute {fmt_pct(-loss, True, 1)} ({fmt_money(Decimal(str(equity)) - Decimal(str(day_start)), ccy, True)})"
                            f" – mehr als deine Grenze von {fmt_pct(limit / 100, digits=1)}.")
            elif kind.startswith("kurs"):
                symbol = alert.get("symbol", "")
                price = prices.get(symbol)
                if price is not None:
                    name = (names or {}).get(symbol) or symbol
                    p = float(price)
                    if (kind == "kurs_unter" and p < limit) or (kind == "kurs_ueber" and p > limit):
                        word = "unter" if kind == "kurs_unter" else "über"
                        text = f"{name}: Kurs {fmt_price(Decimal(str(p)))} – {word} deiner Grenze " \
                               f"{fmt_price(Decimal(str(limit)))}."
            if text:
                self.fired[key] = today
                changed = True
                out.append((alert, text))
        if changed:
            self._save()
        return out

    def status(self, alerts: list[dict]) -> list[dict]:
        """Für die Anzeige: Alarm + „ausgelöst am …“."""
        today = date.today().isoformat()
        out = []
        for alert in alerts or []:
            done = self.fired.get(key_of(alert))
            fired = bool(done) and (alert.get("kind") != "tagesverlust" or done == today)
            out.append({**alert, "fired": done if fired else ""})
        return out
