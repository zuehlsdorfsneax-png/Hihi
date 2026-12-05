"""Version 4.1: Stufe wechseln, ohne alles zu verkaufen.

Bis 4.0 ging ein Stufenwechsel im Konto nur über „Alles verkaufen“, und Werte, die die neue Stufe nicht kennt, blieben
danach ohne Kurse für immer liegen. Jetzt: gemeinsame Werte bleiben, nur Werte der alten Stufe werden verkauft, Käufe
der neuen Stufe warten, bis das Geld frei ist – mit Vorschau in beiden Oberflächen."""
from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from types import SimpleNamespace

import pytest

import traid.data.sentiment as sentiment
from traid import accounts as acc
from traid import config as config_mod
from traid.config import AppConfig, apply_risk_preset
from traid.data.base import DataProvider
from traid.engine import EngineState, ManualOrderRequest, TradingEngine
from traid.factory import make_calendar, make_sim_broker
from traid.levelswitch import level_symbols, plan_switch, with_level
from traid.models import Bar, Position
from traid.storage import Store
from traid.strategies.base import Signal, Strategy

UTC = timezone.utc


class Fixed(Strategy):
    """Feste Ziel-Anteile je Wert – für nachrechenbare Umstellungen."""
    key = "fest"
    title = "Fest"

    def __init__(self, targets, key="fest"):
        super().__init__()
        self.targets = targets
        self.key = key
        self.imported = []

    @property
    def warmup_bars(self):
        return 3

    def on_bar(self, ctx, bars):
        t = self.targets.get(ctx.symbol)
        return Signal(t, "fest", weight=0.5 if t else None)

    def export_state(self):
        return {"merkt": self.key}

    def import_state(self, state):
        self.imported.append(state)


class Feed(DataProvider):
    name = "test"

    def __init__(self, bars):
        self.bars = bars

    def history(self, symbol, interval, start, end):
        return [b for b in self.bars.get(symbol, []) if start <= b.ts and b.ts + timedelta(days=1) <= end]

    def latest_quote(self, symbol):
        return None


def _days(n, start=datetime(2025, 1, 6, 16, 0, tzinfo=UTC)):
    out, d = [], start
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def _feed():
    days = _days(40)
    prices = {"A": 100, "B": 50, "C": 20, "D": 10, "BTC-EUR": 200}
    bars = {}
    for s, p in prices.items():
        stamps = [days[0] + timedelta(days=i) for i in range(56)] if "-" in s else days
        bars[s] = [Bar(s, t, D(p + i), D(p + i), D(p + i), D(p + i), D(1000)) for i, t in enumerate(stamps)]
    return Feed(bars)


def _cfg(symbols):
    c = AppConfig(mode="paper", data_provider="synthetic", symbols=symbols, interval="1d", starting_cash=10000.0,
                  fee_profile="zero", market="XETRA")
    c.execution.half_spread_bps = 0
    c.execution.slippage_bps = 0
    c.autopilot.enabled = False
    c.risk.max_data_age_seconds = 0
    c.trading.rebalance_threshold = 0.0
    return c


def _engine(store, feed, clock, symbols, targets, key="fest"):
    c = _cfg(symbols)
    cal = make_calendar(c)
    return TradingEngine(c, make_sim_broker(c, cal), feed, Fixed(targets, key), store=store, calendar=cal,
                         clock=lambda: clock["t"])


def _first_level(store, feed, clock, symbols, targets):
    """Stufe 1 kauft ein; danach wird das Programm „geschlossen“ (Lauf bleibt, Bestand bleibt)."""
    e1 = _engine(store, feed, clock, symbols, targets)
    run = e1.start_run()
    e1.warmup()
    clock["t"] = datetime(2025, 2, 4, 10, 0, tzinfo=UTC)            # Dienstag, Xetra offen
    e1.live_tick()
    held = {s: p.qty for s, p in e1.broker.acct.positions.items() if p.qty}
    e1._persist_state()
    e1._do_stop(False, resumable=True)
    return run, held


def _switched(store, feed, clock, run, symbols, targets, key="fest", running=True):
    e2 = _engine(store, feed, clock, symbols, targets, key)
    e2.resume_run(run)
    e2.warmup()
    if running:
        e2._do_resume()
    return e2


def test_switch_keeps_shared_values_sells_only_old_ones_and_buys_new():
    store, feed = Store(), _feed()
    clock = {"t": datetime(2025, 2, 3, 17, 0, tzinfo=UTC)}
    run, held = _first_level(store, feed, clock, ["A", "B", "C"], {"A": 0.6, "B": 0.6, "C": 0.6})
    assert set(held) == {"A", "B", "C"}
    clock["t"] = datetime(2025, 2, 6, 10, 0, tzinfo=UTC)            # Donnerstag, Xetra offen
    e2 = _switched(store, feed, clock, run, ["A", "D"], {"A": 1.0, "D": 1.0})
    assert set(e2._leftover) == {"B", "C"}
    # alte Werte stehen mit aktuellem Kurs im Depot (nicht mit dem Kurs ihres Kaufs)
    assert e2.last_prices["B"][0] == D(50 + 21) and e2.last_prices["C"][0] == D(20 + 21)   # Schluss Dienstag
    e2.live_tick()
    pos = {s: p.qty for s, p in e2.broker.acct.positions.items() if p.qty}
    assert "B" not in pos and "C" not in pos                         # nur die alten Werte verkauft
    assert pos["A"] >= held["A"]                                     # gemeinsamer Wert blieb (nur angepasst)
    assert pos["D"] > 0                                              # neuer Wert gekauft
    fills = store.fills(run)
    sells = [f for f in fills if f.symbol in ("B", "C")][-2:]
    buy_d = next(f for f in fills if f.symbol == "D")
    assert all(f.tag == "umstellung" for f in sells)
    assert max(f.ts for f in sells) <= buy_d.ts                      # erst verkauft, dann gekauft
    assert not any(f.symbol == "A" and f.side.value == "sell" for f in fills)   # A nie komplett verkauft
    texts = [e.message for e in e2.events]
    assert any(t.startswith("Stufenwechsel: B, C gehören nicht zu den eingestellten Werten") for t in texts)
    assert any(t.startswith("Stufenwechsel abgeschlossen") for t in texts)
    e2._publish()
    assert e2.snapshot().leftover == {}
    assert store.ledger_balance(run) == e2.broker.acct.cash           # Kassenbuch stimmt


def test_old_values_wait_while_paused_and_crypto_sells_on_weekends():
    store, feed = Store(), _feed()
    clock = {"t": datetime(2025, 2, 3, 17, 0, tzinfo=UTC)}
    run, held = _first_level(store, feed, clock, ["A", "B", "BTC-EUR"], {"A": 0.5, "B": 0.5, "BTC-EUR": 0.5})
    assert {"B", "BTC-EUR"} <= set(held)
    clock["t"] = datetime(2025, 2, 8, 12, 0, tzinfo=UTC)            # Samstag: Xetra zu, Krypto handelbar
    paused = _switched(store, feed, clock, run, ["A"], {"A": 1.0}, running=False)
    paused.live_tick()
    assert paused.broker.acct.position_qty("BTC-EUR") == held["BTC-EUR"]      # angehalten: nichts verkauft
    paused._publish()
    assert "sobald der Autopilot arbeitet" in paused.snapshot().leftover["BTC-EUR"]
    paused._do_stop(False, resumable=True)
    e2 = _switched(store, feed, clock, run, ["A"], {"A": 1.0})
    e2.live_tick()
    assert e2.broker.acct.position_qty("BTC-EUR") == 0             # Krypto rund um die Uhr verkauft
    assert e2.broker.acct.position_qty("B") == held["B"]           # Aktie wartet auf die Börse
    e2._publish()
    assert "Börsenöffnung" in e2.snapshot().leftover["B"]
    clock["t"] = datetime(2025, 2, 10, 10, 0, tzinfo=UTC)           # Montag
    e2.live_tick()
    assert e2.broker.acct.position_qty("B") == 0


def test_bought_by_hand_stays_untouched_but_gets_current_prices():
    store, feed = Store(), _feed()
    clock = {"t": datetime(2025, 2, 3, 17, 0, tzinfo=UTC)}
    e1 = _engine(store, feed, clock, ["A"], {"A": 0.5})
    run = e1.start_run()
    e1.warmup()
    clock["t"] = datetime(2025, 2, 4, 10, 0, tzinfo=UTC)
    e1.live_tick()
    ok, msg = e1._do_manual(ManualOrderRequest("C", "buy", amount=D("500")))
    assert ok, msg
    e1._sim_fill_at_prices(clock["t"])
    e1._collect_fills()
    qty_c = e1.broker.acct.position_qty("C")
    assert qty_c > 0
    e1._do_stop(False, resumable=True)
    clock["t"] = datetime(2025, 2, 11, 10, 0, tzinfo=UTC)
    e2 = _switched(store, feed, clock, run, ["A"], {"A": 0.5})
    assert e2._leftover == {} and e2._extra == {"C"}
    e2.live_tick()
    assert e2.broker.acct.position_qty("C") == qty_c                 # von Hand gekauft: nicht verkauft
    assert e2.broker.acct.positions["C"].last_price == D(20 + 24)      # aber mit aktuellem Kurs (Schluss Freitag)
    assert any("Von Hand gekaufte Werte" in e.message for e in e2.events)


def test_state_of_another_strategy_is_not_loaded_after_a_switch():
    store, feed = Store(), _feed()
    clock = {"t": datetime(2025, 2, 3, 17, 0, tzinfo=UTC)}
    run, _ = _first_level(store, feed, clock, ["A"], {"A": 0.5})
    clock["t"] = datetime(2025, 2, 6, 10, 0, tzinfo=UTC)
    same = _switched(store, feed, clock, run, ["A"], {"A": 0.5}, running=False)
    assert same.strategy.imported == [{"merkt": "fest"}]               # gleiche Regel: Zustand übernommen
    same._do_stop(False, resumable=True)
    other = _switched(store, feed, clock, run, ["A"], {"A": 0.5}, key="anders", running=False)
    assert other.strategy.imported == []                              # andere Regel: neu bestimmen


def _pos(qty, avg, last):
    return Position("X", D(str(qty)), D(str(avg)), D(str(last)))


def test_plan_shows_what_stays_what_is_sold_and_what_is_new():
    cfg = AppConfig()
    apply_risk_preset(cfg.autopilot, "maximal")
    positions = {"SXRV.DE": _pos(2, 1000, 1100), "BTC-EUR": _pos(-0.1, 90000, 80000), "XEON.DE": _pos(10, 140, 141),
                 "SAP.DE": _pos(3, 200, 210)}
    snap = SimpleNamespace(account=SimpleNamespace(currency="EUR", positions=positions))
    names = {"SXRV.DE": "Nasdaq-100", "BTC-EUR": "Bitcoin", "XEON.DE": "Geldmarkt", "SAP.DE": "SAP",
             "EUNH.DE": "Euro-Staatsanleihen", "4GLD.DE": "Gold", "ETH-EUR": "Ether"}
    plan = plan_switch(cfg, "sicher", snap, auto_symbols={"SXRV.DE", "BTC-EUR", "XEON.DE"},
                       name_of=lambda s: names.get(s, s), running=True)
    assert [i.symbol for i in plan.sell] == ["BTC-EUR", "SXRV.DE"]   # größter Wert zuerst
    assert [i.symbol for i in plan.keep] == ["XEON.DE"]
    assert [i.symbol for i in plan.manual] == ["SAP.DE"]               # von Hand gekauft: bleibt
    assert [i.symbol for i in plan.new] == ["EUNH.DE", "4GLD.DE"]
    assert [i.symbol for i in plan.drop] == ["ETH-EUR"]                 # fällt weg, war nicht im Depot
    assert plan.sell_value == D("2200") + D("8000")
    assert plan.sell_pnl == D("200") + D("1000")                       # Short mit Gewinn
    text = " ".join(t for _, t in plan.lines())
    assert ("Wird verkauft, weil es nicht zu „Sicher“ gehört: Bitcoin (Short – wird zurückgekauft) ≈ 8.000,00 €, "
            "Nasdaq-100 ≈ 2.200,00 €. Zusammen ≈ 10.200,00 €. Ergebnis dabei +1.200,00 €.") in text
    assert "Bleibt im Depot: Geldmarkt" in text and "Neu dazu: Euro-Staatsanleihen, Gold" in text
    assert "Von Hand gekauft, bleibt unberührt: SAP" in text
    assert "Kauft TRAID ab jetzt nicht mehr: Ether (gerade nicht im Depot)" in text
    assert "Gebühren fallen nur für die Unterschiede an" in text and "Steuer" in text
    d = plan.as_dict()
    assert d["title"] == "Sicher" and d["currentTitle"] == "Maximal" and not d["same"]
    assert [i["symbol"] for i in d["drop"]] == ["ETH-EUR"]
    same = plan_switch(cfg, "maximal", snap)
    assert same.same and "schon eingestellt" in same.lines()[0][1]
    # Clever → „Maximal“: Krypto und Nasdaq bleiben, nur der Geldmarkt-ETF gehört nicht dazu; nichts ist neu
    up = plan_switch(with_level(cfg, "clever"), "maximal", snap, auto_symbols={"SXRV.DE", "BTC-EUR", "XEON.DE"})
    assert [i.symbol for i in up.sell] == ["XEON.DE"] and {i.symbol for i in up.keep} == {"SXRV.DE", "BTC-EUR"}
    assert up.new == [] and {i.symbol for i in up.drop} == {"4GLD.DE", "EUNH.DE"}


def test_plan_calls_only_really_new_values_new():
    """Werte, die schon zur alten Stufe gehörten und nur gerade nicht im Depot sind, sind nicht „neu“ (4.2)."""
    cfg = AppConfig()
    apply_risk_preset(cfg.autopilot, "clever")                         # enthält Gold und Euro-Staatsanleihen
    snap = SimpleNamespace(account=SimpleNamespace(currency="EUR", positions={"XEON.DE": _pos(10, 140, 141)}))
    names = {"ETH-EUR": "Ether", "BTC-EUR": "Bitcoin", "SXRV.DE": "Nasdaq-100"}
    plan = plan_switch(cfg, "sicher", snap, name_of=lambda s: names.get(s, s))
    assert plan.new == [] and [i.symbol for i in plan.keep] == ["XEON.DE"]
    assert {i.symbol for i in plan.drop} == {"BTC-EUR", "ETH-EUR", "SXRV.DE"}
    text = " ".join(t for _, t in plan.lines())
    assert "Neu dazu" not in text and "Kauft TRAID ab jetzt nicht mehr:" in text
    back = plan_switch(with_level(cfg, "sicher"), "clever", snap)
    assert {i.symbol for i in back.new} == {"BTC-EUR", "ETH-EUR", "SXRV.DE"} and back.drop == []


def test_kraken_levels_share_bitcoin_and_ether_so_nothing_is_sold():
    cfg = AppConfig(broker="kraken")
    apply_risk_preset(cfg.autopilot, "maximal")
    assert level_symbols(cfg, "sicher") == level_symbols(cfg, "maximal") == ["BTC-EUR", "ETH-EUR"]
    snap = SimpleNamespace(account=SimpleNamespace(currency="EUR", positions={
        "BTC-EUR": _pos(0.01, 90000, 91000), "ETH-EUR": _pos(0.2, 3000, 3100)}))
    plan = plan_switch(cfg, "sicher", snap)
    assert plan.sell == [] and len(plan.keep) == 2


def test_store_knows_what_traid_traded_itself():
    store, feed = Store(), _feed()
    clock = {"t": datetime(2025, 2, 3, 17, 0, tzinfo=UTC)}
    e1 = _engine(store, feed, clock, ["A"], {"A": 0.5})
    run = e1.start_run()
    e1.warmup()
    clock["t"] = datetime(2025, 2, 4, 10, 0, tzinfo=UTC)
    e1.live_tick()
    assert e1._do_manual(ManualOrderRequest("C", "buy", amount=D("100")))[0]
    e1._sim_fill_at_prices(clock["t"])
    e1._collect_fills()
    assert store.auto_traded_symbols(run_id=run) == {"A"}
    assert store.auto_traded_symbols(mode="paper", broker=e1.broker.name) == {"A"}


def test_real_money_confirmation_lists_what_a_switch_will_sell():
    """Broker-Konto: Vor dem Start mit echtem Geld steht in der Bestätigung, welche selbst gekauften Werte nach einem
    Stufenwechsel verkauft werden – von Hand gekaufte Werte nicht."""
    from traid.levelswitch import leftover_candidates
    from traid.models import Fill, Order, OrderStatus, Side
    store = Store()
    now = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
    run = store.create_run(mode="broker_paper", broker="ibkr", data_provider="-", strategy="x", config={},
                           config_hash="h", starting_cash=1000, currency="EUR", ts=now)
    for i, (symbol, tag) in enumerate((("VBTC.DE", "strategie:supertrend"), ("SAP.DE", "manuell"),
                                       ("XEON.DE", "strategie:autopilot"))):
        order = Order(f"o{i}", symbol, Side.BUY, D(2), created_at=now, status=OrderStatus.FILLED, filled_qty=D(2),
                      tag=tag)
        store.upsert_order(run, order)
        store.record_fill(run, Fill(f"f{i}", order.id, symbol, Side.BUY, D(2), D(50), D(0), now, tag))
    cfg = AppConfig(mode="broker_paper", broker="ibkr")
    apply_risk_preset(cfg.autopilot, "sicher")                        # Geldmarkt, Anleihen, Gold
    assert leftover_candidates(store, cfg) == ["VBTC.DE"]              # SAP von Hand, XEON gehört zur Stufe
    assert leftover_candidates(store, AppConfig()) == []               # Simulation: Vorschau im Konto genügt


# ---------------------------------------------------------------------------------------------- Oberfläche
@pytest.fixture
def home(tmp_home, monkeypatch):
    monkeypatch.setattr(config_mod, "_ACTIVE_ACCOUNT", [None])
    monkeypatch.delenv("TRAID_ACCOUNT", raising=False)
    old = sentiment.OFFLINE
    sentiment.OFFLINE = True
    yield tmp_home
    sentiment.OFFLINE = old


class _Window:
    def __init__(self):
        self.open = True

    def alive(self):
        return self.open

    def focus(self):
        pass

    def close(self):
        self.open = False


class RisingFeed(DataProvider):
    """Gleichmäßig steigende Tageskurse bis gestern – jede Trendregel kauft, egal an welchem Tag der Test läuft."""
    name = "steigend"

    def __init__(self):
        today = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
        self.days = [today - timedelta(days=i) for i in range(600, 0, -1)]

    def history(self, symbol, interval, start, end):
        base = 50 + sum(map(ord, symbol)) % 200
        out = []
        for i, day in enumerate(self.days):
            if ("-" not in symbol and day.weekday() >= 5) or not (start <= day and day + timedelta(days=1) <= end):
                continue
            p = D(str(round(base * 1.002 ** i, 4)))
            out.append(Bar(symbol, day, p, p * D("1.01"), p * D("0.99"), p, D(1000)))
        return out

    def latest_quote(self, symbol):
        return None


def _pump(app, until, seconds=90.0):
    end = time.time() + seconds
    while time.time() < end:
        app.update()
        if until():
            return True
        time.sleep(0.02)
    return False


def test_switch_from_the_new_interface_keeps_the_depot(home, monkeypatch):
    """Konto mit Bestand: Vorschau, Wechsel mit einem Klick – gleiches Kassenbuch, nur Werte der alten Stufe weg."""
    import threading
    import tkinter as tk
    import traid.controller as controller_mod
    from traid.config import load_config, save_config, set_active_account
    from traid.controller import Controller
    monkeypatch.setattr(controller_mod, "make_data", lambda *a, **k: RisingFeed())
    from traid.ui.app import TraidApp
    from traid.webui.bridge import Bridge
    a = acc.create_account("Wechsel", "paper", 10000, preset="maximal")
    set_active_account(a.id)
    cfg = load_config()
    cfg.data_provider = "synthetic"
    cfg.extras.update_check = False
    cfg.risk.max_data_age_seconds = 0        # Testkurse (Schluss gestern) gelten zu jeder Uhrzeit als frisch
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
        th = threading.Thread(target=lambda: results.__setitem__(name, getattr(bridge, name.split(":")[0])(*args)))
        th.start()
        assert _pump(app, lambda: not th.is_alive(), 60)
        return results[name]

    try:
        assert call("post:start", "autopilot", {"action": "start"})[0] == 200

        def crypto_held():
            snap = ctl.snapshot()
            return snap is not None and any(s.endswith("-EUR") and p.qty for s, p in snap.account.positions.items())
        assert _pump(app, crypto_held), "Maximal hat nichts gekauft"
        run_id = ctl.snapshot().run_id
        code, plan = bridge.get("level/plan", {"key": "sicher"})
        assert code == 200 and plan["title"] == "Sicher" and plan["currentTitle"] == "Maximal"
        assert {i["symbol"] for i in plan["sell"]} >= {s for s, p in ctl.snapshot().account.positions.items()
                                                       if s.endswith("-EUR") and p.qty}
        assert bridge.get("level/plan", {"key": "gibtsnicht"})[0] == 400
        code, res = call("post:level", "level", {"key": "sicher"})
        assert code == 200 and "Dein Bestand bleibt" in res["message"]
        assert config_mod.matching_preset(ctl.cfg.autopilot) == "sicher"

        def switched():
            snap = ctl.snapshot()
            return (snap is not None and snap.run_id == run_id and snap.state is EngineState.RUNNING
                    and set(snap.names) >= {"XEON.DE"}
                    and not any(s.endswith("-EUR") and p.qty for s, p in snap.account.positions.items()))
        assert _pump(app, switched), "Krypto der alten Stufe nicht verkauft"
        assert ctl.snapshot().run_id == run_id                       # dasselbe Depot, kein Neuanfang
        assert acc.get_account(a.id).risk.startswith("Sicher")       # Kontenauswahl zeigt die neue Stufe
        assert bridge.get("state", {})[1]["level"] == "Sicher"
        # schon eingestellt: nichts passiert
        assert call("post:same", "level", {"key": "sicher"})[1]["message"].endswith("ist schon eingestellt.")
        # Broker-Konto: Bestätigung im klassischen Fenster (nie direkt aus der neuen Oberfläche)
        opened = []
        app.open_level_switch = lambda key=None: opened.append(key)
        ctl.cfg.mode = "live"
        code, res = call("post:live", "level", {"key": "clever"})
        assert code == 202 and "klassischen Fenster" in res["message"]
        assert _pump(app, lambda: opened == ["clever"], 5)
        code, msg = app.switch_level("clever")
        assert code == 403 and "ECHTGELD" in msg                       # läuft mit echtem Geld: nur mit Bestätigung
        ctl.cfg.mode = "paper"
    finally:
        try:
            app.controller.shutdown(5)
        except Exception:
            pass
        try:
            app.destroy()
        except tk.TclError:
            pass


def test_classic_dialog_shows_the_preview(home):
    import tkinter as tk
    from traid.config import load_config, save_config, set_active_account
    from traid.controller import Controller
    from traid.ui.app import TraidApp
    from traid.ui.level_dialog import LevelSwitchDialog
    a = acc.create_account("Klassisch", "paper", 1000, preset="clever")
    set_active_account(a.id)
    cfg = load_config()
    cfg.data_provider = "synthetic"
    cfg.extras.update_check = False
    save_config(cfg)
    try:
        app = TraidApp(Controller(), account=acc.get_account(a.id))
    except tk.TclError as exc:
        pytest.skip(f"Tk nicht nutzbar: {exc}")
    seen = {}

    def inspect():
        dlg = next(w for w in app.winfo_children() if isinstance(w, LevelSwitchDialog))
        dlg.v_level.set("maximal")
        dlg._update()
        seen["text"] = " ".join(w.cget("text") for row in dlg.preview.winfo_children()
                                for w in row.winfo_children())
        seen["button"] = dlg.ok.cget("text")
        dlg.destroy()
    try:
        app.controller.stop()
        app.after(400, inspect)
        dlg = LevelSwitchDialog(app)
        assert dlg.result is None                                       # geschlossen ohne Wechsel
        assert seen["button"] == "Zu „Maximal“ wechseln"
        # Clever → Maximal: Gold fällt weg (verkauft, falls gekauft, sonst „kauft ab jetzt nicht mehr“)
        assert ("Kauft TRAID ab jetzt nicht mehr:" in seen["text"] or "Wird verkauft, weil" in seen["text"])
        assert "Gold" in seen["text"] and "Gebühren fallen nur für die Unterschiede an" in seen["text"]
    finally:
        try:
            app.controller.shutdown(5)
        except Exception:
            pass
        try:
            app.destroy()
        except tk.TclError:
            pass
