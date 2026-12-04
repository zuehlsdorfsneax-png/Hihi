"""Version 2.4: Einstellungen mit Reitern (Simulation/Echtgeld getrennt), Konten-Vergleich, Vergleichskonto mit
Risikostufe, Handel mit Vorschau, Nachrichten-Nutzung, Risiko-Erklärungen."""
import os

import pytest

from traid import accounts as acc
from traid import config as config_mod
from traid.config import load_config, set_active_account


@pytest.fixture
def no_account(tmp_home, monkeypatch):
    monkeypatch.setattr(config_mod, "_ACTIVE_ACCOUNT", [None])
    monkeypatch.delenv("TRAID_ACCOUNT", raising=False)
    return tmp_home


def test_compare_account_gets_risk_preset_without_wizard(no_account):
    a = acc.create_account("Vergleich Maximal", "paper", 5000, preset="maximal")
    assert not a.needs_setup and a.risk == "Maximal (100 %, Hebel nach Stimmung)"
    cfg = load_config(a.folder / "settings.json")
    assert cfg.autopilot.enabled and cfg.autopilot.profile == 4 and cfg.autopilot.allow_leverage
    assert cfg.starting_cash == 5000


def test_account_rows_show_value_and_result(no_account):
    from traid.ui.views_compare import account_rows
    a = acc.create_account("Depot", "paper", 10_000)
    acc.update_snapshot(a.id, value=10_500, pnl=500)
    b = acc.create_account("Echt", "live")
    row_a = next(r for r in account_rows(a.id) if r[0].startswith("Depot"))
    assert row_a[0] == "Depot (dieses Fenster)" and row_a[4] == "10.500,00 €" and row_a[5] == "+500,00 €"
    assert row_a[6] == "+5,0 %" and row_a[7] == "geöffnet"
    row_b = next(r for r in account_rows(a.id) if r[0] == "Echt")
    assert row_b[1] == "Echtgeld" and row_b[4] == "–" and row_b[7] == "geschlossen"


tk = pytest.importorskip("tkinter")
needs_display = pytest.mark.skipif(not os.environ.get("DISPLAY") and os.name != "nt", reason="kein Bildschirm")


def _app(account):
    from traid.controller import Controller
    from traid.storage import Store
    from traid.ui.app import TraidApp
    set_active_account(account.id)
    try:
        return TraidApp(Controller(store=Store()), account=acc.get_account(account.id))
    except tk.TclError as exc:
        pytest.skip(f"Tk nicht nutzbar: {exc}")


@needs_display
def test_settings_tabs_separate_simulation_and_real_money(no_account):
    sim = acc.create_account("Sim", "paper", 1000)
    acc.update_snapshot(sim.id, seen=False, needs_setup=False)
    app = _app(sim)
    try:
        view = app.views["settings"]
        app.show("settings")
        app.update()
        assert view._tab_list() == ["konto", "autopilot", "benachrichtigung", "mehr"]   # kein Echtgeld-Reiter
        assert "disabled" in view.mode_box.state()                                      # Art fest am Konto
        view._show_tab("mehr")
        app.update()
        shown = {tab for frame, tab in view.sections if frame.winfo_manager()}
        assert shown == {"mehr"}
        app.controller.cfg.ui_expert = True
        assert view._tab_list()[-1] == "experte"
    finally:
        app.destroy()


@needs_display
def test_live_account_has_real_money_tab_with_checklist(no_account):
    live = acc.create_account("Echt", "live")
    acc.update_snapshot(live.id, seen=False, needs_setup=False)
    app = _app(live)
    try:
        view = app.views["settings"]
        app.show("settings")
        assert "echtgeld" in view._tab_list()
        view._show_tab("echtgeld")
        app.update()
        labels = [w.cget("text") for w in view.live_status.winfo_children() if isinstance(w, tk.Label)]
        assert "fehlt" in labels and "keine" in labels                  # Budget-Deckel fehlt, keine PIN
    finally:
        app.destroy()


@needs_display
def test_trade_preview_in_euro_and_news_usage_text(no_account):
    from decimal import Decimal
    sim = acc.create_account("Sim", "paper", 1000)
    acc.update_snapshot(sim.id, seen=False, needs_setup=False)
    app = _app(sim)
    try:
        trade = app.views["trade"]
        assert trade.qty_mode.get() == "amount"
        trade.symbol.set("SXRV.DE")
        trade.qty.set("1.000")                                          # deutsche Schreibweise
        trade._preview(Decimal("500"), "EUR")
        text = trade.preview.cget("text")
        assert text.startswith("Vorschau: Du kaufst ca. 2 Stück zu je 500,00 € = 1.000,00 €")
        news = app.views["news"]
        message, tone = news._usage_text()
        assert "NIE wegen einer Schlagzeile" in message and tone == "muted"   # Radar aus: klar gesagt
    finally:
        app.destroy()
