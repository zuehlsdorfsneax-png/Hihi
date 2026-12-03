"""Grid-Bot (wie bei Pionex, Binance, OctoBot) auf Stundenkursen nachgerechnet – um die Frage „Warum kein
Grid-Bot?“ mit Zahlen zu beantworten.

Ablauf wie ein Spot-Grid: N Kursstufen (gleicher Abstand in %) zwischen Unter- und Obergrenze um den Startkurs.
Jede Stufe hat ein Fach: entweder Geld (wartet auf Kauf an der Stufe) oder Münzen (warten auf Verkauf eine Stufe
höher). Start: Fächer über dem Kurs werden sofort mit Münzen befüllt (wie bei Pionex). Je Stunde läuft der Kurs
bei grüner Kerze Eröffnung→Tief→Hoch→Schluss, bei roter Eröffnung→Hoch→Tief→Schluss (für den Bot günstig:
Kauf und Verkauf in derselben Stunde zählen). Mit „nachziehen“ wird das Gitter beim Verlassen des Bereichs neu
um den aktuellen Kurs gelegt (Trailing/Infinity-Grid) – Verluste werden dabei realisiert.

Nutzung: grid.py DATADIR SYMBOL [von] [bis] [--tag]
Mit --tag rechnet es auf Tageskursen (lange Zeiträume; unterschätzt den Bot etwas, weil je Tag und Stufe höchstens
ein Kauf und ein Verkauf zählen).
"""
import csv
import sys
from datetime import datetime, timezone
from pathlib import Path


def load(path, start=None, end=None):
    rows = []
    with open(path) as fh:
        for r in csv.DictReader(fh):
            ts = datetime.fromisoformat(r["timestamp"])
            if (start and ts < start) or (end and ts > end):
                continue
            rows.append((ts, float(r["open"]), float(r["high"]), float(r["low"]), float(r["close"])))
    return rows


class Grid:
    def __init__(self, price, cash, width, step, fee):
        self.fee, self.width, self.step = fee, width, step
        self.cash, self.coins = cash, 0.0
        self.trades = 0
        self.profit_trips = 0
        self._build(price)

    def _build(self, price):
        lo, hi = price * (1 - self.width), price * (1 + self.width)
        levels, p = [], lo
        while p < hi:
            levels.append(p)
            p *= 1 + self.step
        self.levels = levels
        total = self.cash + self.coins * price
        self.per_slot = total / len(levels)
        # Münzen auf null bzw. Geld auf null stellen, dann Fächer neu befüllen (Kauf/Verkauf zum Marktkurs)
        need = sum(self.per_slot / price for p in levels if p >= price)
        diff = need - self.coins
        if diff > 0:
            cost = diff * price * (1 + self.fee)
            self.cash -= cost; self.coins += diff
        elif diff < 0:
            self.cash += -diff * price * (1 - self.fee); self.coins += diff
        if diff:
            self.trades += 1
        # Fach i: Menge Münzen (>0) oder None (Geld, wartet auf Kauf an levels[i])
        self.slot = [self.per_slot / price if p >= price else None for p in levels]
        self.lo, self.hi = levels[0], levels[-1] * (1 + self.step)

    def _down(self, low):
        for i, p in enumerate(self.levels):
            if self.slot[i] is None and low <= p and p < self._last:
                qty = self.per_slot / p
                cost = qty * p * (1 + self.fee)
                if cost <= self.cash + 1e-9:
                    self.cash -= cost; self.coins += qty; self.slot[i] = qty; self.trades += 1

    def _up(self, high):
        for i, p in enumerate(self.levels):
            target = p * (1 + self.step)
            if self.slot[i] is not None and high >= target and target > self._last:
                qty = self.slot[i]
                self.cash += qty * target * (1 - self.fee); self.coins -= qty; self.slot[i] = None
                self.trades += 1; self.profit_trips += 1

    def bar(self, o, h, low, c, trail):
        self._last = o
        path = (low, h) if c >= o else (h, low)
        for px in path:
            if px == low:
                self._down(low)
            else:
                self._up(h)
            self._last = px
        if trail and (c < self.lo or c > self.hi):
            self._build(c)

    def value(self, price):
        return self.cash + self.coins * price


def run(bars, width, step, fee, trail):
    g = Grid(bars[0][1], 10000.0, width, step, fee)
    peak, dd = 10000.0, 0.0
    for _, o, h, low, c in bars:
        g.bar(o, h, low, c, trail)
        v = g.value(c)
        peak = max(peak, v); dd = max(dd, 1 - v / peak)
    return g.value(bars[-1][4]), dd, g.trades, g.profit_trips


if __name__ == "__main__":
    daily = "--tag" in sys.argv
    args = [a for a in sys.argv[1:] if a != "--tag"]
    data, sym = Path(args[0]), args[1]
    start = datetime.fromisoformat(args[2]).replace(tzinfo=timezone.utc) if len(args) > 2 else None
    end = datetime.fromisoformat(args[3]).replace(tzinfo=timezone.utc) if len(args) > 3 else None
    bars = load(data / (f"{sym}.csv" if daily else f"{sym}_1h.csv"), start, end)
    p0, p1 = bars[0][1], bars[-1][4]
    peak, dd = p0, 0.0
    for b in bars:
        peak = max(peak, b[2]); dd = max(dd, 1 - b[3] / peak)
    print(f"{sym} {bars[0][0]:%Y-%m-%d} – {bars[-1][0]:%Y-%m-%d}: Halten {p1 / p0 - 1:+.1%} (Einbruch −{dd:.0%})")
    for fee, fee_name in ((0.0005, "0,05 % (Pionex)"), (0.0025, "0,25 % (Kraken Maker)")):
        for trail in (False, True):
            for width in (0.2, 0.35, 0.5):
                for step in (0.005, 0.01, 0.02):
                    if step <= 2 * fee:
                        continue
                    v, d, n, trips = run(bars, width, step, fee, trail)
                    print(f"  Gebühr {fee_name:22} {'nachziehen' if trail else 'fest     '} ±{width:.0%} "
                          f"Abstand {step:.1%}: {v / 10000 - 1:+6.1%}  Einbruch −{d:.0%}  "
                          f"{n:5} Aufträge, {trips:4} Gewinn-Runden", flush=True)
