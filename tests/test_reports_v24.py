"""Version 2.4: Testbericht zum Weitergeben (Konto und Zeitreise) – vollständig, kompakt, ohne Geheimnisse."""
from datetime import datetime, timezone

from traid.analysis_report import build_report, max_drawdown, save_report
from traid.config import AppConfig
from traid.factory import load_backtest_bars, make_calendar, make_sim_broker
from traid.engine import TradingEngine
from traid.storage import Store
from traid.strategies import create_strategy

UTC = timezone.utc


def _run():
    cfg = AppConfig(mode="backtest", data_provider="synthetic", symbols=["A", "B"], interval="1d",
                    starting_cash=10_000.0, fee_profile="trade_republic", market="XETRA")
    cfg.autopilot.enabled = False
    cfg.backtest.days = 300
    cal = make_calendar(cfg)
    bars, h, _ = load_backtest_bars(cfg, cal, now=datetime(2025, 6, 1, tzinfo=UTC))
    store = Store()
    eng = TradingEngine(cfg, make_sim_broker(cfg, cal), None, create_strategy("trend_sma", {"fast": 5, "slow": 20}),
                        store=store, calendar=cal)
    res = eng.run_backtest(bars, h)
    return cfg, store, res


def test_report_contains_everything_needed_to_improve_the_algorithm(tmp_path):
    cfg, store, res = _run()
    assert res.fills, "Testlauf ohne Käufe – Bericht wäre leer"
    text = build_report(store, res.run_id, title="Testkonto", cfg=cfg, names={"A": "Aktie A"})
    for part in ("# TRAID-Testbericht: Testkonto", "## Kurzfassung", "Größter Rückgang", "## Einstellungen",
                 "## Ergebnis je Wert", "Aktie A (A)", "## Monatsergebnisse", "## Käufe und Verkäufe",
                 "## Auffälligkeiten", "```csv", "datum;depotwert"):
        assert part in text, part
    trade_rows = [line for line in text.splitlines() if line.startswith("| ") and (" Kauf |" in line or
                                                                                    " Verkauf |" in line)]
    assert len(trade_rows) == len(res.fills)                     # jeder Kauf und Verkauf steht drin
    assert "KRAKEN" not in text and "pin" not in text.lower()    # keine Schlüssel, keine PIN
    path = save_report(text, tmp_path, "Mein Depot/1")
    assert path.exists() and path.name.startswith("TRAID-Testbericht-Mein-Depot-1-")


def test_report_stays_compact_for_many_trades():
    cfg, store, res = _run()
    text = build_report(store, res.run_id, title="kurz", cfg=cfg, max_trades=5)
    assert f"die letzten 5 von {len(res.fills)}" in text
    assert max_drawdown([100, 120, 90, 130]) == 0.25


def test_report_uses_time_travel_benchmark():
    cfg, store, res = _run()
    end = res.equity_curve[-1][0]
    text = build_report(store, res.run_id, title="Zeitreise", cfg=cfg, benchmark=[(end, 11_000)])
    assert "| Einfach halten | 11.000,00 € (+10,0 %) |" in text


def test_controller_saves_report_for_the_account(tmp_home):
    from traid.config import save_config
    from traid.controller import Controller
    cfg, store, res = _run()
    save_config(AppConfig())
    ctl = Controller(store=store)
    ok, path, text = ctl.make_analysis_report()
    assert ok and path.endswith(".md") and "zum-weitergeben" in path
    assert text.startswith("# TRAID-Testbericht: Depot")
    empty = Controller(store=Store())
    assert empty.make_analysis_report()[0] is False                  # ohne Lauf: klare Meldung statt Fehler
