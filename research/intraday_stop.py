"""Supertrend mit echtem Stopp im Tagesverlauf gegen Ausstieg erst zum Tagesschluss (Krypto, Tageskerzen).

Idee (Kaminski/Lo 2014, „When do stop-loss rules stop losses?“): Stopps helfen, wenn Kurse Momentum haben – Krypto
hat das. TRAID prüft den Supertrend einmal täglich nach Tagesschluss und verkauft dann zur Eröffnung. Ein Stopp-Auftrag
an der Börse (Kraken kann das) würde schon im Tagesverlauf auslösen, sobald der Kurs die Linie berührt.

Vergleich auf denselben Tageskerzen (OHLC), gleiche Supertrend-Linie (ATR 10, × 3), Gebühr je Seite 0,4 %
(Kraken-Taker), Stopp-Ausführung 0,2 % schlechter als die Linie (Rutsch), Kurslücken zum Eröffnungskurs:
  close  – wie TRAID heute: Ausstieg zur nächsten Eröffnung, wenn der Schlusskurs unter der Linie liegt
  stop   – Stopp im Tagesverlauf; danach erst wieder kaufen, wenn der Trend frisch nach oben dreht
  stop+  – Stopp im Tagesverlauf; Wiedereinstieg am Folgetag, wenn der Schlusskurs noch über der Linie liegt
Nutzung: intraday_stop.py DATADIR
"""
import csv
import sys
from datetime import datetime
from pathlib import Path

FEE, SLIP = 0.004, 0.002


def load(path: Path):
    rows = []
    with open(path) as f:
        for r in csv.DictReader(f):
            try:
                rows.append((datetime.fromisoformat(r["timestamp"][:10]), float(r["open"]), float(r["high"]),
                             float(r["low"]), float(r["close"])))
            except (KeyError, ValueError):
                continue
    return rows


def supertrend(rows, n=10, mult=3.0):
    """Je Tag: (Trend +1/−1, untere Linie, obere Linie) nach Tagesschluss."""
    out, atr = [], None
    fu = fl = None
    trend = 1
    for i, (_, o, h, l, c) in enumerate(rows):
        pc = rows[i - 1][4] if i else c
        tr = max(h - l, abs(h - pc), abs(l - pc))
        atr = tr if atr is None else (atr * (n - 1) + tr) / n
        mid = (h + l) / 2
        bu, bl = mid + mult * atr, mid - mult * atr
        if fu is None:
            fu, fl = bu, bl
        else:
            fu = min(bu, fu) if pc <= fu else bu
            fl = max(bl, fl) if pc >= fl else bl
        if c > fu:
            trend = 1
        elif c < fl:
            trend = -1
        out.append((trend, fl, fu))
    return out


def run(rows, st, mode, start):
    cash, qty, eq, peak, dd, trades = 1.0, 0.0, [], 0.0, 0.0, 0
    blocked = False                                   # nach Stopp: auf frisches Aufwärtssignal warten (mode stop)
    for i in range(1, len(rows)):
        ts, o, h, l, c = rows[i]
        trend_prev, fl_prev, _ = st[i - 1]
        if ts < start:
            continue
        # 1) Entscheidung von gestern Abend wird zur Eröffnung ausgeführt
        want = trend_prev > 0 and not blocked
        if want and qty == 0:
            qty, cash, trades = cash * (1 - FEE) / o, 0.0, trades + 1
        elif not want and qty > 0:
            cash, qty, trades = qty * o * (1 - FEE), 0.0, trades + 1
        # 2) Stopp im Tagesverlauf an der Linie von gestern
        if mode != "close" and qty > 0 and l <= fl_prev:
            px = min(o, fl_prev) * (1 - SLIP)
            cash, qty, trades = qty * px * (1 - FEE), 0.0, trades + 1
            blocked = mode == "stop"
        # 3) nach Tagesschluss: frisches Abwärtssignal hebt die Sperre auf (nächstes Aufwärtssignal ist „frisch“)
        if st[i][0] < 0:
            blocked = False
        v = cash + qty * c
        eq.append((ts, v))
        peak = max(peak, v)
        dd = max(dd, 1 - v / peak)
    years = (eq[-1][0] - eq[0][0]).days / 365.25
    return (eq[-1][1] / eq[0][1]) ** (1 / years) - 1, dd, trades


def main():
    data = Path(sys.argv[1])
    sets = [("BTC 2018", "BTC-EUR", "2018-01-01"), ("ETH 2018", "ETH-EUR", "2018-01-01"),
            ("SOL 2021", "SOL-EUR", "2021-01-01"), ("BTC ab 2022", "BTC-EUR", "2022-01-01"),
            ("ETH ab 2022", "ETH-EUR", "2022-01-01"), ("SOL ab 2022", "SOL-EUR", "2022-01-01")]
    modes = ("close", "stop", "stop+")
    agg = {m: [] for m in modes}
    print(f"{'Markt':12} " + " | ".join(f"{m:28}" for m in modes))
    for name, sym, start in sets:
        rows = load(data / f"{sym}.csv")
        st = supertrend(rows)
        cells = []
        for m in modes:
            cagr, dd, n = run(rows, st, m, datetime.fromisoformat(start))
            agg[m].append((cagr, dd))
            cells.append(f"{cagr * 100:6.1f} % DD {dd * 100:3.0f} % ({n:3d} Tr.)")
        print(f"{name:12} " + " | ".join(f"{c:28}" for c in cells))
    print("-" * 60)
    for m in modes:
        a = agg[m]
        print(f"{m:6} Ø CAGR {sum(x for x, _ in a) / len(a) * 100:5.1f} %  Ø DD {sum(d for _, d in a) / len(a) * 100:4.0f} %")


if __name__ == "__main__":
    main()
