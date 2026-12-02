"""Eröffnungs-Strategien: kurz vor bzw. zur Markteröffnung kaufen – gemessen mit Tageskursen (Eröffnung/Schluss).

Varianten (je Handelstag, alle Werte Long, Kosten je Kauf+Verkauf als Prozent abgezogen):
* Overnight:        Kauf in der Schlussauktion, Verkauf zur Eröffnung am nächsten Tag (Schluss -> Eröffnung)
* Tagsüber:         Kauf zur Eröffnung, Verkauf zum Schluss (Eröffnung -> Schluss)
* Lücke runter:     nur wenn die Eröffnung ≥ g % unter dem Vortagesschluss liegt: zur Eröffnung kaufen, zum Schluss
                    verkaufen (Wette auf das Schließen der Kurslücke)
* Lücke hoch:       nur wenn die Eröffnung ≥ g % über dem Vortagesschluss liegt: mitlaufen bis zum Schluss
* Nach Minus-Tag:   wenn der Vortag im Minus schloss: zur Eröffnung kaufen, zum Schluss verkaufen
* Monatswechsel:    Kauf zum Schluss des viertletzten Handelstags, Verkauf zum Schluss des 3. Handelstags im
                    Folgemonat (bekannter Kalendereffekt)
Vergleich: einfach Halten derselben Werte.

Aufruf:  python research/eroeffnung.py research/data
"""
import csv
import sys
from datetime import date
from pathlib import Path

DATA = Path(sys.argv[1])
SYMBOLS = {"SPY": "S&P 500 (USA)", "QQQ": "Nasdaq-100 (USA)", "^GDAXI": "DAX", "EUNL.DE": "MSCI World (Xetra)",
           "SXRV.DE": "Nasdaq-100 (Xetra)", "AAPL": "Apple", "NVDA": "Nvidia", "SAP.DE": "SAP"}
COSTS = (0.0005, 0.0015, 0.0030)          # je Kauf+Verkauf: sehr günstig / IBKR realistisch / mit Spread teurer


def load(sym):
    rows = []
    with open(DATA / f"{sym}.csv") as fh:
        for r in csv.DictReader(fh):
            try:
                o, c = float(r["open"]), float(r["close"])
            except (KeyError, ValueError):
                continue
            if o > 0 and c > 0:
                rows.append((date.fromisoformat(r["timestamp"][:10]), o, c))
    return rows


def cagr(total, days):
    years = days / 365.25
    return total ** (1 / years) - 1 if years > 0 and total > 0 else -1.0


def run(rows, cost, start=date(2010, 1, 1)):
    rows = [r for r in rows if r[0] >= start]
    if len(rows) < 300:
        return None
    # Datenqualität: Tage mit Eröffnung == Vortagesschluss (Yahoo füllt bei Xetra-ETFs gern auf) zählen
    same_open = sum(1 for i in range(1, len(rows)) if abs(rows[i][1] / rows[i - 1][2] - 1) < 1e-9)
    days = (rows[-1][0] - rows[0][0]).days
    res = {}
    hold = rows[-1][2] / rows[0][2]
    res["Halten"] = (cagr(hold, days), 0)
    eq = {k: 1.0 for k in ("Overnight", "Tagsüber", "Lücke runter 1 %", "Lücke runter 2 %", "Lücke hoch 1 %",
                           "Nach Minus-Tag", "Monatswechsel")}
    n = {k: 0 for k in eq}
    for i in range(1, len(rows)):
        d, o, c = rows[i]
        pc = rows[i - 1][2]
        on = o / pc - 1
        idr = c / o - 1
        eq["Overnight"] *= 1 + on - cost
        n["Overnight"] += 1
        eq["Tagsüber"] *= 1 + idr - cost
        n["Tagsüber"] += 1
        if on <= -0.01:
            eq["Lücke runter 1 %"] *= 1 + idr - cost
            n["Lücke runter 1 %"] += 1
        if on <= -0.02:
            eq["Lücke runter 2 %"] *= 1 + idr - cost
            n["Lücke runter 2 %"] += 1
        if on >= 0.01:
            eq["Lücke hoch 1 %"] *= 1 + idr - cost
            n["Lücke hoch 1 %"] += 1
        if i >= 2 and rows[i - 1][2] < rows[i - 2][2]:
            eq["Nach Minus-Tag"] *= 1 + idr - cost
            n["Nach Minus-Tag"] += 1
    # Monatswechsel: Schluss des viertletzten Handelstags bis Schluss des 3. Handelstags im Folgemonat
    by_month: dict[tuple, list[int]] = {}
    for i, (d, _, _) in enumerate(rows):
        by_month.setdefault((d.year, d.month), []).append(i)
    months = sorted(by_month)
    for m0, m1 in zip(months, months[1:]):
        a, b = by_month[m0], by_month[m1]
        if len(a) < 4 or len(b) < 3:
            continue
        buy, sell = rows[a[-4]][2], rows[b[2]][2]
        eq["Monatswechsel"] *= sell / buy - cost
        n["Monatswechsel"] += 1
    for k, v in eq.items():
        res[k] = (cagr(v, days), n[k])
    return res, same_open / len(rows), rows[0][0]


def main():
    for start, label in ((date(2010, 1, 1), "2010–2026"), (date(2022, 1, 1), "2022–2026")):
        print(f"\n===== {label} – Rendite pro Jahr (Anzahl Trades) bei Kosten je Hin+Rück: "
              + " / ".join(f"{c * 100:.2f} %" for c in COSTS) + " =====")
        for sym, name in SYMBOLS.items():
            try:
                rows = load(sym)
            except FileNotFoundError:
                continue
            outs = [run(rows, c, start) for c in COSTS]
            if outs[0] is None:
                continue
            res0, same, first = outs[0]
            warn = f"  ⚠ {same * 100:.0f} % Tage mit Eröffnung = Vortagesschluss (Daten unzuverlässig)" if same > 0.05 else ""
            print(f"\n{name} ({sym}, ab {first}){warn}")
            for key in res0:
                cells = []
                for res, _, _ in outs:
                    r, nn = res[key]
                    cells.append(f"{r * 100:+6.1f} %")
                trades = res0[key][1]
                print(f"  {key:20} " + "  ".join(cells) + (f"   ({trades} Trades)" if trades else ""))


if __name__ == "__main__":
    main()
