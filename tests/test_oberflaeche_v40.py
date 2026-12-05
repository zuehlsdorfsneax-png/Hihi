"""Version 4.0: neue Oberfläche (HTML/CSS/JS im eigenen Fenster), Alarme, Schutzregeln, Kennzahlen.

Geprüft wird alles ohne echtes Fenster: Webserver (Sicherheit), Brücke (Anmelden, Befehle), Daten der Seiten,
Alarme, Wiederholungsbremse und Preisband, neue Kennzahlen, Rückfall auf die klassische Ansicht."""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from test_timetravel_v20 import WaveData, _run

import traid.data.sentiment as sentiment
from traid import accounts as acc
from traid import config as config_mod
from traid.alerts import AlertWatch, clean_alerts
from traid.config import AppConfig
from traid.metrics import compute_metrics, longest_drawdown_days, monthly_returns
from traid.models import Order, OrderType, Side
from traid.webui import data
from traid.webui.bridge import Bridge, markdown_page
from traid.webui.server import UiServer

UTC = timezone.utc


@pytest.fixture
def home(tmp_home, monkeypatch):
    monkeypatch.setattr(config_mod, "_ACTIVE_ACCOUNT", [None])
    monkeypatch.delenv("TRAID_ACCOUNT", raising=False)
    old = sentiment.OFFLINE
    sentiment.OFFLINE = True
    yield tmp_home
    sentiment.OFFLINE = old


@pytest.fixture
def server(home):
    bridge = Bridge()
    srv = UiServer(bridge)
    srv.start()
    yield srv
    srv.stop()


def call(srv, path, token=True, body=None, host=None, raw=None):
    url = f"http://127.0.0.1:{srv.port}{path}"
    headers = {}
    if token:
        headers["X-Traid-Token"] = srv.token if token is True else token
    if host:
        headers["Host"] = host
    data_ = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    if data_ is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data_, headers=headers, method="POST" if data_ is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=10) as res:
            return res.status, res.read(), res.headers
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read(), exc.headers


# ---------------------------------------------------------------------------------------------- Server
def test_server_only_local_with_token_and_strict_headers(server):
    code, body, headers = call(server, "/", token=False)
    assert code == 200 and b"app.js" in body
    assert "default-src 'self'" in headers["Content-Security-Policy"] and headers["X-Content-Type-Options"] == "nosniff"
    assert call(server, "/api/session", token=False)[0] == 403
    assert call(server, "/api/session", token="falsch")[0] == 403
    code, body, _ = call(server, "/api/session")
    assert code == 200 and json.loads(body)["stage"] == "login"
    # fremder Host-Name (DNS-Rebinding) und Pfad-Tricks
    assert call(server, "/api/session", host="angreifer.example:80")[0] == 421
    assert call(server, "/../traid/config.py", token=False)[0] == 404
    assert call(server, "/vendor/../../server.py", token=False)[0] == 404
    # Befehle: nur mit Code, nur JSON, nicht zu groß
    assert call(server, "/api/ping", token=False, body={})[0] == 403
    assert call(server, "/api/ping", raw=b"kein json")[0] == 400
    assert call(server, "/api/ping", raw=b"[1,2]")[0] == 400
    assert call(server, "/api/ping", raw=b"{" + b" " * 70000 + b"}")[0] == 413
    assert call(server, "/api/ping", body={"visible": False})[0] == 200
    assert server.bridge.page_hidden()
    # Berichte nur mit Code, nur aus dem Berichte-Ordner
    assert call(server, "/report?name=x.md", token=False)[0] == 403
    assert call(server, f"/report?name=../settings.json&t={server.token}", token=False)[0] == 404
    assert server.url().startswith(f"http://127.0.0.1:{server.port}/#t=")      # Code nur hinter „#“


def test_static_files_complete_and_attributed():
    srv = UiServer(Bridge())
    for need in ("/", "/index.html", "/app.js", "/app.css", "/icon.svg",
                 "/vendor/lightweight-charts.standalone.production.js", "/vendor/NOTICE-lightweight-charts.txt",
                 "/vendor/LICENSE-lightweight-charts.txt"):
        assert need in srv.files, need
    js = srv.files["/app.js"].read_text(encoding="utf-8")
    assert "innerHTML" not in js                       # fremde Texte (Kursnamen) nie als HTML
    assert "tradingview.com" in js                     # Hinweis auf TradingView (Lizenz)
    notice = srv.files["/vendor/NOTICE-lightweight-charts.txt"].read_text(encoding="utf-8")
    assert "TradingView" in notice


# ---------------------------------------------------------------------------------------------- Anmelden
def test_login_lists_accounts_checks_pin_and_creates_simulations(server, home):
    from traid import pin as pinlib
    a = acc.create_account("Depot A", "paper", 5000, preset="clever")
    b = acc.create_account("Mit PIN", "paper", 1000, preset="ruhig")
    pinlib.set_pin("4826", home=b.folder)
    code, body, _ = call(server, "/api/accounts")
    rows = {r["name"]: r for r in json.loads(body)["accounts"]}
    assert rows["Mit PIN"]["pin"] and not rows["Depot A"]["pin"]
    assert rows["Depot A"]["valueText"] == "5.000,00 €" and rows["Depot A"]["valueNote"] == "Startgeld"
    assert call(server, "/api/accounts/open", body={"id": b.id, "pin": "0000"})[0] == 403
    assert server.bridge.open_requests.empty()
    assert call(server, "/api/accounts/open", body={"id": b.id, "pin": "4826"})[0] == 200
    assert server.bridge.open_requests.get_nowait() == b.id
    assert call(server, "/api/accounts/open", body={"id": a.id})[0] == 200
    # neues Simulationskonto
    code, body, _ = call(server, "/api/accounts/new", body={"name": "Web", "cash": "2.500", "level": "mutig"})
    assert code == 200
    new = acc.get_account(json.loads(body)["id"])
    assert new.starting_cash == 2500 and not new.needs_setup and new.risk.startswith("Mutig")
    assert call(server, "/api/accounts/new", body={"name": "X", "cash": "1", "level": "turbo"})[0] == 400
    assert call(server, "/api/accounts/new", body={"name": "", "cash": "1", "level": "clever"})[0] == 400
    # ohne offenes Konto: keine Kontodaten, keine Befehle
    assert call(server, "/api/state")[0] == 409
    assert call(server, "/api/notaus", body={})[0] == 409


def test_without_window_traid_falls_back_to_classic(home, monkeypatch):
    import traid.webui.host as host
    monkeypatch.setattr(host, "open_window", lambda url, bridge, prefer=None: None)
    assert host.run() is False
    host.set_preference("klassisch")
    assert host.preference() == "klassisch"
    host.set_preference("neu")
    assert host.preference() == "neu"
    with pytest.raises(ValueError):
        host.set_preference("bunt")
    assert host.colors() == "system"                       # Standard: wie Windows
    host.set_colors("dark")
    assert host.colors() == "dark" and host.preference() == "neu"
    with pytest.raises(ValueError):
        host.set_colors("pink")


# ---------------------------------------------------------------------------------------------- Daten der Seiten
def test_levels_payload_from_measured_numbers():
    rows = data.levels(None)
    assert [r["key"] for r in rows] == ["sicher", "ruhig", "clever", "mutig", "maximal"]
    clever = rows[2]
    assert clever["recommended"] and clever["from2018"] == "91.199 €" and clever["dd2018"] == "−13 %"
    assert rows[-1]["from2018"] == "3,4 Mio. €"


def test_timetravel_and_chart_payloads(home):
    from traid.config import apply_risk_preset
    from traid.timetravel import TimeTravel
    cfg = AppConfig()
    apply_risk_preset(cfg.autopilot, "clever")
    tt = TimeTravel(cfg, date(2023, 6, 1), date(2023, 12, 29), cash=10000, seconds_per_day=0.0, data=WaveData())
    _run(tt)
    out = data.timetravel(tt)
    assert out["state"] == "fertig" and out["summary"]["endText"].endswith("€")
    assert out["result"].startswith("Aus 10.000,00 € wurden ")
    times = [t for t, _ in out["curve"]]
    assert times == sorted(set(times)) and len(times) > 50                 # streng aufsteigend
    assert out["trades"] == tt.summary["trades"]
    json.dumps(out)                                                        # alles JSON-fähig
    # Chart eines Werts: Kerzen, 200-Tage-Linie, Marken auf Kerzentagen
    snap = tt.snapshot()
    sym = next(iter(snap.names))
    bars = list(tt.engine.history[sym])
    fills = [r for r in tt.engine.store.fill_rows(tt.engine.run_id) if r["symbol"] == sym]
    ch = data.chart(snap, bars, fills, sym)
    assert ch["candles"] and all(a["time"] < b["time"] for a, b in zip(ch["candles"], ch["candles"][1:]))
    candle_times = {c["time"] for c in ch["candles"]}
    assert ch["markers"] and all(m["time"] in candle_times for m in ch["markers"])
    if len(ch["candles"]) >= 200:
        assert ch["sma"][0]["time"] == ch["candles"][199]["time"]
    json.dumps(ch)


def test_analysis_payload_and_new_metrics():
    t0 = datetime(2024, 1, 1, tzinfo=UTC)
    vals = [100, 110, 105, 90, 95, 111, 120, 100, 101]
    curve = [(t0 + timedelta(days=20 * i), v) for i, v in enumerate(vals)]
    assert longest_drawdown_days(curve) == 80.0
    m = compute_metrics(curve, [], 100)
    assert m["sortino"] > m["sharpe"] > 0 and m["calmar"] == pytest.approx(m["cagr"] / m["max_drawdown"])
    months = monthly_returns(curve)
    assert months[(2024, 1)] == pytest.approx(0.10)
    out = data.analysis(curve, [], 100)
    labels = [t["label"] for t in out["tiles"]]
    assert {"Rendite pro Jahr", "Größter Rückgang", "Sharpe", "Sortino", "Calmar", "Profit-Faktor"} <= set(labels)
    assert out["years"][0]["year"] == 2024 and out["years"][0]["texts"][0] == "+10,0 %"
    assert data.analysis([], [], 100) == {"tiles": [], "months": [], "years": []}


def test_report_preview_escapes_text():
    page = markdown_page("# Tag\n- Achtung: <script>alert(1)</script>\n- OK: gut")
    assert "<script>" not in page and "&lt;script&gt;" in page and 'class="warn"' in page


# ---------------------------------------------------------------------------------------------- Alarme
def test_alerts_validate_fire_once_and_rearm_daily(tmp_path):
    alerts = clean_alerts([{"kind": "depot_unter", "value": "9000"}, {"kind": "tagesverlust", "value": 3},
                           {"kind": "kurs_ueber", "value": 100000, "symbol": "btc-eur"},
                           {"kind": "depot_unter", "value": 9000}])                    # doppelt → einmal
    assert len(alerts) == 3 and alerts[2]["symbol"] == "BTC-EUR"
    for bad in ([{"kind": "x", "value": 1}], [{"kind": "depot_unter", "value": -1}],
                [{"kind": "tagesverlust", "value": 120}], [{"kind": "kurs_unter", "value": 5}]):
        with pytest.raises(ValueError):
            clean_alerts(bad)
    w = AlertWatch(tmp_path / "alarme.json")
    day1 = datetime(2026, 12, 4, 10, tzinfo=UTC)
    fired = w.check(alerts, Decimal("8900"), Decimal("9300"), {"BTC-EUR": Decimal("101000")}, day1,
                    names={"BTC-EUR": "Bitcoin"})
    assert len(fired) == 3 and fired[2][1].startswith("Bitcoin: Kurs 101.000,00")
    assert w.check(alerts, Decimal("8800"), Decimal("9300"), {"BTC-EUR": Decimal("102000")}, day1) == []
    w2 = AlertWatch(tmp_path / "alarme.json")                                 # nach Neustart: nicht doppelt
    day2 = day1 + timedelta(days=1)
    again = w2.check(alerts, Decimal("8000"), Decimal("8800"), {"BTC-EUR": Decimal("90000")}, day2)
    assert [a["kind"] for a, _ in again] == ["tagesverlust"]                  # nur Tagesverlust gilt neu


def test_engine_reports_alert_once_and_never_in_time_travel(home):
    from traid.data.synthetic import SyntheticProvider
    from traid.engine import TradingEngine
    from traid.factory import make_calendar, make_sim_broker
    from traid.storage import Store
    from traid.strategies import create_strategy
    cfg = AppConfig(mode="paper", data_provider="synthetic", market="24/7", symbols=["A"], interval="1m",
                    starting_cash=100.0, fee_profile="zero")
    cfg.autopilot.enabled = False
    cfg.strategy.name = "buy_hold"
    cfg.alerts = clean_alerts([{"kind": "depot_ueber", "value": 1}])
    cal = make_calendar(cfg)
    clock = {"t": datetime(2026, 3, 2, tzinfo=UTC)}
    store = Store(home / "t.db")
    eng = TradingEngine(cfg, make_sim_broker(cfg, cal), SyntheticProvider(cal), create_strategy("buy_hold"),
                        store=store, calendar=cal, clock=lambda: clock["t"])
    seen = []
    eng.listener = seen.append
    eng.start_run()
    eng.warmup()
    for _ in range(4):
        clock["t"] += timedelta(minutes=1)
        eng.live_tick()
    alerts = [e for e in seen if e.category == "alert"]
    assert len(alerts) == 1 and alerts[0].message.startswith("Alarm: Depotwert")
    from traid.notify import Notifier
    note = Notifier.__new__(Notifier)
    note.cfg = cfg
    msg = Notifier.message_for(note, alerts[0])
    assert msg.title == "TRAID: Alarm"
    eng.reports_enabled = False                                              # Zeitreise/Vergleich: nie
    eng._alert_watch = None
    assert eng._check_alerts(clock["t"]) is None


# ---------------------------------------------------------------------------------------------- Schutzregeln
def _risk():
    from traid.config import RiskConfig
    from traid.fees import FEE_PROFILES
    from traid.market_calendar import get_calendar
    from traid.risk import RiskManager
    return RiskManager(RiskConfig(max_orders_per_day=1000, max_position_pct=1.0), FEE_PROFILES["zero"],
                       get_calendar("24/7"), allow_short=False, allow_fractional=True, enforce_hours=False)


def _snap(cash="100000"):
    from traid.models import AccountSnapshot
    c = Decimal(cash)
    z = Decimal(0)
    return AccountSnapshot(ts=datetime(2026, 3, 2, tzinfo=UTC), currency="EUR", cash=c, equity=c, long_value=z,
                           short_value=z, realized_pnl=z, unrealized_pnl=z, fees_paid=z, financing_paid=z, deposits=c,
                           buying_power=c, positions={})


def test_price_band_rejects_typos_in_limits():
    rm = _risk()
    now = datetime(2026, 3, 2, 12, tzinfo=UTC)
    buy = Order("o1", "A", Side.BUY, Decimal("1"), OrderType.LIMIT, limit_price=Decimal("1200"))
    decision = rm.check(buy, Decimal("100"), _snap(), [], now)
    assert not decision and "Tippfehler" in decision.reason
    ok = Order("o2", "A", Side.BUY, Decimal("1"), OrderType.LIMIT, limit_price=Decimal("101"))
    assert rm.check(ok, Decimal("100"), _snap(), [], now)
    low = Order("o3", "A", Side.BUY, Decimal("1"), OrderType.LIMIT, limit_price=Decimal("50"))
    assert rm.check(low, Decimal("100"), _snap(), [], now)                # Kauf weit unter Kurs: harmlos


def test_repeat_throttle_stops_order_loops_but_allows_selling():
    from traid.risk import REPEAT_LIMIT
    rm = _risk()
    now = datetime(2026, 3, 2, 12, tzinfo=UTC)
    for i in range(REPEAT_LIMIT):
        assert rm.check(Order(f"b{i}", "A", Side.BUY, Decimal("1"), OrderType.MARKET), Decimal("100"), _snap(), [],
                        now + timedelta(minutes=i))
    blocked = rm.check(Order("bx", "A", Side.BUY, Decimal("1"), OrderType.MARKET), Decimal("100"), _snap(), [],
                       now + timedelta(minutes=10))
    assert not blocked and "Wiederholungsbremse" in blocked.reason
    assert rm.check(Order("c1", "B", Side.BUY, Decimal("1"), OrderType.MARKET), Decimal("100"), _snap(), [],
                    now + timedelta(minutes=10))                            # anderer Wert: frei
    later = now + timedelta(minutes=75)
    assert rm.check(Order("by", "A", Side.BUY, Decimal("1"), OrderType.MARKET), Decimal("100"), _snap(), [], later)


needs_display = pytest.mark.skipif(not __import__("os").environ.get("DISPLAY") and __import__("os").name != "nt",
                                   reason="kein Bildschirm")


class _Window:
    kind = "test"

    def __init__(self):
        self.open = True

    def alive(self):
        return self.open

    def focus(self):
        pass

    def close(self):
        self.open = False


@needs_display
def test_app_runs_hidden_and_takes_commands_from_the_new_interface(home):
    import threading
    import tkinter as tk
    from traid.config import load_config, save_config, set_active_account
    from traid.ui.app import TraidApp
    a = acc.create_account("Web", "paper", 1000, preset="clever")
    set_active_account(a.id)
    cfg = load_config()
    cfg.data_provider = "synthetic"
    cfg.extras.update_check = False
    save_config(cfg)
    from traid.controller import Controller
    bridge = Bridge()
    bridge.window = _Window()
    try:     # eigener Controller: kein Symbol im Infobereich (das hielte den Testprozess unter Windows am Leben)
        app = TraidApp(Controller(), account=acc.get_account(a.id), web=bridge)
    except tk.TclError as exc:
        pytest.skip(f"Tk nicht nutzbar: {exc}")
    bridge.attach(app)
    results = {}

    def worker():
        results["start"] = bridge.post("autopilot", {"action": "start"})
        results["theme"] = bridge.post("settings", {"theme": "dark"})
        results["alerts"] = bridge.post("alerts", {"alerts": [{"kind": "depot_unter", "value": 500}]})
        results["bad"] = bridge.post("alerts", {"alerts": [{"kind": "depot_unter", "value": -5}]})
        results["classic"] = bridge.post("classic", {"page": "settings"})
    try:
        app.update()
        assert app.state() == "withdrawn"                     # klassisches Fenster unsichtbar
        th = threading.Thread(target=worker)
        th.start()
        end = time.time() + 60
        while th.is_alive() and time.time() < end:
            app.update()
            time.sleep(0.02)
        assert results["start"][0] == 200
        assert results["theme"][0] == 200 and app.controller.cfg.theme == "dark"
        assert results["alerts"][0] == 200 and app.controller.cfg.alerts[0]["kind"] == "depot_unter"
        assert results["bad"][0] == 400
        assert results["classic"][0] == 200 and app.state() == "normal"
        code, state = bridge.get("state", {})
        assert code == 200 and state["account"]["name"] == "Web" and state["level"] == "Clever"
        code, settings = bridge.get("settings", {})
        assert settings["alerts"][0]["label"].startswith("Depotwert fällt unter 500,00 €")
        # Hinweise landen in der neuen Oberfläche
        app._toast("Test", "Hallo", "info")
        assert [t["title"] for t in bridge.get("state", {})[1]["toasts"]][-1] == "Test"
        # Fenster zu, Autopilot läuft, Symbol im Infobereich vorhanden → läuft im Hintergrund weiter
        class Tray:
            notes = []

            def notify(self, title, text):
                self.notes.append(title)

            def stop(self):
                pass
        app.tray = Tray()
        bridge.window.close()
        end = time.time() + 2
        while time.time() < end:
            app.update()
            time.sleep(0.05)
        assert app.winfo_exists() and Tray.notes == ["TRAID läuft weiter"]
        # ohne Infobereich → Konto wird geschlossen
        app.tray = None
        app._web_closed_handled = False
        end = time.time() + 10
        closed = False
        while time.time() < end and not closed:
            try:
                app.update()
                closed = not app.winfo_exists()
            except tk.TclError:
                closed = True
            time.sleep(0.05)
        assert closed                                          # Konto ordentlich geschlossen
    finally:
        try:
            if getattr(app, "tray", None) is not None:
                app.tray.stop()
            app.controller.shutdown(5)
        except Exception:
            pass
        try:
            app.destroy()
        except tk.TclError:
            pass
