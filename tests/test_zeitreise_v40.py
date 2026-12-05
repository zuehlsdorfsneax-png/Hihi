"""Version 4.0: Zeitreise zeigt ihr Ergebnis sofort (kein Fensterwechsel nötig), ganze Kurve, richtige Kennzahlen.

Ursache des Fehlers: Bei Tempo „Maximum“ hielt der Rechen-Thread das Python-GIL fast ununterbrochen; jeder Aufruf
der Oberfläche wartete bis zu 5 ms, eine Aktualisierung dauerte 1–1,6 s statt 0,15 s. Unter Windows blieb das
Fenster deshalb stehen, bis man es durch einen Fensterwechsel neu zeichnen ließ."""
from __future__ import annotations

import math
import threading
import time
from datetime import date, datetime, timedelta, timezone

import pytest
from test_timetravel_v20 import WaveData, _run

import traid.data.sentiment as sentiment
from traid.config import AppConfig
from traid.metrics import max_drawdown, thin_curve
from traid.timetravel import TimeTravel, apply_preset

UTC = timezone.utc


class LongWave(WaveData):
    """Wie WaveData, aber auch Jahre vor 2023 mit positiven Kursen (lange Reisen mit Vorlauf)."""

    def history(self, symbol, interval, start, end):
        from traid.money import D
        return [type(b)(b.symbol, b.ts, b.open + D(300), b.high + D(300), b.low + D(300), b.close + D(300),
                        b.volume, b.final) for b in super().history(symbol, interval, start, end)]


@pytest.fixture(autouse=True)
def offline():
    old = sentiment.OFFLINE
    sentiment.OFFLINE = True
    yield
    sentiment.OFFLINE = old


def test_thin_curve_keeps_start_end_and_extremes():
    t0 = datetime(2019, 1, 1, tzinfo=UTC)
    curve = [(t0 + timedelta(hours=5 * i), 10000 + 3000 * math.sin(i / 300) + 0.5 * i) for i in range(12600)]
    curve[777] = (curve[777][0], 2000.0)                        # tiefer Einbruch weit vorne
    th = thin_curve(curve, 5000)
    assert len(th) <= 5001 and th[0] == curve[0] and th[-1] == curve[-1]
    assert all(a[0] < b[0] for a, b in zip(th, th[1:]))          # zeitlich geordnet, keine Doppel
    assert min(v for _, v in th) == 2000.0
    assert max_drawdown([v for _, v in th]) == pytest.approx(max_drawdown([v for _, v in curve]))
    assert thin_curve(curve[:100], 5000) == curve[:100]          # kurze Kurven bleiben unverändert


def test_long_time_travel_reports_whole_period():
    """Vorher: Anzeige nur die letzten 5000 Punkte – eine Reise ab 2019 begann im Bild 2023, Rückgang und Zahl der
    Käufe/Verkäufe stimmten nicht."""
    cfg = apply_preset(AppConfig(), "clever")
    tt = TimeTravel(cfg, date(2019, 1, 2), date(2025, 11, 30), cash=10000, seconds_per_day=0.0, data=LongWave())
    _run(tt, timeout=300)
    assert tt.state == "fertig", tt.message
    snap = tt.snapshot()
    assert snap.equity_curve[0][0].date() <= date(2019, 1, 3)    # Kurve beginnt am Anfang der Reise
    full = [float(v) for _, v in tt.engine.equity_curve]
    assert tt.max_dd == pytest.approx(max_drawdown(full), abs=1e-9)
    assert tt.summary["max_drawdown"] == tt.max_dd
    assert tt.fill_count == tt.summary["trades"]               # stimmt auch, wenn die Ereignisliste gekürzt ist
    text = tt.result_text()
    assert text.startswith("Aus 10.000,00 € wurden ") and "Einfach halten" in text and "Größter Rückgang" in text


def test_hold_pauses_the_calculation_while_the_window_draws():
    cfg = apply_preset(AppConfig(), "clever")
    tt = TimeTravel(cfg, date(2021, 1, 4), date(2025, 6, 30), cash=10000, seconds_per_day=0.0, data=LongWave())
    tt.start()
    t0 = time.time()
    while tt.state != "läuft" and time.time() - t0 < 120:
        time.sleep(0.02)
    with tt.hold():
        time.sleep(0.05)                                        # Rechen-Thread erreicht die nächste Abfrage
        before = tt.sim_now
        time.sleep(0.3)
        assert tt.sim_now == before                              # steht, solange gezeichnet wird
    time.sleep(0.3)
    assert tt.sim_now > before or not tt.running                 # und rechnet danach weiter
    tt.stop()
    tt.wait(30)


def test_maximum_speed_leaves_room_for_the_window():
    """Bei Tempo „Maximum“ muss ein zweiter Thread (die Oberfläche) regelmäßig drankommen."""
    cfg = apply_preset(AppConfig(), "clever")
    tt = TimeTravel(cfg, date(2020, 1, 2), date(2025, 6, 30), cash=10000, seconds_per_day=0.0, data=LongWave())
    tt.start()
    t0 = time.time()
    while tt.state != "läuft" and time.time() - t0 < 120:
        time.sleep(0.02)
    gaps, stop = [], threading.Event()

    def ui():
        last = time.perf_counter()
        while not stop.is_set():
            time.sleep(0.001)                                   # gibt das GIL ab und will es zurück – wie Tk-Aufrufe
            now = time.perf_counter()
            gaps.append(now - last)
            last = now
    th = threading.Thread(target=ui)
    th.start()
    time.sleep(1.5)
    stop.set()
    th.join()
    tt.stop()
    tt.wait(30)
    gaps.sort()
    assert len(gaps) > 50
    assert gaps[int(len(gaps) * 0.95)] < 0.05                    # fast immer nach spätestens 50 ms wieder dran


needs_display = pytest.mark.skipif(not __import__("os").environ.get("DISPLAY") and __import__("os").name != "nt",
                                   reason="kein Bildschirm")


@needs_display
def test_window_shows_result_without_focus_change(tmp_home, monkeypatch):
    import tkinter as tk

    import traid.data.yahoo as yahoo
    from traid import accounts as acc
    from traid.config import load_config, save_config, set_active_account
    monkeypatch.setattr(yahoo, "YahooProvider", LongWave)
    a = acc.create_account("Depot", "paper", 10000, preset="clever")
    set_active_account(a.id)
    cfg = load_config()
    cfg.data_provider = "synthetic"
    cfg.extras.update_check = False
    save_config(cfg)
    from traid.controller import Controller
    from traid.ui.app import TraidApp
    try:
        app = TraidApp(Controller(), account=a)
    except tk.TclError as exc:
        pytest.skip(f"Tk nicht nutzbar: {exc}")
    try:
        app.show("timetravel")
        view = app.views["timetravel"]
        view.v_start.set("04.01.2023")
        view.v_end.set("30.06.2023")
        view.v_speed.set("Maximum")
        view._start()
        t0 = time.time()
        while (view.tt.running or view._result_for is not view.tt) and time.time() - t0 < 120:
            app.update()
            time.sleep(0.05)
        assert view.tt.state == "fertig"
        app.update()
        assert view.result.winfo_ismapped()
        assert view.result.cget("text").startswith("Ergebnis: Aus 10.000,00 € wurden ")
        assert view.c_trades.value.cget("text") == str(view.tt.summary["trades"])
    finally:
        try:
            app.controller.shutdown(5)
        except Exception:
            pass
        app.destroy()
