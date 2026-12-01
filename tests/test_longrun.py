"""Fahrplan Testfall M (Last und Langzeit), beschleunigt: viele Live-Takte hintereinander."""
import time
import tracemalloc
from datetime import datetime, timedelta, timezone

from traid.config import AppConfig
from traid.data.synthetic import SyntheticProvider
from traid.engine import TradingEngine
from traid.factory import make_calendar, make_sim_broker
from traid.storage import Store
from traid.strategies import create_strategy

UTC = timezone.utc


def test_3000_live_ticks_stable_memory_no_duplicates(tmp_path):
    cfg = AppConfig(mode="paper", data_provider="synthetic", market="24/7", symbols=["A", "B"], interval="1m",
                    starting_cash=1000.0, fee_profile="zero")
    cfg.autopilot.enabled = False
    cfg.strategy.name = "rsi"
    cfg.strategy.params = {"period": 3, "low": 45.0, "high": 55.0}
    cfg.trading.allow_short = True
    cfg.risk.trading_hours_only = False
    cfg.risk.max_orders_per_day = 100000
    cfg.risk.max_daily_loss_pct = 1.0
    cfg.risk.max_drawdown_pct = 1.0
    cal = make_calendar(cfg)
    clock = {"t": datetime(2026, 3, 2, 0, 0, tzinfo=UTC)}
    store = Store(tmp_path / "long.db")
    eng = TradingEngine(cfg, make_sim_broker(cfg, cal), SyntheticProvider(cal, seed=9),
                        create_strategy(cfg.strategy.name, cfg.strategy.params), store=store, calendar=cal,
                        clock=lambda: clock["t"])
    run = eng.start_run()
    eng.warmup()
    # 1) Tempo ohne Messwerkzeug (tracemalloc bremst stark, besonders unter Windows)
    t0 = time.time()
    for _ in range(1500):
        clock["t"] += timedelta(minutes=1)
        eng.live_tick()
    per_tick = (time.time() - t0) / 1500
    # 2) Speicher über weitere 1500 Takte: darf nach der Anlaufphase nicht unbegrenzt wachsen
    tracemalloc.start()
    baseline = None
    for i in range(1500):
        clock["t"] += timedelta(minutes=1)
        eng.live_tick()
        if i == 200:
            baseline = tracemalloc.get_traced_memory()[0]
    current = tracemalloc.get_traced_memory()[0]
    tracemalloc.stop()
    eng._flush_equity()
    fills = store.fills(run)
    assert len(fills) > 50                                          # es wurde wirklich gehandelt
    assert len({f.fill_id for f in fills}) == len(fills)            # keine Doppelbuchung
    assert store.ledger_balance(run) == eng.broker.acct.cash        # Kassenbuch stimmt auf den Cent
    assert current - baseline < 30 * 1024 * 1024                    # kein unbegrenztes Speicherwachstum
    assert per_tick < 0.1                                           # < 100 ms je Abfrage (Takt: 2 Min.)
    assert store.integrity_ok()
