"""Bekannte Handelsstrategien aus Praxis und Forschung – nachgebaut und an echten Kursen gemessen.

* Dual Momentum (Gary Antonacci, „Global Equities Momentum“): monatlich in den stärksten Wert der letzten
  12 Monate – aber nur, wenn er besser lief als der sichere Hafen; sonst Anleihen bzw. Cash.
* Accelerating Momentum: wie Dual Momentum, aber mit 1-/3-/6-Monats-Durchschnitt (reagiert schneller).
* Turtle Trading (Richard Dennis): Ausbruch über das 55-Tage-Hoch, Ausstieg unter das 20-Tage-Tief,
  Positionsgröße nach Schwankung (ATR).
* MACD mit Trendfilter: MACD(12/26/9) über der Signallinie UND Kurs über der 200-Tage-Linie.
* Connors RSI(2): kurzfristig überverkaufte Kurse im Aufwärtstrend kaufen, beim Rücklauf verkaufen.
* Supertrend: ATR-Nachlaufstopp, in der Praxis sehr verbreitet.
* Time-Series Momentum (Moskowitz/Ooi/Pedersen 2012): Richtung der 12-Monats-Rendite, Größe nach
  Ziel-Schwankung.
* Gehebelter Trend (Gayed/Bilello 2016, „Leverage for the Long Run“): Hebel nur, solange der Kurs über
  der 200-Tage-Linie liegt und der Markt ruhig ist – sonst Cash.

Alle Strategien sehen nur abgeschlossene Balken (keine Zukunftsdaten).
"""
from __future__ import annotations

from datetime import timedelta

import numpy as np

from ..market_calendar import trades_around_the_clock
from .base import (Param, Signal, Strategy, StrategyContext, clamp_short, closes, highs, lows, period_key,
                   realized_vol)

#: Werte, die als „sicherer Hafen“ gelten (Anleihen/Geldmarkt)
SAFE_HINTS = ("EUNH", "XEON", "TLT", "IEF", "SHY", "BND", "AGG", "EXHA", "IS0L")


def _ema(x: np.ndarray, span: int) -> np.ndarray:
    alpha = 2.0 / (span + 1.0)
    out = np.empty_like(x)
    out[0] = x[0]
    for i in range(1, len(x)):
        out[i] = alpha * x[i] + (1 - alpha) * out[i - 1]
    return out


def _atr(bars, n: int) -> float | None:
    if len(bars) < n + 1:
        return None
    h, low, c = highs(bars, n + 1), lows(bars, n + 1), closes(bars, n + 1)
    tr = np.maximum(h[1:] - low[1:], np.maximum(abs(h[1:] - c[:-1]), abs(low[1:] - c[:-1])))
    return float(tr.mean())


def _adx(bars, n: int = 14) -> float | None:
    """Trendstärke ADX nach Wilder (0–100; unter ~20 = Seitwärtsmarkt). Gerechnet über die letzten 6·n Balken,
    damit der Wert nur von diesem Fenster abhängt (gleich im Test, in der Zeitreise und live)."""
    m = min(len(bars), 6 * n + 1)
    if m < 2 * n + 2:
        return None
    h, low, c = highs(bars, m), lows(bars, m), closes(bars, m)
    up, dn = h[1:] - h[:-1], low[:-1] - low[1:]
    pdm = np.where((up > dn) & (up > 0), up, 0.0)
    mdm = np.where((dn > up) & (dn > 0), dn, 0.0)
    tr = np.maximum(h[1:] - low[1:], np.maximum(abs(h[1:] - c[:-1]), abs(low[1:] - c[:-1])))

    def wilder(x: np.ndarray) -> np.ndarray:
        out = np.empty(len(x) - n + 1)
        s = float(x[:n].sum())
        out[0] = s
        for i in range(n, len(x)):
            s = s - s / n + float(x[i])
            out[i - n + 1] = s
        return out

    atr_s = np.maximum(wilder(tr), 1e-12)
    pdi, mdi = 100 * wilder(pdm) / atr_s, 100 * wilder(mdm) / atr_s
    dx = 100 * abs(pdi - mdi) / np.maximum(pdi + mdi, 1e-12)
    if len(dx) < n:
        return None
    adx = float(dx[:n].mean())
    for v in dx[n:]:
        adx = (adx * (n - 1) + float(v)) / n
    return adx


def _rsi(c: np.ndarray, n: int) -> float:
    d = np.diff(c)
    up = np.where(d > 0, d, 0.0)
    dn = np.where(d < 0, -d, 0.0)
    # Wilder-Glättung
    au, ad = up[:n].mean(), dn[:n].mean()
    for i in range(n, len(d)):
        au = (au * (n - 1) + up[i]) / n
        ad = (ad * (n - 1) + dn[i]) / n
    if ad == 0:
        return 100.0
    return 100 - 100 / (1 + au / ad)


def _is_safe(symbol: str) -> bool:
    return any(h in symbol.upper() for h in SAFE_HINTS)


class _MonthlyPortfolio(Strategy):
    """Gemeinsamer Rahmen: einmal im Monat Gewichte für alle Werte festlegen."""

    def weights(self, ctx: StrategyContext, universe: dict) -> tuple[dict[str, float], dict[str, str]] | None:
        raise NotImplementedError

    def on_bar(self, ctx: StrategyContext, bars) -> Signal:
        if len(bars) < self.warmup_bars:
            return Signal(None, "Aufwärmphase")
        universe = ctx.universe or {ctx.symbol: bars}
        key = period_key(bars[-1].ts, "month")
        book = self.state.setdefault("__portfolio__", {})
        if book.get("key") != key:
            result = self.weights(ctx, {s: list(b) for s, b in universe.items()})
            if result is None:
                return Signal(None, "Aufwärmphase (nicht alle Werte haben genug Historie)")
            book.update(key=key, weights=result[0], why=result[1])
        w = book["weights"].get(ctx.symbol, 0.0)
        why = book["why"].get(ctx.symbol, "")
        return Signal(1.0 if w > 0 else 0.0, why, weight=w)


class DualMomentum(_MonthlyPortfolio):
    key = "dual_momentum"
    title = "Dual Momentum (Antonacci)"
    description = ("Monatlich: der Wert mit der besten Rendite der letzten 12 Monate bekommt alles – aber nur, wenn "
                   "er besser lief als der sichere Hafen (Anleihen-ETF bzw. 0 %). Sonst Anleihen oder Cash.")
    params_spec = (
        Param("lookback", 252, "Rückblick (Balken)", 21, 756),
        Param("top", 1, "Anzahl Werte", 1, 10),
    )

    @property
    def warmup_bars(self) -> int:
        return int(self.params["lookback"]) + 2

    def _score(self, bars) -> float | None:
        n = int(self.params["lookback"])
        if len(bars) < n + 1:
            return None
        c = closes(bars, n + 1)
        return float(c[-1] / c[0] - 1)

    def weights(self, ctx, universe):
        scores = {s: self._score(b) for s, b in universe.items()}
        if any(v is None for v in scores.values()):
            return None
        safe = [s for s in universe if _is_safe(s)]
        risky = [s for s in universe if s not in safe] or list(universe)
        hurdle = max([scores[s] for s in safe] + [0.0])
        ranked = sorted(risky, key=scores.get, reverse=True)
        chosen = [s for s in ranked[:int(self.params["top"])] if scores[s] > hurdle]
        if not chosen and safe:
            best_safe = max(safe, key=scores.get)
            chosen = [best_safe] if scores[best_safe] > 0 else []
        w = {s: 1 / len(chosen) for s in chosen}
        why = {s: (f"Momentum {scores[s] * 100:+.1f} % – " + ("gewählt" if s in w else "nicht gewählt"))
               for s in universe}
        return w, why


class AcceleratingMomentum(DualMomentum):
    key = "accel_momentum"
    title = "Accelerating Momentum (1/3/6 Monate)"
    description = ("Wie Dual Momentum, aber bewertet nach dem Durchschnitt der 1-, 3- und 6-Monats-Rendite – "
                   "reagiert schneller auf Trendwechsel. Stärkster Wert, sonst sicherer Hafen bzw. Cash.")
    params_spec = (Param("top", 1, "Anzahl Werte", 1, 10),)

    @property
    def warmup_bars(self) -> int:
        return 128

    def _score(self, bars) -> float | None:
        if len(bars) < 127:
            return None
        c = closes(bars, 127)
        return float(np.mean([c[-1] / c[-1 - k] - 1 for k in (21, 63, 126)]))


#: HAA: Frühwarn-Wert (inflationsgeschützte US-Staatsanleihen), Fluchtwerte (mittlere Staatsanleihen, Geldmarkt)
#: (US-ETF wie in der Studie bzw. UCITS-Gegenstück an der Xetra: IUST = $ TIPS, SXRM = $ Treasury 7–10 J.,
#: EUNH = Euro-Staatsanleihen, XEON = Euro-Tagesgeld)
HAA_CANARY = ("TIP", "IUST")
HAA_BONDS = ("IEF", "SXRM", "EUNH")
HAA_CASH = ("BIL", "SHV", "XEON")


def _base_symbol(symbol: str) -> str:
    return symbol.upper().split(".")[0]


def momentum_13612(bars) -> float | None:
    """Keller-Momentum „13612U“: Durchschnitt der 1-, 3-, 6- und 12-Monats-Rendite (Kalendertage)."""
    now = float(bars[-1].close)
    rets = []
    for days in (30, 91, 182, 365):
        past = _close_days_ago(bars, days)
        if past is None or past <= 0:
            return None
        rets.append(now / past - 1)
    return float(np.mean(rets))


class HybridAssetAllocation(_MonthlyPortfolio):
    key = "haa"
    title = "HAA – Hybrid Asset Allocation (Keller/Keuning 2023)"
    description = ("Monatlich: Ein Frühwarn-Wert (inflationsgeschützte US-Anleihen, TIP) entscheidet. "
                   "Steigt er (Momentum > 0): die 4 stärksten Anlageklassen zu gleichen Teilen – ein Wert mit "
                   "negativem Momentum wird durch Anleihen (IEF) bzw. Geldmarkt (BIL) ersetzt. Fällt er: alles in "
                   "Anleihen oder Geldmarkt. Momentum = Durchschnitt der 1-, 3-, 6- und 12-Monats-Rendite. "
                   "Gedacht für US-ETFs (z. B. Alpaca): SPY, IWM, VEA, VWO, VNQ, DBC, IEF, TLT, TIP, BIL. "
                   "Gemessen 2008–2026: 8,5 % pro Jahr, größter Einbruch −20 % (50/50 Aktien/Anleihen: 7,8 %, "
                   "−23 %). Mit Euro-ETFs an der Xetra nur 1–3 % pro Jahr – dort nicht empfohlen.")
    params_spec = (Param("top", 4, "Anzahl Werte im Angriffsmodus", 1, 8),)

    @property
    def warmup_bars(self) -> int:
        return 252                           # 12 Monate Verlauf (gerechnet wird mit Kalendertagen)

    def weights(self, ctx, universe):
        mom = {s: momentum_13612(b) for s, b in universe.items()}
        if any(v is None for v in mom.values()):
            return None
        canary = [s for s in universe if _base_symbol(s) in HAA_CANARY]
        cash = [s for s in universe if _base_symbol(s) in HAA_CASH]
        bonds = [s for s in universe if _base_symbol(s) in HAA_BONDS]
        offensive = [s for s in universe if s not in canary and s not in cash] or list(universe)
        defensive = bonds + cash
        safe = max(defensive, key=mom.get) if defensive else None
        if safe is not None and safe not in cash and mom[safe] <= 0:
            safe = cash[0] if cash else None             # Anleihen fallen auch → Geldmarkt bzw. Cash
        attack = all(mom[s] > 0 for s in canary)          # ohne Frühwarn-Wert immer Angriffsmodus
        w: dict[str, float] = {}
        top = int(self.params["top"])
        if attack:
            for s in sorted(offensive, key=mom.get, reverse=True)[:top]:
                pick = s if mom[s] > 0 else safe
                if pick is not None:
                    w[pick] = w.get(pick, 0.0) + 1.0 / top
        elif safe is not None:
            w[safe] = 1.0
        mode = "Angriff" if attack else "Verteidigung"
        signal = ", ".join(f"{s} {mom[s] * 100:+.1f} %" for s in canary) or "kein Frühwarn-Wert"
        why = {s: (f"HAA {mode} (Frühwarnung: {signal}) – Momentum {mom[s] * 100:+.1f} %, "
                   + (f"Anteil {w[s] * 100:.0f} %" if s in w else "nicht gewählt")) for s in universe}
        return w, why


class Turtle(Strategy):
    key = "turtle"
    title = "Turtle Trading (Donchian-Ausbruch)"
    description = ("Kauf beim Ausbruch über das Hoch der letzten 55 Tage, Verkauf unter das Tief der letzten 20 Tage. "
                   "Positionsgröße nach Schwankung (ATR), damit jeder Wert ähnlich viel Risiko trägt.")
    params_spec = (
        Param("entry", 55, "Einstieg: Hoch der letzten N Balken", 5, 400),
        Param("exit", 20, "Ausstieg: Tief der letzten N Balken", 2, 200),
        Param("risk", 0.02, "Risiko je 2 ATR in Anteil des Depots", 0.002, 0.2),
    )

    @property
    def warmup_bars(self) -> int:
        return int(self.params["entry"]) + 22

    def on_bar(self, ctx: StrategyContext, bars) -> Signal:
        n_in, n_out = int(self.params["entry"]), int(self.params["exit"])
        if len(bars) < n_in + 2:
            return Signal(None, "Aufwärmphase")
        st = ctx.state
        last = float(bars[-1].close)
        hi = float(highs(bars[:-1], n_in).max())
        lo = float(lows(bars[:-1], n_out).min())
        pos = st.get("pos", 0)
        if pos == 0 and last > hi:
            pos = 1
        elif pos > 0 and last < lo:
            pos = 0
        elif pos == 0 and ctx.allow_short and last < float(lows(bars[:-1], n_in).min()):
            pos = -1
        elif pos < 0 and last > float(highs(bars[:-1], n_out).max()):
            pos = 0
        st["pos"] = pos
        atr = _atr(bars, 20) or last * 0.02
        n = max(len(ctx.universe) or 1, 1)
        # 2 ATR Verlust = risk × Depot  ->  Anteil = risk / (2·ATR/Kurs), höchstens gleich verteilt
        weight = min(1.0 / n, float(self.params["risk"]) / max(2 * atr / last, 1e-6))
        why = f"Kurs {last:.2f}, {n_in}-Tage-Hoch {hi:.2f}, {n_out}-Tage-Tief {lo:.2f}"
        return Signal(clamp_short(float(pos), ctx.allow_short), why, weight=weight if pos else 0.0)


class MACDTrend(Strategy):
    key = "macd_trend"
    title = "MACD mit Trendfilter"
    description = "Long, solange MACD(12/26) über seiner Signallinie (9) liegt UND der Kurs über der 200-Tage-Linie."
    params_spec = (
        Param("fast", 12, "Schnell (EMA)", 2, 100),
        Param("slow", 26, "Langsam (EMA)", 5, 300),
        Param("signal", 9, "Signallinie", 2, 100),
        Param("trend", 200, "Trendfilter SMA (0 = aus)", 0, 400),
    )

    @property
    def warmup_bars(self) -> int:
        return max(int(self.params["slow"]) * 4, int(self.params["trend"])) + 2

    def on_bar(self, ctx: StrategyContext, bars) -> Signal:
        if len(bars) < self.warmup_bars:
            return Signal(None, "Aufwärmphase")
        c = closes(bars, self.warmup_bars)
        macd = _ema(c, int(self.params["fast"])) - _ema(c, int(self.params["slow"]))
        sig = _ema(macd, int(self.params["signal"]))
        t = int(self.params["trend"])
        up = c[-1] > c[-t:].mean() if t else True
        long = macd[-1] > sig[-1] and up
        return Signal(1.0 if long else 0.0, f"MACD {macd[-1]:.3f} {'>' if macd[-1] > sig[-1] else '<'} Signal "
                                            f"{sig[-1]:.3f}" + ("" if up else ", unter 200-Tage-Linie"))


class ConnorsRSI2(Strategy):
    key = "rsi2"
    title = "Connors RSI(2) – Rücksetzer im Aufwärtstrend"
    description = ("Kauft, wenn der Kurs über der 200-Tage-Linie liegt und der 2-Tage-RSI unter 10 fällt "
                   "(kurzfristig überverkauft). Verkauft, sobald der Kurs über dem 5-Tage-Durchschnitt schließt.")
    params_spec = (
        Param("entry", 10.0, "Kauf unter RSI(2)", 1.0, 50.0),
        Param("trend", 200, "Trendfilter SMA", 20, 400),
        Param("exit_sma", 5, "Verkauf über SMA", 2, 50),
    )

    @property
    def warmup_bars(self) -> int:
        return int(self.params["trend"]) + 30

    def on_bar(self, ctx: StrategyContext, bars) -> Signal:
        if len(bars) < self.warmup_bars:
            return Signal(None, "Aufwärmphase")
        c = closes(bars, self.warmup_bars)
        st = ctx.state
        rsi = _rsi(c[-30:], 2)
        up = c[-1] > c[-int(self.params["trend"]):].mean()
        pos = st.get("pos", 0)
        if pos == 0 and up and rsi < float(self.params["entry"]):
            pos = 1
        elif pos == 1 and (c[-1] > c[-int(self.params["exit_sma"]):].mean() or not up):
            pos = 0
        st["pos"] = pos
        return Signal(float(pos), f"RSI(2) {rsi:.0f}, {'über' if up else 'unter'} 200-Tage-Linie")


def _st_step(st: dict, prefix: str, b, atr: float, mult: float) -> tuple[int, float, float]:
    """Ein Schritt der Supertrend-Linie; Zustand unter ``prefix`` in ``st``. Liefert (Trend, oben, unten)."""
    mid = (float(b.high) + float(b.low)) / 2
    upper, lower = mid + mult * atr, mid - mult * atr
    c = float(b.close)
    fu, fl = st.get(prefix + "upper", upper), st.get(prefix + "lower", lower)
    prev_c = st.get(prefix + "close", c)
    fu = upper if (upper < fu or prev_c > fu) else fu
    fl = lower if (lower > fl or prev_c < fl) else fl
    trend = st.get(prefix + "trend", 1)
    if trend > 0 and c < fl:
        trend = -1
    elif trend < 0 and c > fu:
        trend = 1
    st.update({prefix + "upper": fu, prefix + "lower": fl, prefix + "close": c, prefix + "trend": trend})
    return trend, fu, fl


def _close_days_ago(bars, days: int) -> float | None:
    """Schlusskurs des letzten Balkens, der mindestens ``days`` Kalendertage zurückliegt (None = zu wenig Verlauf)."""
    cutoff = bars[-1].ts - timedelta(days=days)
    if bars[0].ts > cutoff:
        return None
    lo, hi = 0, len(bars) - 1
    while lo < hi:                      # letzter Index mit ts <= cutoff
        mid = (lo + hi + 1) // 2
        if bars[mid].ts <= cutoff:
            lo = mid
        else:
            hi = mid - 1
    return float(bars[lo].close)


#: Linien-Sätze für ``ens`` (ATR-Länge, ATR-Vielfaches)
ENSEMBLES = {1: ((10, 2.0), (10, 3.0), (10, 4.0)), 2: ((5, 3.0), (10, 3.0), (20, 3.0)),
             3: ((10, 3.0), (20, 3.0), (40, 3.0))}


class Supertrend(Strategy):
    key = "supertrend"
    title = "Supertrend (ATR-Nachlaufstopp)"
    description = "Long, solange der Kurs über dem Supertrend (ATR 10 × 3) liegt; Ausstieg beim Bruch des Stopps."
    params_spec = (
        Param("atr", 10, "ATR-Länge", 2, 100),
        Param("mult", 3.0, "ATR-Vielfaches", 0.5, 10.0),
        Param("inverse_vol", 0, "Gewichtung nach Schwankung (1 = ruhige Werte größer)", 0, 1),
        Param("short_atr", 0, "Short: eigene ATR-Länge (0 = wie Long)", 0, 200),
        Param("short_mult", 0.0, "Short: eigenes ATR-Vielfaches (0 = wie Long)", 0.0, 20.0),
        Param("short_regime", 0, "Short nur unter der N-Tage-Linie (0 = immer)", 0, 400),
        Param("short_size", 1.0, "Short: Anteil der vollen Position", 0.1, 1.0),
        Param("short_mom", 0, "Short nur, wenn der Kurs unter dem von vor N Tagen liegt (0 = immer)", 0, 730),
        Param("short_crypto", 0, "Short nur bei Krypto (1 = Aktien/ETFs nie short)", 0, 1),
        Param("ens", 0, "Mehrere Linien kombinieren (0 = aus, 1 = ATR×2/3/4, 2 = Länge 5/10/20, 3 = Länge 10/20/40)",
              0, 3),
        Param("vol_target", 0.0, "Ziel-Schwankung p. a. (0 = aus; z. B. 0,6 = Position kleiner, wenn wilder)", 0.0, 3.0),
        # Stimmung/Aufmerksamkeit im Internet (nur Krypto; traid/data/sentiment.py) – 0 = aus
        Param("base_size", 1.0, "Normale Long-Größe (mit Hebel 2: 0,5 = 1×, 1,0 = 2×)", 0.1, 1.0),
        Param("fng_exit", 0, "Verkaufen bei Angst-und-Gier-Index ≥ (extreme Gier)", 0, 100),
        Param("fng_entry", 0, "Kein Neukauf bei Angst-und-Gier-Index ≥", 0, 100),
        Param("fng_fear", 0, "Kaufen bei extremer Angst (Index ≤), auch im Abwärtstrend", 0, 100),
        Param("fng_boost", 0, "Volle Größe (Hebel) bei Index ≥ und Aufwärtstrend", 0, 100),
        Param("buzz_exit", 0.0, "Verkaufen, wenn Wikipedia-Aufrufe ≥ x-fach normal (Hype-Spitze)", 0.0, 50.0),
        Param("buzz_boost", 0.0, "Volle Größe (Hebel), wenn Aufrufe ≥ x-fach normal und Aufwärtstrend", 0.0, 50.0),
        Param("sent_all", 0, "Stimmungs-Regeln auch für Aktien/ETFs (1) statt nur Krypto (0)", 0, 1),
        # Ideen aus anderen Programmen (README „Neu in Version 2.1“) – gemessen und NICHT übernommen, nur für
        # research/turbo.py; in den Einstellungen ausgeblendet. 0 = aus
        Param("adx_min", 0, "Neukauf nur bei Trendstärke ADX ≥ (0 = aus; üblich 20–25)", 0, 60, research=True),
        Param("adx_len", 14, "ADX-Länge", 5, 50, research=True),
        Param("cooldown", 0, "Wartezeit nach Verkauf in Tagen, bevor wieder gekauft wird (0 = aus)", 0, 90,
              research=True),
        Param("long_mom", 0, "Neukauf nur, wenn der Kurs über dem von vor N Tagen liegt (0 = immer)", 0, 730,
              research=True),
        Param("concentrate", 0.0, "Geld aus Werten im Abwärtstrend auf die Werte im Aufwärtstrend verteilen – "
              "höchstens dieser Anteil je Wert (0 = aus)", 0.0, 1.0, research=True),
        Param("high_boost", 0.0, "Volle Größe (Hebel), wenn der Kurs höchstens x unter dem 52-Wochen-Hoch liegt "
              "(0 = aus; z. B. 0,1 = 10 %)", 0.0, 0.9, research=True),
    )

    @property
    def needs_sentiment(self) -> bool:
        return any(float(self.params[k]) > 0 for k in ("fng_exit", "fng_entry", "fng_fear", "fng_boost",
                                                       "buzz_exit", "buzz_boost"))

    @property
    def needs_wiki(self) -> bool:
        return float(self.params["buzz_exit"]) > 0 or float(self.params["buzz_boost"]) > 0

    def _two_lines(self) -> bool:
        return int(self.params["short_atr"]) > 0 or float(self.params["short_mult"]) > 0

    @property
    def warmup_bars(self) -> int:
        # Die Nachlauf-Linie hängt vom Verlauf ab: genug Vorlauf, damit sie nach einem Neustart gleich aussieht
        n = max(int(self.params["atr"]), int(self.params["short_atr"]),
                *(en for en, _ in ENSEMBLES.get(int(self.params["ens"]), ())))
        mom = max(int(self.params["short_mom"]), int(self.params["long_mom"]))
        mom_bars = mom + 10 if mom else 0
        adx_bars = 6 * int(self.params["adx_len"]) + 2 if float(self.params["adx_min"]) > 0 else 0
        return max(n * 12, 120, int(self.params["short_regime"]) + 10, mom_bars, adx_bars)

    def _has_entry_filter(self) -> bool:
        return float(self.params["adx_min"]) > 0 or int(self.params["cooldown"]) > 0 or int(self.params["long_mom"]) > 0

    def _entry_filter(self, ctx: StrategyContext, bars, target: float, why: str) -> tuple[float, str]:
        """Filter für den Einstieg in einen Aufwärtstrend. Gilt nur für den Neukauf: Wer schon long ist, bleibt
        es bis zum Bruch der Linie (auch nach einem Neustart – dann zählt die gehaltene Position)."""
        st = ctx.state
        if st.get("long_on") or ctx.position_qty > 0:
            st["long_on"] = True
            return target, why
        p, b = self.params, bars[-1]
        cd = int(p["cooldown"])
        if cd and st.get("exit_ts") is not None and b.ts - st["exit_ts"] < timedelta(days=cd):
            return 0.0, f"{why} · Wartezeit nach dem letzten Verkauf ({cd} Tage)"
        lm = int(p["long_mom"])
        if lm:
            past = _close_days_ago(bars, lm)
            if past is None or float(b.close) <= past:
                return 0.0, f"{why} · kein Kauf: Kurs nicht über dem von vor {lm} Tagen"
        amin = float(p["adx_min"])
        if amin > 0:
            adx = _adx(bars, int(p["adx_len"]))
            if adx is None or adx < amin:
                shown = f"{adx:.0f}" if adx is not None else "?"
                return 0.0, f"{why} · Trend noch zu schwach (ADX {shown} < {amin:.0f})"
        st["long_on"] = True
        return target, why

    def on_bar(self, ctx: StrategyContext, bars) -> Signal:
        n = int(self.params["atr"])
        if len(bars) < n + 2:
            return Signal(None, "Aufwärmphase")
        st = ctx.state
        b = bars[-1]
        atr = _atr(bars, n)
        trend, fu, fl = _st_step(st, "", b, atr, float(self.params["mult"]))
        short_trend = trend
        if self._two_lines():
            sn = int(self.params["short_atr"]) or n
            sm = float(self.params["short_mult"]) or float(self.params["mult"])
            s_atr = _atr(bars, sn) if len(bars) >= sn + 2 else None
            if s_atr is not None:
                short_trend, _, _ = _st_step(st, "s_", b, s_atr, sm)
            else:
                short_trend = 1
        ens = ENSEMBLES.get(int(self.params["ens"]))
        ups = 0
        for i, (en, em) in enumerate(ens or ()):
            # alle Linien laufen ab dem ersten Balken mit (pfadabhängig, auch in der Aufwärmphase)
            e_atr = _atr(bars, en) if len(bars) >= en + 2 else None
            if e_atr is not None:
                t_i, _, _ = _st_step(st, f"e{i}_", b, e_atr, em)
                ups += t_i > 0
        st["count"] = st.get("count", 0) + 1
        if st["count"] < max(3 * n, 30):
            # Startwert „aufwärts“ ist willkürlich: erst nach genug Verlauf ist die Linie eindeutig
            # (gefunden: mit nur 15 Tagen Vorgeschichte meldete Bitcoin am 02.12.2026 „aufwärts“, mit 40+ „abwärts“)
            return Signal(None, "Aufwärmphase (Supertrend-Linie bildet sich)")
        if ens:
            if ups:
                frac = ups / len(ens)
                target, why = frac, f"Supertrend: {ups} von {len(ens)} Linien aufwärts"
                return self._scaled(ctx, bars, target, why)
            trend = -1                                   # alle Linien abwärts
        if trend > 0:
            target, why = float(self.params["base_size"]), f"Supertrend aufwärts, Stopp {fl:.2f}"
            if self._has_entry_filter():
                target, why = self._entry_filter(ctx, bars, target, why)
        else:
            if st.pop("long_on", False):
                st["exit_ts"] = b.ts                     # für die Wartezeit nach dem Verkauf
            target, why = 0.0, f"Supertrend abwärts, Stopp {fu:.2f}"
            crypto_only = int(self.params["short_crypto"]) and not trades_around_the_clock(ctx.symbol)
            if ctx.allow_short and short_trend < 0 and not crypto_only:
                regime = int(self.params["short_regime"])
                c = float(b.close)
                mom = int(self.params["short_mom"])
                past = _close_days_ago(bars, mom) if mom else None
                if regime and (len(bars) < regime or c >= float(closes(bars, regime).mean())):
                    why += f", kein Short über der {regime}-Tage-Linie"
                elif mom and (past is None or c >= past):
                    why += f", kein Short: Kurs nicht unter dem von vor {mom} Tagen"
                else:
                    target = -float(self.params["short_size"])
        if self.needs_sentiment:
            target, why = self._sentiment(ctx, bars, trend, target, why)
        hb = float(self.params["high_boost"])
        if hb > 0 and 0 < target < 1.0:
            cutoff = b.ts - timedelta(days=365)
            year_high = max(float(x.close) for x in bars if x.ts >= cutoff)
            if float(b.close) >= (1 - hb) * year_high:
                target = 1.0
                why += f" · nahe am 52-Wochen-Hoch ({float(b.close) / year_high * 100:.0f} %): volle Größe"
        return self._scaled(ctx, bars, target, why)

    def _sentiment(self, ctx: StrategyContext, bars, trend: int, target: float, why: str) -> tuple[float, str]:
        """Internet-Stimmung (Angst-und-Gier-Index) und Aufmerksamkeit (Wikipedia-Aufrufe) – nur für Krypto.
        Fehlen Werte (kein Netz), bleibt das Trend-Signal unverändert."""
        from ..data.sentiment import FNG, SENTIMENT, base_asset, wiki_series
        if base_asset(ctx.symbol) is None and not int(self.params["sent_all"]):
            return target, why
        st = ctx.state
        day = bars[-1].ts.date()
        p = self.params
        fng = SENTIMENT.value(FNG, day)
        ratio = None
        series = wiki_series(ctx.symbol)
        if series and (float(p["buzz_exit"]) > 0 or float(p["buzz_boost"]) > 0):
            from datetime import timedelta as _td
            short_avg = SENTIMENT.mean(series, day - _td(days=1), 7)        # Aufrufe erst am Folgetag bekannt
            long_avg = SENTIMENT.mean(series, day - _td(days=1), 90)
            if short_avg and long_avg:
                ratio = short_avg / long_avg
        if fng is not None and int(p["fng_fear"]) and trend < 0:
            if fng <= int(p["fng_fear"]):
                st["fear_buy"] = True
            elif fng >= 50:
                st["fear_buy"] = False
            if st.get("fear_buy"):
                return float(p["base_size"]), f"{why} · Angst-und-Gier {fng:.0f}: Kauf bei extremer Angst"
        elif trend > 0:
            st["fear_buy"] = False
        if target > 0:
            if fng is not None and int(p["fng_exit"]) and fng >= int(p["fng_exit"]):
                return 0.0, f"{why} · Angst-und-Gier {fng:.0f}: extreme Gier – Gewinne mitnehmen"
            if ratio is not None and float(p["buzz_exit"]) and ratio >= float(p["buzz_exit"]):
                return 0.0, f"{why} · Wikipedia-Aufrufe {ratio:.1f}-fach normal: Hype-Spitze – raus"
            if fng is not None and int(p["fng_entry"]) and fng >= int(p["fng_entry"]) and ctx.position_qty <= 0:
                return 0.0, f"{why} · Angst-und-Gier {fng:.0f}: kein Neukauf in der Euphorie"
            boost = (fng is not None and int(p["fng_boost"]) and fng >= int(p["fng_boost"])) or \
                (ratio is not None and float(p["buzz_boost"]) and ratio >= float(p["buzz_boost"]))
            if boost:
                what = f"Angst-und-Gier {fng:.0f}" if fng is not None and int(p["fng_boost"]) else \
                    f"Wikipedia-Aufrufe {ratio:.1f}-fach"
                return 1.0, f"{why} · {what}: Hype-Welle – volle Größe"
        return target, why

    def _scaled(self, ctx: StrategyContext, bars, target: float, why: str) -> Signal:
        vt = float(self.params["vol_target"])
        if vt > 0 and target != 0:
            vol = realized_vol(list(bars), 60, ctx.bars_per_year)
            if vol and vol > vt:
                target *= vt / vol
                why += f", Größe {abs(target) * 100:.0f} % (Schwankung {vol * 100:.0f} % p. a.)"
        weight = None
        if int(self.params["inverse_vol"]) and ctx.universe and len(ctx.universe) > 1:
            inv = {}
            for sym, hist in ctx.universe.items():
                vol = realized_vol(list(hist), 60, ctx.bars_per_year)
                inv[sym] = 1.0 / max(vol or 0.5, 0.02)
            weight = inv.get(ctx.symbol, 0.0) / sum(inv.values())
            why += f", Gewicht {weight * 100:.0f} % (nach Schwankung)"
        cap = float(self.params["concentrate"])
        if cap > 0 and ctx.universe and len(ctx.universe) > 1:
            # Werte im Aufwärtstrend teilen sich auch das Geld der Werte im Abwärtstrend (statt Cash)
            book = self.state.setdefault("__trend__", {})
            book[ctx.symbol] = target > 0
            n = len(ctx.universe)
            k = sum(1 for sym, up in book.items() if up and sym in ctx.universe)
            if target > 0:
                share = max(1.0 / n, min(cap, 1.0 / max(k, 1)))
                weight = share if weight is None else weight * share * n
                why += f", Anteil {share * 100:.0f} % ({k} von {n} Werten im Aufwärtstrend)"
        return Signal(target, why, weight=weight)


class TimeSeriesMomentum(Strategy):
    key = "tsmom"
    title = "Time-Series Momentum (Moskowitz)"
    description = ("Monatlich: Richtung der 12-Monats-Rendite bestimmt Long (oder Short, falls erlaubt), die Größe "
                   "richtet sich nach einer Ziel-Schwankung (Standard 20 % pro Jahr). Option: Mittel der Richtungen "
                   "über 1, 3, 6 und 12 Monate (Hurst/Ooi/Pedersen), wöchentlich oder täglich umgeschichtet.")
    params_spec = (
        Param("lookback", 252, "Rückblick (Balken)", 21, 756),
        Param("vol_target", 0.20, "Ziel-Schwankung p. a. (0 = volle Größe)", 0.0, 1.0),
        Param("multi", 0, "Mehrere Zeiträume (1 = Mittel der Richtung über 1/3/6/12 Monate, Hurst/Ooi/Pedersen)",
              0, 1),
        Param("rebalance", 0, "Umschichten: 0 = monatlich, 1 = wöchentlich, 2 = täglich", 0, 2),
    )

    @property
    def warmup_bars(self) -> int:
        return int(self.params["lookback"]) + 2 if not int(self.params["multi"]) else 260

    def on_bar(self, ctx: StrategyContext, bars) -> Signal:
        n = int(self.params["lookback"])
        if len(bars) < (n + 2 if not int(self.params["multi"]) else 30):
            return Signal(None, "Aufwärmphase")
        st = ctx.state
        key = period_key(bars[-1].ts, ("month", "week", "day")[int(self.params["rebalance"])])
        if st.get("key") != key:
            if int(self.params["multi"]):
                now = float(bars[-1].close)
                pasts = [_close_days_ago(bars, d) for d in (30, 91, 182, 365)]
                if any(x is None for x in pasts):
                    return Signal(None, "Aufwärmphase (12 Monate Verlauf nötig)")
                signs = [1.0 if now > x else -1.0 for x in pasts]
                direction = float(np.mean(signs))
                text = f"Richtung 1/3/6/12 Monate: {' '.join('+' if x > 0 else '−' for x in signs)}"
            else:
                c = closes(bars, n + 1)
                r = c[-1] / c[0] - 1
                direction = 1.0 if r > 0 else -1.0
                text = f"12-Monats-Rendite {r * 100:+.1f} %"
            vt = float(self.params["vol_target"])
            vol = realized_vol(bars, 60, ctx.bars_per_year) or 0.2
            scale = min(1.0, vt / vol) if vt > 0 else 1.0
            st.update(key=key, target=clamp_short(direction * scale, ctx.allow_short),
                      why=f"{text}, Schwankung {vol * 100:.0f} %")
        return Signal(st["target"], st["why"])


class LeveragedTrend(Strategy):
    key = "lev_trend"
    title = "Gehebelter Trend (Leverage for the Long Run)"
    description = ("Volle Position (mit eingestelltem Hebel), solange der Kurs über der 200-Tage-Linie liegt; darunter "
                   "Cash. Mit Ziel-Schwankung wird der Hebel in unruhigen Phasen automatisch kleiner. "
                   "Hohe Chance, aber auch tiefe Einbrüche – nur mit Hebel-Häkchen sinnvoll.")
    params_spec = (
        Param("sma", 200, "Trendlinie (Balken)", 20, 400),
        Param("vol_target", 0.0, "Ziel-Schwankung p. a. inkl. Hebel (0 = aus)", 0.0, 2.0),
        Param("max_lev", 2.0, "Eingestellter Hebel (für die Ziel-Schwankung)", 1.0, 5.0),
    )

    @property
    def warmup_bars(self) -> int:
        return int(self.params["sma"]) + 2

    def on_bar(self, ctx: StrategyContext, bars) -> Signal:
        n = int(self.params["sma"])
        if len(bars) < n + 1:
            return Signal(None, "Aufwärmphase")
        c = closes(bars, n)
        up = c[-1] > c.mean()
        if not up:
            return Signal(0.0, f"unter {n}-Tage-Linie – Cash")
        vt = float(self.params["vol_target"])
        target = 1.0
        if vt > 0:
            vol = realized_vol(bars, 20, ctx.bars_per_year) or 0.2
            target = min(1.0, vt / (vol * float(self.params["max_lev"])))
        return Signal(round(target, 3), f"über {n}-Tage-Linie – investiert {target * 100:.0f} % des Hebels")
