"""Autopilot: wählt laufend selbst die passende Strategie – ohne Blick in die Zukunft.

Funktionsweise (walk-forward, "Schatten-Depots")
------------------------------------------------
* Alle Kandidaten-Strategien laufen bei jedem Balken im Hintergrund mit.
* Für jeden Kandidaten führt der Autopilot ein virtuelles Schatten-Depot:
  Rendite aus der Position des Vortags minus geschätzte Kosten je Umschichtung.
* Am Monatswechsel bewertet er alle Kandidaten über das zurückliegende Fenster
  (Standard 3 Jahre) – nur mit Daten, die zu diesem Zeitpunkt bekannt waren.
* Gewechselt wird nur, wenn ein Kandidat deutlich besser ist (Hysterese),
  sonst bleibt der Standard: gestreutes Halten mit Ausgleich.

Damit ist der Autopilot auch im Backtest ehrlich messbar.
"""
from __future__ import annotations

import math

import numpy as np

from .base import Param, Signal, Strategy, StrategyContext, period_key

PROFILES = {0: "Vorsichtig", 1: "Ausgewogen", 2: "Offensiv", 3: "Turbo"}


def _candidates(profile: int, n_symbols: int, ml: bool = False) -> list[tuple[str, str, dict]]:
    """(Kurzname, Strategie-Schlüssel, Parameter) je Risikoprofil."""
    if profile >= 3:
        # Turbo: die Strategien mit der höchsten gemessenen Rendite (README Abschnitt 2d) – mehr Schwankung
        turbo = [("Halten", "buy_hold", {}), ("Trendfilter", "trend_filter", {}),
                 ("Supertrend", "supertrend", {}), ("Dual Momentum", "dual_momentum", {})]
        if n_symbols >= 2:
            turbo.append(("Rotation Top 1", "momentum_rotation", {"top": 1}))
        if ml:
            turbo.append(("KI (Boosting)", "gbm_trend", {}))
        return turbo
    base = [("Halten", "buy_hold", {}),
            ("Trendfilter", "trend_filter", {}),
            ("Trendfilter+Risiko", "trend_filter", {"vol_target": 0.12 if profile == 0 else 0.15})]
    if n_symbols >= 3:
        # Rotation bleibt gestreut: mindestens die Hälfte der Werte (nie alles auf einen Wert)
        base.append(("Rotation", "momentum_rotation", {"top": max(2, math.ceil(n_symbols / 2))}))
    # Kein "Bargeld"-Kandidat: Er wurde nach Einbrüchen gewählt und verpasste die Erholung
    # (gemessen 2000–2026 auf 12 Märkten: ohne ihn mehr Rendite, kleinere Einbrüche, mehr Gewinnjahre).
    if profile >= 2:
        base += [("Trend 50/200", "trend_sma", {"fast": 50, "slow": 200}),
                 ("Rückkehr zum Mittel", "mean_reversion", {}),
                 ("Ausbruch", "breakout", {"lookback": 55, "exit_lookback": 20})]
        if n_symbols >= 2:
            base.append(("Rotation Top 1", "momentum_rotation", {"top": 1}))
    if ml:
        # KI-Kandidat: nur auf Wunsch – im 12-Märkte-Test schwächer als Halten (siehe README)
        base.append(("KI (Boosting)", "gbm_trend", {}))
    return base


class AutoPilot(Strategy):
    key = "autopilot"
    title = "AUTOPILOT – wählt selbst die beste Strategie"
    description = ("Lässt mehrere bewährte Strategien im Hintergrund mitlaufen, bewertet sie monatlich nur mit "
                   "vergangenen Daten (Rendite im Verhältnis zur Schwankung, Einbrüche) und handelt mit der "
                   "jeweils besten. Wechselt nur bei deutlichem Vorsprung. Standard: gestreutes Halten.")
    params_spec = (
        Param("profile", 1, "Risikoprofil: 0 vorsichtig, 1 ausgewogen, 2 offensiv, 3 Turbo", 0, 3),
        Param("window", 756, "Bewertungsfenster (Balken, 756 = 3 Jahre)", 60, 5000),
        Param("min_history", 252, "Mindesthistorie vor erstem Wechsel (Balken)", 20, 5000),
        Param("margin", 0.25, "Nötiger Vorsprung (Punkte Rendite/Risiko)", 0.0, 3.0),
        Param("cost_bps", 10.0, "Geschätzte Kosten je Umschichtung (Basispunkte)", 0.0, 200.0),
        Param("aggressive", 0, "Bewertung: 0 = Einbrüche vermeiden, 1 = Rendite betonen", 0, 1),
        Param("ml", 0, "KI-Kandidat (Gradient Boosting) mitbewerten: 0 = nein, 1 = ja", 0, 1),
    )

    def __init__(self, **params):
        super().__init__(**params)
        self._cands: list[tuple[str, Strategy]] | None = None
        self._n_symbols = 1
        self.selected = 0
        self.history_of_choices: list[tuple[object, str, str]] = []
        self.last_scores: dict[str, float] = {}

    # ------------------------------------------------------------------ Kandidaten
    def _ensure(self, n_symbols: int) -> None:
        if self._cands is not None and n_symbols == self._n_symbols:
            return
        from . import create_strategy
        self._n_symbols = n_symbols
        self._cands = [(label, create_strategy(key, params))
                       for label, key, params in _candidates(int(self.params["profile"]), n_symbols,
                                                             bool(int(self.params.get("ml", 0))))]
        self._expo = [dict() for _ in self._cands]       # je Kandidat: Symbol -> Exposure
        self._ret = [dict() for _ in self._cands]        # je Kandidat: Zeitstempel -> Rendite
        self._last_close: dict[str, float] = {}
        self._stamps: list = []
        self.selected = 0
        # Lernen aus eigenen Wechseln
        self._open_evals: list[dict] = []
        self.evaluated: list[dict] = []
        self.margin_adj = 0.0
        self._last_sigs: dict[tuple[int, str], Signal] = {}
        pending, self._pending_state = getattr(self, "_pending_state", None), None
        if pending:
            self.import_state(pending)

    @property
    def warmup_bars(self) -> int:
        inner = 260
        return int(self.params["window"]) + inner

    @property
    def candidate_names(self) -> list[str]:
        return [label for label, _ in self._cands] if self._cands else []

    def reset(self) -> None:
        super().reset()
        self._cands = None

    # ------------------------------------------------------------------ Bewertung
    def _score(self, idx: int, bars_per_year: float, part: int = 0) -> float:
        """Bewertung im Fenster; part 1/2 = erste/zweite Hälfte (für die Konsistenzprüfung)."""
        window = int(self.params["window"])
        stamps = self._stamps[-window:]
        if part:
            half = len(stamps) // 2
            stamps = stamps[:half] if part == 1 else stamps[half:]
        r = np.array([self._ret[idx].get(t, 0.0) for t in stamps])
        if len(r) < 20:
            return float("-inf")
        mean, sd = r.mean() * bars_per_year, r.std(ddof=1) * math.sqrt(bars_per_year)
        equity = np.cumprod(1 + r)
        peak = np.maximum.accumulate(equity)
        mdd = float(((peak - equity) / peak).max())
        profile = int(self.params["profile"])
        if profile < 3 and int(self.params["aggressive"]):
            profile = 2
        if sd <= 1e-12:
            sharpe = 0.0
        else:
            sharpe = mean / sd
        # vorsichtig: Einbrüche stark bestrafen; offensiv: Rendite stärker gewichten
        if profile == 0:
            return sharpe - 2.0 * mdd
        if profile == 1:
            return sharpe - 1.0 * mdd
        if profile == 2:
            return sharpe + 0.5 * mean / 0.10 - 0.5 * mdd
        # Turbo: Rendite zählt am meisten, Einbrüche nur wenig
        return sharpe + 1.0 * mean / 0.10 - 0.25 * mdd

    def _maybe_switch(self, ts, bars_per_year: float) -> None:
        if len(self._stamps) < int(self.params["min_history"]):
            return
        scores = [self._score(i, bars_per_year) for i in range(len(self._cands))]
        self.last_scores = {self._cands[i][0]: round(s, 3) for i, s in enumerate(scores)}
        best = int(np.argmax(scores))
        margin = self.effective_margin
        consistent = all(self._score(best, bars_per_year, part) > self._score(self.selected, bars_per_year, part)
                         for part in (1, 2))
        if best != self.selected and scores[best] > scores[self.selected] + margin and consistent:
            old = self._cands[self.selected][0]
            self._open_evals.append({"ts": ts, "from": self.selected, "to": best, "n": 0,
                                     "to_ret": 0.0, "from_ret": 0.0})
            self.selected = best
            self.history_of_choices.append((ts, old, self._cands[best][0]))

    # ------------------------------------------------------------------ Lernen
    EVAL_BARS = 63          # ein Wechsel wird nach ca. 3 Monaten (Tageskurse) beurteilt

    @property
    def effective_margin(self) -> float:
        return float(self.params["margin"]) + self.margin_adj

    def _track_switches(self, key) -> None:
        """Nach jedem abgeschlossenen Stichtag: hat sich der letzte Wechsel gelohnt?"""
        still_open = []
        for rec in self._open_evals:
            rec["to_ret"] += self._ret[rec["to"]].get(key, 0.0)
            rec["from_ret"] += self._ret[rec["from"]].get(key, 0.0)
            rec["n"] += 1
            if rec["n"] >= self.EVAL_BARS:
                rec["hit"] = rec["to_ret"] > rec["from_ret"]
                self.evaluated.append(rec)
                self._learn()
            else:
                still_open.append(rec)
        self._open_evals = still_open

    def _learn(self) -> None:
        """Wechselt der Autopilot oft daneben, wird er vorsichtiger – und umgekehrt."""
        recent = self.evaluated[-6:]
        if len(recent) < 3:
            return
        rate = sum(1 for r in recent if r["hit"]) / len(recent)
        if rate < 0.4:
            self.margin_adj = min(self.margin_adj + 0.10, 0.75)
        elif rate >= 0.7:
            self.margin_adj = max(self.margin_adj - 0.05, 0.0)

    def learning_summary(self) -> dict:
        hits = sum(1 for r in self.evaluated if r["hit"])
        n = len(self.evaluated)
        if n == 0:
            text = "Noch kein Wechsel lange genug her, um ihn zu beurteilen."
        else:
            text = (f"{hits} von {n} Strategiewechseln haben sich in den 3 Monaten danach gelohnt. "
                    f"Wechsel-Schwelle jetzt {self.effective_margin:.2f}"
                    + (" (vorsichtiger geworden)" if self.margin_adj > 0 else " (Grundeinstellung)") + ".")
        return {"evaluated": n, "hits": hits, "margin": round(self.effective_margin, 3), "text": text,
                "open": len(self._open_evals)}

    # ------------------------------------------------------------------ Ablauf
    def on_bar(self, ctx: StrategyContext, bars) -> Signal:
        universe = ctx.universe or {ctx.symbol: bars}
        self._ensure(len(universe))
        sym = ctx.symbol
        bar = bars[-1]
        close = float(bar.close)
        prev = self._last_close.get(sym)
        self._last_close[sym] = close
        # Stichtag: bei Tageskursen das Datum (Krypto 00:00 UTC und Xetra 08:00 UTC fallen zusammen)
        key = bar.ts.date() if ctx.bars_per_year <= 400 else bar.ts
        if not self._stamps or self._stamps[-1] != key:
            if self._stamps:
                self._track_switches(self._stamps[-1])
            # neuer Stichtag: Monatswechsel? -> Auswahl prüfen (nur mit Vergangenheit)
            if self._stamps and period_key(self._stamps[-1], "month") != period_key(key, "month"):
                self._maybe_switch(bar.ts, ctx.bars_per_year)
            self._stamps.append(key)
            if len(self._stamps) > int(self.params["window"]) * 2 + 10:
                cut = self._stamps[0]
                self._stamps = self._stamps[1:]
                for book in self._ret:
                    book.pop(cut, None)
        cost = float(self.params["cost_bps"]) / 10000
        n = len(universe)
        chosen_signal = None
        for i, (label, strat) in enumerate(self._cands):
            sub = StrategyContext(sym, ctx.now, ctx.position_qty, ctx.allow_short, ctx.warmup,
                                  strat.symbol_state(sym), universe, ctx.bars_per_year)
            try:
                sig = strat.on_bar(sub, bars)
            except Exception:
                sig = Signal(None, "Fehler")
            old = self._expo[i].get(sym, 0.0)
            if prev:
                self._ret[i][key] = self._ret[i].get(key, 0.0) + old * (close / prev - 1)
            if sig.target is not None:
                weight = sig.weight if sig.weight is not None else 1.0 / n
                new = float(sig.target) * float(weight)
                if new != old:
                    self._ret[i][key] = self._ret[i].get(key, 0.0) - abs(new - old) * cost
                self._expo[i][sym] = new
            self._last_sigs[(i, sym)] = sig
            if i == self.selected:
                chosen_signal = sig
        label = self._cands[self.selected][0]
        if chosen_signal is None or chosen_signal.target is None:
            return Signal(None, f"[Autopilot: {label}] {chosen_signal.reason if chosen_signal else ''}")
        return Signal(chosen_signal.target, f"[Autopilot: {label}] {chosen_signal.reason}", chosen_signal.weight)

    # ------------------------------------------------------------------ Zustand über Neustarts
    def export_state(self) -> dict | None:
        if not self._cands:
            return None
        return {"selected": self._cands[self.selected][0], "margin_adj": round(self.margin_adj, 4),
                "choices": [(ts.isoformat() if hasattr(ts, "isoformat") else str(ts), a, b)
                            for ts, a, b in self.history_of_choices[-20:]],
                "hits": [bool(r.get("hit")) for r in self.evaluated[-6:]]}

    def import_state(self, state: dict) -> None:
        """Nach einem Neustart: die zuletzt gewählte Strategie und die gelernte Wechsel-Schwelle übernehmen,
        statt sie aus einem anderen Startpunkt neu herzuleiten."""
        if not state:
            return
        if not self._cands:
            self._pending_state = state          # Kandidaten entstehen erst mit den ersten Kursen
            return
        labels = [label for label, _ in self._cands]
        if state.get("selected") in labels:
            self.selected = labels.index(state["selected"])
        self.margin_adj = float(state.get("margin_adj", self.margin_adj))
        from datetime import datetime as _dt
        choices = []
        for ts, a, b in state.get("choices", []):
            try:
                choices.append((_dt.fromisoformat(ts), a, b))
            except (TypeError, ValueError):
                continue
        if choices:
            self.history_of_choices = choices
        hits = state.get("hits") or []
        if hits:
            self.evaluated = [{"hit": h} for h in hits]

    def signal_for(self, symbol: str) -> Signal | None:
        if not self._cands:
            return None
        sig = self._last_sigs.get((self.selected, symbol))
        if sig is None or sig.target is None:
            return None
        label = self._cands[self.selected][0]
        return Signal(sig.target, f"[Autopilot: {label}] {sig.reason}", sig.weight)

    def shadow_summary(self, bars_per_year: float = 252.0) -> list[tuple[str, float, float, bool]]:
        """Je Kandidat: (Name, Rendite p. a., max. Einbruch, aktiv) im Bewertungsfenster."""
        if not self._cands or len(self._stamps) < 20:
            return []
        stamps = self._stamps[-int(self.params["window"]):]
        out = []
        for i, (label, _) in enumerate(self._cands):
            r = np.array([self._ret[i].get(t, 0.0) for t in stamps])
            equity = np.cumprod(1 + r)
            years = len(r) / bars_per_year
            ann = float(equity[-1] ** (1 / years) - 1) if years > 0 and equity[-1] > 0 else 0.0
            peak = np.maximum.accumulate(equity)
            mdd = float(((peak - equity) / peak).max())
            out.append((label, ann, mdd, i == self.selected))
        return out

    @property
    def current_label(self) -> str:
        return self._cands[self.selected][0] if self._cands else "Halten"

    def explain(self) -> str:
        if not self._cands:
            return "Autopilot sammelt noch Daten."
        label = self._cands[self.selected][0]
        text = f"Aktive Strategie: {label}."
        if self.last_scores:
            ranking = sorted(self.last_scores.items(), key=lambda kv: kv[1], reverse=True)
            text += " Bewertung (höher = besser): " + ", ".join(f"{k} {v:+.2f}" for k, v in ranking) + "."
        return text + " " + self.learning_summary()["text"]
