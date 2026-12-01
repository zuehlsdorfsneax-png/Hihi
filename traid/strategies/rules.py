"""Regelbasierte Strategien: Trend, Rückkehr zum Mittel, Ausbruch, RSI, Kaufen & Halten."""
from __future__ import annotations

import numpy as np

from .base import Param, Signal, Strategy, StrategyContext, clamp_short, closes, highs, lows


class BuyAndHold(Strategy):
    key = "buy_hold"
    title = "Kaufen und Halten"
    description = "Einmal kaufen und halten – der wichtigste Vergleichsmaßstab."

    @property
    def warmup_bars(self) -> int:
        return 1

    def on_bar(self, ctx: StrategyContext, bars) -> Signal:
        return Signal(1.0, "Halten")


class Cash(Strategy):
    key = "cash"
    title = "Bargeld"
    description = "Nie investiert – Vergleichswert ohne Risiko (und ohne Ertrag)."

    @property
    def warmup_bars(self) -> int:
        return 1

    def on_bar(self, ctx, bars) -> Signal:
        return Signal(0.0, "Cash")


class ManualOnly(Strategy):
    key = "manual"
    title = "Nur manuell (keine Automatik)"
    description = "Die App handelt nicht selbst – nur deine Orders aus dem Handelsfenster werden ausgeführt."

    @property
    def warmup_bars(self) -> int:
        return 1

    def on_bar(self, ctx, bars) -> Signal:
        return Signal(None, "manuell")


class TrendSMA(Strategy):
    key = "trend_sma"
    title = "Trend (gleitende Durchschnitte)"
    description = ("Long, wenn der schnelle Durchschnitt über dem langsamen liegt; "
                   "sonst Short (falls erlaubt) bzw. Cash.")
    params_spec = (
        Param("fast", 10, "Schneller Durchschnitt (Balken)", 2, 500),
        Param("slow", 30, "Langsamer Durchschnitt (Balken)", 3, 1000),
    )

    @property
    def warmup_bars(self) -> int:
        return int(self.params["slow"]) + 1

    def on_bar(self, ctx, bars) -> Signal:
        fast, slow = int(self.params["fast"]), int(self.params["slow"])
        if fast >= slow:
            raise ValueError("Schneller Durchschnitt muss kürzer als der langsame sein")
        if len(bars) < slow:
            return Signal(None, "Aufwärmphase")
        c = closes(bars, slow)
        f_ma, s_ma = c[-fast:].mean(), c.mean()
        if f_ma > s_ma:
            return Signal(1.0, f"SMA{fast} {f_ma:.2f} > SMA{slow} {s_ma:.2f}")
        return Signal(clamp_short(-1.0, ctx.allow_short), f"SMA{fast} {f_ma:.2f} <= SMA{slow} {s_ma:.2f}")


class MeanReversion(Strategy):
    key = "mean_reversion"
    title = "Rückkehr zum Mittel (z-Wert)"
    description = "Kauft starke Abweichungen nach unten, shortet starke Abweichungen nach oben."
    params_spec = (
        Param("lookback", 20, "Rückblick (Balken)", 5, 500),
        Param("entry_z", 1.5, "Einstieg ab |z|", 0.2, 5.0),
        Param("exit_z", 0.2, "Ausstieg unter |z|", 0.0, 3.0),
    )

    @property
    def warmup_bars(self) -> int:
        return int(self.params["lookback"]) + 1

    def on_bar(self, ctx, bars) -> Signal:
        n = int(self.params["lookback"])
        if len(bars) < n:
            return Signal(None, "Aufwärmphase")
        c = closes(bars, n)
        sd = c.std(ddof=1)
        if sd == 0 or not np.isfinite(sd):
            return Signal(None, "Keine Streuung – keine Aussage")
        z = (c[-1] - c.mean()) / sd
        st = ctx.state
        current = st.get("target", 0.0)
        entry, exit_ = float(self.params["entry_z"]), float(self.params["exit_z"])
        if z <= -entry:
            current = 1.0
        elif z >= entry:
            current = clamp_short(-1.0, ctx.allow_short)
        elif abs(z) <= exit_:
            current = 0.0
        st["target"] = current
        return Signal(current, f"z={z:.2f}")


class Breakout(Strategy):
    key = "breakout"
    title = "Ausbruch (Donchian / Daytrading)"
    description = ("Long beim Ausbruch über das Hoch der letzten N Balken, Short beim Bruch des Tiefs. "
                   "Ausstieg an der Mitte des Kanals. Geeignet für Intraday-Balken.")
    params_spec = (
        Param("lookback", 20, "Kanal (Balken)", 3, 500),
        Param("exit_lookback", 10, "Ausstiegskanal (Balken)", 2, 500),
    )

    @property
    def warmup_bars(self) -> int:
        return int(self.params["lookback"]) + 2

    def on_bar(self, ctx, bars) -> Signal:
        n, m = int(self.params["lookback"]), int(self.params["exit_lookback"])
        if len(bars) < n + 1:
            return Signal(None, "Aufwärmphase")
        prev = bars[:-1]
        hi, lo = highs(prev, n).max(), lows(prev, n).min()
        close = float(bars[-1].close)
        st = ctx.state
        current = st.get("target", 0.0)
        if close > hi:
            current = 1.0
            why = f"Ausbruch über {hi:.2f}"
        elif close < lo:
            current = clamp_short(-1.0, ctx.allow_short)
            why = f"Bruch unter {lo:.2f}"
        else:
            ehi, elo = highs(prev, m).max(), lows(prev, m).min()
            mid = (ehi + elo) / 2
            if current > 0 and close < mid or current < 0 and close > mid:
                current = 0.0
                why = f"Ausstieg an Kanalmitte {mid:.2f}"
            else:
                why = "im Kanal"
        st["target"] = current
        return Signal(current, why)


class RSIReversal(Strategy):
    key = "rsi"
    title = "RSI überkauft/überverkauft"
    description = "Long unter RSI 30, Short über RSI 70, Ausstieg bei 50. Klassisch für Daytrading."
    params_spec = (
        Param("period", 14, "RSI-Periode", 2, 200),
        Param("low", 30.0, "Überverkauft", 1.0, 50.0),
        Param("high", 70.0, "Überkauft", 50.0, 99.0),
    )

    @property
    def warmup_bars(self) -> int:
        return int(self.params["period"]) * 3

    @staticmethod
    def rsi(values: np.ndarray, period: int) -> float:
        diff = np.diff(values)
        gains = np.clip(diff, 0, None)
        losses = np.clip(-diff, 0, None)
        avg_gain = gains[:period].mean()
        avg_loss = losses[:period].mean()
        for g, l in zip(gains[period:], losses[period:]):
            avg_gain = (avg_gain * (period - 1) + g) / period
            avg_loss = (avg_loss * (period - 1) + l) / period
        if avg_loss == 0:
            return 100.0 if avg_gain > 0 else 50.0
        rs = avg_gain / avg_loss
        return 100 - 100 / (1 + rs)

    def on_bar(self, ctx, bars) -> Signal:
        period = int(self.params["period"])
        if len(bars) < period * 3:
            return Signal(None, "Aufwärmphase")
        value = self.rsi(closes(bars, period * 3), period)
        st = ctx.state
        current = st.get("target", 0.0)
        if value < float(self.params["low"]):
            current = 1.0
        elif value > float(self.params["high"]):
            current = clamp_short(-1.0, ctx.allow_short)
        elif current > 0 and value >= 50 or current < 0 and value <= 50:
            current = 0.0
        st["target"] = current
        return Signal(current, f"RSI={value:.1f}")
