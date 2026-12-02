"""Zusatzdaten für die Forschung (nicht im Repo gespeichert):

* Stundenkurse (Yahoo, max. 730 Tage): <SYMBOL>_1h.csv
* Krypto-Angst-und-Gier-Index (alternative.me, täglich seit 01.02.2018): FNG.csv
* Wikipedia-Seitenaufrufe (Aufmerksamkeit im Internet, täglich seit 01.07.2015): WIKI_<Artikel>.csv

Aufruf:  python research/fetch_extra.py research/data
"""
import csv
import json
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from traid.data.yahoo import YahooProvider

UA = {"User-Agent": "TRAID-Research/1.0 (open-source trading research tool)"}
out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
now = datetime.now(timezone.utc)


def get_json(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as resp:
        return json.load(resp)


# Angst-und-Gier-Index
data = [] if (out / "FNG.csv").exists() and "--neu" not in sys.argv else get_json("https://api.alternative.me/fng/?limit=0&format=json")["data"]
if data:
    rows = sorted((datetime.fromtimestamp(int(d["timestamp"]), timezone.utc).date().isoformat(), int(d["value"]))
                  for d in data)
    with open(out / "FNG.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["date", "value"])
        w.writerows(rows)
    print(f"FNG: {len(rows)} Tage {rows[0][0]} – {rows[-1][0]}")

# Wikipedia-Aufmerksamkeit
for article in ("Bitcoin", "Ethereum", "Solana_(blockchain_platform)", "Cryptocurrency"):
    url = ("https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user/"
           f"{article}/daily/20150701/{now:%Y%m%d}")
    name = article.split("_")[0]
    if (out / f"WIKI_{name}.csv").exists():
        print(f"WIKI_{name}: schon vorhanden")
        continue
    try:
        items = get_json(url)["items"]
    except Exception as exc:          # Wikimedia begrenzt die Abfragen (429) – später erneut versuchen
        print(f"WIKI_{name}: übersprungen ({exc})")
        continue
    with open(out / f"WIKI_{name}.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["date", "views"])
        for it in items:
            ts = it["timestamp"]
            w.writerow([f"{ts[:4]}-{ts[4:6]}-{ts[6:8]}", it["views"]])
    print(f"WIKI_{name}: {len(items)} Tage")

# Stundenkurse
yp = YahooProvider()
for sym in (sys.argv[2].split(",") if len(sys.argv) > 2 and not sys.argv[2].startswith("--") else
            ["BTC-EUR", "ETH-EUR", "SOL-EUR"]):
    bars = [b for b in yp.history(sym, "1h", now - timedelta(days=728), now) if b.final]
    with open(out / f"{sym}_1h.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["timestamp", "open", "high", "low", "close", "volume"])
        for b in bars:
            w.writerow([b.ts.isoformat(), b.open, b.high, b.low, b.close, b.volume or ""])
    print(f"{sym} 1h: {len(bars)} Stunden {bars[0].ts:%Y-%m-%d} – {bars[-1].ts:%Y-%m-%d}")
