"""Misst Strategie-Varianten auf vielen Märkten. Nutzung: suite.py DATADIR 'spec1;spec2' [nur=name1,name2]
spec = strategie:param=wert,...|overlay  (overlay z. B. protect=0.1)"""
import sys, logging, copy, math
from pathlib import Path
from collections import defaultdict
from datetime import datetime, timezone
logging.disable(logging.CRITICAL)
from traid.config import AppConfig, RISK_PRESETS, effective_config
from traid.data.csv_provider import load_csv
from traid.factory import make_calendar, make_sim_broker
from traid.engine import TradingEngine
from traid.strategies import create_strategy

DATA = Path(sys.argv[1]); SPECS = sys.argv[2].split(";")
ONLY = sys.argv[3].split(",") if len(sys.argv) > 3 else None
UTC = timezone.utc
SETS = [  # (Name, Symbole, Markt, Start)
    ("SPY 2000", ["SPY"], "NYSE", None), ("QQQ 2000", ["QQQ"], "NYSE", None), ("DAX 2000", ["^GDAXI"], "XETRA", None),
    ("MSCIW 2009", ["EUNL.DE"], "XETRA", None), ("SP500€ 2010", ["SXR8.DE"], "XETRA", None),
    ("US-Mix 2004", ["SPY", "TLT", "GLD"], "NYSE", None), ("Klassik 2009", ["EUNL.DE", "EUNH.DE", "4GLD.DE"], "XETRA", None),
    ("Welt 2014", ["EUNL.DE", "IS3N.DE", "EUNH.DE", "4GLD.DE"], "XETRA", None),
] + [(f"P:{k}", None, "XETRA", "2018-01-02") for k in RISK_PRESETS]

def parse(spec):
    head, _, overlay = spec.partition("|")
    name, _, ps = head.partition(":")
    params = {}
    for kv in filter(None, ps.split(",")):
        k, v = kv.split("="); params[k] = float(v) if "." in v else int(v)
    ov = {}
    for kv in filter(None, overlay.split(",")):
        k, v = kv.split("="); ov[k] = float(v)
    return name, params, ov

def yearly(curve):
    by = {}
    for ts, v in curve:
        by.setdefault(ts.year, [None, None])
        if by[ts.year][0] is None: by[ts.year][0] = float(v)
        by[ts.year][1] = float(v)
    years = sorted(by); out = {}
    prev = None
    for y in years:
        start = prev if prev is not None else by[y][0]
        out[y] = by[y][1] / start - 1; prev = by[y][1]
    return out

def run(setname, symbols, market, start, spec):
    name, params, ov = parse(spec)
    cfg = AppConfig(mode="backtest", starting_cash=10000.0, fee_profile="trade_republic", market=market, interval="1d")
    cfg.autopilot.enabled = False
    if symbols is None:
        p = RISK_PRESETS[setname[2:]]
        ap = AppConfig().autopilot
        for f in ("assets", "allow_short", "allow_leverage", "short_term"): setattr(ap, f, p[f])
        c2 = AppConfig(); c2.autopilot = ap; eff = effective_config(c2)
        symbols = eff.symbols; cfg.trading.allow_short = eff.trading.allow_short
        if name == "autopilot":
            params = {**eff.strategy.params, **params}
    cfg.symbols = symbols
    cfg.risk.max_drawdown_pct = 1.0; cfg.risk.max_daily_loss_pct = 1.0; cfg.risk.max_orders_per_day = 1000
    for k, v in ov.items():
        if k == "safe":
            cfg.trading.safe_symbol = "XEON.DE" if market == "XETRA" else ""
            if cfg.trading.safe_symbol and "XEON.DE" not in symbols:
                symbols = symbols + ["XEON.DE"]
            continue
        setattr(cfg.trading, k, v)
    cfg.symbols = symbols
    cal = make_calendar(cfg)
    s0 = datetime.fromisoformat(start).replace(tzinfo=UTC) if start else None
    bars = {}
    for s in symbols:
        b = load_csv(DATA / f"{s}.csv", s, cal).bars[s]
        bars[s] = [x for x in b if s0 is None or x.ts >= s0]
    first = max(min(x.ts.date() for x in v) for v in bars.values())
    bars = {s: [x for x in v if x.ts.date() >= first] for s, v in bars.items()}
    eng = TradingEngine(cfg, make_sim_broker(cfg, cal), None, create_strategy(name, params), store=None, calendar=cal)
    r = eng.run_backtest(bars)
    m = r.metrics; ys = yearly(r.equity_curve)
    full = [v for y, v in ys.items()]
    return {"cagr": m.get("cagr", 0), "dd": m["max_drawdown"], "sharpe": m.get("sharpe", 0),
            "pos": sum(1 for v in full if v > 0) / len(full), "worst": min(full), "trades": m["trades"],
            "costs": m["fees"] + m["financing"]}

agg = defaultdict(list)
print(f"{'Markt':14} " + " | ".join(f"{s[:34]:34}" for s in SPECS))
for setname, symbols, market, start in SETS:
    if ONLY and setname not in ONLY: continue
    cells = []
    for spec in SPECS:
        res = run(setname, symbols, market, start, spec); agg[spec].append(res)
        cells.append(f"{res['cagr']*100:5.1f}% DD{res['dd']*100:4.0f}% +J{res['pos']*100:3.0f}% min{res['worst']*100:4.0f}%")
    print(f"{setname:14} " + " | ".join(f"{c:34}" for c in cells), flush=True)
print("-" * 40)
for spec in SPECS:
    a = agg[spec]; n = len(a)
    print(f"{spec[:60]:60} Ø CAGR {sum(x['cagr'] for x in a)/n*100:5.2f}%  Ø DD {sum(x['dd'] for x in a)/n*100:4.1f}%  "
          f"Ø Sharpe {sum(x['sharpe'] for x in a)/n:4.2f}  Ø Gewinnjahre {sum(x['pos'] for x in a)/n*100:4.1f}%  "
          f"schlechtestes Jahr Ø {sum(x['worst'] for x in a)/n*100:5.1f}%  Märkte mit Plus {sum(1 for x in a if x['cagr']>0)}/{n}")
