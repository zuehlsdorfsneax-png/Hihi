"""Strategie-Schnittstelle.

Eine Strategie sieht NUR bereits abgeschlossene Balken und liefert eine
Zielposition als Anteil:

*  +1.0 = voll Long (Anteil × Hebel × Depotwert)
*  -1.0 = voll Short (nur wenn Short erlaubt)
*   0.0 = keine Position (Cash)
*  None = unverändert lassen

Eine Strategie darf weder Kassenbuch noch Datenquelle verändern.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal

import numpy as np

from ..models import Bar


@dataclass
class StrategyContext:
    symbol: str
    now: datetime
    position_qty: Decimal
    allow_short: bool
    warmup: bool = False           # True = nur Zustand aufbauen, nicht handeln
    state: dict = field(default_factory=dict)
    #: Kursverläufe ALLER Symbole bis jetzt (für Portfolio-Strategien wie Rotation)
    universe: dict = field(default_factory=dict)
    #: Balken pro Jahr (252 bei Tageskursen) – für Volatilität und Zeiträume
    bars_per_year: float = 252.0


@dataclass(frozen=True)
class Signal:
    target: float | None
    reason: str = ""
    #: optional: Portfolio-Gewicht (Anteil am Depotwert). None = gleiches Gewicht je Symbol.
    weight: float | None = None
    #: sicherer Baustein (Geldmarkt/Anleihen/Gold): die Selbstkontrolle verkleinert ihn nicht
    safe: bool = False


@dataclass(frozen=True)
class Param:
    name: str
    default: float | int
    label: str
    minimum: float | None = None
    maximum: float | None = None
    #: nur für Messungen (research/): gemessen und nicht übernommen – erscheint nicht in den Einstellungen
    research: bool = False


class Strategy(ABC):
    key: str = "base"
    title: str = "Basis"
    description: str = ""
    params_spec: tuple[Param, ...] = ()

    def __init__(self, **params):
        self.params = {p.name: p.default for p in self.params_spec}
        for name, value in params.items():
            if name not in self.params:
                raise ValueError(f"{self.title}: unbekannter Parameter '{name}'")
            spec = next(p for p in self.params_spec if p.name == name)
            value = type(spec.default)(value)
            if spec.minimum is not None and value < spec.minimum:
                raise ValueError(f"{spec.label} muss >= {spec.minimum} sein")
            if spec.maximum is not None and value > spec.maximum:
                raise ValueError(f"{spec.label} muss <= {spec.maximum} sein")
            self.params[name] = value
        self.state: dict[str, dict] = {}

    @property
    def warmup_bars(self) -> int:
        return 50

    def symbol_state(self, symbol: str) -> dict:
        return self.state.setdefault(symbol, {})

    def reset(self) -> None:
        self.state.clear()

    @abstractmethod
    def on_bar(self, ctx: StrategyContext, bars: list[Bar]) -> Signal:
        """Wird nach jedem abgeschlossenen Balken aufgerufen."""

    # ------------------------------------------------------------------ Zustand über Neustarts
    def export_state(self) -> dict | None:
        """Entscheidungen, die nicht aus der Kurshistorie neu berechnet werden können (z. B. die aktuelle Wahl
        des Autopiloten). None = nichts zu sichern."""
        return None

    def import_state(self, state: dict) -> None:
        pass

    def signal_for(self, symbol: str) -> "Signal | None":
        """Aktuelles Signal nach import_state (für die Startaufstellung nach einem Neustart)."""
        return None

    def describe(self) -> str:
        args = ", ".join(f"{k}={v}" for k, v in self.params.items())
        return f"{self.title} ({args})" if args else self.title


def closes(bars: list[Bar], n: int | None = None) -> np.ndarray:
    seq = bars[-n:] if n else bars
    return np.array([float(b.close) for b in seq], dtype=float)


def highs(bars: list[Bar], n: int) -> np.ndarray:
    return np.array([float(b.high) for b in bars[-n:]], dtype=float)


def lows(bars: list[Bar], n: int) -> np.ndarray:
    return np.array([float(b.low) for b in bars[-n:]], dtype=float)


def clamp_short(target: float, allow_short: bool) -> float:
    return target if allow_short or target >= 0 else 0.0


def realized_vol(bars: list[Bar], lookback: int, bars_per_year: float) -> float | None:
    """Annualisierte Schwankung der letzten ``lookback`` Renditen."""
    if len(bars) < lookback + 1:
        return None
    c = closes(bars, lookback + 1)
    r = np.diff(np.log(c))
    sd = float(r.std(ddof=1))
    if not np.isfinite(sd) or sd <= 0:
        return None
    return sd * float(np.sqrt(bars_per_year))


def period_key(ts, period: str) -> tuple:
    """Schlüssel für Umschicht-Termine: 'month', 'week' oder 'day'."""
    if period == "month":
        return (ts.year, ts.month)
    if period == "week":
        iso = ts.isocalendar()
        return (iso[0], iso[1])
    return (ts.year, ts.month, ts.day)
