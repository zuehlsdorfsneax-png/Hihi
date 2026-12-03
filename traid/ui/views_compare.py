"""Ansicht 'Vergleich': Hauptdepot und Vergleichsdepots (andere Risikostufen) nebeneinander."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from ..config import RISK_PRESETS
from ..money import fmt_money, fmt_pct
from ..report_period import max_drawdown
from .views_main import View
from .widgets import EquityChart

#: Farbe folgt dem Depot, nicht der Platzierung
COLOR = {"main": "cmp1", "sicher": "cmp2", "ausgewogen": "cmp3", "wachstum": "cmp4", "riskant": "cmp5"}


class CompareView(View):
    title = "Vergleich"

    def __init__(self, parent, app):
        super().__init__(parent, app)
        self.info = ttk.Label(self, style="MutedBg.TLabel", wraplength=1000, justify="left", text="")
        self.info.pack(anchor="w", pady=(0, 8))
        cols = ("depot", "value", "pnl", "pct", "dd", "trades", "strategy")
        self.table = ttk.Treeview(self, columns=cols, show="headings", height=6)
        for col, text, width, anchor in (("depot", "Depot", 220, "w"), ("value", "Depotwert", 120, "e"),
                                         ("pnl", "Ergebnis", 110, "e"), ("pct", "in %", 80, "e"),
                                         ("dd", "Größter Rückgang", 130, "e"), ("trades", "Käufe/Verkäufe", 110, "e"),
                                         ("strategy", "Autopilot wählt gerade", 260, "w")):
            self.table.heading(col, text=text, anchor=anchor)
            self.table.column(col, width=width, anchor=anchor)
        self.table.pack(fill="x")
        panel = ttk.Frame(self, style="Panel.TFrame", padding=10)
        panel.pack(fill="both", expand=True, pady=(12, 0))
        ttk.Label(panel, text="Depotwert im Vergleich", style="H2.TLabel").pack(anchor="w")
        self.chart = EquityChart(panel, app.pal, height=3.0, empty_text="Vergleichsdepots unter Einstellungen → Extras "
                                 "ankreuzen und den Autopiloten starten.")
        self.chart.pack(fill="both", expand=True)
        self._sig = None

    def on_palette(self, pal):
        self.chart.set_palette(pal)

    def refresh(self, snap):
        ctl = self.app.controller
        rows = []
        if snap is not None:
            rows.append(("main", "Dein Depot · " + snap.mode.label, snap))
        for key, csnap in ctl.compare_snapshots():
            rows.append((key, "Vergleich: " + RISK_PRESETS[key]["name"], csnap))
        if not ctl.cfg.extras.compare:
            self.info.configure(text="Noch keine Vergleichsdepots eingerichtet. Unter Einstellungen → Extras "
                                     "Risikostufen ankreuzen – sie laufen beim nächsten Start virtuell mit echten Kursen "
                                     "und gleichem Startbetrag mit.")
        else:
            self.info.configure(text="Gleicher Startbetrag, gleiche echte Kurse, gleiche Gebühren – nur die "
                                     "Risiko-Häkchen unterscheiden sich. Aussagekräftig erst nach Wochen bis Monaten; "
                                     "kurzfristig entscheidet oft der Zufall.")
        sig = tuple((k, s.account.equity if s else None, len(s.recent_fills) if s else 0) for k, _, s in rows)
        if sig == self._sig:
            return
        self._sig = sig
        self.table.delete(*self.table.get_children())
        series = []
        for key, name, s in rows:
            if s is None:
                self.table.insert("", "end", values=(name, "startet …", "", "", "", "", ""))
                continue
            a = s.account
            dd = max_drawdown([v for _, v in s.equity_curve]) if s.equity_curve else 0
            self.table.insert("", "end", values=(
                name, fmt_money(a.equity, a.currency), fmt_money(a.net_pnl, a.currency, True),
                fmt_pct(a.net_pnl_pct, True), fmt_pct(dd), str(len(s.recent_fills)),
                s.strategy_label or s.strategy_key or "–"))
            series.append((name, s.equity_curve, COLOR.get(key, "cmp1")))
        self.chart.plot(series)
