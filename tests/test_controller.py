"""Controller ohne Oberfläche: Start im Worker-Thread, Snapshot, manuelle Order, Stopp, Doppelstart-Sperre."""
import time
from decimal import Decimal

from traid.config import AppConfig, save_config
from traid.controller import Controller
from traid.engine import EngineState, ManualOrderRequest
from traid.storage import Store


def wait_for(cond, timeout=20.0):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.05)
    return False


def test_controller_paper_run_with_synthetic_24_7(tmp_home):
    cfg = AppConfig(mode="paper", data_provider="synthetic", market="24/7", symbols=["DEMO"], interval="1m",
                    starting_cash=1000.0, fee_profile="zero")
    cfg.strategy.name = "manual"
    cfg.autopilot.enabled = False
    cfg.trading.poll_seconds = 5
    save_config(cfg)
    ctl = Controller(store=Store())
    assert ctl.start() is None
    assert ctl.start() is not None                       # zweiter Start gesperrt (kein zweiter Worker)
    assert wait_for(lambda: ctl.snapshot() is not None and ctl.snapshot().last_prices)
    ok, msg = ctl.manual_order(ManualOrderRequest("DEMO", "buy", amount=Decimal("100")))
    assert ok, msg
    assert wait_for(lambda: "DEMO" in ctl.snapshot().account.positions)
    ctl.pause()
    assert wait_for(lambda: ctl.snapshot().state is EngineState.PAUSED)
    ctl.stop(flatten=True)
    assert wait_for(lambda: not ctl.is_running)
    assert ctl.snapshot().account.positions == {}
    runs = ctl.store.list_runs()
    assert runs[0]["status"] == "stopped"


def test_controller_rejects_live_without_confirmation(tmp_home):
    cfg = AppConfig(mode="live", broker="alpaca", market="NYSE", symbols=["AAPL"])
    cfg.risk.max_order_value = 100
    save_config(cfg)
    ctl = Controller(store=Store())
    assert "Budget-Deckel" in ctl.start(live_confirmed=False)     # ohne Deckel kein Echtgeld
    cfg.trading.capital_limit = 50
    save_config(cfg)
    ctl = Controller(store=Store())
    assert "nicht bestätigt" in ctl.start(live_confirmed=False)


def test_connection_test_without_tws_gives_helpful_hint(tmp_home):
    cfg = AppConfig(mode="broker_paper", broker="ibkr")
    cfg.ibkr.port = 1          # dort läuft sicher kein TWS
    ctl = Controller(store=Store())
    result = ctl.test_connection(cfg)
    assert result["ok"] is False
    assert "TWS" in result["hint"] or "ib_async" in result["hint"]
