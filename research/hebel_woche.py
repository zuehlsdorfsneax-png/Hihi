"""Was bringt eine Woche mit hohem Hebel (bis 100x)? Messung an echten Tageskursen.

Jede Woche wird einmal am Montag eröffnet und nach einer Woche geschlossen (Krypto: 7 Tage, Börse: 5 Handelstage).
Liquidation (Totalverlust des Einsatzes), sobald der Kurs innerhalb der Woche – laut Tageshoch/-tief – um
1/Hebel minus 0,5 % Erhaltungsmarge gegen die Position läuft. Mehr als den Einsatz kann man nicht verlieren
(isolierte Marge bzw. Knock-out-Zertifikat).
Kosten: 0,05 % je Seite auf den Positionswert, Finanzierung 10 % p. a. auf den Positionswert (Long) bzw. 0 (Short).

Richtungen:
  long       – immer kaufen
  trend      – Supertrend (ATR 10 × 3, wie TRAID) am Freitag/Sonntag davor: aufwärts = long, abwärts = short
  hellseher  – kennt die Richtung der Woche vorher (unmöglich, obere Schranke)

Aufruf:  python research/hebel_woche.py <datenordner> [ab-datum] [bis-datum]
"""
import csv
import sys
from datetime import date
from pathlib import Path

import numpy as np

LEVERS = [1, 2, 3, 5, 10, 20, 50, 100]
FEE, MM, FUND = 0.0005, 0.005, 0.10
ASSETS = {"BTC-EUR": True, "ETH-EUR": True, "^GDAXI": False, "NVDA": False}
NAMES = {"BTC-EUR": "Bitcoin", "ETH-EUR": "Ether", "^GDAXI": "DAX", "NVDA": "Nvidia"}


def load(folder: Path, sym: str):
    rows = list(csv.DictReader(open(folder / f"{sym}.csv")))
    d = [date.fromisoformat(r["timestamp"][:10]) for r in rows]
    o, h, low, c = (np.array([float(r[k]) for r in rows]) for k in ("open", "high", "low", "close"))
    return d, o, h, low, c


def supertrend(h, low, c, n=10, mult=3.0):
    tr = np.maximum(h[1:] - low[1:], np.maximum(abs(h[1:] - c[:-1]), abs(low[1:] - c[:-1])))
    trend = np.zeros(len(c))
    fu = fl = None
    t, prev_c = 1, None
    for i in range(n + 1, len(c)):
        atr = tr[i - n:i].mean()
        mid = (h[i] + low[i]) / 2
        up, lo = mid + mult * atr, mid - mult * atr
        fu = up if fu is None or up < fu or prev_c > fu else fu
        fl = lo if fl is None or lo > fl or prev_c < fl else fl
        if t > 0 and c[i] < fl:
            t = -1
        elif t < 0 and c[i] > fu:
            t = 1
        prev_c = c[i]
        trend[i] = t if i >= 3 * n + n else 0
    return trend


def weeks(sym, d, o, h, low, c, start, end, crypto):
    trend = supertrend(h, low, c)
    span = 7 if crypto else 5
    out = []
    for i in range(1, len(d) - span + 1):
        if d[i].weekday() != 0 or not (start <= d[i] <= end):
            continue
        j = i + span - 1
        if (d[j] - d[i]).days > 8:      # Feiertage/Lücken: Woche überspringen
            continue
        e = o[i]
        out.append(dict(day=d[i], ret=c[j] / e - 1, down=1 - low[i:j + 1].min() / e,
                        up=h[i:j + 1].max() / e - 1, trend=trend[i - 1]))
    return out


def result(w, direction, lev):
    if direction == 0:
        return 0.0
    adverse = w["down"] if direction > 0 else w["up"]
    if lev > 1 and adverse >= 1 / lev - MM:
        return -1.0
    r = lev * direction * w["ret"] - 2 * FEE * lev - (FUND / 52 * lev if direction > 0 else 0)
    return max(r, -1.0)


def direction(w, mode):
    if mode == "long":
        return 1
    if mode == "trend":
        return int(w["trend"])
    return 1 if w["ret"] >= 0 else -1


def main():
    folder = Path(sys.argv[1])
    start = date.fromisoformat(sys.argv[2]) if len(sys.argv) > 2 else date(2018, 1, 1)
    end = date.fromisoformat(sys.argv[3]) if len(sys.argv) > 3 else date(2030, 1, 1)
    for sym, crypto in ASSETS.items():
        ws = weeks(sym, *load(folder, sym), start, end, crypto)
        print(f"\n=== {NAMES[sym]}: {len(ws)} Wochen {ws[0]['day']} – {ws[-1]['day']} ===")
        calm = np.mean([w["down"] < 0.005 for w in ws]) * 100
        print(f"Wochen, in denen der Kurs nie 0,5 % unter den Montagskurs fiel: {calm:.1f} %")
        for mode in ("long", "trend", "hellseher"):
            print(f"-- {mode}")
            print(f"{'Hebel':>6} {'Totalverl.':>10} {'Median':>8} {'Schnitt':>8} {'≥+100%':>7} {'beste':>8}"
                  f" {'10 € Einsatz/Woche, Jahr':>24} {'alles drin, 1 J.':>16}")
            for lev in LEVERS:
                rs = np.array([result(w, direction(w, mode), lev) for w in ws])
                act = rs[[direction(w, mode) != 0 for w in ws]]
                liq = np.mean(act <= -0.999) * 100
                yearly = act.mean() * 10 * 52
                logs = np.log1p(np.maximum(rs, -0.999999))
                growth = np.exp(logs.mean() * 52) - 1
                comp = "Totalverlust" if (rs <= -0.999).any() else f"{growth * 100:+.0f} %"
                print(f"{lev:>5}x {liq:>9.1f}% {np.median(act) * 100:>+7.1f}% {act.mean() * 100:>+7.1f}%"
                      f" {np.mean(act >= 1) * 100:>6.1f}% {act.max() * 100:>+7.0f}% {yearly:>+20.0f} €"
                      f" {comp:>16}")
        # Obergrenze: Hellseher mit dem größten Hebel, der in dieser Woche gerade nicht liquidiert worden wäre
        best = []
        for w in ws:
            adverse = w["down"] if w["ret"] >= 0 else w["up"]
            lev = min(100.0, 1 / (adverse + MM))
            best.append(lev * abs(w["ret"]) - 2 * FEE * lev)
        best = np.array(best)
        print(f"Hellseher mit perfektem Hebel je Woche (max. 100x): Median {np.median(best) * 100:+.0f} %,"
              f" beste Woche {best.max() * 100:+.0f} %")
    per_year(folder, "BTC-EUR", "trend")




def per_year(folder: Path, sym: str = "BTC-EUR", mode: str = "trend"):
    """Jedes Kalenderjahr: jede Woche 10 € neu einsetzen – was kommt nach 52 Wochen heraus?"""
    ws = weeks(sym, *load(folder, sym), date(2018, 1, 1), date(2030, 1, 1), ASSETS[sym])
    print(f"\n{NAMES[sym]}, {mode}: jede Woche 10 € neu einsetzen (Summe der Auszahlungen je Jahr)")
    print("Jahr  Einsatz " + " ".join(f"{lev:>6}x" for lev in LEVERS))
    for y in sorted({w["day"].year for w in ws}):
        yw = [w for w in ws if w["day"].year == y and direction(w, mode) != 0]
        pay = [sum(10 * (1 + result(w, direction(w, mode), lev)) for w in yw) for lev in LEVERS]
        print(f"{y}  {10 * len(yw):>5} € " + " ".join(f"{p:>6.0f}€" for p in pay))


if __name__ == "__main__":
    main()
