"""Kennzahlen: Rendite, Drawdown, Sharpe, Trefferquote."""
from __future__ import annotations

import math
from collections import defaultdict
from datetime import datetime
from decimal import Decimal

from .models import Fill


def max_drawdown(values: list[float]) -> float:
    peak = -math.inf
    worst = 0.0
    for v in values:
        peak = max(peak, v)
        if peak > 0:
            worst = max(worst, (peak - v) / peak)
    return worst


def thin_curve(curve: list, limit: int = 5000, recent: int = 1500) -> list:
    """Lange Depotkurven für die Anzeige ausdünnen, ohne den Anfang abzuschneiden (Version 4.0).

    Die letzten ``recent`` Punkte bleiben genau; davor bleibt je Abschnitt der tiefste und der höchste Punkt (in
    zeitlicher Reihenfolge) – so bleiben Form, Hochs und Einbrüche sichtbar. Vorher zeigte die Anzeige nur die
    letzten 5000 Punkte: Eine Zeitreise ab 2019 begann im Bild erst 2023."""
    n = len(curve)
    if n <= limit:
        return list(curve)
    recent = min(recent, limit // 2)
    older, tail = curve[:n - recent], curve[n - recent:]
    buckets = max((limit - recent - 1) // 2, 1)
    size = math.ceil(len(older) / buckets)
    out = [older[0]]
    for start in range(0, len(older), size):
        chunk = older[start:start + size]
        lo = min(range(len(chunk)), key=lambda k: chunk[k][1])
        hi = max(range(len(chunk)), key=lambda k: chunk[k][1])
        for k in sorted({lo, hi}):
            if start + k:                            # Anfangspunkt steht schon drin
                out.append(chunk[k])
    return out + list(tail)


def periods_per_year(curve: list[tuple[datetime, float]]) -> float:
    if len(curve) < 3:
        return 252.0
    span_days = (curve[-1][0] - curve[0][0]).total_seconds() / 86400
    if span_days <= 0:
        return 252.0
    trading_days = span_days * 252 / 365
    return max(1.0, (len(curve) - 1) / max(trading_days, 1e-9) * 252)


def round_trips(fills: list[Fill]) -> list[float]:
    """Realisierte Ergebnisse je geschlossener (Teil-)Position inkl. Gebühren (FIFO-frei, Durchschnittspreis)."""
    pos: dict[str, float] = defaultdict(float)
    avg: dict[str, float] = defaultdict(float)
    fee_open: dict[str, float] = defaultdict(float)
    results: list[float] = []
    for f in fills:
        q = float(f.qty) * f.side.sign
        p = float(f.price)
        old = pos[f.symbol]
        new = old + q
        if old == 0 or (old > 0) == (q > 0):
            avg[f.symbol] = (avg[f.symbol] * abs(old) + p * abs(q)) / abs(new)
            fee_open[f.symbol] += float(f.fee)
        else:
            closed = min(abs(old), abs(q))
            share = closed / abs(old)
            pnl = (p - avg[f.symbol]) * closed * (1 if old > 0 else -1)
            pnl -= float(f.fee) * (closed / abs(q)) + fee_open[f.symbol] * share
            fee_open[f.symbol] *= (1 - share)
            results.append(pnl)
            if new != 0 and (new > 0) != (old > 0):
                avg[f.symbol] = p
                fee_open[f.symbol] = float(f.fee) * (1 - closed / abs(q))
        pos[f.symbol] = new
    return results


def compute_metrics(curve: list[tuple[datetime, Decimal | float]], fills: list[Fill],
                    starting_cash: Decimal | float, fees_paid=0, financing_paid=0) -> dict:
    values = [float(v) for _, v in curve]
    start = float(starting_cash)
    end = values[-1] if values else start
    total_return = end / start - 1 if start > 0 else 0.0
    out = {
        "start_value": round(start, 2),
        "end_value": round(end, 2),
        "net_pnl": round(end - start, 2),
        "total_return": total_return,
        "max_drawdown": max_drawdown(values) if values else 0.0,
        "fills": len(fills),
        "fees": round(float(fees_paid), 2),
        "financing": round(float(financing_paid), 2),
    }
    if len(curve) >= 2:
        days = (curve[-1][0] - curve[0][0]).total_seconds() / 86400
        if days >= 30 and end > 0 and start > 0:
            out["cagr"] = (end / start) ** (365 / days) - 1
        rets = [values[i] / values[i - 1] - 1 for i in range(1, len(values)) if values[i - 1] > 0]
        if len(rets) > 2:
            mean = sum(rets) / len(rets)
            var = sum((r - mean) ** 2 for r in rets) / (len(rets) - 1)
            sd = math.sqrt(var)
            ppy = periods_per_year([(t, float(v)) for t, v in curve])
            out["sharpe"] = (mean / sd * math.sqrt(ppy)) if sd > 0 else 0.0
            out["volatility"] = sd * math.sqrt(ppy)
            # Version 4.0: nur Abwärts-Schwankung zählt als Risiko (Sortino); Rendite je Einbruch (Calmar)
            down = math.sqrt(sum(min(r, 0.0) ** 2 for r in rets) / len(rets))
            out["sortino"] = (mean / down * math.sqrt(ppy)) if down > 0 else None
        if out.get("cagr") is not None and out["max_drawdown"] > 0:
            out["calmar"] = out["cagr"] / out["max_drawdown"]
        out["longest_drawdown_days"] = longest_drawdown_days(curve)
    trips = round_trips(fills)
    out["trades"] = len(trips)
    if trips:
        wins = [t for t in trips if t > 0]
        losses = [t for t in trips if t <= 0]
        out["win_rate"] = len(wins) / len(trips)
        out["avg_win"] = sum(wins) / len(wins) if wins else 0.0
        out["avg_loss"] = sum(losses) / len(losses) if losses else 0.0
        gross_loss = -sum(losses)
        out["profit_factor"] = (sum(wins) / gross_loss) if gross_loss > 0 else None
        out["expectancy"] = sum(trips) / len(trips)           # Ø Ergebnis je abgerechnetem Verkauf
        out["best_trade"], out["worst_trade"] = max(trips), min(trips)
    return out


def longest_drawdown_days(curve: list[tuple[datetime, Decimal | float]]) -> float:
    """Längste Zeit unter einem früheren Höchststand (Tage bis zum neuen Hoch bzw. bis heute)."""
    longest, peak, peak_t, under = 0.0, None, None, False
    for t, v in curve:
        v = float(v)
        if peak is None or v >= peak:
            if under:
                longest = max(longest, (t - peak_t).total_seconds() / 86400)
            peak, peak_t, under = v, t, False
        else:
            under = True
    if under and curve:
        longest = max(longest, (curve[-1][0] - peak_t).total_seconds() / 86400)
    return round(longest, 1)


def monthly_returns(curve: list[tuple[datetime, Decimal | float]]) -> dict[tuple[int, int], float]:
    """Rendite je Kalendermonat (lokale Zeit) aus der Depotkurve: letzter Wert des Monats / letzter des Vormonats.
    Ein- und Auszahlungen sind in der Kurve nicht herausgerechnet – bei Sparplänen daher nur grob."""
    last: dict[tuple[int, int], float] = {}
    first: dict[tuple[int, int], float] = {}
    for t, v in curve:
        local = t.astimezone()
        key = (local.year, local.month)
        first.setdefault(key, float(v))
        last[key] = float(v)
    out, prev = {}, None
    for key in sorted(last):
        base = prev if prev is not None else first[key]
        if base > 0:
            out[key] = last[key] / base - 1
        prev = last[key]
    return out
