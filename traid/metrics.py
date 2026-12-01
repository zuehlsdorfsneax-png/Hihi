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
    return out
