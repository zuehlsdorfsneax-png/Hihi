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
        Param("sma", 200, "Durchschnitt (Balken)", 3, 1000),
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


class TrendMulti(Strategy):
    key = "trend_multi"
    title = "Trend gestuft (mehrere Zeiträume)"
    description = ("Prüft die Entwicklung über 1, 3, 6 und 12 Monate. Je mehr Zeiträume im Plus sind, desto mehr "
                   "wird investiert (0 %, 25 %, 50 %, 75 % oder 100 %). Steigt nach schnellen Erholungen früher wieder "
                   "ein als ein einzelner 200-Tage-Filter und vermeidet Alles-oder-nichts-Wechsel.")
    params_spec = (
        Param("rebalance", 1, "Prüfen: 0 täglich, 1 wöchentlich, 2 monatlich", 0, 2),
        Param("floor", 0.0, "Mindest-Investitionsquote (0 = darf ganz raus)", 0.0, 1.0),
        Param("vol_target", 0.0, "Ziel-Schwankung p. a. (0 = aus)", 0.0, 1.0),
    )
    LOOKBACKS = (21, 63, 126, 252)

    @property
    def warmup_bars(self) -> int:
        return max(self.LOOKBACKS) + 2

    def on_bar(self, ctx: StrategyContext, bars) -> Signal:
        if len(bars) < max(self.LOOKBACKS) + 1:
            return Signal(None, "Aufwärmphase")
        st = ctx.state
        key = period_key(bars[-1].ts, PERIODS[int(self.params["rebalance"])])
        if st.get("key") == key and "target" in st:
            return Signal(st["target"], st.get("why", ""))
        c = closes(bars, max(self.LOOKBACKS) + 1)
        ups = [c[-1] / c[-1 - lb] - 1 for lb in self.LOOKBACKS]
        score = sum(1 for u in ups if u > 0) / len(ups)
        if ctx.allow_short and score == 0:
            target = -0.5                            # nur bei durchgehend fallenden Kursen leicht short
        else:
            target = max(score, float(self.params["floor"]))
        vt = float(self.params["vol_target"])
        if vt > 0 and target:
            vol = realized_vol(bars, 60, ctx.bars_per_year)
            if vol:
                target *= min(1.0, vt / vol)
        why = f"{sum(1 for u in ups if u > 0)} von 4 Zeiträumen im Plus -> Anteil {target * 100:.0f} %"
        st.update(key=key, target=round(target, 4), why=why)
        return Signal(st["target"], why)


class Ensemble(Strategy):
    key = "ensemble"
    title = "Mischung (Halten + Trend gestuft + Rotation)"
    description = ("Verteilt das Geld zu gleichen Teilen auf drei bewährte Ansätze statt auf einen einzigen: "
                   "einfaches Halten, gestufter Trend und Momentum-Rotation. Fehler einer Strategie wiegen dadurch "
                   "weniger schwer – das Ergebnis schwankt weniger als bei jeder einzelnen.")
    params_spec = (
        Param("hold", 1.0, "Anteil Halten", 0.0, 1.0),
        Param("trend", 1.0, "Anteil Trend gestuft", 0.0, 1.0),
        Param("rotation", 1.0, "Anteil Rotation (ab 3 Werten)", 0.0, 1.0),
    )

    def __init__(self, **params):
        super().__init__(**params)
        self._parts: list[tuple[float, Strategy]] | None = None
        self._n = 0

    def _ensure(self, n: int) -> None:
        if self._parts is not None and n == self._n:
            return
        from . import create_strategy
        self._n = n
        parts = [(float(self.params["hold"]), create_strategy("buy_hold")),
                 (float(self.params["trend"]), create_strategy("trend_multi"))]
        if n >= 3:
            parts.append((float(self.params["rotation"]), create_strategy("momentum_rotation",
                                                                          {"top": max(2, -(-n // 2))})))
        total = sum(w for w, _ in parts) or 1.0
        self._parts = [(w / total, s) for w, s in parts if w > 0]

    @property
    def warmup_bars(self) -> int:
        return 260

    def reset(self) -> None:
        super().reset()
        self._parts = None

    def on_bar(self, ctx: StrategyContext, bars) -> Signal:
        universe = ctx.universe or {ctx.symbol: bars}
        n = len(universe)
        self._ensure(n)
        total = 0.0
        known = False
        reasons = []
        for share, strat in self._parts:
            sub = StrategyContext(ctx.symbol, ctx.now, ctx.position_qty, ctx.allow_short, ctx.warmup,
                                  strat.symbol_state(ctx.symbol), universe, ctx.bars_per_year)
            sig = strat.on_bar(sub, bars)
            st = strat.symbol_state(ctx.symbol)
            if sig.target is None:
                target, weight = st.get("_last", (0.0, 1.0 / n))
            else:
                known = True
                target = float(sig.target)
                weight = float(sig.weight) if sig.weight is not None else 1.0 / n
                st["_last"] = (target, weight)
            total += share * target * weight
        if not known:
            return Signal(None, "Aufwärmphase")
        reasons = f"Mischung: {abs(total) * 100:.0f} % des Depots"
        if total >= 0:
            return Signal(1.0 if total > 0 else 0.0, reasons, weight=round(total, 6))
        return Signal(clamp_short(-1.0, ctx.allow_short), reasons, weight=round(-total, 6))
