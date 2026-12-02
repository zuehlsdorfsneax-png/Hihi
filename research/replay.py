"""Live-Simulation über den echten Live-Ablauf (live_tick) mit historischen Tageskursen.

Die Uhr läuft Tag für Tag mit 5 Abfragen (00:05, 08:20, 12:00, 16:45, 21:30 UTC). Die Kursquelle verhält sich
wie Yahoo: Tageskerzen sind erst nach Sitzungsende fertig, während der Sitzung gibt es nur den Eröffnungskurs,
Xetra-Kurse kommen ~15 Minuten verzögert. Optional: Sparplan, Neustart (Fortsetzen) in der Mitte.

Nutzung: replay.py DATADIR [preset] [start] [ende] [--sparplan 100] [--neustart] [--backtest]
Prüft am Ende: Kassenbuch = Cash, keine Fehler im Protokoll, keine hängenden Aufträge, Berichte erzeugbar.
"""
import argparse
import bisect
import logging
import os
import sys
import tempfile
import time as _time
from datetime import datetime, timedelta, timezone
from pathlib import Path

logging.disable(logging.CRITICAL)
os.environ.setdefault("TRAID_HOME", tempfile.mkdtemp(prefix="traid-replay-"))

from traid.config import AppConfig, RISK_PRESETS, effective_config  # noqa: E402
from traid.data.base import DataProvider  # noqa: E402
from traid.data.csv_provider import load_csv  # noqa: E402
from traid.engine import EngineState, TradingEngine  # noqa: E402
from traid.factory import make_calendar, make_sim_broker  # noqa: E402
from traid.models import Bar  # noqa: E402
from traid.money import D  # noqa: E402
from traid.storage import Store  # noqa: E402
from traid.strategies import create_strategy  # noqa: E402

UTC = timezone.utc
TICKS = [(0, 5), (8, 20), (12, 0), (16, 45), (21, 30)]


class ReplayProvider(DataProvider):
    name = "replay"

    def __init__(self, bars: dict[str, list[Bar]], calendars: dict, clock):
        self.bars = bars
        self.ts = {s: [b.ts for b in v] for s, v in bars.items()}
        self.cal = calendars
        self.clock = clock

    def _session_end(self, symbol: str, bar: Bar) -> datetime:
        if "-" in symbol:                                   # Krypto: Tageskerze 00:00–24:00 UTC
            return bar.ts + timedelta(days=1)
        cal = self.cal["us" if bar.ts.hour >= 12 else "de"]
        return cal.session_bounds(cal.session_date(bar.ts))[1]

    def feed_time(self, symbol):
        now = self.clock()
        return now - timedelta(minutes=15) if symbol.endswith(".DE") else now

    def history(self, symbol, interval, start, end):
        now = min(end, self.clock())
        asof = self.feed_time(symbol)
        series = self.bars[symbol]
        i0 = bisect.bisect_left(self.ts[symbol], start)
        out = []
        for b in series[i0:]:
            if b.ts > now:
                break
            if b.ts > asof:                                 # Kursquelle hängt hinterher (Xetra ~15 Min.)
                break
            if self._session_end(symbol, b) <= asof:
                out.append(b)
            else:                                           # laufende Sitzung: nur Eröffnungskurs bekannt
                out.append(Bar(symbol, b.ts, b.open, b.open, b.open, b.open, b.volume, final=False))
        return out


def _offline_sentiment(data_dir: Path) -> None:
    """Stimmungsdaten aus dem Datenordner (research/fetch_extra.py) statt aus dem Netz – reproduzierbar."""
    import traid.data.sentiment as sentiment
    sentiment.load_folder(data_dir)
    sentiment.OFFLINE = True


def build(preset: str, savings: float, short: bool = False):
    if preset == "krypto":                     # Krypto pur (wie Kraken): BTC + ETH, Kraken-Gebühren
        cfg = AppConfig(starting_cash=10000.0, fee_profile="kraken")
        cfg.autopilot.assets = ["krypto"]
        cfg.autopilot.allow_short = short
        cfg.savings.amount = savings
        eff = effective_config(cfg)
        eff.fee_profile = "kraken"
        return eff
    p = RISK_PRESETS[preset]
    cfg = AppConfig(starting_cash=10000.0, fee_profile="trade_republic")
    cfg.autopilot.assets = list(p["assets"])
    for f in ("allow_short", "allow_leverage", "short_term"):
        setattr(cfg.autopilot, f, p[f])
    cfg.autopilot.allow_short = cfg.autopilot.allow_short or short
    cfg.autopilot.profile = p.get("profile", 1)
    cfg.autopilot.protection = p.get("protection", 0.0)
    cfg.savings.amount = savings
    return effective_config(cfg)


def load(eff, data_dir: Path, start: datetime, end: datetime):
    cal = make_calendar(eff)
    bars = {}
    for s in eff.symbols:
        b = load_csv(data_dir / f"{s}.csv", s, cal).bars[s]
        bars[s] = [x for x in b if x.ts <= end]
    return bars


def make_engine(eff, data, clock, store):
    cal = make_calendar(eff)
    return TradingEngine(eff, make_sim_broker(eff, cal), data, create_strategy(eff.strategy.name, eff.strategy.params),
                         store=store, calendar=cal, clock=clock)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("data")
    ap.add_argument("preset", nargs="?", default="turbo")
    ap.add_argument("start", nargs="?", default="2022-01-03")
    ap.add_argument("end", nargs="?", default="2026-11-30")
    ap.add_argument("--sparplan", type=float, default=0.0)
    ap.add_argument("--neustart", action="store_true")
    ap.add_argument("--backtest", action="store_true", help="zusätzlich Backtest über denselben Zeitraum")
    ap.add_argument("--verlauf", action="store_true", help="monatlich Depotwert/Cash-Anteil live vs. Backtest")
    ap.add_argument("--strategie", default="", help="Strategie erzwingen, z. B. autopilot:aggressive=1 oder supertrend")
    ap.add_argument("--short", action="store_true", help="„Auf fallende Kurse setzen“ ankreuzen")
    a = ap.parse_args()
    start = datetime.fromisoformat(a.start).replace(tzinfo=UTC)
    end = datetime.fromisoformat(a.end).replace(hour=23, tzinfo=UTC)
    eff = build(a.preset, a.sparplan, a.short)
    if a.strategie:
        from traid.config import StrategyConfig
        name, _, ps = a.strategie.partition(":")
        params = {k: (float(v) if "." in v else int(v)) for k, v in (kv.split("=") for kv in ps.split(",") if kv)}
        eff.strategy = StrategyConfig(name, params)
    bars = load(eff, Path(a.data), start, end)
    _offline_sentiment(Path(a.data))
    clock = {"now": start + timedelta(hours=7)}
    cals = {"de": make_calendar(AppConfig(market="XETRA")), "us": make_calendar(AppConfig(market="NYSE"))}
    data = ReplayProvider(bars, cals, lambda: clock["now"])
    store = Store(Path(os.environ["TRAID_HOME"]) / "replay.db")
    eng = make_engine(eff, data, lambda: clock["now"], store)
    run_id = eng.start_run(ts=clock["now"])
    eng.warmup()
    t0 = _time.time()
    day = start.date()
    restarted = False
    ticks = 0
    mid = start + (end - start) / 2
    trace = {}
    while datetime.combine(day, datetime.min.time(), UTC) <= end:
        if a.verlauf and day.day == 1:
            acc = eng.broker.account()
            trace[f"{day:%Y-%m}"] = (float(acc.equity), float(acc.cash / acc.equity) if acc.equity else 0.0,
                                     sorted(s for s, p in acc.positions.items() if p.qty))
        for h, m in TICKS:
            clock["now"] = datetime(day.year, day.month, day.day, h, m, tzinfo=UTC)
            if clock["now"] > end:
                break
            eng._process_commands()
            if eng.state in (EngineState.RUNNING, EngineState.PAUSED):
                eng.live_tick()
            ticks += 1
        if a.neustart and not restarted and clock["now"] >= mid:
            # Programm schließen und neu starten: Lauf muss nahtlos fortgesetzt werden
            before = eng.broker.account().equity
            eng._do_stop(False, resumable=True)
            eng = make_engine(eff, data, lambda: clock["now"], store)
            eng.resume_run(run_id)
            eng.warmup()
            eng._do_resume()
            after = eng.broker.account().equity
            print(f"Neustart am {clock['now']:%d.%m.%Y}: Depotwert vorher {before}, nachher {after}", flush=True)
            restarted = True
        day += timedelta(days=1)
    eng._publish()
    acct = eng.broker.acct
    snap = eng.broker.account()
    deposits = store.deposits(run_id)
    events = store.events(run_id, limit=100000)
    errors = [e for e in events if e["level"] == "error"]
    warns = {}
    for e in events:
        if e["level"] == "warn":
            key = e["message"].split(":")[0][:60]
            warns[key] = warns.get(key, 0) + 1
    orders = store.orders(run_id, limit=10 ** 6)
    rejected = [o for o in orders if o.status.value == "rejected"]
    years = (end - start).days / 365.25
    growth = float(snap.equity) / float(deposits)
    print(f"\n=== Live-Simulation {a.preset} {a.start} – {a.end} ({ticks} Abfragen, {_time.time() - t0:.0f} s) ===")
    print(f"Strategie {eff.strategy.name} {eff.strategy.params}, Hebel {eff.trading.leverage}, "
          f"Gewinnsicherung {eff.trading.protection}, Sparplan {a.sparplan} €/Monat")
    print(f"Einzahlungen {deposits} €, Depotwert {snap.equity} € (x{growth:.2f}, ca. {(growth ** (1 / years) - 1) * 100:.1f} % "
          f"p. a. ohne Zeitgewichtung), Gebühren {snap.fees_paid} €, Zinsen {snap.financing_paid} €")
    curve = [float(v) for _, v in store.equity_curve(run_id)]
    peak, mdd = 0.0, 0.0
    for v in curve:
        peak = max(peak, v)
        mdd = max(mdd, (peak - v) / peak if peak else 0.0)
    print(f"Größter Rückgang (live): −{mdd * 100:.1f} %")
    print(f"Ausführungen {len(store.fill_rows(run_id))}, Aufträge {len(orders)}, abgelehnt {len(rejected)}")
    for o in rejected[:8]:
        print("   abgelehnt:", o.created_at.date(), o.symbol, o.side.value, o.reason[:100])
    print(f"Fehler im Protokoll: {len(errors)}")
    for e in errors[:8]:
        print("   FEHLER:", e["ts"][:16], e["message"][:140])
    print("Warnungen (häufigste):", sorted(warns.items(), key=lambda kv: -kv[1])[:8])
    ok_ledger = abs(store.ledger_balance(run_id) - acct.cash) < D("0.01")
    print(f"Kassenbuch = Cash: {ok_ledger}  ({store.ledger_balance(run_id)} vs {acct.cash})")
    print(f"Offene Aufträge am Ende: {len(eng._open_orders())}, wartende Signale: {sorted(eng._pending_signals)}")
    reports = sorted(Path(os.environ["TRAID_HOME"]).glob("reports/*/*"))
    print(f"Berichte geschrieben: {sum(1 for r in reports if r.suffix == '.md')} Tages-, "
          f"{sum(1 for r in reports if r.name.startswith('woche'))} Wochen-, "
          f"{sum(1 for r in reports if r.name.startswith('monat'))} Monatsberichte")
    if a.backtest:
        bt_cfg = build(a.preset, 0.0, a.short)
        bt_cfg.mode = "backtest"
        bt_cfg.risk.max_drawdown_pct = eff.risk.max_drawdown_pct
        cal = make_calendar(bt_cfg)
        bt_bars = {s: [b for b in v if b.ts >= start] for s, v in load(bt_cfg, Path(a.data), start, end).items()}
        warm = {s: [b for b in v if b.ts < start] for s, v in load(bt_cfg, Path(a.data), start, end).items()}
        eng2 = TradingEngine(bt_cfg, make_sim_broker(bt_cfg, cal), None,
                             create_strategy(bt_cfg.strategy.name, bt_cfg.strategy.params), calendar=cal)
        merged = {s: warm[s][-400:] + bt_bars[s] for s in bt_bars}
        r = eng2.run_backtest(merged)
        if a.verlauf:
            bt = {}
            for ts, eq in r.equity_curve:
                bt.setdefault(f"{ts:%Y-%m}", float(eq))
            for month, (eq, cash, held) in trace.items():
                print(f"  {month}: live {eq:10.0f} (Cash {cash * 100:3.0f} %)  Backtest {bt.get(month, 0):10.0f}  "
                      f"live gehalten: {','.join(h.split('.')[0] for h in held)}")
        print(f"Backtest gleicher Zeitraum (+400 Tage Vorlauf, ohne Sparplan): Endwert {r.metrics['end_value']}, "
              f"CAGR {r.metrics.get('cagr', 0) * 100:.1f} %, größter Einbruch {r.metrics['max_drawdown'] * 100:.0f} %")
    return 0 if ok_ledger and not errors else 1


if __name__ == "__main__":
    sys.exit(main())
