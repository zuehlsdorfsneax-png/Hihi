"""Bausteine: mehrere Regeln mit festen Anteilen in EINEM Depot (Version 3.0).

Beispiel „Clever“: 30 % des Depots folgen der Maximal-Regel (Nasdaq-100, Bitcoin, Ether, Supertrend, Hebel nach
Stimmung), 70 % der Regel von „Nur sehr sicher“ (Geldmarkt, Staatsanleihen, Gold) – statt als Bargeld zu liegen.

Jeder Baustein hat eigene Werte (keine Überschneidung), eine eigene Regel mit eigenem Zustand und einen eigenen
Hebel. Der Rechenkern kennt nur einen Hebel (den größten); kleinere Bausteine werden entsprechend umgerechnet, so dass
z. B. der sichere Baustein nie Kredit nutzt. Short nur in Bausteinen, die Short erlauben.
"""
from __future__ import annotations

from ..models import Bar
from .base import Signal, Strategy, StrategyContext


class Sleeve:
    def __init__(self, spec: dict):
        from . import create_strategy
        self.name = str(spec.get("name") or spec.get("preset") or spec["strategy"])
        self.preset = spec.get("preset", "")
        self.share = float(spec["share"])
        self.symbols = list(spec["symbols"])
        self.leverage = float(spec.get("leverage", 1.0) or 1.0)
        self.short = bool(spec.get("short", False))
        self.safe = bool(spec.get("safe", False))
        self.strategy = create_strategy(spec["strategy"], dict(spec.get("params") or {}))


class Sleeves(Strategy):
    key = "bausteine"
    title = "Bausteine"
    description = "Mehrere Regeln mit festen Anteilen in einem Depot (z. B. 30 % Maximal-Regel + 70 % sicher)."
    params_spec = ()

    def __init__(self, sleeves: list | None = None, leverage: float = 1.0):
        super().__init__()
        if not sleeves:
            raise ValueError("Bausteine: mindestens ein Baustein nötig")
        self.params = {"sleeves": sleeves, "leverage": float(leverage)}
        self.sleeves = [Sleeve(s) for s in sleeves]
        total = sum(s.share for s in self.sleeves)
        if not 0.99 <= total <= 1.01:
            raise ValueError(f"Bausteine: Anteile ergeben {total:.0%} statt 100 %")
        self.owner: dict[str, Sleeve] = {}
        for sl in self.sleeves:
            for sym in sl.symbols:
                if sym in self.owner:
                    raise ValueError(f"Bausteine: {sym} steckt in zwei Bausteinen")
                self.owner[sym] = sl
        self.leverage = max(float(leverage), max(s.leverage for s in self.sleeves))

    # ------------------------------------------------------------------ Eigenschaften für den Rechenkern
    @property
    def warmup_bars(self) -> int:
        return max(s.strategy.warmup_bars for s in self.sleeves)

    @property
    def needs_sentiment(self) -> bool:
        return any(getattr(s.strategy, "needs_sentiment", False) for s in self.sleeves)

    @property
    def needs_wiki(self) -> bool:
        return any(getattr(s.strategy, "needs_wiki", False) for s in self.sleeves)

    def symbol_state(self, symbol: str) -> dict:
        sl = self.owner.get(symbol)
        return sl.strategy.symbol_state(symbol) if sl else super().symbol_state(symbol)

    def reset(self) -> None:
        for s in self.sleeves:
            s.strategy.reset()

    def describe(self) -> str:
        return "Bausteine: " + " + ".join(f"{s.share:.0%} {s.name} [{s.strategy.describe()}]".replace("%", " %")
                                         for s in self.sleeves)

    @property
    def current_label(self) -> str:
        parts = []
        for s in self.sleeves:
            label = getattr(s.strategy, "current_label", "") or s.strategy.title
            parts.append(f"{s.share * 100:.0f} % {s.name}: {label}")
        return " · ".join(parts)

    @property
    def history_of_choices(self) -> list:
        out = []
        for s in self.sleeves:
            out += list(getattr(s.strategy, "history_of_choices", []) or [])
        return out

    def explain(self) -> str:
        lines = []
        for s in self.sleeves:
            fn = getattr(s.strategy, "explain", None)
            text = fn() if callable(fn) else s.strategy.description
            lines.append(f"{s.share * 100:.0f} % {s.name}: {text}")
        return "\n".join(lines)

    # ------------------------------------------------------------------ Signale
    def _convert(self, sl: Sleeve, sig: Signal | None, symbol: str) -> Signal | None:
        if sig is None or sig.target is None:
            return sig
        target = float(sig.target)
        if target < 0 and not sl.short:
            target = 0.0
        # Hebel des Bausteins statt des größten Hebels im Depot (sicherer Baustein: nie Kredit)
        target *= sl.leverage / self.leverage
        weight = sl.share * (sig.weight if sig.weight is not None else 1.0 / len(sl.symbols))
        return Signal(target, f"{sl.name}: {sig.reason}", weight=weight, safe=sl.safe)

    def on_bar(self, ctx: StrategyContext, bars: list[Bar]) -> Signal:
        sl = self.owner.get(ctx.symbol)
        if sl is None:
            return Signal(None, "kein Baustein")
        universe = {s: v for s, v in (ctx.universe or {}).items() if s in sl.symbols}
        sub = StrategyContext(ctx.symbol, ctx.now, ctx.position_qty, ctx.allow_short and sl.short, ctx.warmup,
                              sl.strategy.symbol_state(ctx.symbol), universe if len(sl.symbols) > 1 else {},
                              ctx.bars_per_year)
        return self._convert(sl, sl.strategy.on_bar(sub, bars), ctx.symbol)

    # ------------------------------------------------------------------ Zustand über Neustarts
    def export_state(self) -> dict | None:
        states = {str(i): s.strategy.export_state() for i, s in enumerate(self.sleeves)}
        states = {k: v for k, v in states.items() if v is not None}
        return states or None

    def import_state(self, state: dict) -> None:
        for i, s in enumerate(self.sleeves):
            part = (state or {}).get(str(i))
            if part is not None:
                s.strategy.import_state(part)

    def signal_for(self, symbol: str) -> Signal | None:
        sl = self.owner.get(symbol)
        if sl is None:
            return None
        return self._convert(sl, sl.strategy.signal_for(symbol), symbol)
