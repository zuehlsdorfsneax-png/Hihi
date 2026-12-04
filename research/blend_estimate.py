"""Vorab-Schätzung für Bausteine: Depotkurven mehrerer Stufen mischen (monatlich auf feste Anteile zurückgesetzt).
Nutzung: blend_estimate.py DATADIR – grobe Schätzung, die echte Messung macht turbo.py/replay.py mit „bausteine“."""
import sys, logging
from datetime import datetime, timezone, timedelta
from pathlib import Path
logging.disable(logging.CRITICAL)
sys.path.insert(0, str(Path(__file__).parent))
import traid.data.sentiment as sentiment
DATA = Path(sys.argv[1]); sentiment.load_folder(DATA); sentiment.OFFLINE = True
from traid.config import AppConfig, apply_risk_preset, effective_config
from traid.data.csv_provider import load_csv
from traid.engine import TradingEngine
from traid.factory import make_calendar, make_sim_broker
from traid.strategies import create_strategy
UTC = timezone.utc

def curve(preset, start, end, share=None):
    c = AppConfig(mode="backtest", starting_cash=10000.0, fee_profile="trade_republic", interval="1d")
    apply_risk_preset(c.autopilot, preset)
    eff = effective_config(c); eff.mode = "backtest"
    if share is not None:
        eff.trading.risk_share = share
    eff.risk.max_drawdown_pct = 1.0; eff.risk.max_daily_loss_pct = 1.0; eff.risk.max_orders_per_day = 1000
    eff.market = "24/7" if any("-" in s for s in eff.symbols) else "XETRA"
    cal = make_calendar(eff)
    t0 = datetime.fromisoformat(start).replace(tzinfo=UTC) - timedelta(days=500)
    t1 = datetime.fromisoformat(end).replace(tzinfo=UTC)
    bars = {}
    for s in eff.symbols:
        b = load_csv(DATA / f"{s}.csv", s, cal).bars[s]
        bars[s] = [x for x in b if t0 <= x.ts <= t1]
    first = max(v[0].ts for v in bars.values())
    bars = {s: [x for x in v if x.ts >= first] for s, v in bars.items()}
    strat = create_strategy(eff.strategy.name, eff.strategy.params)
    eng = TradingEngine(eff, make_sim_broker(eff, cal), None, strat, store=None, calendar=cal)
    r = eng.run_backtest(bars)
    m0 = datetime.fromisoformat(start).replace(tzinfo=UTC)
    out = {}
    for t, v in r.equity_curve:
        if t >= m0:
            out[t.date()] = float(v)
    return out

def hold(symbol, start, end):
    cal = make_calendar(AppConfig(market="XETRA"))
    b = load_csv(DATA / f"{symbol}.csv", symbol, cal).bars[symbol]
    m0 = datetime.fromisoformat(start).replace(tzinfo=UTC); t1 = datetime.fromisoformat(end).replace(tzinfo=UTC)
    return {x.ts.date(): float(x.close) for x in b if m0 <= x.ts <= t1}

def blend(curves, weights):
    days = sorted(set.intersection(*[set(c) for c in curves]))
    # Werte vortragen
    val = [None] * len(curves)
    eq, out, units, month = 10000.0, [], None, None
    last = [None] * len(curves)
    for d in days:
        last = [c[d] for c in curves]
        if units is None or d.month != month:
            if units is not None:
                eq = sum(u * p for u, p in zip(units, last))
            units = [eq * w / p for w, p in zip(weights, last)]
            month = d.month
        eq_now = sum(u * p for u, p in zip(units, last))
        out.append((d, eq_now))
    v0, v1 = out[0][1], out[-1][1]
    yrs = (out[-1][0] - out[0][0]).days / 365.25
    peak, dd = v0, 0
    for _, v in out:
        peak = max(peak, v); dd = max(dd, 1 - v / peak)
    return (v1 / v0) ** (1 / yrs) - 1, dd

for start, end in (("2018-01-02", "2026-11-30"), ("2022-01-03", "2026-11-30"), ("2018-01-02", "2021-12-31")):
    mx = curve("maximal", start, end)
    au = curve("ausgewogen", start, end)
    cl = curve("clever", start, end)
    sc = curve("sicher", start, end)
    xe = hold("XEON.DE", start, end)
    print(f"--- {start}..{end}")
    for name, cs, ws in (("Clever heute", [cl], [1]), ("Ausgewogen", [au], [1]), ("Maximal", [mx], [1]),
                         ("30 Max + 70 Ausg", [mx, au], [0.3, 0.7]), ("25 Max + 75 Ausg", [mx, au], [0.25, 0.75]),
                         ("35 Max + 65 Ausg", [mx, au], [0.35, 0.65]),
                         ("30 Max + 70 Geldmarkt", [mx, xe], [0.3, 0.7]), ("30 Max + 70 Sicher", [mx, sc], [0.3, 0.7]),
                         ("30 Max + 35 Ausg + 35 Geldm.", [mx, au, xe], [0.3, 0.35, 0.35])):
        cagr, dd = blend(cs, ws)
        print(f"{name:30} {cagr*100:6.1f} % pro Jahr  DD {dd*100:5.1f} %", flush=True)
