"""Ansicht 'Vergleich': deine Konten nebeneinander (jedes Konto läuft in seinem eigenen Fenster) – und optional die
Vergleichsdepots, die im selben Fenster mitlaufen (andere Risikostufen, gleiche Kurse)."""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

from .. import accounts as acc
from ..config import RISK_PRESETS
from ..money import fmt_money, fmt_pct
from ..report_period import max_drawdown
from .theme import L, M, S, XL, XS, px
from .views_main import View
from .widgets import EquityChart

#: Farbe folgt dem Depot, nicht der Platzierung
COLOR = {"main": "cmp1", "sicher": "cmp2", "ausgewogen": "cmp3", "wachstum": "cmp4", "riskant": "cmp5"}


def account_rows(current_id: str | None = None) -> list[tuple]:
    """Zeilen der Konten-Tabelle aus den gespeicherten Konto-Angaben (jedes offene Fenster aktualisiert sie)."""
    rows = []
    for a in acc.list_accounts():
        base = a.starting_cash or 0
        pct = (a.last_pnl / base) if (a.last_pnl is not None and base) else None
        name = a.name + (" (dieses Fenster)" if a.id == current_id else "")
        state = "geöffnet" if a.id == current_id or acc.is_open(a.id) else "geschlossen"
        rows.append((name, a.kind_label, a.risk or "–", fmt_money(base, a.currency) if base else "–",
                     fmt_money(a.last_value, a.currency) if a.last_value is not None else "–",
                     fmt_money(a.last_pnl, a.currency, True) if a.last_pnl is not None else "–",
                     fmt_pct(pct, True, 1) if pct is not None else "–", state))
    return rows


class NewCompareAccount(tk.Toplevel):
    """Vergleichskonto: Name, Risikostufe, Startkapital – wird angelegt und gleich in einem eigenen Fenster gestartet."""

    def __init__(self, parent, pal):
        super().__init__(parent)
        self.result = None
        self.title("Vergleichskonto anlegen")
        self.configure(bg=pal["panel"])
        self.transient(parent)
        self.resizable(False, False)
        frame = ttk.Frame(self, style="Inner.TFrame", padding=XL)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Vergleichskonto anlegen", style="H2.TLabel").pack(anchor="w")
        ttk.Label(frame, style="Muted.TLabel", wraplength=px(420), justify="left", text=(
            "Ein eigenes Simulations-Konto mit einer anderen Risikostufe. Es öffnet sich in einem neuen Fenster und "
            "läuft dort mit echten Kursen – so siehst du, welche Einstellung besser abschneidet.")).pack(
            anchor="w", pady=(XS, M))
        self.v_preset = tk.StringVar(value=RISK_PRESETS["maximal"]["name"])
        ttk.Label(frame, text="Risikostufe", style="Panel.TLabel").pack(anchor="w")
        ttk.Combobox(frame, textvariable=self.v_preset, values=[p["name"] for p in RISK_PRESETS.values()],
                     state="readonly", width=34).pack(anchor="w", pady=(XS, M))
        ttk.Label(frame, text="Startkapital (virtuell)", style="Panel.TLabel").pack(anchor="w")
        self.v_cash = tk.StringVar(value="10.000")
        ttk.Entry(frame, textvariable=self.v_cash, width=12, justify="right").pack(anchor="w", pady=(XS, M))
        btns = ttk.Frame(frame, style="Inner.TFrame")
        btns.pack(fill="x", pady=(M, 0))
        ttk.Button(btns, text="Abbrechen", command=self.destroy).pack(side="right")
        ttk.Button(btns, text="Anlegen und starten", style="Accent.TButton", command=self._ok).pack(side="right",
                                                                                                padx=S)
        self.grab_set()
        self.wait_window()

    def _ok(self):
        from .wizard import parse_amount
        key = next(k for k, p in RISK_PRESETS.items() if p["name"] == self.v_preset.get())
        try:
            cash = parse_amount(self.v_cash.get())
        except ValueError:
            messagebox.showwarning("Vergleichskonto", "Bitte das Startkapital als Zahl eingeben.", parent=self)
            return
        base = f"Vergleich {RISK_PRESETS[key]['name'].split(' (')[0]}"
        names = {a.name.casefold() for a in acc.list_accounts()}
        name, n = base, 2
        while name.casefold() in names:
            name, n = f"{base} {n}", n + 1
        try:
            from .login import _last_theme
            self.result = acc.create_account(name, "paper", cash, theme=_last_theme(), preset=key)
        except acc.AccountError as exc:
            messagebox.showwarning("Vergleichskonto", str(exc), parent=self)
            return
        self.destroy()


class CompareView(View):
    title = "Vergleich"

    def __init__(self, parent, app):
        super().__init__(parent, app)
        head = ttk.Frame(self)
        head.pack(fill="x", pady=(0, S))
        ttk.Label(head, text="Deine Konten im Vergleich", style="H2Bg.TLabel").pack(side="left")
        ttk.Button(head, text="Vergleichskonto anlegen …", style="Accent.TButton",
                   command=self._new_account).pack(side="right")
        ttk.Button(head, text="Konto in neuem Fenster öffnen …", command=app.open_other_account).pack(
            side="right", padx=(0, S))
        ttk.Label(self, style="MutedBg.TLabel", wraplength=1000, justify="left", text=(
            "Jedes Konto ist ein eigenes Depot und läuft in seinem eigenen Fenster. Werte aktualisieren sich etwa "
            "jede Minute, solange das Fenster eines Kontos offen ist. Aussagekräftig erst nach Wochen bis Monaten – "
            "kurzfristig entscheidet oft der Zufall.")).pack(anchor="w", pady=(0, S))
        cols = ("konto", "art", "risiko", "start", "wert", "ergebnis", "pct", "status")
        self.accounts = ttk.Treeview(self, columns=cols, show="headings", height=6)
        for col, text, width, anchor in (("konto", "Konto", 220, "w"), ("art", "Art", 150, "w"),
                                         ("risiko", "Risikostufe", 240, "w"), ("start", "Startkapital", 110, "e"),
                                         ("wert", "Wert", 120, "e"), ("ergebnis", "Ergebnis", 110, "e"),
                                         ("pct", "in %", 70, "e"), ("status", "Fenster", 90, "w")):
            self.accounts.heading(col, text=text, anchor=anchor)
            self.accounts.column(col, width=width, anchor=anchor, stretch=anchor == "w")
        self.accounts.pack(fill="x")

        # Vergleichsdepots im selben Fenster (Einstellungen → Mehr → Extras)
        ttk.Label(self, text="Vergleichsdepots in diesem Fenster", style="H2Bg.TLabel").pack(anchor="w",
                                                                                             pady=(L, XS))
        self.info = ttk.Label(self, style="MutedBg.TLabel", wraplength=1000, justify="left", text="")
        self.info.pack(anchor="w", pady=(0, 8))
        cols = ("depot", "value", "pnl", "pct", "dd", "trades", "strategy")
        self.table = ttk.Treeview(self, columns=cols, show="headings", height=4)
        for col, text, width, anchor in (("depot", "Depot", 220, "w"), ("value", "Depotwert", 120, "e"),
                                         ("pnl", "Ergebnis", 110, "e"), ("pct", "in %", 80, "e"),
                                         ("dd", "Größter Rückgang", 130, "e"), ("trades", "Käufe/Verkäufe", 110, "e"),
                                         ("strategy", "Autopilot wählt gerade", 260, "w")):
            self.table.heading(col, text=text, anchor=anchor)
            self.table.column(col, width=width, anchor=anchor, stretch=anchor == "w")
        self.table.pack(fill="x")
        panel = ttk.Frame(self, style="Panel.TFrame", padding=10)
        panel.pack(fill="both", expand=True, pady=(12, 0))
        ttk.Label(panel, text="Depotwert im Vergleich", style="H2.TLabel").pack(anchor="w")
        self.chart = EquityChart(panel, app.pal, height=2.6, empty_text="Vergleichsdepots unter Einstellungen → "
                                 "Mehr → Extras ankreuzen und den Autopiloten starten.")
        self.chart.pack(fill="both", expand=True)
        self._sig = None
        self._acc_sig = None
        self._acc_at = 0.0

    def _new_account(self):
        dlg = NewCompareAccount(self, self.app.pal)
        if dlg.result is not None:
            try:
                acc.launch_window(dlg.result.id)
            except Exception as exc:
                messagebox.showerror("Vergleichskonto", f"Fenster konnte nicht gestartet werden: {exc}")
            self._acc_at = 0.0

    def on_palette(self, pal):
        self.chart.set_palette(pal)

    def _refresh_accounts(self):
        import time
        if time.monotonic() - self._acc_at < 5:
            return
        self._acc_at = time.monotonic()
        current = getattr(getattr(self.app, "account", None), "id", None)
        rows = account_rows(current)
        if rows == self._acc_sig:
            return
        self._acc_sig = rows
        self.accounts.delete(*self.accounts.get_children())
        for row in rows:
            self.accounts.insert("", "end", values=row)

    def refresh(self, snap):
        self._refresh_accounts()
        ctl = self.app.controller
        rows = []
        if snap is not None:
            rows.append(("main", "Dieses Konto · " + snap.mode.label, snap))
        for key, csnap in ctl.compare_snapshots():
            rows.append((key, "Vergleich: " + RISK_PRESETS[key]["name"], csnap))
        if not ctl.cfg.extras.compare:
            self.info.configure(text="Keine eingerichtet. Unter Einstellungen → Mehr → Extras Risikostufen ankreuzen – "
                                     "sie laufen dann in diesem Fenster virtuell mit gleichem Startbetrag mit. "
                                     "Einfacher: oben ein Vergleichskonto anlegen.")
        else:
            self.info.configure(text="Gleicher Startbetrag, gleiche echte Kurse, gleiche Gebühren – nur die "
                                     "Risiko-Häkchen unterscheiden sich.")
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
