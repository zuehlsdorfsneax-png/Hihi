"""Prüfstand für unbekannte Lagen: Wie schlagen sich die Stufen in Situationen, die beim Einstellen nie vorkamen?

Nutzung: robust.py DATADIR 'preset[|overlay];…' [teil=echt,kunst,wackeln] [stufen=clever,ausgewogen]

Drei Teile (alle mit dem echten Rechenkern, echten Gebühren, ohne Blick in die Zukunft):
* echt   – echte Kurse aus Zeiten/Märkten, die zum Einstellen NIE benutzt wurden: Dotcom-Crash 2000–2003,
           Finanzkrise 2007–2009, 2000–2017 insgesamt, andere Werte (Kleinwerte, Schwellenländer, Immobilien,
           DAX-Aktien, Solana statt Bitcoin/Ether).
* kunst  – künstliche Krisen, je 20 Zufallsläufe: Absturz über Nacht, langer Bärenmarkt, Zickzack ohne Trend,
           Blase und Platzen, plötzlich viel wildere Kurse, Krypto-Winter, Datenfehler (Kurs ×10 für einen Tag) –
           und zum Vergleich eine ruhige, normale Zukunft.
* wackeln – die Regel mit leicht veränderten Einstellungen (±30 %): bricht das Ergebnis ein, war es Zufall.

Overlays (hinter „|“, mit Komma): brake=90 (Ausnahme-Bremse: Position kleiner, wenn die Schwankung über dem
90. Perzentil der eigenen Geschichte liegt), lm=365 (Neukauf nur über dem Kurs von vor 365 Tagen),
ens=1 (mehrere Linien), vt=0.6 (feste Ziel-Schwankung), share=0.3 (Anteil im Risiko), check=1 (Kursprüfung).
"""
from __future__ import annotations

import dataclasses
import logging
import math
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import numpy as np

logging.disable(logging.CRITICAL)
from traid.config import AppConfig, apply_risk_preset, effective_config  # noqa: E402
from traid.data.csv_provider import load_csv  # noqa: E402
from traid.engine import TradingEngine  # noqa: E402
from traid.factory import make_calendar, make_sim_broker  # noqa: E402
from traid.models import Bar  # noqa: E402

# Forschung (Version 3.5): Mischung der Stufe „Clever“ verändern, z. B. TRAID_MIX=0.5 → 50 % Maximal + 50 % sicher
import os as _os  # noqa: E402
from traid.config import RISK_PRESETS as _RP  # noqa: E402
if _os.environ.get("TRAID_MIX"):
    _mix = float(_os.environ["TRAID_MIX"])
    _RP["clever"]["sleeves"] = [("maximal", _mix), ("sicher", round(1 - _mix, 4))]
from traid.strategies import create_strategy  # noqa: E402
import traid.data.sentiment as sentiment  # noqa: E402

UTC = timezone.utc
DATA = Path(sys.argv[1])
SPECS = sys.argv[2].split(";")
OPTS = dict(a.split("=", 1) for a in sys.argv[3:] if "=" in a)
PARTS = OPTS.get("teil", "echt,kunst,wackeln").split(",")
SEEDS = int(OPTS.get("laeufe", 20))
sentiment.load_folder(DATA)
sentiment.OFFLINE = True


# ====================================================================== Ausführung
def parse(spec: str):
    head, _, ov = spec.partition("|")
    over = {}
    for kv in filter(None, ov.split(",")):
        k, v = kv.split("=")
        over[k] = float(v)
    return head, over


def relative_brake(strat, pct: float):
    """Ausnahme-Bremse: Liegt die Schwankung der letzten 20 Tage über dem ``pct``-Perzentil der eigenen
    Geschichte (alle 20-Tage-Fenster davor), wird die Position im Verhältnis kleiner (höchstens auf ein Viertel)."""
    inner = strat.on_bar

    def on_bar(ctx, bars, _inner=inner):
        sig = _inner(ctx, bars)
        if sig is None or not sig.target or len(bars) < 160:
            return sig
        closes = np.array([float(b.close) for b in bars[-600:]])
        r = np.diff(np.log(np.maximum(closes, 1e-9)))
        if len(r) < 140:
            return sig
        win = 20
        csum = np.cumsum(np.insert(r ** 2, 0, 0.0))
        vols = np.sqrt((csum[win:] - csum[:-win]) / win)
        now, past = vols[-1], vols[:-win]
        limit = np.percentile(past, pct)
        if now <= limit or limit <= 0:
            return sig
        f = max(0.25, float(limit / now))
        return dataclasses.replace(sig, target=sig.target * f,
                                   reason=f"{sig.reason} · Ausnahme-Bremse ×{f:.2f}")
    strat.on_bar = on_bar
    return strat


def flip_brake(strat, flips: int, days: int = 120, factor: float = 0.25):
    """Zickzack-Bremse: Hat ein Wert in den letzten ``days`` Tagen mindestens ``flips``-mal die Richtung gewechselt
    (Kauf↔Verkauf), funktioniert die Trendregel dort gerade nicht – nur noch ``factor`` der Größe."""
    inner = strat.on_bar

    def on_bar(ctx, bars, _inner=inner):
        sig = _inner(ctx, bars)
        if sig is None or sig.target is None:
            return sig
        st = ctx.state
        side = (sig.target > 0) - (sig.target < 0)
        ts = bars[-1].ts
        if st.get("fb_side") is not None and side != st["fb_side"]:
            st.setdefault("fb_flips", []).append(ts)
        st["fb_side"] = side
        recent = [t for t in st.get("fb_flips", []) if (ts - t).days <= days]
        st["fb_flips"] = recent
        if side and len(recent) >= flips:
            return dataclasses.replace(sig, target=sig.target * factor,
                                       reason=f"{sig.reason} · Zickzack-Bremse ({len(recent)} Wechsel)")
        return sig
    strat.on_bar = on_bar
    return strat


def equity_brake(strat, eng_ref: dict, days: int = 120, factor: float = 0.5):
    """Selbstkontrolle: Liegt der Depotwert unter seinem Durchschnitt der letzten ``days`` Tage, arbeitet die Regel
    gerade gegen uns – Positionen nur ``factor`` so groß, bis es wieder aufwärts geht."""
    inner = strat.on_bar

    def on_bar(ctx, bars, _inner=inner):
        sig = _inner(ctx, bars)
        eng = eng_ref.get("eng")
        if sig is None or not sig.target or eng is None or len(eng.equity_curve) < days:
            return sig
        ts = bars[-1].ts
        vals = [float(v) for t, v in eng.equity_curve if (ts - t).days <= days]
        if len(vals) < 20 or float(eng.equity_curve[-1][1]) >= sum(vals) / len(vals):
            return sig
        return dataclasses.replace(sig, target=sig.target * factor, reason=f"{sig.reason} · Selbstkontrolle")
    strat.on_bar = on_bar
    return strat


def run_case(preset: str, bars: dict[str, list[Bar]], market: str, spec_over: dict, m0: datetime | None = None,
             safe_bars: dict[str, list[Bar]] | None = None) -> dict:
    """Ein Lauf. ``bars`` = riskante Werte; ``safe_bars`` = sichere Werte (nur für Stufen aus Bausteinen: der
    sichere Baustein bekommt diese, die anderen Bausteine die riskanten Werte)."""
    c = AppConfig(mode="backtest", starting_cash=10000.0, fee_profile="trade_republic", market=market,
                  interval="1d")
    apply_risk_preset(c.autopilot, preset)
    eff = effective_config(c)
    eff.mode, eff.symbols, eff.market, eff.interval = "backtest", list(bars), market, "1d"
    eff.risk.max_drawdown_pct = 1.0
    eff.risk.max_daily_loss_pct = 1.0
    eff.risk.max_orders_per_day = 1000
    params = dict(eff.strategy.params)
    over = dict(spec_over)
    if "share" in over:
        eff.trading.risk_share = over.pop("share")
    if "lm" in over:
        params["long_mom"] = int(over.pop("lm"))
    if "ens" in over:
        params["ens"] = int(over.pop("ens"))
    if "vt" in over:
        params["vol_target"] = over.pop("vt")
    if "atr" in over:
        params["atr"] = int(over.pop("atr"))
    if "mult" in over:
        params["mult"] = over.pop("mult")
    if "fng" in over:
        params["fng_boost"] = int(over.pop("fng"))
    if over.pop("noshort", 0):
        eff.trading.allow_short = False
    if "adx" in over:
        params["adx_min"] = int(over.pop("adx"))
    if "cd" in over:
        params["cooldown"] = int(over.pop("cd"))
    if "sc" in over:                                 # Selbstkontrolle im Rechenkern (wie im Programm)
        eff.trading.self_check_days = int(over.pop("sc"))
    if "scm" in over:
        eff.trading.self_check_margin = over.pop("scm")
    if "scf" in over:
        eff.trading.self_check_factor = over.pop("scf")
    if "check" in over:
        eff.risk.price_check = bool(over.pop("check"))
    brake = over.pop("brake", None)
    flips = over.pop("flips", None)
    eqb = over.pop("eqb", None)
    if "ss" in over:
        params["short_size"] = over.pop("ss")
    st_keys = ("long_mom", "ens", "vol_target", "atr", "mult", "fng_boost", "adx_min", "cooldown", "short_size")
    if eff.strategy.name == "bausteine":
        # Bausteine: riskante Bausteine bekommen die Werte des Korbs, der sichere die sicheren Werte; Overlays der
        # Trendregel wirken auf die riskanten Bausteine
        st_over = {k: v for k, v in params.items() if k in st_keys}
        sleeves = []
        for sl in params["sleeves"]:
            sl = dict(sl)
            if sl.get("safe"):
                sl["symbols"] = list(safe_bars or {})
            else:
                sl["symbols"] = list(bars)
                if sl["strategy"] == "supertrend":
                    sl["params"] = {**sl["params"], **{k: v for k, v in st_over.items()
                                                       if v != eff.strategy.params.get(k)}}
            sleeves.append(sl)
        params = {"sleeves": sleeves, "leverage": params["leverage"]}
        bars = {**bars, **(safe_bars or {})}
        eff.symbols = list(bars)
    elif eff.strategy.name != "supertrend":
        params = {k: v for k, v in params.items() if k in ("profile", "aggressive")}
    strat = create_strategy(eff.strategy.name, params)
    if brake:
        strat = relative_brake(strat, brake)
    if flips:
        strat = flip_brake(strat, int(flips))
    ref = {}
    if eqb:
        strat = equity_brake(strat, ref, int(eqb))
    cal = make_calendar(eff)
    eng = TradingEngine(eff, make_sim_broker(eff, cal), None, strat, store=None, calendar=cal)
    ref["eng"] = eng
    res = eng.run_backtest(bars)
    curve = [(t, float(v)) for t, v in res.equity_curve if m0 is None or t >= m0]   # erst ab Messbeginn werten
    v0, v1 = curve[0][1], curve[-1][1]
    years = max((curve[-1][0] - curve[0][0]).days / 365.25, 0.1)
    peak, dd = v0, 0.0
    for _, v in curve:
        peak = max(peak, v)
        dd = max(dd, 1 - v / peak)
    return {"ret": v1 / v0 - 1, "cagr": (v1 / v0) ** (1 / years) - 1 if v1 > 0 else -1, "dd": dd,
            "trades": res.metrics["trades"]}


# ====================================================================== Teil 1: echte, nie benutzte Daten
#: sichere Werte je echtem Zeitraum für Stufen aus Bausteinen (leer = der sichere Teil bleibt Bargeld)
SAFE_REAL = {"Finanzkrise 07-09": ["IEF", "GLD"], "Schwellenl.+Immob. 05-17": ["IEF", "GLD"],
             "Solana statt BTC/ETH": ["XEON.DE", "EUNH.DE", "4GLD.DE"], "Gold+Rohstoffe 06-17": ["IEF"]}
REAL = [  # (Name, Symbole, Markt, Start, Ende) – keine dieser Zeiten/Körbe wurde zum Einstellen benutzt
    ("Dotcom 00-03 QQQ+IWM", ["QQQ", "IWM"], "NYSE", "2000-01-03", "2003-12-31"),
    ("Dotcom 00-03 QQQ+SPY+TLT", ["QQQ", "SPY", "TLT"], "NYSE", "2000-01-03", "2003-12-31"),
    ("Finanzkrise 07-09", ["QQQ", "VWO", "VNQ"], "NYSE", "2007-01-03", "2009-12-31"),
    ("US 2000-2017", ["QQQ", "SPY", "IWM", "VWO"], "NYSE", "2000-01-03", "2017-12-29"),
    ("Schwellenl.+Immob. 05-17", ["VWO", "VNQ", "DBC"], "NYSE", "2005-01-03", "2017-12-29"),
    ("DAX-Aktien 2000-17", ["SAP.DE", "SIE.DE", "ALV.DE", "BMW.DE"], "XETRA", "2000-01-03", "2017-12-29"),
    ("Solana statt BTC/ETH", ["SOL-EUR", "QQQ"], "24/7", "2020-06-01", "2026-11-30"),
    ("Gold+Rohstoffe 06-17", ["GLD", "DBC"], "NYSE", "2006-03-01", "2017-12-29"),
]


def load_real(symbols, market, start, end):
    t0 = datetime.fromisoformat(start).replace(tzinfo=UTC) - timedelta(days=400)   # Vorlauf für die Linien
    t1 = datetime.fromisoformat(end).replace(tzinfo=UTC)
    cal = make_calendar(AppConfig(market=market))
    out = {}
    for s in symbols:
        b = load_csv(DATA / f"{s}.csv", s, cal).bars[s]
        out[s] = [x for x in b if t0 <= x.ts <= t1]
    first = max(v[0].ts for v in out.values())
    return {s: [x for x in v if x.ts >= first] for s, v in out.items()}


# ====================================================================== Teil 2: künstliche Krisen
D = Decimal


def synth(scenario: str, seed: int) -> tuple[dict[str, list[Bar]], str]:
    """Zwei aktienähnliche Werte (Werktage) und ein kryptoähnlicher (täglich), gemeinsamer Markt-Faktor."""
    rng = np.random.default_rng(seed * 7919 + sum(map(ord, scenario)))          # stabil über Programmläufe
    normal = [(400, 0.12, 0.18)]                                  # Vorlauf: ruhiger Aufwärtsmarkt
    seg = {
        "Normale Zukunft": [(900, 0.08, 0.18)],
        "Absturz über Nacht": [(250, 0.15, 0.18), ("gap", -0.35), (500, 0.0, 0.30)],
        "Langer Bärenmarkt": [(800, -0.45, 0.35), (200, 0.05, 0.25)],
        "Zickzack ohne Trend": [("chop", 900, 0.45)],
        "Blase und Platzen": [(300, 0.90, 0.30), (300, -0.90, 0.45), (300, 0.0, 0.30)],
        "Plötzlich wild": [(700, 0.0, 0.80)],
        "Krypto-Winter": [("cryptowinter", 600)],
        "Datenfehler": [(500, 0.08, 0.18)],
        "Alles fällt": [(365, -0.30, 0.25), (300, 0.0, 0.20)],
    }[scenario]
    steps = []                                  # (Drift p. a., Vol p. a., Sprung, Rückkehr zum Mittel)
    for part in normal + seg:
        if part[0] == "gap":
            steps.append((0.0, 0.0, part[1], 0.0, False))
        elif part[0] == "chop":
            steps += [(0.0, part[2], 0.0, 0.08, False)] * part[1]
        elif part[0] == "cryptowinter":
            steps += [(0.0, 0.15, 0.0, 0.0, True)] * part[1]
        else:
            steps += [(part[1], part[2], 0.0, 0.0, False)] * part[0]
    n = len(steps)
    start = datetime(2030, 1, 1, tzinfo=UTC)
    names = {"KUNSTA.DE": 1.0, "KUNSTB.DE": 1.3, "KUNSTK-EUR": 2.5}       # Beta zum Markt
    out: dict[str, list[Bar]] = {s: [] for s in names}
    logp = {s: math.log(100.0) for s in names}
    level = {s: math.log(100.0) for s in names}
    for i, (mu, vol, jump, revert, crypto_winter) in enumerate(steps):
        day = start + timedelta(days=i)
        dt = 1 / 365
        f = rng.standard_normal()
        for s, beta in names.items():
            is_crypto = s.endswith("-EUR")
            v = vol * (beta if is_crypto else 1.0)
            m = mu * (1.6 if is_crypto and mu > 0 else 1.0) + (mu * 0.6 if is_crypto and mu < 0 else 0)
            if crypto_winter:
                m, v = (-1.2, 0.9) if is_crypto else (0.0, 0.15)
            eps = 0.8 * f + 0.6 * rng.standard_normal()
            step = (m - 0.5 * v * v) * dt + v * math.sqrt(dt) * eps
            if jump:
                step += math.log(1 + jump * (1.4 if is_crypto else 1.0))
            if revert:
                step += -revert * (logp[s] - level[s])
            else:
                level[s] = logp[s] + step
            prev = logp[s]
            logp[s] += step
            if not is_crypto and day.weekday() >= 5:
                continue
            o, c = math.exp(prev + (step if jump else 0)), math.exp(logp[s])
            hi = max(o, c) * math.exp(abs(rng.normal(0, v * math.sqrt(dt) * 0.5)))
            lo = min(o, c) * math.exp(-abs(rng.normal(0, v * math.sqrt(dt) * 0.5)))
            ts = day if is_crypto else day.replace(hour=8)
            bar = Bar(s, ts, D(f"{o:.4f}"), D(f"{hi:.4f}"), D(f"{lo:.4f}"), D(f"{c:.4f}"), D(1000), True)
            out[s].append(bar)
    if scenario == "Datenfehler":                                  # ein Tag mit Kurs ×10 bzw. ×0,1 (Datenfehler)
        for s, k in (("KUNSTA.DE", 10), ("KUNSTK-EUR", 0.1)):
            i = len(out[s]) * 2 // 3
            b = out[s][i]
            kd = D(str(k))
            out[s][i] = Bar(s, b.ts, b.open, b.high * kd if k > 1 else b.high, b.low * kd if k < 1 else b.low,
                            b.close * D(str(k)), b.volume, True)
    safe = synth_safe(scenario, rng, n, start)
    return out, "24/7", start + timedelta(days=400), safe      # gewertet ab Ende des ruhigen Vorlaufs


def synth_safe(scenario: str, rng, n: int, start: datetime) -> dict[str, list[Bar]]:
    """Sichere Werte (Werktage): Geldmarkt, Anleihen, Gold. Anleihen laufen je Lauf mal gegen, mal mit dem Markt;
    bei „Alles fällt“ fallen Anleihen ein Jahr lang mit (wie 2022)."""
    params = {"KUNSTGELD.DE": (0.02, 0.005, 0.0), "KUNSTANL.DE": (0.02, 0.06, rng.uniform(-0.4, 0.3)),
              "KUNSTGOLD.DE": (0.04, 0.15, rng.uniform(-0.1, 0.2))}
    out = {s: [] for s in params}
    logp = {s: math.log(100.0) for s in params}
    dt = 1 / 365
    for i in range(n):
        day = start + timedelta(days=i)
        crash = scenario == "Alles fällt" and 400 <= i < 765
        f = rng.standard_normal()
        for s, (mu, vol, rho) in params.items():
            if crash:
                mu, vol = {"KUNSTGELD.DE": (0.005, 0.005), "KUNSTANL.DE": (-0.15, 0.08),
                           "KUNSTGOLD.DE": (0.0, 0.18)}[s]
                rho = 0.5 if s == "KUNSTANL.DE" else rho
            eps = rho * f + math.sqrt(max(1 - rho * rho, 0.0)) * rng.standard_normal()
            prev = logp[s]
            logp[s] += (mu - 0.5 * vol * vol) * dt + vol * math.sqrt(dt) * eps
            if day.weekday() >= 5:
                continue
            o, c = math.exp(prev), math.exp(logp[s])
            hi, lo = max(o, c) * 1.001, min(o, c) * 0.999
            out[s].append(Bar(s, day.replace(hour=8), D(f"{o:.4f}"), D(f"{hi:.4f}"), D(f"{lo:.4f}"),
                              D(f"{c:.4f}"), D(1000), True))
    return out


SCENARIOS = ["Normale Zukunft", "Absturz über Nacht", "Langer Bärenmarkt", "Zickzack ohne Trend", "Blase und Platzen",
             "Plötzlich wild", "Krypto-Winter", "Datenfehler", "Alles fällt"]


# ====================================================================== Ausgabe
def pct(x):
    return f"{x * 100:+6.1f}%"


def main():
    stufen = OPTS.get("stufen", "clever").split(",")
    cases = [(p, s) for p in stufen for s in SPECS]
    if "echt" in PARTS:
        print("== Echte Kurse aus Zeiten/Märkten, die nie zum Einstellen benutzt wurden (pro Jahr, größter Einbruch)")
        agg = defaultdict(list)
        for name, syms, market, a, b in REAL:
            try:
                bars = load_real(syms, market, a, b)
                safe = load_real(SAFE_REAL[name], market, a, b) if name in SAFE_REAL else None
            except FileNotFoundError as exc:
                print(f"{name:26} fehlt: {exc}")
                continue
            cells = []
            for preset, spec in cases:
                head, over = parse(spec)
                r = run_case(preset, bars, "24/7" if any("-" in s for s in syms) else market, over,
                             datetime.fromisoformat(a).replace(tzinfo=UTC), safe)
                agg[(preset, spec)].append(r)
                cells.append(f"{pct(r['cagr'])} DD{r['dd'] * 100:3.0f}")
            print(f"{name:26} " + " | ".join(f"{c:16}" for c in cells), flush=True)
        for (preset, spec), rs in agg.items():
            print(f"  {preset+' '+spec:40} Ø {pct(np.mean([r['cagr'] for r in rs]))} pro Jahr · schlechtester "
                  f"{pct(min(r['cagr'] for r in rs))} · Ø Einbruch {np.mean([r['dd'] for r in rs]) * 100:4.1f}% · "
                  f"tiefster {max(r['dd'] for r in rs) * 100:4.1f}%", flush=True)
    if "kunst" in PARTS:
        print(f"\n== Künstliche Krisen, je {SEEDS} Zufallsläufe (Endergebnis gesamt: Mitte / schlechteste 10 %, "
              "größter Einbruch: Mitte / schlimmster)")
        summary = defaultdict(list)
        for sc in SCENARIOS:
            cells = []
            runs = [synth(sc, k) for k in range(SEEDS)]
            for preset, spec in cases:
                head, over = parse(spec)
                rs = [run_case(preset, bars, market, over, m0, safe) for bars, market, m0, safe in runs]
                summary[(preset, spec)] += rs
                rets = np.array([r["ret"] for r in rs])
                dds = np.array([r["dd"] for r in rs])
                cells.append(f"{pct(np.median(rets))}/{pct(np.percentile(rets, 10))} DD{np.median(dds)*100:3.0f}/"
                             f"{dds.max()*100:3.0f}")
            print(f"{sc:22} " + " | ".join(f"{c:30}" for c in cells), flush=True)
        for (preset, spec), rs in summary.items():
            rets = np.array([r["ret"] for r in rs])
            print(f"  {preset+' '+spec:40} alle Krisen: Mitte {pct(np.median(rets))} · schlechteste 5 % "
                  f"{pct(np.percentile(rets, 5))} · Verlust in {np.mean(rets < 0) * 100:4.1f}% der Läufe · "
                  f"schlimmster Einbruch {max(r['dd'] for r in rs) * 100:4.1f}%", flush=True)
    if "eigen" in PARTS:
        print("\n== Eigene Messdaten (damit wurde eingestellt): was kostet die Schutzregel hier?")
        own = [("Max2 2018", ["SXRV.DE", "BTC-EUR", "ETH-EUR"], "24/7", "2018-01-02", "2026-11-30"),
               ("Max2 ab 2022", ["SXRV.DE", "BTC-EUR", "ETH-EUR"], "24/7", "2022-01-03", "2026-11-30"),
               ("Max2 18-21", ["SXRV.DE", "BTC-EUR", "ETH-EUR"], "24/7", "2018-01-02", "2021-12-31")]
        for name, syms, market, a, b in own:
            bars = load_real(syms, market, a, b)
            safe = load_real(["XEON.DE", "EUNH.DE", "4GLD.DE"], market, a, b)
            cells = []
            for preset, spec in cases:
                _, over = parse(spec)
                r = run_case(preset, bars, market, over, datetime.fromisoformat(a).replace(tzinfo=UTC), safe)
                cells.append(f"{pct(r['cagr'])} DD{r['dd'] * 100:3.0f}")
            print(f"{name:26} " + " | ".join(f"{c:16}" for c in cells), flush=True)
    if "wackeln" in PARTS:
        print("\n== Einstellungen wackeln (Clever-Regel, Tageskurse 2018–2026 und ab 2022)")
        base = [("Max2 2018", ["SXRV.DE", "BTC-EUR", "ETH-EUR"], "24/7", "2018-01-02", "2026-11-30"),
                ("Max2 ab 2022", ["SXRV.DE", "BTC-EUR", "ETH-EUR"], "24/7", "2022-01-03", "2026-11-30")]
        variants = ["", "atr=7", "atr=13", "mult=2.1", "mult=3.9", "fng=50", "fng=70", "share=0.25", "share=0.35"]
        for preset, spec in cases:
            _, over0 = parse(spec)
            for name, syms, market, a, b in base:
                bars = load_real(syms, market, a, b)
                safe = load_real(["XEON.DE", "EUNH.DE", "4GLD.DE"], market, a, b)
                row = []
                for v in variants:
                    over = dict(over0)
                    over.update(parse("x|" + v)[1] if v else {})
                    r = run_case(preset, bars, market, over, datetime.fromisoformat(a).replace(tzinfo=UTC), safe)
                    row.append(f"{v or 'Standard'}: {pct(r['cagr'])} DD{r['dd'] * 100:3.0f}")
                print(f"{preset+' '+spec:22} {name:14} " + " · ".join(row), flush=True)


if __name__ == "__main__":
    main()
