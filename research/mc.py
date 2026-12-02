import sys, logging
from pathlib import Path
import numpy as np
logging.disable(logging.CRITICAL)
sys.path.insert(0, str(Path(__file__).parent))
import turbo_lib as T
T.DATA = Path(sys.argv[1]); T.RETURN_CURVE = True
rng = np.random.default_rng(42)

def stats(name, curve):
    ts = np.array([t.timestamp() for t, _ in curve]); v = np.array([float(x) for _, x in curve])
    out = {}
    for days in (30, 91):
        reach, end = [], []
        for i in range(len(ts)):
            j = np.searchsorted(ts, ts[i] + days * 86400)
            if j >= len(ts): break
            seg = v[i:j + 1] / v[i] - 1
            reach.append(seg.max() >= 0.2); end.append(seg[-1])
        end = np.array(end)
        out[days] = (np.mean(reach), np.mean(end >= 0.2), np.mean(end <= -0.2), np.percentile(end, [5, 25, 50, 75, 95]))
    # Block-Bootstrap: 10.000 Pfade über 3 Kalendermonate aus Monatsblöcken (Dichte der Kursreihe beachten)
    r = v[1:] / v[:-1] - 1
    per_day = len(v) / ((ts[-1] - ts[0]) / 86400)
    block = max(5, int(round(30.4 * per_day)))
    paths = []
    for _ in range(10000):
        starts = rng.integers(0, len(r) - block, 3)
        path = np.concatenate([r[s:s + block] for s in starts])
        paths.append(np.cumprod(1 + path))
    paths = np.array(paths)
    mc_reach = np.mean(paths.max(axis=1) >= 1.2); mc_end = paths[:, -1] - 1
    print(f"\n{name}  (Punkte je Tag {per_day:.2f}, Block {block})")
    for days, (reach, endhit, loss, pct) in out.items():
        label = "1 Monat " if days == 30 else "3 Monate"
        print(f"  historisch {label}: +20 % irgendwann erreicht {reach*100:5.1f} %, am Ende ≥ +20 % {endhit*100:5.1f} %, "
              f"am Ende ≤ −20 % {loss*100:4.1f} %  | Ergebnis 5/25/50/75/95 %: " + " / ".join(f"{x*100:+.0f}" for x in pct))
    print(f"  Monte Carlo 3 Monate (10.000 Pfade): +20 % irgendwann {mc_reach*100:5.1f} %, am Ende ≥ +20 % "
          f"{np.mean(mc_end >= 0.2)*100:5.1f} %, ≤ −20 % {np.mean(mc_end <= -0.2)*100:4.1f} %, Verlust überhaupt "
          f"{np.mean(mc_end < 0)*100:4.1f} %, Median {np.median(mc_end)*100:+.1f} %")

for spec, label in (("preset", "TURBO (Supertrend, 2x Hebel, Gewinnsicherung 30 %)"), ("buy_hold", "Halten desselben Korbs"),
                    ("supertrend", "Supertrend ohne Hebel")):
    curve = T.run("P:turbo", None, "XETRA", "2018-01-02", spec)
    stats(label, curve)
