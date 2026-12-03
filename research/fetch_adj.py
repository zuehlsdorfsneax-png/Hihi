"""Lädt Tageskurse MIT Ausschüttungen (Yahoo „adjclose“) für die Forschung – nötig für Anleihen- und
Geldmarkt-ETFs, deren Ertrag fast nur aus Zinsen besteht (z. B. BIL, IEF, TLT). Speichert OHLC skaliert mit dem
Faktor adjclose/close, also wie ein thesaurierender Fonds. Nutzung: fetch_adj.py ZIELORDNER SYM1,SYM2,..."""
import csv
import sys
from datetime import datetime, timezone
from pathlib import Path

from traid.net import HttpClient

out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
http = HttpClient(timeout=20, retries=2)
now = datetime.now(timezone.utc)
for sym in sys.argv[2].split(","):
  try:
    data = http.get_json("https://query1.finance.yahoo.com/v8/finance/chart/" + sym,
                         params={"interval": "1d", "period1": int(datetime(2000, 1, 1, tzinfo=timezone.utc).timestamp()),
                                 "period2": int(now.timestamp()), "includePrePost": "false", "events": "div,splits"})
    res = data["chart"]["result"][0]
  except Exception as exc:                                # unbekanntes Symbol o. Ä.
    print(f"{sym:8} FEHLER {str(exc)[:80]}"); continue
  if True:
    q = res["indicators"]["quote"][0]
    adj = res["indicators"]["adjclose"][0]["adjclose"]
    rows = []
    for i, t in enumerate(res["timestamp"]):
        o, h, lo, c, a = q["open"][i], q["high"][i], q["low"][i], q["close"][i], adj[i]
        if None in (o, h, lo, c, a) or min(o, h, lo, c, a) <= 0:
            continue
        f = a / c
        ts = datetime.fromtimestamp(int(t), timezone.utc)
        if ts.date() >= now.date():
            continue                                      # laufender Tag ist noch nicht fertig
        rows.append([ts.isoformat(), f"{o * f:.4f}", f"{max(h, o, c) * f:.4f}", f"{min(lo, o, c) * f:.4f}",
                     f"{a:.4f}", q["volume"][i] or ""])
    with open(out / f"{sym}.csv", "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["timestamp", "open", "high", "low", "close", "volume"]); w.writerows(rows)
    print(f"{sym:8} {len(rows):5} Tage  {rows[0][0][:10]} – {rows[-1][0][:10]}  "
          f"Gesamtrendite inkl. Ausschüttungen {float(rows[-1][4]) / float(rows[0][4]) - 1:+.0%}")
