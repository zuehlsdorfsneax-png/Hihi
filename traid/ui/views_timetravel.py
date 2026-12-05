"""Ansicht 'Zeitreise': TRAID ab einem Tag der Vergangenheit im Zeitraffer zuschauen – mit dem echten
Programmablauf, ohne Blick in die Zukunft, getrennt vom echten Depot."""
from __future__ import annotations

import time
import tkinter as tk
from datetime import date, datetime, timedelta
from tkinter import messagebox, ttk

from ..config import OFFERED_PRESETS, RISK_PRESETS
from ..metrics import thin_curve
from ..money import fmt_money, fmt_pct
from ..timetravel import DEFAULT_SPEED, SPEEDS
from . import texts
from .components import HoldingsTable, Pill, StatCard, TradeList, holding_rows
from .theme import px, type_font
from .views_main import View
from .widgets import EquityChart, ScrollFrame, ToolTip

WEEKDAYS = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")
MINE = "Meine Einstellungen"


def parse_day(text: str) -> date:
    text = text.strip()
    for fmt in ("%d.%m.%Y", "%Y-%m-%d", "%d.%m.%y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            pass
    raise ValueError(f"Datum nicht erkannt: {text} (Beispiel: 03.01.2022)")


class TimeTravelView(View):
    title = "Zeitreise"

    def __init__(self, parent, app):
        super().__init__(parent, app)
        pal = app.pal
        self.tt = None
        # rollbare Seite: bei kleinen Fenstern / hoher Windows-Skalierung rollen statt quetschen
        self.page = ScrollFrame(self, pal, stretch=True, autohide=True)
        self.page.pack(fill="both", expand=True)
        body = self.page.inner
        # ---------------------------------------------------------------- Steuerung
        ctl = ttk.Frame(body, style="Panel.TFrame", padding=(16, 12))
        ctl.pack(fill="x")
        ttk.Label(ctl, text="TRAID handelt ab einem Tag deiner Wahl Tag für Tag mit den damaligen Kursen. Dein Depot "
                            "bleibt unberührt.",
                  style="Muted.TLabel", wraplength=1000, justify="left").pack(anchor="w", pady=(0, 8))
        # Zeile 1: Zeitraum und Startgeld, rechts Schnellwahl für bekannte Marktphasen
        row1 = ttk.Frame(ctl, style="Inner.TFrame")
        row1.pack(fill="x")
        ttk.Label(row1, text="Start ab", style="Panel.TLabel").pack(side="left")
        self.v_start = tk.StringVar(value="03.01.2022")
        ttk.Entry(row1, textvariable=self.v_start, width=11).pack(side="left", padx=(6, 0))
        today = date.today()
        ttk.Label(row1, text="bis", style="Panel.TLabel").pack(side="left", padx=(12, 6))
        self.v_end = tk.StringVar(value=f"{today - timedelta(days=1):%d.%m.%Y}")
        ttk.Entry(row1, textvariable=self.v_end, width=11).pack(side="left")
        ttk.Label(row1, text="Startgeld", style="Panel.TLabel").pack(side="left", padx=(16, 6))
        self.v_cash = tk.StringVar(value="10000")
        ttk.Entry(row1, textvariable=self.v_cash, width=9).pack(side="left")
        ttk.Label(row1, text="€", style="Panel.TLabel").pack(side="left", padx=(4, 0))
        presets = (("vor 1 Jahr", today - timedelta(days=365)), ("2022 Bärenmarkt", date(2022, 1, 3)),
                   ("2020 Corona-Crash", date(2020, 1, 2)), ("2018", date(2018, 1, 2)))
        for label, day in reversed(presets):
            ttk.Button(row1, text=label, style="Small.TButton",
                       command=lambda d=day: self.v_start.set(f"{d:%d.%m.%Y}")).pack(side="right", padx=(4, 0))
        # Zeile 2: Strategie, Tempo und Steuerung
        row2 = ttk.Frame(ctl, style="Inner.TFrame")
        row2.pack(fill="x", pady=(10, 0))
        ttk.Label(row2, text="Strategie", style="Panel.TLabel").pack(side="left")
        self.v_preset = tk.StringVar(value=MINE)
        names = [MINE] + [RISK_PRESETS[k]["name"] for k in OFFERED_PRESETS]
        ttk.Combobox(row2, textvariable=self.v_preset, values=names, state="readonly", width=26).pack(side="left",
                                                                                                    padx=(6, 16))
        ttk.Label(row2, text="Tempo", style="Panel.TLabel").pack(side="left")
        self.v_speed = tk.StringVar(value=DEFAULT_SPEED)
        speed = ttk.Combobox(row2, textvariable=self.v_speed, values=list(SPEEDS), state="readonly", width=24)
        speed.pack(side="left", padx=(6, 16))
        speed.bind("<<ComboboxSelected>>", lambda e: self._speed())
        # Zeile 3: Knöpfe (eigene Zeile – passt auch auf 1366 Pixel Breite)
        actions = ttk.Frame(ctl, style="Inner.TFrame")
        actions.pack(fill="x", pady=(10, 0))
        self.btn_start = ttk.Button(actions, text="Zeitreise starten", style="Accent.TButton", command=self._start)
        self.btn_start.pack(side="left")
        self.btn_pause = ttk.Button(actions, text="Pause", command=self._pause)
        self.btn_pause.pack(side="left", padx=(8, 0))
        self.btn_stop = ttk.Button(actions, text="Stopp", command=self._stop)
        self.btn_stop.pack(side="left", padx=(8, 0))
        self.btn_batch = ttk.Button(actions, text="5 Durchläufe vergleichen", command=self._batch_start)
        self.btn_batch.pack(side="left", padx=(24, 0))
        self.btn_report = ttk.Button(actions, text="Bericht zum Weitergeben", command=self._report)
        self.btn_report.pack(side="left", padx=(8, 0))
        self.btn_report.state(["disabled"])
        # Zeile 4: Zufall wie im echten Leben
        row3 = ttk.Frame(ctl, style="Inner.TFrame")
        row3.pack(fill="x", pady=(8, 0))
        self.v_real = tk.BooleanVar(value=True)
        real = ttk.Checkbutton(row3, text="Wie im echten Leben (kleiner Zufall – jeder Durchlauf etwas anders)",
                               variable=self.v_real)
        real.pack(side="left")
        ToolTip(real, "An: Kurs im Tagesverlauf, Ausführungspreis und Uhrzeit der Abfrage schwanken etwas – wie im "
                      "echten Betrieb. Die Kurse der Vergangenheit und die Regeln bleiben exakt gleich, deshalb "
                      "unterscheiden sich die Ergebnisse meist nur wenig.\nAus: exakte Wiederholung – gleiche "
                      "Einstellungen ergeben immer genau denselben Betrag.", lambda: self.app.pal)
        self.runs_label = ttk.Label(ctl, text="", style="Muted.TLabel", wraplength=1000, justify="left")
        self.runs_label.pack(anchor="w", pady=(6, 0))
        self.runs: list[dict] = []                 # beendete Durchläufe (nur in diesem Fenster)
        self._batch_left = 0
        self._recorded = None

        # ---------------------------------------------------------------- Uhr, Kennzahlen, Fortschritt
        # eine Karte statt Uhr-Band + vier Einzelkarten: spart eine Zeile, damit die Kurve genug Höhe bekommt
        band = tk.Frame(body, bg=pal["panel"], padx=20, pady=12, highlightthickness=1,
                        highlightbackground=pal["border"])
        band.pack(fill="x", pady=(12, 0))
        self.band = band
        top = tk.Frame(band, bg=pal["panel"])
        top.pack(fill="x")
        clock = tk.Frame(top, bg=pal["panel"])
        clock.pack(side="left", anchor="n")
        self.sim_clock = tk.Label(clock, text="–", bg=pal["panel"], fg=pal["fg"],
                                  font=type_font("title"), anchor="w")
        self.sim_clock.pack(anchor="w")
        self.status = tk.Label(clock, text="Noch nicht gestartet", bg=pal["panel"], fg=pal["muted"],
                               font=type_font("caption"), anchor="w")
        self.status.pack(anchor="w", pady=(2, 0))
        self.state_pill = Pill(top, pal, "bereit", "muted")
        self.state_pill.pack(side="right", anchor="n")
        kpis = tk.Frame(top, bg=pal["panel"])
        kpis.pack(side="left", fill="x", expand=True, padx=(32, 16))
        self.band_parts = (top, clock, kpis)
        self.c_value = StatCard(kpis, pal, "Depotwert", flat=True)
        self.c_bench = StatCard(kpis, pal, "Einfach halten", flat=True,
                                tip="Startgeld am ersten Tag gleich auf alle Werte verteilt und liegen gelassen.")
        self.c_dd = StatCard(kpis, pal, "Größter Rückgang", flat=True)
        self.c_trades = StatCard(kpis, pal, "Käufe und Verkäufe", flat=True)
        for i, c in enumerate((self.c_value, self.c_bench, self.c_dd, self.c_trades)):
            c.grid(row=0, column=i, sticky="nw", padx=(0, 16))
            kpis.columnconfigure(i, weight=1, uniform="kpi")
        self.progress = ttk.Progressbar(band, maximum=1000)
        self.progress.pack(fill="x", pady=(12, 0))
        # Ergebnis in einem Satz – erscheint, sobald die Reise fertig ist (Version 4.0)
        self.result = tk.Label(band, text="", bg=pal["panel"], fg=pal["fg"], font=type_font("body_strong"),
                               anchor="w", justify="left", wraplength=px(1000))
        self._heavy_at = 0.0
        self._result_for = None

        # ---------------------------------------------------------------- Werte (unten fest)
        hold = ttk.Frame(body, style="Panel.TFrame", padding=10)
        hold.pack(side="bottom", fill="x", pady=(12, 0))
        ttk.Label(hold, text="Was TRAID in der Zeitreise gerade hält", style="H2.TLabel").pack(anchor="w")
        self.table = HoldingsTable(hold, pal, show_watch=False)   # nur Gehaltenes – Beobachtetes kostet hier Platz
        self.table.pack(fill="x", pady=(6, 0))

        # ---------------------------------------------------------------- Kurve und Käufe/Verkäufe
        mid = ttk.Frame(body)
        mid.pack(fill="both", expand=True, pady=(12, 0))
        self.mid = mid
        left = ttk.Frame(mid, style="Panel.TFrame", padding=10)
        left.pack(side="left", fill="both", expand=True)
        self.chart_panel = left
        ttk.Label(left, text="Depot gegen „einfach halten“", style="H2.TLabel").pack(anchor="w")
        self.chart = EquityChart(left, pal, height=2.4,
                                 empty_text="Startdatum wählen und „Zeitreise starten“ drücken")
        self.chart.pack(fill="both", expand=True)
        feed = ttk.Frame(mid, style="Panel.TFrame", padding=10)
        feed.pack(side="left", fill="both", padx=(12, 0))
        self.feed_panel = feed
        self._stacked = False
        mid.bind("<Configure>", self._on_mid_width, add="+")
        ttk.Label(feed, text="Käufe und Verkäufe", style="H2.TLabel").pack(anchor="w")
        self.feed = TradeList(feed, pal, "Noch keine – TRAID wartet auf ein Signal.", width=px(420),
                              height=px(220))
        self.feed.pack(fill="both", expand=True, pady=(6, 0))
        self._fast = False
        self._update_buttons()

    def _on_mid_width(self, event) -> None:
        """Schmales Fenster: Käufe/Verkäufe unter die Kurve statt daneben (sonst werden Namen abgeschnitten)."""
        stacked = event.width < px(1050)
        if stacked == self._stacked:
            return
        self._stacked = stacked
        self.chart_panel.pack_forget()
        self.feed_panel.pack_forget()
        if stacked:
            self.chart_panel.pack(side="top", fill="both", expand=True)
            self.feed_panel.pack(side="top", fill="x", pady=(12, 0))
        else:
            self.chart_panel.pack(side="left", fill="both", expand=True)
            self.feed_panel.pack(side="left", fill="both", padx=(12, 0))

    # ------------------------------------------------------------------ Steuerung
    def _start(self, batch: bool = False):
        from ..timetravel import TimeTravel, apply_preset
        try:
            start, end = parse_day(self.v_start.get()), parse_day(self.v_end.get())
            cash = float(self.v_cash.get().replace(".", "").replace(",", ".") or 10000)
        except ValueError as exc:
            messagebox.showwarning("Zeitreise", str(exc), parent=self)
            return
        if end >= date.today():
            end = date.today() - timedelta(days=1)
        cfg = self.app.controller.cfg
        if self.v_preset.get() != MINE:
            key = next(k for k, p in RISK_PRESETS.items() if p["name"] == self.v_preset.get())
            cfg = apply_preset(cfg, key)
        if self.tt is not None and self.tt.running:
            self.tt.stop()
        if not batch:
            self._batch_left = 0
        speed = 0.0 if batch else SPEEDS[self.v_speed.get()]
        try:
            self.tt = TimeTravel(cfg, start, end, cash=cash, seconds_per_day=speed,
                                 realistic=bool(self.v_real.get()) or batch)
        except ValueError as exc:
            messagebox.showwarning("Zeitreise", str(exc), parent=self)
            return
        self.app.controller.timetravel = self.tt
        self.table.update_rows([], "EUR")
        self.result.pack_forget()                    # altes Ergebnis weg, bis die neue Reise fertig ist
        self._heavy_at = 0.0
        self.tt.start()
        self._fast_clock()
        self._update_buttons()

    # ------------------------------------------------------------------ mehrere Durchläufe
    def _batch_start(self):
        """5 Durchläufe hintereinander im Tempo „Maximum“, jeweils mit anderem Zufall – zeigt die Spanne."""
        self._batch_left = 5
        self.v_real.set(True)
        self._start(batch=True)
        self.after(500, self._batch_check)

    def _batch_check(self):
        tt = self.tt
        if self._batch_left <= 0 or tt is None:
            return
        if tt.running:
            self.after(500, self._batch_check)
            return
        self._record(tt)
        if tt.state != "fertig":                     # gestoppt oder Fehler: Serie beenden
            self._batch_left = 0
            self._update_buttons()
            return
        self._batch_left -= 1
        if self._batch_left > 0:
            self._start(batch=True)
            self.after(500, self._batch_check)
        else:
            self._update_buttons()

    def _record(self, tt) -> None:
        """Beendeten Durchlauf merken (einmal) und die Liste „Deine Durchläufe“ zeigen."""
        if tt is None or tt is self._recorded or tt.state != "fertig" or not tt.summary:
            return
        self._recorded = tt
        self.runs.append({"key": (tt.start_day, tt.end_day, round(tt.cash, 2), self.v_preset.get()),
                          "value": float(tt.summary["end_value"]), "seed": tt.seed})
        self._show_runs()

    def _show_runs(self) -> None:
        if not self.runs:
            self.runs_label.configure(text="")
            return
        key = self.runs[-1]["key"]
        same = [r for r in self.runs if r["key"] == key][-8:]
        start, end, cash, preset = key
        values = "  ·  ".join(fmt_money(r["value"], "EUR") + ("" if r["seed"] else " (exakt)") for r in same)
        text = f"Deine Durchläufe ({preset}, {start:%d.%m.%Y}–{end:%d.%m.%Y}): {values}"
        vals = [r["value"] for r in same]
        if len(vals) > 1:
            lo, hi = min(vals), max(vals)
            text += (f"\nSpanne: {fmt_money(lo, 'EUR')} bis {fmt_money(hi, 'EUR')} – Unterschied "
                     f"{fmt_pct((hi - lo) / cash, digits=1)} vom Startgeld. So viel macht der Zufall bei Kursen im "
                     "Tagesverlauf, Ausführung und Uhrzeit aus; den Rest bestimmen die Kurse der Vergangenheit.")
        self.runs_label.configure(text=text)

    def _pause(self):
        if self.tt is None:
            return
        if self.tt.state == "pausiert":
            self.tt.resume()
        else:
            self.tt.pause()
        self._update_buttons()

    def _report(self):
        """Zeitreise als Testbericht (Datei + Zwischenablage) – zum Auswerten und Verbessern des Algorithmus."""
        from pathlib import Path
        from tkinter import messagebox
        from ..analysis_report import build_report, save_report
        from ..report import reports_dir
        from .views_reports import copy_text, open_path
        tt = self.tt
        if tt is None or tt.engine is None or not tt.engine.run_id:
            return
        snap = tt.snapshot()
        title = f"Zeitreise {tt.start_day:%d.%m.%Y}–{tt.sim_now:%d.%m.%Y} ({self.v_preset.get()})"
        extra = [f"- Startgeld: {tt.cash:,.2f} €".replace(",", "X").replace(".", ",").replace("X", "."),
                 "- „Einfach halten“: Startgeld am ersten Tag gleich verteilt auf alle Werte, dann liegen lassen.",
                 "- Ablauf wie live: Tageskerzen erst nach Börsenschluss, Aufträge zur nächsten Eröffnung.",
                 (f"- Wie im echten Leben: an (Startzahl {tt.seed}) – Kurs im Tagesverlauf, Ausführung und Uhrzeit "
                  "mit kleinem Zufall" if tt.seed else "- Wie im echten Leben: aus (exakte Wiederholung)")]
        text = build_report(tt.engine.store, tt.engine.run_id, title=title, cfg=tt.cfg, snapshot=snap,
                            benchmark=list(tt.benchmark), extra=extra)
        path = save_report(text, reports_dir() / "zeitreisen", title)
        copy_text(self, text)
        messagebox.showinfo("Bericht", f"Gespeichert:\n{path}\n\nDer Text liegt auch in der Zwischenablage (Strg+V "
                                       "zum Einfügen) – zum Auswerten und Verbessern des Algorithmus.")
        open_path(Path(path).parent)

    def _stop(self):
        if self.tt is not None:
            self.tt.stop()
        self._update_buttons()

    def _speed(self):
        if self.tt is not None:
            self.tt.set_speed(SPEEDS[self.v_speed.get()])

    def _update_buttons(self):
        running = self.tt is not None and self.tt.running
        if self.tt is not None and not running:
            self._record(self.tt)
        self.btn_start.state(["disabled"] if running else ["!disabled"])
        self.btn_batch.state(["disabled"] if running or self._batch_left > 0 else ["!disabled"])
        if self._batch_left > 0:
            self.btn_batch.configure(text=f"Durchlauf {6 - self._batch_left} von 5 …")
        else:
            self.btn_batch.configure(text="5 Durchläufe vergleichen")
        self.btn_pause.state(["!disabled"] if running and self.tt.state in ("läuft", "pausiert") else ["disabled"])
        self.btn_stop.state(["!disabled"] if running else ["disabled"])
        done = self.tt is not None and self.tt.state in ("fertig", "gestoppt") and self.tt.engine is not None
        self.btn_report.state(["!disabled"] if done else ["disabled"])
        if self.tt is not None:
            self.btn_pause.configure(text="Weiter" if self.tt.state == "pausiert" else "Pause")

    # ------------------------------------------------------------------ Anzeige
    def _fast_clock(self):
        """Simulierte Uhr flüssig weiterlaufen lassen (unabhängig vom 500-ms-Takt der Oberfläche)."""
        tt = self.tt
        if tt is None:
            return
        if tt.state in ("läuft", "pausiert", "lädt"):
            self._show_clock(tt.display_time())
            self.progress.configure(value=tt.progress() * 1000)
            self.after(120, self._fast_clock)

    def tick(self):
        if self.tt is not None and not self.tt.running:
            self._update_buttons()

    def on_palette(self, pal):
        self.page.set_palette(pal)
        for c in (self.c_value, self.c_bench, self.c_dd, self.c_trades):
            c.set_palette(pal)
        self.chart.set_palette(pal)
        self.table.set_palette(pal)
        self.state_pill.set_palette(pal)
        for w in (self.band, *self.band_parts, self.sim_clock, self.status):
            w.configure(bg=pal["panel"])
        self.band.configure(highlightbackground=pal["border"])
        self.sim_clock.configure(fg=pal["fg"])
        self.status.configure(fg=pal["muted"])
        self.result.configure(bg=pal["panel"], fg=pal["fg"])
        self.feed.set_palette(pal)

    def refresh(self, _snap) -> None:
        tt = self.tt
        if tt is None:
            return
        tone = {"läuft": "accent", "pausiert": "warn", "fertig": "pos", "fehler": "neg", "gestoppt": "muted",
                "lädt": "paper"}.get(tt.state, "muted")
        self.state_pill.set(tt.state, tone)
        self._update_buttons()
        if tt.state == "lädt" or tt.snapshot() is None:
            self.status.configure(text=tt.message or "Lade …")
            return
        done = tt.state in ("fertig", "gestoppt") and not tt.running
        # Kurve und Tabellen sind teuer: während der Reise höchstens einmal pro Sekunde, am Ende sofort
        heavy = done or time.monotonic() - self._heavy_at >= 1.0
        with tt.hold():                              # Rechen-Thread wartet, solange gezeichnet wird
            self._draw(tt, heavy)
        if heavy:
            self._heavy_at = time.monotonic()
        if done and self._result_for is not tt:
            self._result_for = tt
            self._show_result(tt)

    def _draw(self, tt, heavy: bool) -> None:
        snap = tt.snapshot()
        a = snap.account
        cash0 = tt.cash
        span = f"{tt.start_day:%d.%m.%Y} bis {tt.end_day:%d.%m.%Y}"
        if tt.state in ("fertig", "gestoppt"):
            cagr = tt.summary.get("cagr")
            self.status.configure(text=span + (f" · {fmt_pct(cagr, True, 1)} pro Jahr" if cagr is not None else ""))
            self.progress.configure(value=tt.progress() * 1000)
            self._show_clock(tt.sim_now)          # Uhr auf den letzten simulierten Moment (auch bei Tempo „Maximum“)
        elif tt.state == "fehler":
            self.status.configure(text=f"Fehler: {tt.message}")
        else:
            total = (tt.end_day - tt.start_day).days + 1
            day = (tt.sim_now.astimezone().date() - tt.start_day).days + 1
            self.status.configure(text=f"Tag {min(day, total)} von {total} · {span}")
        ret = float(a.equity) / cash0 - 1
        self.c_value.set(fmt_money(a.equity, a.currency), f"{fmt_pct(ret, True)} seit Start",
                         "pos" if ret > 0 else "neg" if ret < 0 else None)
        bench = float(tt.benchmark[-1][1]) if tt.benchmark else None
        if bench is not None:
            diff = float(a.equity) - bench
            self.c_bench.set(fmt_money(bench, a.currency), f"{fmt_money(diff, a.currency, True)} "
                                                           f"{'vorn' if diff >= 0 else 'hinten'}")
        dd = tt.max_dd                              # über die ganze Reise, nicht nur über die gezeigten Punkte
        self.c_dd.set(fmt_pct(-dd, digits=1) if dd else fmt_pct(0, digits=1), "vom Höchststand",
                      "neg" if dd > 0.2 else None)
        self.c_trades.set(str(tt.fill_count), f"Kosten {fmt_money(a.fees_paid + a.financing_paid, a.currency)}")
        if not heavy:
            return
        series = [("TRAID", thin_curve(snap.equity_curve, 1500, 300), "line1")]
        if tt.benchmark:
            series.append(("Einfach halten", thin_curve(list(tt.benchmark), 1500, 300), "line2"))
        self.chart.plot(series)
        self.table.update_rows(holding_rows(snap), a.currency)
        self.feed.set_rows(texts.trade_rows(snap, limit=20, with_year=True))

    def _show_result(self, tt) -> None:
        """Ende der Reise: Ergebnis-Satz zeigen und das Fenster sofort neu zeichnen – nicht erst beim nächsten
        Fensterwechsel."""
        text = tt.result_text() if tt.state == "fertig" else ""
        if tt.state == "gestoppt" and tt.summary:
            text = "Angehalten am " + f"{tt.sim_now.astimezone():%d.%m.%Y}. " + tt.result_text()
        if text:
            self.result.configure(text="Ergebnis: " + text if tt.state == "fertig" else text)
            self.result.pack(fill="x", pady=(10, 0))
        else:
            self.result.pack_forget()
        try:
            self.chart.canvas.draw()                  # sofort statt „wenn Zeit ist“
        except Exception:
            pass
        self.update_idletasks()
        if tt.state == "fertig" and self._batch_left <= 0 and text:
            try:
                self.app._toast("Zeitreise fertig", text, "pos", seconds=12)
            except Exception:
                pass

    def _show_clock(self, ts) -> None:
        t = ts.astimezone()
        self.sim_clock.configure(text=f"{WEEKDAYS[t.weekday()]} {t:%d.%m.%Y}  {t:%H:%M}")
