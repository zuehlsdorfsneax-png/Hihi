"""Version 3.6 – zukunftsfest: Stufen aus drei Bausteinen messen.

Bausteine: Maximal-Regel (Nasdaq-100 + Krypto, Supertrend, Hebel bei Gier) · Welt-Trend (Supertrend über einen
breit gestreuten Korb aus vielen Anlageklassen – Idee: Moskowitz/Ooi/Pedersen 2012, Hurst/Ooi/Pedersen 2017,
Faber 2007) · Sicher (Geldmarkt, Staatsanleihen, Gold – Autopilot vorsichtig).

Zwei Welten:
* US-Welt 2008–2026 (Finanzkrise, Jahre ohne Krypto-Boom; nie zum Einstellen von TRAID benutzt):
  Maximal = QQQ + Bitcoin (ab 2014), Welt-Trend = S&P 500, Nebenwerte, Industrieländer, Schwellenländer, lange
  Staatsanleihen, Rohstoffe, Immobilien; Sicher = BIL/IEF/GLD
* EU-Welt 2018–2026 (die Werte, die TRAID wirklich handelt): Maximal = SXRV + BTC + ETH, Welt-Trend = Welt, Schwellen-
  länder, USA, Europa, Immobilien, Rohstoffe (Xetra); Sicher = XEON/EUNH/4GLD
Ein Wert gehört immer nur zu einem Baustein (sonst steuerten zwei Regeln denselben Bestand).

Ein Lauf je Mischung und Welt (mit Vorlauf), Kennzahlen je Teilzeitraum aus derselben Depotkurve.
Nutzung: zukunft.py DATADIR [mischung,mischung,…] [US,EU]   mischung = maximal/welttrend/sicher in Prozent, z. B. 30/0/70
(„@0.8“ dahinter = Schwankungs-Bremse für die Maximal-Regel; ohne „@“ wie im Programm, „@0“ = ohne Bremse).
"""
import copy
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path

logging.disable(logging.CRITICAL)
from traid.config import AppConfig, apply_risk_preset, effective_config  # noqa: E402
from traid.data.csv_provider import load_csv  # noqa: E402
from traid.engine import TradingEngine  # noqa: E402
from traid.factory import make_calendar, make_sim_broker  # noqa: E402
from traid.strategies import create_strategy  # noqa: E402
import traid.data.sentiment as sentiment  # noqa: E402

UTC = timezone.utc
DATA = Path(sys.argv[1])
sentiment.load_folder(DATA)
sentiment.OFFLINE = True

WORLDS = {
    "US": {"maximal": ["QQQ", "BTC-EUR"],
           "welttrend": ["SPY", "IWM", "VEA", "VWO", "TLT", "DBC", "VNQ"],
           "sicher": ["BIL", "IEF", "GLD"], "start": "2007-07-26",
           "windows": [("2008–26", "2008-08-01", None), ("2008–12", "2008-08-01", "2012-12-31"),
                       ("2013–17", "2013-01-02", "2017-12-29"), ("2018–21", "2018-01-02", "2021-12-31"),
                       ("2022–26", "2022-01-03", None)]},
    "EU": {"maximal": ["SXRV.DE", "BTC-EUR", "ETH-EUR"],
           "welttrend": ["EUNL.DE", "IS3N.DE", "SXR8.DE", "EUNK.DE", "IQQ6.DE", "EXXY.DE"],
           "sicher": ["XEON.DE", "EUNH.DE", "4GLD.DE"], "start": "2015-01-02",
           "windows": [("2018–26", "2018-01-02", None), ("ab 2022", "2022-01-03", None),
                       ("2018–21", "2018-01-02", "2021-12-31")]},
}


def template():
    """Bausteine-Einstellungen von „Clever“ als Vorlage (Regeln, Hebel, Short, Selbstkontrolle wie im Programm)."""
    cfg = AppConfig()
    apply_risk_preset(cfg.autopilot, "clever")
    return effective_config(cfg)


def sleeves_for(world: dict, mix: tuple[float, float, float], vt: float | None = None) -> list[dict]:
    base = {p["preset"]: p for p in template().strategy.params["sleeves"]}
    out = []
    m, w, s = mix
    if m > 0:
        sl = {**copy.deepcopy(base["maximal"]), "share": m, "symbols": list(world["maximal"])}
        if vt is not None:                       # Schwankungs-Bremse (Moreira/Muir 2017, Harvey u. a. 2018); 0 = aus
            sl["params"] = {**sl["params"], "vol_target": vt}
        out.append(sl)
    if w > 0:
        out.append({"name": "Welt-Trend", "preset": "welttrend", "share": w, "strategy": "supertrend", "params": {},
                    "symbols": list(world["welttrend"]), "leverage": 1.0, "short": False, "safe": False})
    if s > 0:
        out.append({**copy.deepcopy(base["sicher"]), "share": s, "symbols": list(world["sicher"])})
    return out


def run(world_name: str, mix: tuple[float, float, float], vt: float | None = None) -> dict:
    world = WORLDS[world_name]
    eff = template()
    sleeves = sleeves_for(world, mix, vt)
    symbols = list(dict.fromkeys(sym for sl in sleeves for sym in sl["symbols"]))
    lev = max(sl["leverage"] for sl in sleeves)
    cfg = copy.deepcopy(eff)
    cfg.mode, cfg.interval, cfg.symbols = "backtest", "1d", symbols
    cfg.market = "24/7" if any("-" in s for s in symbols) else "NYSE"
    cfg.starting_cash = 10000.0
    cfg.trading.leverage = lev
    cfg.risk.max_leverage = max(cfg.risk.max_leverage, lev)
    cfg.risk.max_position_pct = max(cfg.risk.max_position_pct, lev)
    cfg.risk.max_drawdown_pct = 1.0
    cfg.risk.max_daily_loss_pct = 1.0
    cfg.risk.max_orders_per_day = 1000
    cal = make_calendar(cfg)
    s0 = datetime.fromisoformat(world["start"]).replace(tzinfo=UTC)
    bars = {}
    for s in symbols:
        b = load_csv(DATA / f"{s}.csv", s, cal).bars[s]
        bars[s] = [x for x in b if x.ts >= s0]
    strat = create_strategy("bausteine", {"sleeves": sleeves, "leverage": lev})
    eng = TradingEngine(cfg, make_sim_broker(cfg, cal), None, strat, store=None, calendar=cal)
    curve = eng.run_backtest(bars).equity_curve
    out = {}
    for name, a, b in world["windows"]:
        t0 = datetime.fromisoformat(a).replace(tzinfo=UTC)
        t1 = datetime.fromisoformat(b).replace(tzinfo=UTC) if b else None
        part = [(t, float(v)) for t, v in curve if t >= t0 and (t1 is None or t <= t1)]
        v0, v1 = part[0][1], part[-1][1]
        yrs = max((part[-1][0] - part[0][0]).days / 365.25, 0.1)
        peak, dd = v0, 0.0
        for _, v in part:
            peak = max(peak, v)
            dd = max(dd, 1 - v / peak)
        out[name] = ((v1 / v0) ** (1 / yrs) - 1, dd)
    return out


if __name__ == "__main__":
    # „30/0/70@0.5“ = Schwankungs-Bremse 0,5; ohne „@“ wie im Programm (seit 3.6: 0,8); „@0“ = ohne Bremse
    specs = (sys.argv[2] if len(sys.argv) > 2 else "30/0/70,15/15/70").split(",")
    for world_name in sys.argv[3].split(",") if len(sys.argv) > 3 else ("US", "EU"):
        for spec in specs:
            part, _, vt = spec.partition("@")
            mix = tuple(float(x) / 100 for x in part.split("/"))
            res = run(world_name, mix, float(vt) if vt else None)
            label = spec
            print(f"{world_name} {label:12} " + " | ".join(f"{k} {c * 100:5.1f}% DD{d * 100:3.0f}"
                                                        for k, (c, d) in res.items()), flush=True)
