"""Robuste Langfrist-Strategien (an echten Kursen 2000–2026 geprüft, siehe README "Forschung").

Gemeinsame Ideen, die über lange Zeiträume am stabilsten waren:
* langsamer Trendfilter statt schneller Signale (weniger Gebühren, schützt vor langen Baissen)
* Volatilitätssteuerung: in unruhigen Phasen kleinere Positionen
* Streuung über Anlageklassen und Momentum-Rotation
* seltene, feste Umschichttermine (Monatswechsel) statt täglicher Reaktion
"""
from __future__ import annotations

import numpy as np

from .base import (Param, Signal, Strategy, StrategyContext, clamp_short, closes, period_key, realized_vol)

PERIODS = {0: "day", 1: "week", 2: "month"}


class TrendFilter(Strategy):
    key = "trend_filter"
    title = "Trendfilter mit Risikosteuerung (Langfrist)"
    description = ("Investiert, solange der Kurs über seinem langfristigen Durchschnitt liegt (Standard 200 Tage), "
                   "sonst Cash (oder Short, falls erlaubt). Prüft nur zum Monats-/Wochenwechsel und verkleinert die "
                   "Position, wenn der Markt stark schwankt. Ziel: lange Crashs vermeiden, wenig Gebühren.")
    params_spec = (
        Param("sma", 200, "Durchschnitt (Balken)", 20, 1000),
        Param("band", 0.01, "Puffer gegen Fehlsignale (0,01 = 1 %)", 0.0, 0.2),
        Param("vol_target", 0.0, "Ziel-Schwankung p. a. (0 = aus, z. B. 0,15)", 0.0, 1.0),
        Param("vol_lookback", 60, "Schwankung über (Balken)", 10, 500),
        Param("rebalance", 2, "Prüfen: 0 täglich, 1 wöchentlich, 2 monatlich", 0, 2),
    )

    @property
    def warmup_bars(self) -> int:
        return int(self.params["sma"]) + 2

    def on_bar(self, ctx: StrategyContext, bars) -> Signal:
        n = int(self.params["sma"])
        if len(bars) < n:
            return Signal(None, "Aufwärmphase")
        st = ctx.state
        key = period_key(bars[-1].ts, PERIODS[int(self.params["rebalance"])])
        if st.get("key") == key and "target" in st:
            return Signal(st["target"], st.get("why", ""))
        c = closes(bars, n)
        sma = c.mean()
        last = c[-1]
        band = float(self.params["band"])
        prev = st.get("dir", 0)
        if last > sma * (1 + band) or (prev > 0 and last >= sma * (1 - band)):
            direction = 1
        elif last < sma * (1 - band) or (prev < 0 and last <= sma * (1 + band)):
            direction = -1
        else:
            direction = prev
        st["dir"] = direction
        scale = 1.0
        vt = float(self.params["vol_target"])
        vol = None
        if vt > 0:
            vol = realized_vol(bars, int(self.params["vol_lookback"]), ctx.bars_per_year)
            if vol:
                scale = min(1.0, vt / vol)
        target = clamp_short(direction * scale, ctx.allow_short) if direction else 0.0
        why = f"Kurs {last:.2f} {'über' if direction > 0 else 'unter'} SMA{n} {sma:.2f}"
        if vol:
            why += f", Schwankung {vol * 100:.0f} % -> Anteil {scale * 100:.0f} %"
        st.update(key=key, target=round(target, 4), why=why)
        return Signal(st["target"], why)


class MomentumRotation(Strategy):
    key = "momentum_rotation"
    title = "Momentum-Rotation (mehrere ETFs/Anlageklassen)"
    description = ("Vergleicht monatlich alle Werte nach ihrer Entwicklung der letzten 3, 6 und 12 Monate und "
                   "investiert in die besten (Standard: 2). Nur Werte mit positivem Trend, sonst Cash. "
                   "Optional Gewichtung nach Schwankung. Braucht mehrere Symbole, z. B. Aktien-, Anleihen- und Gold-ETF.")
    params_spec = (
        Param("top", 2, "Anzahl gleichzeitig gehaltener Werte", 1, 20),
        Param("abs_filter", 1, "Nur bei positivem Trend investieren (1 = ja)", 0, 1),
        Param("inverse_vol", 1, "Gewichtung nach Schwankung (1 = ja)", 0, 1),
        Param("vol_target", 0.0, "Ziel-Schwankung Portfolio p. a. (0 = aus)", 0.0, 1.0),
    )
    LOOKBACKS = (63, 126, 252)

    @property
    def warmup_bars(self) -> int:
        return max(self.LOOKBACKS) + 2

    def _score(self, bars) -> float | None:
        if len(bars) < max(self.LOOKBACKS) + 1:
            return None
        c = closes(bars, max(self.LOOKBACKS) + 1)
        return float(np.mean([c[-1] / c[-1 - lb] - 1 for lb in self.LOOKBACKS]))

    def on_bar(self, ctx: StrategyContext, bars) -> Signal:
        if len(bars) < self.warmup_bars:
            return Signal(None, "Aufwärmphase")
        universe = ctx.universe or {ctx.symbol: bars}
        key = period_key(bars[-1].ts, "month")
        book = self.state.setdefault("__portfolio__", {})
        if book.get("key") != key:
            scores = {s: self._score(list(b)) for s, b in universe.items()}
            valid = {s: v for s, v in scores.items() if v is not None}
            if len(valid) < len(universe):
                return Signal(None, "Aufwärmphase (nicht alle Werte haben genug Historie)")
            ranked = sorted(valid, key=valid.get, reverse=True)
            chosen = ranked[:int(self.params["top"])]
            if int(self.params["abs_filter"]):
                chosen = [s for s in chosen if valid[s] > 0]
            weights: dict[str, float] = {}
            if chosen:
                if int(self.params["inverse_vol"]):
                    vols = {s: realized_vol(list(universe[s]), 60, ctx.bars_per_year) or 0.2 for s in chosen}
                    inv = {s: 1 / max(v, 0.01) for s, v in vols.items()}
                    total = sum(inv.values())
                    weights = {s: inv[s] / total for s in chosen}
                else:
                    weights = {s: 1 / len(chosen) for s in chosen}
                vt = float(self.params["vol_target"])
                if vt > 0:
                    port_vol = sum(weights[s] * (realized_vol(list(universe[s]), 60, ctx.bars_per_year) or 0.2)
                                   for s in chosen)
                    if port_vol > 0:
                        scale = min(1.0, vt / port_vol)
                        weights = {s: w * scale for s, w in weights.items()}
            book.update(key=key, weights=weights, scores=valid)
        weights = book["weights"]
        score = book["scores"].get(ctx.symbol)
        if ctx.symbol in weights:
            w = weights[ctx.symbol]
            return Signal(1.0, f"Top-Momentum {score * 100:+.1f} %, Gewicht {w * 100:.0f} %", weight=w)
        why = f"Momentum {score * 100:+.1f} % – nicht unter den besten" if score is not None else "keine Daten"
        return Signal(0.0, why, weight=0.0)
