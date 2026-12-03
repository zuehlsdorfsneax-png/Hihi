"""Version 2.3: Konten – eigene Ordner, Übernahme des bisherigen Depots, Schlüssel je Konto, Sperre gegen doppeltes
Öffnen und das dauerhafte Depot (Bestand bleibt nach Stopp, Neustart und geänderten Einstellungen)."""
import json
import time
from decimal import Decimal

import pytest

from traid import accounts as acc
from traid import config as config_mod
from traid.config import AppConfig, app_home, load_config, save_config, set_active_account


@pytest.fixture
def no_account(tmp_home, monkeypatch):
    monkeypatch.setattr(config_mod, "_ACTIVE_ACCOUNT", [None])
    monkeypatch.delenv("TRAID_ACCOUNT", raising=False)
    return tmp_home


def wait_for(cond, timeout=20.0):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.05)
    return False


def test_create_list_rename_reset_delete(no_account):
    a = acc.create_account("Sicher", "paper", 10_000)
    b = acc.create_account("Maximal", "paper", 2_500)
    assert (a.id, b.id) == ("konto-1", "konto-2")
    assert {x.name for x in acc.list_accounts()} == {"Sicher", "Maximal"}
    assert load_config(b.folder / "settings.json").starting_cash == 2_500       # Art und Geld stehen fest
    assert acc.get_account("konto-2").needs_setup                               # Assistent fragt den Rest
    with pytest.raises(acc.AccountError):
        acc.create_account("sicher", "paper", 100)                              # Name doppelt
    with pytest.raises(acc.AccountError):
        acc.create_account("Leer", "paper", 0)                                  # Simulation braucht Startgeld
    acc.rename_account(b.id, "Maximal Test")
    assert acc.get_account(b.id).name == "Maximal Test"
    (b.folder / "data" / "traid.db").write_text("alt")
    archive = acc.reset_account(b.id)
    assert archive is not None and (archive / "data" / "traid.db").exists()     # Sicherung statt löschen
    assert not (b.folder / "data" / "traid.db").exists()
    target = acc.delete_account(a.id)
    assert target.exists() and acc.get_account(a.id) is None                    # Papierkorb, nicht endgültig
    assert acc.get_account("../böse") is None                                   # keine Pfade von außen


def test_live_account_cannot_be_reset(no_account):
    live = acc.create_account("Echt", "live")
    assert live.is_live and live.kind_label == "Echtgeld"
    with pytest.raises(acc.AccountError):
        acc.reset_account(live.id)


def test_legacy_depot_becomes_first_account(no_account):
    base = no_account
    cfg = AppConfig(starting_cash=4321.0)
    save_config(cfg)                                    # wie Version 2.2: direkt im Datenordner
    (base / "data").mkdir(parents=True, exist_ok=True)
    from traid.storage import Store
    store = Store(base / "data" / "traid.db")
    from datetime import datetime, timezone
    store.create_run(mode="paper", broker="simulator", data_provider="yahoo", strategy="x", config={},
                     config_hash="h", starting_cash=4321, currency="EUR",
                     ts=datetime(2026, 5, 1, tzinfo=timezone.utc))
    store.close()
    moved = acc.migrate_legacy()
    assert moved is not None and moved.id == "konto-1" and moved.name == "Mein Depot"
    assert moved.legacy_secrets and moved.starting_cash == 4321.0
    assert moved.created.startswith("2026-05-01")                               # Eröffnung = ältester Lauf
    assert not (base / "settings.json").exists() and (moved.folder / "settings.json").exists()
    assert (moved.folder / "data" / "traid.db").exists()
    assert acc.migrate_legacy() is None                                         # nur einmal
    set_active_account(moved.id)
    assert app_home() == moved.folder                                           # alles Weitere im Konto-Ordner
    assert load_config().starting_cash == 4321.0


def test_secrets_are_per_account_with_legacy_fallback(no_account, monkeypatch):
    from traid import credentials
    vault = {}

    class FakeKeyring:
        @staticmethod
        def get_password(service, key):
            return vault.get((service, key))

        @staticmethod
        def set_password(service, key, value):
            vault[(service, key)] = value

        @staticmethod
        def delete_password(service, key):
            vault.pop((service, key), None)

    monkeypatch.setattr(credentials, "keyring", FakeKeyring)
    monkeypatch.setattr(credentials, "HAVE_KEYRING", True)
    monkeypatch.delenv("KRAKEN_API_KEY", raising=False)
    vault[("TRAID", "KRAKEN_API_KEY")] = "alt-schluessel"                      # aus Version 2.2
    save_config(AppConfig())
    legacy = acc.migrate_legacy()
    fresh = acc.create_account("Neu", "live")
    set_active_account(legacy.id)
    assert credentials.get_secret("KRAKEN_API_KEY") == "alt-schluessel"         # übernommenes Depot: weiter gültig
    set_active_account(fresh.id)
    assert credentials.get_secret("KRAKEN_API_KEY") is None                     # neues Konto sieht ihn NICHT
    credentials.set_secret("KRAKEN_API_KEY", "neu")
    assert vault[("TRAID", f"{fresh.id}:KRAKEN_API_KEY")] == "neu"
    set_active_account(legacy.id)
    assert credentials.get_secret("KRAKEN_API_KEY") == "alt-schluessel"


def test_account_lock_allows_one_window_per_account(no_account):
    a = acc.create_account("A", "paper", 100)
    b = acc.create_account("B", "paper", 100)
    first = acc.AccountLock(a.id)
    assert first.acquire()
    assert acc.is_open(a.id) and not acc.is_open(b.id)
    assert not acc.AccountLock(a.id).acquire()                                  # zweites Fenster: gesperrt
    with pytest.raises(acc.AccountError):
        acc.delete_account(a.id)                                                # offen: nicht löschen
    first.release()
    assert not acc.is_open(a.id)


def test_window_command_opens_account_in_new_process(no_account):
    cmd = acc.window_command("konto-3")
    assert cmd[-2:] == ["--konto", "konto-3"] and "-m" in cmd                   # aus dem Quellcode: python -m traid
    assert acc.window_command(None)[-1] == "traid"


def test_cli_rejects_unknown_account(no_account, capsys):
    from traid.cli import main
    assert main(["--konto", "konto-99", "strategies"]) == 2
    assert "nicht gefunden" in capsys.readouterr().err


def test_account_keeps_holdings_after_stop_restart_and_setting_changes(no_account):
    """Wie ein echtes Depot: Stopp, neuer Programmlauf und geänderte Einstellungen setzen nichts zurück."""
    from traid.controller import Controller
    from traid.engine import EngineState, ManualOrderRequest
    account = acc.create_account("Depot", "paper", 1000)
    set_active_account(account.id)
    cfg = AppConfig(mode="paper", data_provider="synthetic", market="24/7", symbols=["DEMO"], interval="1m",
                    starting_cash=1000.0, fee_profile="zero")
    cfg.strategy.name = "manual"
    cfg.autopilot.enabled = False
    cfg.trading.poll_seconds = 5
    save_config(cfg)
    ctl = Controller()
    assert ctl.account_mode and ctl.account_run_id() is None
    assert ctl.start() is None
    assert wait_for(lambda: ctl.snapshot() is not None and ctl.snapshot().last_prices)
    ok, msg = ctl.manual_order(ManualOrderRequest("DEMO", "buy", amount=Decimal("100")))
    assert ok, msg
    assert wait_for(lambda: "DEMO" in ctl.snapshot().account.positions)
    run_id = ctl.snapshot().run_id
    ctl.remember_account_run(run_id)
    qty = ctl.snapshot().account.positions["DEMO"].qty
    ctl.stop()
    assert wait_for(lambda: not ctl.is_running)
    ctl.store.close()

    cfg.starting_cash = 5000.0                       # Einstellung geändert: das Depot bleibt trotzdem dasselbe
    save_config(cfg)
    ctl2 = Controller()
    assert ctl2.account_run_id() == run_id
    assert ctl2.watch() is None                      # Konto öffnen: laden und beobachten
    assert wait_for(lambda: ctl2.snapshot() is not None and ctl2.snapshot().run_id == run_id)
    snap = ctl2.snapshot()
    assert snap.state is EngineState.PAUSED          # kein Handel, nur Kurse verfolgen
    assert snap.account.positions["DEMO"].qty == qty
    assert snap.account.deposits == Decimal("1000")  # Startgeld aus dem Kassenbuch, nicht aus den Einstellungen
    ctl2.shutdown()
    assert wait_for(lambda: not ctl2.is_running)
    meta = json.loads((account.folder / "konto.json").read_text(encoding="utf-8"))
    assert meta["run_id"] == run_id


tk = pytest.importorskip("tkinter")
needs_display = pytest.mark.skipif(not __import__("os").environ.get("DISPLAY") and __import__("os").name != "nt",
                                   reason="kein Bildschirm")


@needs_display
def test_login_window_lists_accounts_and_opens_selected(no_account):
    from traid.ui.login import LoginWindow
    acc.create_account("Sicher", "paper", 10_000)
    live = acc.create_account("Echt", "live")
    acc.update_snapshot(live.id, value=1234.5, pnl=-12.3)
    try:
        win = LoginWindow()
    except tk.TclError as exc:
        pytest.skip(f"Tk nicht nutzbar: {exc}")
    try:
        win.update()
        assert set(win.cards) == {"konto-1", "konto-2"}
        assert win.selected == "konto-2"                     # zuletzt benutztes Konto zuerst
        win.select("konto-1")
        win.open_selected()                                  # ohne PIN: direkt öffnen
        assert win.result == "konto-1"
    except Exception:
        win.destroy()
        raise


@needs_display
def test_main_window_shows_account_and_logout(no_account):
    from traid.controller import Controller
    from traid.storage import Store
    from traid.ui.app import TraidApp
    account = acc.create_account("Mein Test", "paper", 500)
    acc.update_snapshot(account.id, seen=False, needs_setup=False)
    set_active_account(account.id)
    try:
        app = TraidApp(Controller(store=Store()), account=acc.get_account(account.id))
    except tk.TclError as exc:
        pytest.skip(f"Tk nicht nutzbar: {exc}")
    app.update()
    assert app.account_name.cget("text") == "Mein Test"
    assert app.account_pill.cget("text") == "Simulation"
    assert app.title() == "TRAID – Mein Test"
    app.logout()
    assert app.logout_requested


def test_exchange_of_symbol_and_opening_hours():
    from datetime import datetime, timezone
    from traid import exchanges as ex
    assert ex.venue_of("SXRV.DE").label == "Xetra (Deutschland)"
    assert ex.venue_of("AAPL").name == "NYSE/Nasdaq"
    assert ex.venue_of("BTC-EUR").label == "Krypto (rund um die Uhr)"
    assert ex.venue_of("7203.T").country == "Japan"
    tuesday_10 = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)          # Di 10:00 deutsche Zeit
    assert ex.status(ex.VENUES["XETRA"], tuesday_10) == (True, "offen bis 17:30")
    assert ex.status(ex.VENUES["NYSE"], tuesday_10) == (False, "öffnet 15:30")
    saturday = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)
    assert ex.status(ex.VENUES["XETRA"], saturday) == (False, "öffnet Mo 09:00")
    assert ex.status(ex.VENUES["24/7"], saturday) == (True, "rund um die Uhr")
    assert ex.VENUES["NYSE"].hours_berlin(tuesday_10) == "15:30–22:00 Uhr"
    assert [v.key for v in ex.venues_for(["BTC-EUR", "SXRV.DE", "EUNL.DE"])] == ["XETRA", "24/7"]


def test_simple_overview_sentences():
    from datetime import datetime, timedelta, timezone
    from types import SimpleNamespace
    from traid.models import Mode, Side
    from traid.ui.simple_overview import event_sentences, holding_lines, money_lines, status_sentence
    acct = SimpleNamespace(equity=Decimal("10130"), net_pnl=Decimal("130"), net_pnl_pct=Decimal("0.013"),
                           deposits=Decimal("10000"), currency="EUR", cash=Decimal("-0.36"))
    now = datetime.now(timezone.utc)
    fill = SimpleNamespace(ts=now - timedelta(hours=1), side=Side.SELL, qty=Decimal("0.05"), price=Decimal("60000"),
                           symbol="BTC-EUR")
    snap = SimpleNamespace(account=acct, mode=Mode.PAPER, ticks=3, risk={}, recent_fills=[fill],
                           names={"BTC-EUR": "Bitcoin"}, state=None)
    account = SimpleNamespace(created_date="03.12.2026")
    lines = money_lines(snap, account, (10000.0, (now - timedelta(days=1)).isoformat()))
    assert lines["change"] == "+130,00 € (+1,3 %) seit Kontoeröffnung am 03.12.2026"
    assert lines["paid"] == "Eingezahlt: 10.000,00 € (virtuelles Geld)"
    assert "seit deinem letzten Besuch (gestern" in lines["recent"] and "+130,00 €" in lines["recent"]
    rows = [{"symbol": "SXRV.DE", "name": "iShares NASDAQ 100", "qty": Decimal("2"), "avg": Decimal("500"),
             "value": Decimal("1100"), "pnl": Decimal("100"), "pct": Decimal("0.1")}]
    have = holding_lines(snap, rows)
    assert have[0]["cost"] == Decimal("1000") and have[0]["where"] == "Xetra (Deutschland)"
    assert have[-1]["name"] == "Geliehen (Hebel)"                    # negatives Bargeld = geliehen, mit Erklärung
    assert event_sentences(snap)[0][1] == "Bitcoin für 3.000,00 € verkauft"
    assert status_sentence(SimpleNamespace(ticks=0), True)[0] == "Aktuelle Kurse werden geladen …"


def test_headless_commands_need_an_account_once_accounts_exist(no_account, capsys):
    from traid.cli import main
    acc.create_account("Depot", "paper", 1000)
    assert main(["autopilot", "--mode", "paper"]) == 2
    assert "--konto konto-1" in capsys.readouterr().err
