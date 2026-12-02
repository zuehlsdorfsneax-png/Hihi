"""Ansicht 'Zeitreise': TRAID ab einem Tag der Vergangenheit im Zeitraffer zuschauen – mit dem echten
Programmablauf, ohne Blick in die Zukunft, getrennt vom echten Depot."""
from __future__ import annotations

import tkinter as tk
from datetime import date, datetime, timedelta
from tkinter import messagebox, ttk

from ..config import RISK_PRESETS
from ..money import fmt_money, fmt_pct
from ..timetravel import DEFAULT_SPEED, SPEEDS
from .components import HoldingsTable, Pill, StatCard, holding_rows
from .theme import ui_font
from .views_main import View
from .widgets import EquityChart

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
        # ---------------------------------------------------------------- Steuerung
        ctl = ttk.Frame(self, style="Panel.TFrame", padding=(16, 12))
        ctl.pack(fill="x")
        ttk.Label(ctl, text="Zurück in der Zeit: TRAID handelt ab einem Tag deiner Wahl – Tag für Tag, so wie es "
                            "damals live gelaufen wäre. TRAID kennt dabei nur die Kurse bis zum jeweiligen Moment. "
                            "Eigenes Übungskonto, dein Depot bleibt unberührt.",
                  style="Muted.TLabel", wraplength=1100, justify="left").pack(anchor="w", pady=(0, 8))
        row1 = ttk.Frame(ctl, style="Inner.TFrame")
        row1.pack(fill="x")
        ttk.Label(row1, text="Start ab", style="Panel.TLabel").pack(side="left")
        self.v_start = tk.StringVar(value="03.01.2022")
        ttk.Entry(row1, textvariable=self.v_start, width=11).pack(side="left", padx=(6, 6))
        today = date.today()
        for label, day in (("vor 1 Jahr", today - timedelta(days=365)), ("2022 Bärenmarkt", date(2022, 1, 3)),
                           ("2020 Corona-Crash", date(2020, 1, 2)), ("2018", date(2018, 1, 2))):
            ttk.Button(row1, text=label, command=lambda d=day: self.v_start.set(f"{d:%d.%m.%Y}")).pack(side="left",
                                                                                                    padx=(0, 4))
        ttk.Label(row1, text="bis", style="Panel.TLabel").pack(side="left", padx=(12, 6))
        self.v_end = tk.StringVar(value=f"{today - timedelta(days=1):%d.%m.%Y}")
        ttk.Entry(row1, textvariable=self.v_end, width=11).pack(side="left")
        ttk.Label(row1, text="Startgeld", style="Panel.TLabel").pack(side="left", padx=(16, 6))
        self.v_cash = tk.StringVar(value="10000")
        ttk.Entry(row1, textvariable=self.v_cash, width=9).pack(side="left")
        ttk.Label(row1, text="€", style="Panel.TLabel").pack(side="left", padx=(4, 0))
        row2 = ttk.Frame(ctl, style="Inner.TFrame")
        row2.pack(fill="x", pady=(10, 0))
        ttk.Label(row2, text="Strategie", style="Panel.TLabel").pack(side="left")
        self.v_preset = tk.StringVar(value=MINE)
        names = [MINE] + [p["name"] for p in RISK_PRESETS.values()]
        ttk.Combobox(row2, textvariable=self.v_preset, values=names, state="readonly", width=30).pack(side="left",
                                                                                                    padx=(6, 16))
        ttk.Label(row2, text="Tempo", style="Panel.TLabel").pack(side="left")
        self.v_speed = tk.StringVar(value=DEFAULT_SPEED)
        speed = ttk.Combobox(row2, textvariable=self.v_speed, values=list(SPEEDS), state="readonly", width=28)
        speed.pack(side="left", padx=(6, 16))
        speed.bind("<<ComboboxSelected>>", lambda e: self._speed())
        self.btn_start = ttk.Button(row2, text="▶  Zeitreise starten", style="Accent.TButton", command=self._start)
        self.btn_start.pack(side="left")
        self.btn_pause = ttk.Button(row2, text="⏸  Pause", command=self._pause)
        self.btn_pause.pack(side="left", padx=(8, 0))
        self.btn_stop = ttk.Button(row2, text="■  Stopp", command=self._stop)
        self.btn_stop.pack(side="left", padx=(8, 0))

        # ---------------------------------------------------------------- Uhr und Fortschritt
        band = tk.Frame(self, bg=pal["sidebar"], padx=18, pady=10)
        band.pack(fill="x", pady=(12, 0))
        self.band = band
        self.sim_clock = tk.Label(band, text="––.––.––––  ––:––", bg=pal["sidebar"], fg="#ffffff",
                                  font=ui_font(22, True))
        self.sim_clock.pack(side="left")
        right = tk.Frame(band, bg=pal["sidebar"])
        right.pack(side="left", fill="x", expand=True, padx=(24, 0))
        self.status = tk.Label(right, text="Noch nicht gestartet", bg=pal["sidebar"], fg=pal["sidebar_fg"],
                               font=ui_font(10), anchor="w")
        self.status.pack(fill="x")
        self.progress = ttk.Progressbar(right, maximum=1000)
        self.progress.pack(fill="x", pady=(6, 0))
        self.state_pill = Pill(band, pal, "bereit", "muted")
        self.state_pill.pack(side="right")

        # ---------------------------------------------------------------- Kennzahlen
        cards = ttk.Frame(self)
        cards.pack(fill="x", pady=(12, 0))
        self.c_value = StatCard(cards, pal, "Depotwert", "accent")
        self.c_bench = StatCard(cards, pal, "Einfach halten", "paper",
                                tip="Startgeld am ersten Tag gleich auf alle Werte verteilt und liegen gelassen.")
        self.c_dd = StatCard(cards, pal, "Größter Rückgang", "neg")
        self.c_trades = StatCard(cards, pal, "Käufe & Verkäufe", "warn")
        for i, c in enumerate((self.c_value, self.c_bench, self.c_dd, self.c_trades)):
            c.pack(side="left", fill="both", expand=True, padx=(0 if i == 0 else 10, 0))

        # ---------------------------------------------------------------- Werte (unten fest)
        hold = ttk.Frame(self, style="Panel.TFrame", padding=10)
        hold.pack(side="bottom", fill="x", pady=(12, 0))
        ttk.Label(hold, text="Was TRAID in der Zeitreise gerade hält", style="H2.TLabel").pack(anchor="w")
        self.table = HoldingsTable(hold, pal)
        self.table.pack(fill="x", pady=(6, 0))

        # ---------------------------------------------------------------- Kurve und Käufe/Verkäufe
        mid = ttk.Frame(self)
        mid.pack(fill="both", expand=True, pady=(12, 0))
        left = ttk.Frame(mid, style="Panel.TFrame", padding=10)
        left.pack(side="left", fill="both", expand=True)
        ttk.Label(left, text="Depot gegen „einfach halten“", style="H2.TLabel").pack(anchor="w")
        self.chart = EquityChart(left, pal, height=2.4)
        self.chart.empty_text = "Startdatum wählen und „Zeitreise starten“ drücken"
        self.chart.pack(fill="both", expand=True)
        feed = ttk.Frame(mid, style="Panel.TFrame", padding=10)
        feed.pack(side="left", fill="both", padx=(12, 0))
        ttk.Label(feed, text="Käufe und Verkäufe", style="H2.TLabel").pack(anchor="w")
        self.feed = tk.Frame(feed, bg=pal["panel"], width=420)
        self.feed.pack(fill="both", expand=True, pady=(6, 0))
        self._feed_sig = None
        self._fast = False
        self._update_buttons()

    # ------------------------------------------------------------------ Steuerung
    def _start(self):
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
        try:
            self.tt = TimeTravel(cfg, start, end, cash=cash, seconds_per_day=SPEEDS[self.v_speed.get()])
        except ValueError as exc:
            messagebox.showwarning("Zeitreise", str(exc), parent=self)
            return
        self.app.controller.timetravel = self.tt
        self._feed_sig = None
        self.table.update_rows([], "EUR")
        self.tt.start()
        self._fast_clock()
        self._update_buttons()

    def _pause(self):
        if self.tt is None:
            return
        if self.tt.state == "pausiert":
            self.tt.resume()
        else:
            self.tt.pause()
        self._update_buttons()

    def _stop(self):
        if self.tt is not None:
            self.tt.stop()
        self._update_buttons()

    def _speed(self):
        if self.tt is not None:
            self.tt.set_speed(SPEEDS[self.v_speed.get()])

    def _update_buttons(self):
        running = self.tt is not None and self.tt.running
        self.btn_start.state(["disabled"] if running else ["!disabled"])
        self.btn_pause.state(["!disabled"] if running and self.tt.state in ("läuft", "pausiert") else ["disabled"])
        self.btn_stop.state(["!disabled"] if running else ["disabled"])
        if self.tt is not None:
            self.btn_pause.configure(text="▶  Weiter" if self.tt.state == "pausiert" else "⏸  Pause")

    # ------------------------------------------------------------------ Anzeige
    def _fast_clock(self):
        """Simulierte Uhr flüssig weiterlaufen lassen (unabhängig vom 500-ms-Takt der Oberfläche)."""
        tt = self.tt
        if tt is None:
            return
        if tt.state in ("läuft", "pausiert", "lädt"):
            t = tt.display_time().astimezone()
            self.sim_clock.configure(text=f"{WEEKDAYS[t.weekday()]} {t:%d.%m.%Y}  {t:%H:%M}")
            self.progress.configure(value=tt.progress() * 1000)
            self.after(120, self._fast_clock)

    def tick(self):
        if self.tt is not None and not self.tt.running:
            self._update_buttons()

    def on_palette(self, pal):
        for c in (self.c_value, self.c_bench, self.c_dd, self.c_trades):
            c.set_palette(pal)
        self.chart.set_palette(pal)
        self.table.set_palette(pal)
        self.state_pill.set_palette(pal)
        for w in (self.band, self.sim_clock, self.status):
            w.configure(bg=pal["sidebar"])
        self.status.configure(fg=pal["sidebar_fg"])
        self.feed.configure(bg=pal["panel"])
        self._feed_sig = None

    def refresh(self, _snap) -> None:
        tt = self.tt
        if tt is None:
            return
        pal = self.app.pal
        tone = {"läuft": "accent", "pausiert": "warn", "fertig": "pos", "fehler": "neg", "gestoppt": "muted",
                "lädt": "paper"}.get(tt.state, "muted")
        self.state_pill.set(tt.state, tone)
        self._update_buttons()
        snap = tt.snapshot()
        if tt.state == "lädt" or snap is None:
            self.status.configure(text=tt.message or "Lade …")
            return
        a = snap.account
        cash0 = tt.cash
        if tt.state in ("fertig", "gestoppt"):
            s = tt.summary
            cagr = f", {s['cagr'] * 100:+.1f} % pro Jahr" if s.get("cagr") is not None else ""
            bench = f" · einfach halten: {fmt_money(s['benchmark'], a.currency)}" if s.get("benchmark") else ""
            self.status.configure(text=f"Ende: {fmt_money(s['end_value'], a.currency)} ({s['return'] * 100:+.1f} %"
                                       f"{cagr}) · größter Rückgang −{s['max_drawdown'] * 100:.0f} %{bench}")
            self.progress.configure(value=tt.progress() * 1000)
        elif tt.state == "fehler":
            self.status.configure(text=f"Fehler: {tt.message}")
        else:
            t = tt.sim_now.astimezone()
            self.status.configure(text=f"Zeitraffer läuft – {tt.start_day:%d.%m.%Y} bis {tt.end_day:%d.%m.%Y} · "
                                       f"Tag {(t.date() - tt.start_day).days + 1}")
        ret = float(a.equity) / cash0 - 1
        self.c_value.set(fmt_money(a.equity, a.currency), f"{fmt_pct(ret, True)} seit Start",
                         "pos" if ret > 0 else "neg" if ret < 0 else None)
        bench = float(tt.benchmark[-1][1]) if tt.benchmark else None
        if bench is not None:
            diff = float(a.equity) - bench
            self.c_bench.set(fmt_money(bench, a.currency), f"TRAID {'vorn' if diff >= 0 else 'hinten'}: "
                                                           f"{fmt_money(diff, a.currency, True)}")
        curve = [float(v) for _, v in snap.equity_curve] or [cash0]
        peak, dd = curve[0], 0.0
        for v in curve:
            peak = max(peak, v)
            dd = max(dd, 1 - v / peak if peak else 0)
        self.c_dd.set(f"−{dd * 100:.1f} %", "vom bisherigen Höchststand", "neg" if dd > 0.2 else None)
        fills = [e for e in list(tt.events) if e.category == "fill"]
        self.c_trades.set(str(len(fills)), f"Kosten {fmt_money(a.fees_paid + a.financing_paid, a.currency)}")
        series = [("TRAID", snap.equity_curve, "line1")]
        if tt.benchmark:
            series.append(("Einfach halten", list(tt.benchmark), "line2"))
        self.chart.plot(series)
        self.table.update_rows(holding_rows(snap), a.currency)
        self._render_feed(fills, pal)
        self._update_buttons()

    def _render_feed(self, fills, pal):
        last = fills[-12:]
        sig = (len(fills), id(pal))
        if sig == self._feed_sig:
            return
        self._feed_sig = sig
        for w in self.feed.winfo_children():
            w.destroy()
        if not last:
            tk.Label(self.feed, text="Noch keine – TRAID wartet auf ein Signal.", bg=pal["panel"], fg=pal["muted"],
                     anchor="w").pack(anchor="w")
            return
        for ev in reversed(last):
            buy = "Kauf" in ev.message
            row = tk.Frame(self.feed, bg=pal["panel"])
            row.pack(fill="x", pady=1)
            tk.Label(row, text="▲" if buy else "▼", bg=pal["pos_soft"] if buy else pal["neg_soft"],
                     fg=pal["pos"] if buy else pal["neg"], font=ui_font(9, True), width=2).pack(side="left")
            when = ev.ts.astimezone().strftime("%d.%m.%y")
            text = ev.message.replace("Ausgeführt: ", "").split(" – ")[0]
            tk.Label(row, text=f"{when}  {text}", bg=pal["panel"], fg=pal["fg"], anchor="w",
                     font=ui_font(9)).pack(side="left", padx=(6, 0))
