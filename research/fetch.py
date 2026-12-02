"""Lädt Tageskurse (Yahoo) für die Forschung und speichert sie lokal als CSV (nicht im Repo)."""
import csv, sys
from datetime import datetime, timezone
from pathlib import Path
from traid.data.yahoo import YahooProvider
out = Path(sys.argv[1]); out.mkdir(exist_ok=True)
yp = YahooProvider()
UNIVERSE = sys.argv[2].split(",") if len(sys.argv) > 2 else ["EUNL.DE", "SXR8.DE", "EXS1.DE", "IS3N.DE", "4GLD.DE", "EUNH.DE", "XEON.DE", "SAP.DE", "SIE.DE",
            "ALV.DE", "BMW.DE", "SPY", "QQQ", "TLT", "GLD", "AAPL", "MSFT", "^GDAXI"]
now = datetime.now(timezone.utc)
for sym in UNIVERSE:
    try:
        bars = [b for b in yp.history(sym, "1d", datetime(2000, 1, 1, tzinfo=timezone.utc), now) if b.final]
    except Exception as e:
        print(sym, "ERR", e); continue
    with open(out / f"{sym}.csv", "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["timestamp", "open", "high", "low", "close", "volume"])
        for b in bars:
            w.writerow([b.ts.isoformat(), b.open, b.high, b.low, b.close, b.volume or ""])
    print(f"{sym:8} {len(bars):5} Tage  {bars[0].ts.date() if bars else '-'} – {bars[-1].ts.date() if bars else '-'}")
