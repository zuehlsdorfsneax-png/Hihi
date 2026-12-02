"""Misst Strategien auf das Ziel '+20 % in 1–3 Monaten'.
Nutzung: turbo.py DATADIR 'spec;spec' [set1,set2]   spec = name:p=v,...|lev=2,protect=0.2
Ausgabe je Markt: CAGR, max. Einbruch, Anteil 1M/3M-Fenster >= +20 %, Anteil 3M-Fenster <= -20 %, Median 3M."""
import sys, logging, bisect
from pathlib import Path
from collections import defaultdict
from datetime import datetime, timezone, timedelta
logging.disable(logging.CRITICAL)
from traid.config import AppConfig, RISK_PRESETS, effective_config
from traid.data.csv_provider import load_csv
from traid.factory import make_calendar, make_sim_broker
from traid.engine import TradingEngine
from traid.strategies import create_strategy

DATA = Path(sys.argv[1]); SPECS = sys.argv[2].split(";")
import traid.data.sentiment as _sentiment  # noqa: E402
_sentiment.load_folder(DATA)                     # Angst-und-Gier-Index, Wikipedia-Aufrufe (fetch_extra.py)
_sentiment.OFFLINE = True                        # Messung nur mit den Dateien (reproduzierbar)
ONLY = sys.argv[3].split(",") if len(sys.argv) > 3 else None
UTC = timezone.utc
SETS = [
    ("SPY 2000", ["SPY"], "NYSE", None), ("QQQ 2000", ["QQQ"], "NYSE", None), ("DAX 2000", ["^GDAXI"], "XETRA", None),
    ("Welt 2014", ["EUNL.DE", "IS3N.DE", "EUNH.DE", "4GLD.DE"], "XETRA", None),
    ("US-Mix 2004", ["SPY", "TLT", "GLD"], "NYSE", None),
    ("DAX-Aktien 2000", ["SAP.DE", "SIE.DE", "ALV.DE", "BMW.DE", "DTE.DE", "MUV2.DE"], "XETRA", None),
    ("BTC 2014", ["BTC-EUR"], "24/7", None),
    ("Krypto+Anl. 2017", ["BTC-EUR", "ETH-EUR", "EUNH.DE"], "24/7", None),
    ("Offensiv 2014", ["QQQ", "BTC-EUR", "GLD", "TLT"], "24/7", None),
    ("Riskant 2018", None, "XETRA", "2018-01-02"),
    ("Turbo-Korb 2018", ["EUNL.DE", "SXRV.DE", "4GLD.DE", "EUNH.DE", "BTC-EUR", "ETH-EUR"], "24/7", "2018-01-02"),
    ("Turbo 18-21", ["EUNL.DE", "SXRV.DE", "4GLD.DE", "EUNH.DE", "BTC-EUR", "ETH-EUR"], "24/7", "2018-01-02|2021-12-31"),
    ("Turbo 21-26", ["EUNL.DE", "SXRV.DE", "4GLD.DE", "EUNH.DE", "BTC-EUR", "ETH-EUR"], "24/7", "2021-01-04|2026-12-01"),
    ("Riskant 18-21", None, "XETRA", "2018-01-02|2021-12-31"),
    ("Riskant 21-26", None, "XETRA", "2021-01-04|2026-12-01"),
    ("Offensiv 14-19", ["QQQ", "BTC-EUR", "GLD", "TLT"], "24/7", "2014-09-17|2019-12-31"),
    ("Offensiv 19-26", ["QQQ", "BTC-EUR", "GLD", "TLT"], "24/7", "2019-01-02|2026-12-01"),
] + [(f"P:{k}", None, "XETRA", "2018-01-02") for k in RISK_PRESETS] + [
    ("P:turbo 18-21", None, "XETRA", "2018-01-02|2021-12-31"), ("P:turbo 21-26", None, "XETRA", "2021-01-04|2026-12-01"),
    ("P:turbo ab 2022", None, "XETRA", "2022-01-03|2026-12-01"), ("P:ausgewogen ab 2022", None, "XETRA", "2022-01-03|2026-12-01"),
    ("P:riskant ab 2022", None, "XETRA", "2022-01-03|2026-12-01"),
    ("P:maximal ab 2022", None, "XETRA", "2022-01-03|2026-12-01"), ("P:maximal 18-21", None, "XETRA", "2018-01-02|2021-12-31"),
    ("P:sicher ab 2022", None, "XETRA", "2022-01-03|2026-12-01"),
    ("P:wachstum ab 2022", None, "XETRA", "2022-01-03|2026-12-01"),
    ("Krypto BTC+ETH 2017", ["BTC-EUR", "ETH-EUR"], "24/7", None),
    ("Krypto BTC+ETH ab 2022", ["BTC-EUR", "ETH-EUR"], "24/7", "2022-01-03|2026-12-01"),
    ("Krypto BTC+ETH+SOL 2020", ["BTC-EUR", "ETH-EUR", "SOL-EUR"], "24/7", None),
    ("Krypto3 ab 2022", ["BTC-EUR", "ETH-EUR", "SOL-EUR"], "24/7", "2022-01-03|2026-12-01"),
    ("Max-Korb 2020", ["SXRV.DE", "BTC-EUR", "ETH-EUR", "SOL-EUR"], "24/7", "2020-05-01"),
    ("Max-Korb ab 2022", ["SXRV.DE", "BTC-EUR", "ETH-EUR", "SOL-EUR"], "24/7", "2022-01-03|2026-12-01"),
    ("BTC 2018", ["BTC-EUR"], "24/7", "2018-03-01"), ("BTC+ETH 2018", ["BTC-EUR", "ETH-EUR"], "24/7", "2018-03-01"),
    ("Max2 2018", ["SXRV.DE", "BTC-EUR", "ETH-EUR"], "24/7", "2018-01-02"),
    ("Max2 18-21", ["SXRV.DE", "BTC-EUR", "ETH-EUR"], "24/7", "2018-01-02|2021-12-31"),
    ("Max2 ab 2022", ["SXRV.DE", "BTC-EUR", "ETH-EUR"], "24/7", "2022-01-03|2026-12-01")]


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


def windows(curve, days):
    ts = [t.timestamp() for t, _ in curve]; vs = [float(v) for _, v in curve]
    out = []
    for i, t in enumerate(ts):
        j = bisect.bisect_left(ts, t + days * 86400)
        if j >= len(ts):
            break
        out.append(vs[j] / vs[i] - 1)
    return out


def run(setname, symbols, market, start, spec):
    name, params, ov = parse(spec)
    cfg = AppConfig(mode="backtest", starting_cash=10000.0, fee_profile="trade_republic", market=market, interval="1d")
    cfg.autopilot.enabled = False
    eff = None
    if symbols is None:
        key = setname[2:].split(" ")[0] if setname.startswith("P:") else "riskant"
        p = RISK_PRESETS[key]
        ap = AppConfig().autopilot
        for f in ("assets", "allow_short", "allow_leverage", "short_term"): setattr(ap, f, p[f])
        ap.profile = p.get("profile", 1); ap.protection = p.get("protection", 0.0)
        c2 = AppConfig(); c2.autopilot = ap; eff = effective_config(c2)
        symbols = eff.symbols
        if name == "preset":
            name, params = eff.strategy.name, {**eff.strategy.params, **params}
        elif name == "autopilot":
            params = {**{k: v for k, v in eff.strategy.params.items() if eff.strategy.name == "autopilot"}, **params}
    cfg.risk.max_drawdown_pct = 1.0; cfg.risk.max_daily_loss_pct = 1.0; cfg.risk.max_orders_per_day = 1000
    ov_keys = set(ov)
    if ov.pop("kraken", 0):
        cfg.fee_profile = "kraken"
    if ov.pop("maker", 0):
        cfg.fee_profile = "kraken_maker"
    if "cash" in ov:
        cfg.financing.cash_rate_pa = ov.pop("cash")
    if "margin" in ov:
        cfg.financing.margin_rate_pa = ov.pop("margin")
    if "borrow" in ov:
        cfg.financing.borrow_rate_pa = ov.pop("borrow")
    if ov.pop("taxhold", 0):
        cfg.tax.hold_for_tax_free = True
    lev = ov.pop("lev", 1.0)
    if lev > 1:
        cfg.trading.leverage = lev; cfg.risk.max_leverage = lev; cfg.risk.max_position_pct = lev
    if ov.pop("short", 0):
        cfg.trading.allow_short = True
    for k, v in ov.items():
        setattr(cfg.trading, k, v)
    if cfg.trading.protection > 0:
        cfg.trading.protection_multiplier = round((2 - cfg.trading.protection) / cfg.trading.protection, 2)
    if spec.split("|")[0].startswith("preset") and eff is not None:
        # Einstellungen der Risikostufe übernehmen – außer, das Overlay setzt sie ausdrücklich (z. B. lev=3)
        if "lev" not in ov_keys:
            cfg.trading.leverage, cfg.risk.max_leverage = eff.trading.leverage, eff.risk.max_leverage
            cfg.risk.max_position_pct = eff.risk.max_position_pct
        if "protection" not in ov_keys:
            cfg.trading.protection = eff.trading.protection
            cfg.trading.protection_multiplier = eff.trading.protection_multiplier
        if eff.trading.allow_short and "borrow" not in ov_keys:
            cfg.trading.allow_short = True
            cfg.financing.borrow_rate_pa = eff.financing.borrow_rate_pa
    cfg.symbols = symbols
    cal = make_calendar(cfg)
    start, _, end = (start or "").partition("|")
    s0 = datetime.fromisoformat(start).replace(tzinfo=UTC) if start else None
    e0 = datetime.fromisoformat(end).replace(tzinfo=UTC) if end else None
    bars = {}
    for s in symbols:
        b = load_csv(DATA / f"{s}.csv", s, cal).bars[s]
        bars[s] = [x for x in b if (s0 is None or x.ts >= s0) and (e0 is None or x.ts <= e0)]
    first = max(min(x.ts.date() for x in v) for v in bars.values())
    bars = {s: [x for x in v if x.ts.date() >= first] for s, v in bars.items()}
    eng = TradingEngine(cfg, make_sim_broker(cfg, cal), None, create_strategy(name, params), store=None, calendar=cal)
    r = eng.run_backtest(bars)
    m = r.metrics
    # nach Steuern (Schätzung): Abgeltungsteuer je Jahr + kurzfristige Krypto/Gold-Gewinne mit 35 % pers. Satz
    from traid.tax import TaxCalculator
    rows = [{"ts": f.ts.isoformat(), "symbol": f.symbol, "side": f.side.value, "qty": str(f.qty),
             "price": str(f.price), "fee": str(f.fee)} for f in r.fills]
    tax = TaxCalculator(allowance=1000).compute(rows, [])
    paid = sum(float(t.steuer) + (0.35 * float(t.privat_kurzfristig) if t.privat_kurzfristig > 1000 else 0)
               for t in tax.years.values())
    years = max((r.equity_curve[-1][0] - r.equity_curve[0][0]).days / 365.25, 0.1)
    end = float(r.equity_curve[-1][1]) - paid
    after_tax = (end / 10000) ** (1 / years) - 1 if end > 0 else -1
    w1, w3 = windows(r.equity_curve, 30), windows(r.equity_curve, 91)
    w3s = sorted(w3)
    return {"cagr": m.get("cagr", 0), "dd": m["max_drawdown"],
            "hit1": sum(x >= 0.2 for x in w1) / max(len(w1), 1), "hit3": sum(x >= 0.2 for x in w3) / max(len(w3), 1),
            "loss3": sum(x <= -0.2 for x in w3) / max(len(w3), 1), "med3": w3s[len(w3s) // 2] if w3s else 0,
            "trades": m["trades"], "costs": m["fees"] + m["financing"], "after_tax": after_tax}


agg = defaultdict(list)
print(f"{'Markt':17} " + " | ".join(f"{s[:40]:40}" for s in SPECS), flush=True)
for setname, symbols, market, start in SETS:
    if ONLY and setname not in ONLY: continue
    cells = []
    for spec in SPECS:
        try:
            res = run(setname, symbols, market, start, spec)
        except Exception as exc:
            cells.append(f"FEHLER {exc}"[:40]); continue
        agg[spec].append(res)
        cells.append(f"{res['cagr']*100:5.1f}% DD{res['dd']*100:3.0f} 3M≥20:{res['hit3']*100:4.1f}% ≤-20:{res['loss3']*100:4.1f}%")
    print(f"{setname:17} " + " | ".join(f"{c:40}" for c in cells), flush=True)
print("-" * 60)
for spec in SPECS:
    a = agg[spec]; n = len(a)
    if not n: continue
    print(f"{spec[:46]:46} Ø CAGR {sum(x['cagr'] for x in a)/n*100:5.1f}%  Ø DD {sum(x['dd'] for x in a)/n*100:4.0f}%  "
          f"1M≥+20% {sum(x['hit1'] for x in a)/n*100:4.1f}%  3M≥+20% {sum(x['hit3'] for x in a)/n*100:4.1f}%  "
          f"3M≤−20% {sum(x['loss3'] for x in a)/n*100:4.1f}%  Median 3M {sum(x['med3'] for x in a)/n*100:+5.1f}%  "
          f"Plus {sum(1 for x in a if x['cagr']>0)}/{n}  nach Steuern Ø {sum(x['after_tax'] for x in a)/n*100:5.1f}%",
          flush=True)
