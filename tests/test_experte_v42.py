"""Version 4.2: Expertenansicht der neuen Oberfläche – Handel von Hand (Suche, Kurs, Vorschau, Auftrag), Positionen,
Signale, Risiko und „Was der Autopilot kaufen darf“ mit Vorschau. Dazu Engine: Handel von Hand auch bei Pause,
Kurse für neu gekaufte Werte, Krypto von Hand rund um die Uhr."""
from __future__ import annotations

import threading
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from types import SimpleNamespace

import pytest
from test_stufenwechsel_v41 import Feed, Fixed, RisingFeed, _cfg, _days, _pump, _Window

from traid import accounts as acc
from traid import config as config_mod
from traid.config import AppConfig, apply_risk_preset
from traid.engine import EngineState, ManualOrderRequest, TradingEngine
from traid.factory import make_calendar, make_sim_broker
from traid.levelswitch import plan_for
from traid.models import Bar, Position
from traid.storage import Store
from traid.webui import data
from traid.webui.bridge import guess_currency, selection_config, trade_problem

UTC = timezone.utc


def _feed():
    days = _days(40)
    bars = {}
    for s, p in {"A": 100, "Z": 30, "BTC-EUR": 200}.items():
        stamps = [days[0] + timedelta(days=i) for i in range(56)] if "-" in s else days
        bars[s] = [Bar(s, t, D(p + i), D(p + i), D(p + i), D(p + i), D(1000)) for i, t in enumerate(stamps)]
    return Feed(bars)


def _engine(clock, store=None):
    c = _cfg(["A"])
    cal = make_calendar(c)
    eng = TradingEngine(c, make_sim_broker(c, cal), _feed(), Fixed({"A": 0.5}), store=store or Store(), calendar=cal,
                        clock=lambda: clock["t"])
    eng.start_run()
    eng.warmup()
    return eng


# ------------------------------------------------------------------------------------------------ Engine
def test_by_hand_while_autopilot_paused_and_new_values_get_prices():
    clock = {"t": datetime(2025, 2, 4, 10, 0, tzinfo=UTC)}           # Dienstag, Xetra offen
    eng = _engine(clock)
    eng._do_pause()
    ok, msg = eng._do_manual(ManualOrderRequest("Z", "buy", amount=D("300")))
    assert ok, msg                                                    # Pause hält nur den Autopiloten an
    assert eng.broker.acct.position_qty("Z") > 0 and "Z" in eng._extra
    clock["t"] = datetime(2025, 2, 7, 10, 0, tzinfo=UTC)
    eng.live_tick()
    # Wert außerhalb der Stufe: weiter Kurse (Freitag 10 Uhr: letzter fertiger Balken ist der vom Mittwoch)
    assert eng.last_prices["Z"][0] == D(30 + 22)
    assert eng.broker.acct.positions["Z"].last_price == D(30 + 22)
    eng._publish()
    assert "Z" in eng.snapshot().names


def test_crypto_by_hand_around_the_clock_but_stocks_only_in_trading_hours():
    clock = {"t": datetime(2025, 2, 8, 12, 0, tzinfo=UTC)}           # Samstag
    eng = _engine(clock)
    eng._do_resume()
    ok, msg = eng._do_manual(ManualOrderRequest("BTC-EUR", "buy", amount=D("100")))
    assert ok, msg                                                    # Krypto im Xetra-Depot: rund um die Uhr
    assert "BTC-EUR" in eng.risk.always_open_symbols
    ok, msg = eng._do_manual(ManualOrderRequest("Z", "buy", amount=D("100")))
    assert not ok and "geschlossen" in msg                           # Aktie: nur zu Handelszeiten
    eng._do_kill("Test")
    ok, msg = eng._do_manual(ManualOrderRequest("BTC-EUR", "buy", amount=D("100")))
    assert not ok and "Gestoppt" in msg                              # nach Not-Aus nichts mehr


# ------------------------------------------------------------------------------------------------ Prüfungen
def test_currency_and_broker_checks_for_trading_by_hand():
    assert guess_currency("BTC-EUR", "CCC") == "EUR" and guess_currency("BTC-USD", "CCC") == "USD"
    assert guess_currency("SAP.DE", "GER") == "EUR" and guess_currency("AAPL", "NMS") == "USD"
    euro = AppConfig()
    assert trade_problem(euro, "SAP.DE", "EUR") is None
    assert "Wird in USD gehandelt" in trade_problem(euro, "AAPL", "USD")
    assert "nur Krypto" in trade_problem(AppConfig(broker="kraken"), "SAP.DE", "EUR")
    assert "VBTC.DE" in trade_problem(AppConfig(broker="ibkr"), "BTC-EUR", "EUR")


def test_trade_preview_in_plain_words():
    p = data.trade_preview("buy", "amount", "500", D("98.63"), "trade_republic", "BTC-EUR", "EUR")
    assert p["ok"] and p["text"].startswith("Du kaufst ca. ") and "zu je 98,63 € = 500,00 €" in p["text"]
    assert "Gebühr" in p["text"]
    assert not data.trade_preview("buy", "amount", "abc", D("1"), "zero", "X", "EUR")["ok"]
    assert not data.trade_preview("sell", "qty", "0", D("1"), "zero", "X", "EUR")["ok"]


def test_selection_from_checkboxes_and_preview():
    cfg = AppConfig()
    apply_risk_preset(cfg.autopilot, "sicher")
    assert selection_config(cfg, {"assets": "gold,quatsch"})[1] == "Unbekannte Anlageklasse."
    assert "mindestens eine" in selection_config(cfg, {"assets": ""})[1]
    new, err = selection_config(cfg, {"assets": "krypto,geldmarkt", "allow_short": "1"})
    assert err is None and new.autopilot.assets == ["geldmarkt", "krypto"] and new.autopilot.allow_short
    assert cfg.autopilot.assets != new.autopilot.assets              # Original unverändert
    positions = {"EUNH.DE": Position("EUNH.DE", D(10), D(100), D(101)),
                 "XEON.DE": Position("XEON.DE", D(5), D(140), D(141))}
    snap = SimpleNamespace(account=SimpleNamespace(currency="EUR", positions=positions))
    plan = plan_for(cfg, new, snap, auto_symbols={"EUNH.DE", "XEON.DE"})
    assert plan.key is None and plan.title == "Eigene Auswahl" and not plan.same
    text = " ".join(t for _, t in plan.lines())
    assert "nicht zur neuen Auswahl gehört" in text
    assert [i.symbol for i in plan.sell] == ["EUNH.DE"] and [i.symbol for i in plan.keep] == ["XEON.DE"]
    assert {i.symbol for i in plan.new} == {"BTC-EUR", "ETH-EUR"} and [i.symbol for i in plan.drop] == ["4GLD.DE"]
    same = plan_for(cfg, cfg, snap)
    assert same.same and "schon eingestellt" in same.lines()[0][1]
    as_level, _ = selection_config(cfg, {"assets": "geldmarkt,anleihen,gold"})
    assert plan_for(cfg, as_level).same                               # entspricht genau der Stufe Sicher


def test_expert_payloads_for_positions_signals_risk_and_choices():
    clock = {"t": datetime(2025, 2, 4, 10, 0, tzinfo=UTC)}
    store = Store()
    eng = _engine(clock, store)
    eng._do_resume()
    eng.live_tick()
    assert eng._do_manual(ManualOrderRequest("Z", "buy", amount=D("200")))[0]
    eng._publish()
    snap = eng.snapshot()
    cfg = eng.cfg
    rows = {r["symbol"]: r for r in data.positions_view(snap, cfg)}
    assert rows["A"]["managed"] == "Autopilot"                         # gehört zu den eingestellten Werten
    assert rows["Z"]["managed"] == "von Hand" and rows["Z"]["qtyText"]
    tx = data.transactions(snap, store.fill_rows(snap.run_id))
    assert tx[0]["symbol"] == "Z" and tx[0]["by"] == "von Hand" and tx[-1]["by"] == "Autopilot"
    sig = data.signals_view(snap, cfg)
    assert sig["rows"] and sig["rows"][0]["targetText"].startswith("kaufen")
    risk = data.risk_view(snap, cfg)
    assert [t["label"] for t in risk["tiles"]] == ["Rückgang vom Höchststand", "Ergebnis heute", "Hebel",
                                                  "Aufträge heute"]
    assert any(l["label"] == "Preisband für Limits" for l in risk["limits"]) and not risk["locked"]
    auto = AppConfig()
    apply_risk_preset(auto.autopilot, "clever")
    classes = data.asset_classes(auto)
    checked = {c["key"] for c in classes["classes"] if c["checked"]}
    assert checked == {"tech", "krypto", "geldmarkt", "anleihen", "gold"} and classes["isLevel"]
    assert {f["key"] for f in classes["flags"]} == {"allow_short", "allow_leverage", "short_term"}


# ------------------------------------------------------------------------------------------------ Oberfläche
@pytest.fixture
def home(tmp_home, monkeypatch):
    import traid.data.sentiment as sentiment
    monkeypatch.setattr(config_mod, "_ACTIVE_ACCOUNT", [None])
    monkeypatch.delenv("TRAID_ACCOUNT", raising=False)
    old = sentiment.OFFLINE
    sentiment.OFFLINE = True
    yield tmp_home
    sentiment.OFFLINE = old


def test_expert_view_trades_by_hand_and_changes_the_selection(home, monkeypatch):
    import tkinter as tk
    import traid.controller as controller_mod
    from traid.config import load_config, save_config, set_active_account
    from traid.controller import Controller
    from traid.ui.app import TraidApp
    from traid.webui.bridge import Bridge
    monkeypatch.setattr(controller_mod, "make_data", lambda *a, **k: RisingFeed())
    a = acc.create_account("Experte", "paper", 10000, preset="maximal")
    set_active_account(a.id)
    cfg = load_config()
    cfg.data_provider = "synthetic"
    cfg.extras.update_check = False
    cfg.risk.max_data_age_seconds = 0
    save_config(cfg)
    bridge = Bridge()
    bridge.window = _Window()
    try:
        app = TraidApp(Controller(), account=acc.get_account(a.id), web=bridge)
    except tk.TclError as exc:
        pytest.skip(f"Tk nicht nutzbar: {exc}")
    bridge.attach(app)
    ctl = app.controller
    results = {}

    def call(name, *args):
        th = threading.Thread(target=lambda: results.__setitem__(name, bridge.post(*args)))
        th.start()
        assert _pump(app, lambda: not th.is_alive(), 60)
        return results[name]

    try:
        assert call("start", "autopilot", {"action": "start"})[0] == 200
        assert _pump(app, lambda: ctl.snapshot() is not None and ctl.snapshot().state is EngineState.RUNNING)
        # Expertenansicht an (gilt auch für die klassische Ansicht)
        code, res = call("expert", "expert", {"on": True})
        assert code == 200 and res["expert"] and ctl.cfg.ui_expert
        assert bridge.get("session", {})[1]["expert"] is True
        # Kurs eines Werts außerhalb der Stufe und Auftrag von Hand (Krypto: rund um die Uhr)
        code, quote = bridge.get("quote", {"symbol": "BTC-EUR"})
        assert code == 200 and quote["price"] > 0 and quote["inLevel"] and len(quote["series"]) > 100
        assert bridge.get("quote", {"symbol": "BTC-USD"})[0] == 409            # falsche Währung
        code, prev = bridge.get("trade/preview", {"symbol": "BTC-EUR", "action": "buy", "unit": "amount",
                                                  "value": "250", "price": str(quote["price"])})
        assert code == 200 and prev["ok"]
        before = ctl.snapshot().account.positions.get("BTC-EUR")
        before = before.qty if before else D(0)
        code, res = call("trade", "trade", {"symbol": "BTC-EUR", "action": "buy" if before >= 0 else "cover",
                                            "unit": "amount", "value": "250"})
        assert code == 200, res
        assert _pump(app, lambda: (ctl.snapshot().account.positions.get("BTC-EUR").qty if
                                   ctl.snapshot().account.positions.get("BTC-EUR") else D(0)) > before, 30)
        assert call("bad", "trade", {"symbol": "BTC-EUR", "action": "buy", "unit": "amount", "value": "-5"})[0] == 400
        code, ex = bridge.get("expert", {})
        assert code == 200 and any(t["by"] == "von Hand" for t in ex["transactions"])
        # Auswahl „was der Autopilot kaufen darf“: Vorschau und Übernehmen (Bestand bleibt)
        code, plan = bridge.get("assets/plan", {"assets": "tech,krypto,geldmarkt", "allow_short": "1",
                                                "allow_leverage": "0", "short_term": "0"})
        assert code == 200 and not plan["same"] and plan["lines"]
        run_id = ctl.snapshot().run_id
        code, res = call("assets", "assets", {"assets": ["tech", "krypto", "geldmarkt"], "allow_short": True,
                                              "allow_leverage": False, "short_term": False})
        assert code == 200 and "Dein Bestand bleibt" in res["message"]
        assert ctl.cfg.autopilot.assets == ["geldmarkt", "tech", "krypto"]
        assert _pump(app, lambda: ctl.snapshot() is not None and ctl.snapshot().run_id == run_id
                     and "XEON.DE" in ctl.snapshot().names, 60)
        # echtes Geld: Auftrag nur über das klassische Fenster (vorausgefüllt, senden erst nach Rückfrage dort)
        ctl.cfg.mode = "live"
        code, res = call("live", "trade", {"symbol": "BTC-EUR", "action": "buy", "unit": "amount", "value": "50"})
        assert code == 202 and "klassischen Fenster" in res["message"]
        assert _pump(app, lambda: app.current == "trade", 5)
        view = app.views["trade"]
        assert view.symbol.get() == "BTC-EUR" and view.qty.get() == "50" and view.action.get() == "buy"
        ctl.cfg.mode = "paper"
        assert call("off", "expert", {"on": False})[1]["expert"] is False
    finally:
        try:
            app.controller.shutdown(5)
        except Exception:
            pass
        try:
            app.destroy()
        except tk.TclError:
            pass
