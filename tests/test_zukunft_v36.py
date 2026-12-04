"""Version 3.6: zukunftsfest (Schwankungs-Bremse in der Maximal-Regel) und Oberfläche in Alltagssprache.

Messung: research/ergebnisse/v36_zukunft.txt – US-Welt 2008–2026 und Xetra/Krypto 2018–2026 gleich oder besser,
in keiner künstlichen Krise schlechter. Breite Trendfolge über viele Anlageklassen gemessen und nicht übernommen."""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace

import numpy as np
from conftest import make_bars

from traid.config import MAXIMAL_PARAMS, AppConfig, apply_risk_preset, effective_config
from traid.models import Event, Fill, Side
from traid.money import D
from traid.strategies import create_strategy
from traid.strategies.base import StrategyContext

UTC = timezone.utc


def test_maximal_rule_brakes_wild_assets_in_every_level():
    assert MAXIMAL_PARAMS["vol_target"] == 0.8
    for key in ("ruhig", "clever", "mutig", "maximal"):
        cfg = AppConfig()
        apply_risk_preset(cfg.autopilot, key)
        eff = effective_config(cfg)
        if eff.strategy.name == "bausteine":
            params = {p["preset"]: p for p in eff.strategy.params["sleeves"]}["maximal"]["params"]
        else:
            params = eff.strategy.params
        assert params["vol_target"] == 0.8, key
    # „Sicher“ nutzt die Maximal-Regel nicht
    cfg = AppConfig()
    apply_risk_preset(cfg.autopilot, "sicher")
    assert "vol_target" not in effective_config(cfg).strategy.params


def _last_signal(params, bars):
    """Regel Tag für Tag füttern (sie baut ihre Linie schrittweise auf) und das letzte Signal liefern."""
    strat, ctx, sig = create_strategy("supertrend", params), StrategyContext("X", bars[0].ts, D(0), False), None
    for i in range(1, len(bars) + 1):
        sig = strat.on_bar(ctx, bars[:i])
    return sig


def test_brake_only_acts_above_80_percent_volatility():
    rng = np.random.default_rng(7)
    calm = make_bars("X", list(100 * np.exp(np.cumsum(rng.normal(0.004, 0.01, 300)))))     # ca. 16 % p. a.
    wild = make_bars("X", list(100 * np.exp(np.cumsum(rng.normal(0.006, 0.09, 300)))))     # ca. 140 % p. a.
    a, b = _last_signal({}, calm), _last_signal({"vol_target": 0.8}, calm)
    assert a.target == b.target == 1.0                           # ruhiger Wert: volle Größe wie bisher
    a, b = _last_signal({}, wild), _last_signal({"vol_target": 0.8}, wild)
    assert a.target == 1.0 and 0.5 < b.target < 0.8              # wilder Wert (ca. 120 % p. a.): kleiner gekauft
    assert "Schwankung" in b.reason


def test_hashes_unchanged():
    assert AppConfig().legacy_hash() == "6d023d8e36e27018"
    assert effective_config(AppConfig()).legacy_hash() == "230b56ff1ed8ddf2"


# ---------------------------------------------------------------------------------------------- Oberfläche
def test_fill_notice_reads_like_a_sentence():
    from traid.ui.simple_overview import fill_toast
    title, text = fill_toast({"symbol": "ETH-EUR", "side": "Verkauf", "kind": "Short", "qty": "4.27184262",
                              "price": "458.5890", "fee": "1.00", "realized": "0", "ccy": "EUR"})
    assert title == "Short eröffnet"
    assert text.startswith("Ether: 4,2718 Stück zu je 458,59 € = 1.959,02 €")
    assert "Wette auf fallende Kurse" in text and "@" not in text and "ETH-EUR" not in text
    title, text = fill_toast({"symbol": "SXRV.DE", "side": "Verkauf", "kind": "", "qty": "10", "price": "1040.5",
                              "fee": "1", "realized": "123.4", "ccy": "EUR"})
    assert title == "Verkauft" and "Nasdaq-100: 10 Stück" in text and "Ergebnis +123,40 €" in text
    assert fill_toast({"fill_id": "alt"}) is None                # ältere Ereignisse: Rückfall auf den Text


def test_engine_hands_fill_details_to_the_window():
    from traid.factory import make_calendar, make_sim_broker
    from traid.engine import TradingEngine
    cfg = AppConfig(mode="backtest", data_provider="synthetic", symbols=["X"], interval="1d", starting_cash=10000.0)
    cfg.backtest.liquidate_at_end = False
    cal = make_calendar(cfg)
    eng = TradingEngine(cfg, make_sim_broker(cfg, cal), None, create_strategy("buy_hold", {}), store=None,
                        calendar=cal)
    eng.run_backtest({"X": make_bars("X", [100 + i for i in range(30)])})
    fills = [e for e in eng.events if e.category == "fill"]
    assert fills, "Kauf erwartet"
    data = fills[0].data
    assert data["symbol"] == "X" and data["side"] == "Kauf" and Decimal(data["qty"]) > 0
    assert fills[0].message.startswith("Ausgeführt: Kauf")      # Protokolltext bleibt gleich


def test_activity_page_shows_what_matters_in_words():
    from traid.ui.views_main import event_text, important_event
    now = datetime(2026, 12, 4, 9, tzinfo=UTC)
    fill = Event(now, "trade", "fill", "Ausgeführt: Kauf 0,01 BTC-EUR @ 90000", {
        "symbol": "BTC-EUR", "side": "Kauf", "kind": "", "qty": "0.01", "price": "90000", "fee": "0.5",
        "realized": "0", "ccy": "EUR"})
    data = Event(now, "info", "data", "BTC-EUR: 1020 Balken (1d) für Aufwärmphase geladen", {})
    start = Event(now, "info", "system", "Lauf 12e5cbd180e1 gestartet – Modus Simulation, Broker simulator", {})
    warn = Event(now, "warn", "risk", "Tagesverlust-Grenze erreicht", {})
    assert [important_event(e) for e in (fill, data, start, warn)] == [True, False, True, True]
    assert event_text(fill) == "Gekauft – Bitcoin: 0,01 Stück zu je 90.000,00 € = 900,00 € · Gebühr 0,50 €"
    assert event_text(start) == "Autopilot gestartet"
    assert event_text(warn) == "Tagesverlust-Grenze erreicht"


def test_recent_orders_name_first_and_allocation_rows():
    from traid.ui.simple_overview import allocation_rows, event_rows
    fill = Fill("f1", "o1", "BTC-EUR", Side.SELL, Decimal("0.5"), Decimal("80000"), Decimal("1"),
                datetime(2026, 12, 4, 8, 20, tzinfo=UTC))
    pos = SimpleNamespace(qty=Decimal("-0.5"), last_price=Decimal("80000"))
    acct = SimpleNamespace(currency="EUR", equity=Decimal("100000"), positions={"BTC-EUR": pos})
    snap = SimpleNamespace(recent_fills=[fill], account=acct, names={})
    when, kind, name, amount = event_rows(snap)[0]
    assert (kind, name, amount) == ("Verkauf", "Bitcoin", "40.000,00 €")
    cfg = AppConfig()
    apply_risk_preset(cfg.autopilot, "clever")
    rows = allocation_rows(snap, cfg)
    assert [r[1] for r in rows] == ["30 %", "70 %"]
    assert rows[0][0].startswith("Maximal") and rows[0][2] == "40.000,00 € (40 %)" and rows[0][3] == "davon Short"
    assert "wartet als Bargeld" in rows[1][3]
    apply_risk_preset(cfg.autopilot, "maximal")                 # ohne Bausteine: keine Aufteilung
    assert allocation_rows(snap, cfg) == []
