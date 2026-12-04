"""Misst Strategien auf das Ziel '+20 % in 1–3 Monaten'.
Nutzung: turbo.py DATADIR 'spec;spec' [set1,set2]   spec = name:p=v,...|lev=2,protect=0.2
Ausgabe je Markt: CAGR, max. Einbruch, Anteil 1M/3M-Fenster >= +20 %, Anteil 3M-Fenster <= -20 %, Median 3M."""
import re, sys, logging, bisect
from pathlib import Path
from collections import defaultdict
from datetime import datetime, timezone, timedelta
logging.disable(logging.CRITICAL)
from traid.config import AppConfig, RISK_PRESETS, effective_config
from traid.data.csv_provider import load_csv
from traid.factory import make_calendar, make_sim_broker
from traid.engine import TradingEngine
from traid.strategies import create_strategy

# Forschung (Version 3.5): Mischung der Stufe „Clever“ verändern, z. B. TRAID_MIX=0.5 → 50 % Maximal + 50 % sicher
import os as _os  # noqa: E402
if _os.environ.get("TRAID_MIX"):
    _mix = float(_os.environ["TRAID_MIX"])
    RISK_PRESETS["clever"]["sleeves"] = [("maximal", _mix), ("sicher", round(1 - _mix, 4))]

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
    ("P:clever ab 2022", None, "XETRA", "2022-01-03|2026-12-01"), ("P:clever 18-21", None, "XETRA", "2018-01-02|2021-12-31"),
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
#: HAA (Keller/Keuning 2023) mit US-ETFs wie in der Studie; „A>B“ = Kurse ab A (Vorlauf), gemessen ab B
HAA_US = ["SPY", "IWM", "VEA", "VWO", "VNQ", "DBC", "IEF", "TLT", "TIP", "BIL"]
SETS += [("HAA-US 2008", HAA_US, "NYSE", "2007-07-26>2008-08-01"),
         ("HAA-US 18-26", HAA_US, "NYSE", "2017-01-03>2018-01-02"),
         ("HAA-US 22-26", HAA_US, "NYSE", "2021-01-04>2022-01-03"),
         ("SPY 08m", ["SPY"], "NYSE", "2007-07-26>2008-08-01"), ("SPY 18m", ["SPY"], "NYSE", "2017-01-03>2018-01-02"),
         ("SPY 22m", ["SPY"], "NYSE", "2021-01-04>2022-01-03"),
         ("SPY+IEF 08m", ["SPY", "IEF"], "NYSE", "2007-07-26>2008-08-01"),
         ("SPY+IEF 18m", ["SPY", "IEF"], "NYSE", "2017-01-03>2018-01-02"),
         ("SPY+IEF 22m", ["SPY", "IEF"], "NYSE", "2021-01-04>2022-01-03")]
#: Version 3.5: alle Stufen in denselben drei Zeiträumen
for _k in RISK_PRESETS:
    for _tag, _span in (("ab 2022", "2022-01-03|2026-12-01"), ("18-21", "2018-01-02|2021-12-31")):
        if not any(s[0] == f"P:{_k} {_tag}" for s in SETS):
            SETS.append((f"P:{_k} {_tag}", None, "XETRA", _span))
    # … und fair MIT Vorlauf (Kurse davor nur zum Einlesen): ohne Vorlauf sitzt der Autopilot (braucht 1 Jahr
    # Geschichte) das erste Jahr in Bargeld – die Supertrend-Stufen (wenige Wochen) wären bevorzugt
    SETS += [(f"P:{_k} w", None, "XETRA", "2015-01-02>2018-01-02"),
             (f"P:{_k} w ab 2022", None, "XETRA", "2018-01-02>2022-01-03|2026-12-01"),
             (f"P:{_k} w 18-21", None, "XETRA", "2015-01-02>2018-01-02|2021-12-31")]
#: Version 3.6 – zukunftsfest: breit gestreute Trendfolge (Moskowitz/Ooi/Pedersen 2012, Hurst/Ooi/Pedersen 2017).
#: US-Korb über 10 Anlageklassen – Zeiten, die nie zum Einstellen von TRAID benutzt wurden (Finanzkrise 2008 ff.)
US_BREIT = ["SPY", "QQQ", "IWM", "VEA", "VWO", "TLT", "IEF", "GLD", "DBC", "VNQ"]
SETS += [("US-Breit 08-26", US_BREIT, "NYSE", "2007-07-26>2008-08-01"),
         ("US-Breit 08-12", US_BREIT, "NYSE", "2007-07-26>2008-08-01|2012-12-31"),
         ("US-Breit 13-17", US_BREIT, "NYSE", "2007-07-26>2013-01-02|2017-12-29"),
         ("US-Breit 22-26", US_BREIT, "NYSE", "2007-07-26>2022-01-03")]
#: derselbe Gedanke mit Xetra-ETFs (in Deutschland handelbar) plus Krypto
WELT_TREND = ["EUNL.DE", "IS3N.DE", "SXR8.DE", "SXRV.DE", "4GLD.DE", "EXXY.DE", "EUNH.DE", "IQQ6.DE", "BTC-EUR",
              "ETH-EUR"]
SETS += [("WeltTrend w", WELT_TREND, "24/7", "2015-01-02>2018-01-02"),
         ("WeltTrend w ab 2022", WELT_TREND, "24/7", "2015-01-02>2022-01-03|2026-12-01"),
         ("WeltTrend w 18-21", WELT_TREND, "24/7", "2015-01-02>2018-01-02|2021-12-31")]
#: Vergleich mit dem Grid-Bot (research/grid.py, Stundenkurse 04.12.2024–02.12.2026)
SETS += [(f"{c} Grid-Zeit", [f"{c}-EUR"], "24/7", "2024-01-01>2024-12-04|2026-12-02") for c in ("BTC", "ETH", "SOL")]
#: HAA mit UCITS-ETFs (Xetra, Euro): S&P 500, Russell 2000, Europa, Schwellenländer, Immobilien, Rohstoffe,
#: $-Staatsanleihen 7–10 J. und 20+ J.; Frühwarnung $ TIPS (IUST), Geldmarkt XEON
HAA_EU = ["SXR8.DE", "ZPRR.DE", "EUNK.DE", "IS3N.DE", "IQQ6.DE", "EXXY.DE", "SXRM.DE", "IS04.DE", "IUST.DE", "XEON.DE"]
HAA_EU_GOLD = HAA_EU + ["4GLD.DE"]
HAA_AUSG = ["EUNH.DE", "4GLD.DE", "EUNL.DE", "IS3N.DE", "IUST.DE", "XEON.DE"]
for tag, warm, meas in (("16-26", "2015-04-01", "2016-05-02"), ("18-26", "2015-04-01", "2018-01-02"),
                        ("22-26", "2015-04-01", "2022-01-03")):
    SETS += [(f"HAA-EU {tag}", HAA_EU, "XETRA", f"{warm}>{meas}"),
             (f"HAA-EU+Gold {tag}", HAA_EU_GOLD, "XETRA", f"{warm}>{meas}"),
             (f"HAA-Ausg {tag}", HAA_AUSG, "XETRA", f"{warm}>{meas}"),
             (f"P:ausgewogen m{tag}", None, "XETRA", f"2014-06-11>{meas}"),
             (f"P:wachstum m{tag}", None, "XETRA", f"2014-06-11>{meas}"),
             (f"P:sicher m{tag}", None, "XETRA", f"2014-06-11>{meas}"),
             (f"Welt m{tag}", ["EUNL.DE"], "XETRA", f"2014-06-11>{meas}"),
             (f"Welt+Anl m{tag}", ["EUNL.DE", "EUNH.DE"], "XETRA", f"2014-06-11>{meas}")]


#: keine Aktien (für die Halloween-Regel): Anleihen, Geldmarkt, Gold, Rohstoffe
NON_EQUITY = {"EUNH", "IEF", "TLT", "TIP", "BIL", "SHV", "XEON", "SXRM", "IS04", "IUST", "SXRL", "DBXP", "EXX6", "IBCI",
              "XUTD", "4GLD", "GLD", "EXXY", "DBC"}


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
        key, *extra = key.split("+")              # „P:ausgewogen+asien“ = Stufe plus zusätzliche Anlageklasse(n)
        from traid.config import apply_risk_preset
        ap = apply_risk_preset(AppConfig().autopilot, key)
        ap.assets = list(ap.assets) + [e for e in extra if e not in ap.assets]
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
    rawsig = ov.pop("rawsig", 0)
    season = ov.pop("season", None)                # Halloween-Regel: Mai–Oktober Aktien × season
    season_scope = int(ov.pop("season_scope", 1))  # 1 = nur Aktien, 2 = auch Krypto
    scale = ov.pop("scale", None)                  # nur diesen Anteil riskant investieren, Rest bleibt Cash
    noshort = ov.pop("noshort", 0)                 # Short der Stufe abschalten (kein Margin-Konto nötig)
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
        cfg.trading.risk_share = eff.trading.risk_share         # Anteil im Risiko (Stufe „Clever“)
        if eff.trading.allow_short and "borrow" not in ov_keys:
            cfg.trading.allow_short = True
            cfg.financing.borrow_rate_pa = eff.financing.borrow_rate_pa
    if noshort:
        cfg.trading.allow_short = False
    cfg.symbols = symbols
    cal = make_calendar(cfg)
    start, _, end = (start or "").partition("|")
    start, _, measure = start.partition(">")
    m0 = datetime.fromisoformat(measure).replace(tzinfo=UTC) if measure else None
    s0 = datetime.fromisoformat(start).replace(tzinfo=UTC) if start else None
    e0 = datetime.fromisoformat(end).replace(tzinfo=UTC) if end else None
    bars = {}
    for s in symbols:
        b = load_csv(DATA / f"{s}.csv", s, cal).bars[s]
        bars[s] = [x for x in b if (s0 is None or x.ts >= s0) and (e0 is None or x.ts <= e0)]
    first = max(min(x.ts.date() for x in v) for v in bars.values())
    bars = {s: [x for x in v if x.ts.date() >= first] for s, v in bars.items()}
    strat = create_strategy(name, params)
    if rawsig:
        # Signale aus Kursen OHNE Ausschüttungen (wie heute live von Yahoo), Abrechnung mit Ausschüttungen (DATA):
        # misst, ob Dividenden-Abschläge die Signale verfälschen. Rohdaten aus dem Nachbarordner „data“.
        raw = {s: {b.ts: b for b in load_csv(DATA.parent / "data" / f"{s}.csv", s, cal).bars[s]} for s in symbols}
        inner = strat.on_bar

        def on_bar(ctx, bars, _inner=inner, _raw=raw):
            if ctx.universe:
                ctx.universe = {s: [_raw[s].get(b.ts, b) for b in v] for s, v in ctx.universe.items()}
                return _inner(ctx, ctx.universe.get(ctx.symbol) or [_raw[ctx.symbol].get(b.ts, b) for b in bars])
            return _inner(ctx, [_raw[ctx.symbol].get(b.ts, b) for b in bars])
        strat.on_bar = on_bar
    if season is not None:
        # „Sell in May“ (Bouman/Jacobsen 2002; Andrade/Chhaochharia/Fuerst 2013): Mai–Oktober den Aktienanteil
        # verkleinern; Anleihen, Geldmarkt, Gold und Rohstoffe bleiben unverändert (Krypto nur mit season_scope=2)
        import dataclasses
        inner_s = strat.on_bar

        def on_bar_season(ctx, bars, _inner=inner_s):
            sig = _inner(ctx, bars)
            if sig is None or sig.target is None or sig.target <= 0 or not 5 <= bars[-1].ts.month <= 10:
                return sig
            crypto = "-" in ctx.symbol
            equity = not crypto and ctx.symbol.upper().split(".")[0] not in NON_EQUITY
            if equity or (crypto and season_scope >= 2):
                return dataclasses.replace(sig, target=sig.target * season,
                                           reason=f"{sig.reason} · Mai–Oktober ×{season:g}")
            return sig
        strat.on_bar = on_bar_season
    if scale is not None:
        # feste Risikoquote: jedes Ziel (Kauf und Short) × scale (Hebel 2x → 2·scale); der Rest bleibt ungenutzt (ohne Zinsen)
        import dataclasses
        inner_x = strat.on_bar

        def on_bar_scale(ctx, bars, _inner=inner_x):
            sig = _inner(ctx, bars)
            if sig is None or sig.target is None or sig.target == 0:
                return sig
            return dataclasses.replace(sig, target=sig.target * scale)       # auch Short-Wetten verkleinern
        strat.on_bar = on_bar_scale
    eng = TradingEngine(cfg, make_sim_broker(cfg, cal), None, strat, store=None, calendar=cal)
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
    curve = r.equity_curve
    cagr, dd = m.get("cagr", 0), m["max_drawdown"]
    if m0 is not None:                                  # erst ab Messbeginn werten (Vorlauf für alle gleich)
        curve = [(t, v) for t, v in curve if t >= m0]
        v0, v1 = float(curve[0][1]), float(curve[-1][1])
        yrs = max((curve[-1][0] - curve[0][0]).days / 365.25, 0.1)
        cagr = (v1 / v0) ** (1 / yrs) - 1
        peak, dd = v0, 0.0
        for _, v in curve:
            peak = max(peak, float(v)); dd = max(dd, 1 - float(v) / peak)
    w1, w3 = windows(curve, 30), windows(curve, 91)
    w3s = sorted(w3)
    return {"cagr": cagr, "dd": dd,
            "hit1": sum(x >= 0.2 for x in w1) / max(len(w1), 1), "hit3": sum(x >= 0.2 for x in w3) / max(len(w3), 1),
            "loss3": sum(x <= -0.2 for x in w3) / max(len(w3), 1), "med3": w3s[len(w3s) // 2] if w3s else 0,
            "trades": m["trades"], "costs": m["fees"] + m["financing"], "after_tax": after_tax}


# Stufen mit Zusatzklasse („P:wachstum+usa ab 2022“): Zeitraum wie die Stufe ohne Zusatz
for wanted in (ONLY or []):
    base = re.sub(r"\+[a-z_+]+", "", wanted)
    if wanted.startswith("P:") and "+" in wanted and not any(s[0] == wanted for s in SETS):
        found = next((s for s in SETS if s[0] == base), None)
        if found is not None:
            SETS.append((wanted, None, found[2], found[3]))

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
