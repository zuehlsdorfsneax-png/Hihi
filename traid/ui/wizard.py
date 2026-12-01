"""Einrichtungsassistent: in 4 Schritten zum laufenden Autopiloten."""
from __future__ import annotations

import copy
import re
import tkinter as tk
from tkinter import messagebox, ttk

from ..config import PRESETS, PROFILE_TEXT
from ..fees import FEE_PROFILES
from .theme import ui_font

#: Gemessene Werte (echte Tageskurse, nach Kosten) – siehe README "Forschung"
PROFILE_FACTS = {
    0: "Gemessen 2000–2026 (S&P 500 / DAX): Einbruch max. ca. −30 bis −34 % statt −56 bis −73 % bei reinem Halten.",
    1: "Gemessen Welt-Portfolio 2014–2026: 10,2 % pro Jahr, Einbruch max. −19 % (reines Halten: 7,7 %, −19 %).",
    2: "Mehr Auswahl und Wechsel. In den Tests mal besser, mal deutlich schlechter als Halten – nur für Erfahrene.",
}

MODES = [
    ("paper", "Simulation (empfohlen)", "Virtuelles Geld, echte Börsenkurse. Kein Konto nötig, kein Risiko."),
    ("broker_paper", "Broker-Demokonto", "Demokonto bei Interactive Brokers oder Alpaca – echte Orderabwicklung "
                                         "ohne echtes Geld."),
    ("live", "Echtgeld", "Echte Aufträge über Interactive Brokers oder Alpaca. Erst nach Wochen in der Simulation!"),
]


def parse_amount(text: str) -> float:
    """'10.000' / '10.000,50' / '10000.5' -> float (deutsche Tausenderpunkte erkannt)."""
    t = text.strip().replace(" ", "").replace("€", "")
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(\.\d{3})+", t):
        t = t.replace(".", "")
    return float(t)


class SetupWizard(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.cfg = copy.deepcopy(app.controller.cfg)
        self.result = False
        self.title("TRAID einrichten")
        self.configure(bg=app.pal["bg"])
        self.transient(app)
        self.geometry("760x560")
        self.step = 0
        self.v_mode = tk.StringVar(value=self.cfg.mode if self.cfg.mode != "backtest" else "paper")
        self.v_broker = tk.StringVar(value=self.cfg.broker if self.cfg.broker != "simulator" else "ibkr")
        self.v_cash = tk.StringVar(value=f"{self.cfg.starting_cash:g}")
        self.v_fees = tk.StringVar(value=FEE_PROFILES[self.cfg.fee_profile].name)
        self.v_profile = tk.IntVar(value=self.cfg.autopilot.profile)
        self.v_preset = tk.StringVar(value=self.cfg.autopilot.preset)
        self.v_symbols = tk.StringVar(value=", ".join(self.cfg.symbols))
        self.v_auto = tk.BooleanVar(value=self.cfg.autopilot.auto_start)
        self.v_notify = tk.BooleanVar(value=self.cfg.autopilot.notify)

        self.header = ttk.Label(self, text="", style="Title.TLabel")
        self.header.pack(anchor="w", padx=20, pady=(16, 0))
        self.hint = ttk.Label(self, text="", style="MutedBg.TLabel")
        self.hint.pack(anchor="w", padx=20)
        self.body = ttk.Frame(self, style="Panel.TFrame", padding=18)
        self.body.pack(fill="both", expand=True, padx=20, pady=12)
        nav = ttk.Frame(self)
        nav.pack(fill="x", padx=20, pady=(0, 16))
        self.back = ttk.Button(nav, text="← Zurück", command=lambda: self.go(-1))
        self.back.pack(side="left")
        self.next = ttk.Button(nav, text="Weiter →", style="Accent.TButton", command=lambda: self.go(1))
        self.next.pack(side="right")
        ttk.Button(nav, text="Abbrechen", command=self.destroy).pack(side="right", padx=8)
        self.render()
        self.grab_set()

    # ------------------------------------------------------------------ Schritte
    def go(self, delta: int):
        if delta > 0 and self.step == 1:
            try:
                if parse_amount(self.v_cash.get()) <= 0:
                    raise ValueError
            except ValueError:
                messagebox.showwarning("Startkapital", "Bitte einen Betrag größer als 0 eingeben.", parent=self)
                return
        if delta > 0 and self.step == 4:
            self.finish()
            return
        self.step = max(0, min(4, self.step + delta))
        self.render()

    def _radio(self, var, value, title, text):
        frame = ttk.Frame(self.body, style="Inner.TFrame")
        frame.pack(fill="x", pady=5)
        ttk.Radiobutton(frame, text=title, value=value, variable=var).pack(anchor="w")
        ttk.Label(frame, text=text, style="Muted.TLabel", wraplength=640, justify="left").pack(anchor="w", padx=(24, 0))

    def render(self):
        for w in self.body.winfo_children():
            w.destroy()
        titles = ["1/5 · Womit soll TRAID handeln?", "2/5 · Wie viel Geld?", "3/5 · Wie viel Risiko?",
                  "4/5 · Was soll gehandelt werden?", "5/5 · Zusammenfassung"]
        self.header.configure(text=titles[self.step])
        self.back.state(["disabled"] if self.step == 0 else ["!disabled"])
        self.next.configure(text="Speichern und Autopilot starten" if self.step == 4 else "Weiter →")
        if self.step == 0:
            self.hint.configure(text="Tipp: Beginne immer mit der Simulation. Sie nutzt echte Kurse, aber kein echtes Geld.")
            for key, title, text in MODES:
                self._radio(self.v_mode, key, title, text)
            row = ttk.Frame(self.body, style="Inner.TFrame")
            row.pack(anchor="w", pady=(12, 0))
            ttk.Label(row, text="Broker (für Demokonto/Echtgeld):", style="Panel.TLabel").pack(side="left")
            ttk.Combobox(row, textvariable=self.v_broker, values=["ibkr", "alpaca"], state="readonly",
                         width=10).pack(side="left", padx=8)
            ttk.Label(self.body, style="Muted.TLabel", wraplength=640, justify="left", text=(
                "Interactive Brokers: Xetra und US-Börsen, TWS/IB Gateway muss laufen. Alpaca: nur US-Werte, "
                "API-Schlüssel unter Einstellungen > API-Schlüssel (Expertenansicht).")).pack(anchor="w", pady=(6, 0))
        elif self.step == 1:
            self.hint.configure(text="Mit kleinen Beträgen fressen Gebühren viel Rendite – siehe Fahrplan (1 € Gebühr bei 10 € = 10 %).")
            row = ttk.Frame(self.body, style="Inner.TFrame")
            row.pack(anchor="w")
            ttk.Label(row, text="Startkapital:", style="Panel.TLabel").pack(side="left")
            ttk.Entry(row, textvariable=self.v_cash, width=14, font=ui_font(13)).pack(side="left", padx=8)
            ttk.Label(row, text=self.cfg.currency, style="Panel.TLabel").pack(side="left")
            row2 = ttk.Frame(self.body, style="Inner.TFrame")
            row2.pack(anchor="w", pady=(16, 0))
            ttk.Label(row2, text="Gebühren wie bei:", style="Panel.TLabel").pack(side="left")
            ttk.Combobox(row2, textvariable=self.v_fees, state="readonly", width=48,
                         values=[p.name for p in FEE_PROFILES.values()]).pack(side="left", padx=8)
            ttk.Label(self.body, style="Muted.TLabel", wraplength=640, justify="left", text=(
                "Der Autopilot handelt selten (meist wenige Male pro Monat), damit Gebühren klein bleiben. "
                "Ab etwa 1.000 € fallen 1 € Gebühren pro Auftrag kaum noch ins Gewicht.")).pack(anchor="w", pady=(12, 0))
        elif self.step == 2:
            self.hint.configure(text="Keine Einstellung garantiert Gewinn. Die Zahlen sind gemessene Vergangenheitswerte.")
            for key, (title, text) in PROFILE_TEXT.items():
                self._radio(self.v_profile, key, title, f"{text}\n{PROFILE_FACTS[key]}")
        elif self.step == 3:
            self.hint.configure(text="Breite Streuung über Länder und Anlageklassen war in allen Tests am stabilsten.")
            for key, p in PRESETS.items():
                self._radio(self.v_preset, key, p["name"], p["text"] + (
                    f"  ({', '.join(p['symbols'])})" if p["symbols"] else ""))
            row = ttk.Frame(self.body, style="Inner.TFrame")
            row.pack(anchor="w", pady=(6, 0), padx=(24, 0))
            ttk.Label(row, text="Eigene Symbole:", style="Panel.TLabel").pack(side="left")
            ttk.Entry(row, textvariable=self.v_symbols, width=46).pack(side="left", padx=8)
        else:
            self.hint.configure(text="Du kannst alles später unter Einstellungen ändern.")
            preset = PRESETS[self.v_preset.get()]
            mode_title = dict((k, t) for k, t, _ in MODES)[self.v_mode.get()]
            lines = [
                f"Betriebsart:   {mode_title}" + ("" if self.v_mode.get() == "paper" else f" über {self.v_broker.get().upper()}"),
                f"Startkapital:  {self.v_cash.get()} {self.cfg.currency}",
                f"Risikoprofil:  {PROFILE_TEXT[self.v_profile.get()][0]}",
                f"Anlagekorb:    {preset['name']}",
                f"Gebühren:      {self.v_fees.get()}",
            ]
            ttk.Label(self.body, text="\n".join(lines), style="Panel.TLabel", justify="left",
                      font=("Consolas", 11)).pack(anchor="w")
            ttk.Checkbutton(self.body, text="Autopilot beim Öffnen von TRAID automatisch starten (nicht bei Echtgeld)",
                            variable=self.v_auto).pack(anchor="w", pady=(16, 0))
            ttk.Checkbutton(self.body, text="Hinweisfenster bei Käufen, Verkäufen und Warnungen anzeigen",
                            variable=self.v_notify).pack(anchor="w")
            ttk.Label(self.body, style="Muted.TLabel", wraplength=640, justify="left", text=(
                "So geht es weiter: TRAID lädt mehrere Jahre Kursgeschichte, bewertet alle Strategien nur mit "
                "vergangenen Daten und richtet das Depot aus. Danach prüft es täglich nach Börsenschluss und "
                "handelt zur nächsten Eröffnung. Du musst nichts weiter tun – der PC muss nur laufen.")).pack(
                anchor="w", pady=(14, 0))

    def finish(self):
        cfg = self.cfg
        cfg.mode = self.v_mode.get()
        cfg.broker = "simulator" if cfg.mode == "paper" else self.v_broker.get()
        cfg.data_provider = "yahoo"
        cfg.starting_cash = parse_amount(self.v_cash.get())
        cfg.fee_profile = next(k for k, p in FEE_PROFILES.items() if p.name == self.v_fees.get())
        cfg.autopilot.enabled = True
        cfg.autopilot.profile = int(self.v_profile.get())
        cfg.autopilot.preset = self.v_preset.get()
        cfg.autopilot.auto_start = bool(self.v_auto.get())
        cfg.autopilot.notify = bool(self.v_notify.get())
        if cfg.autopilot.preset == "eigene":
            cfg.symbols = [s.strip() for s in self.v_symbols.get().split(",") if s.strip()]
            if len(cfg.symbols) < 1:
                messagebox.showwarning("Symbole", "Bitte mindestens ein Symbol eingeben.", parent=self)
                return
        if cfg.mode == "live" and cfg.risk.max_order_value <= 0:
            cfg.risk.max_order_value = max(100.0, round(cfg.starting_cash * 0.6))
        errors = self.app.controller.save(cfg)
        if errors:
            messagebox.showerror("Einrichten", "Bitte korrigieren:\n\n- " + "\n- ".join(errors), parent=self)
            return
        self.result = True
        self.destroy()
