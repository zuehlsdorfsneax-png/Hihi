"""Stufe wechseln, ohne alles zu verkaufen (Version 4.1): Auswahl mit Vorschau auf den eigenen Bestand.

Früher: Autopilot stoppen – im Konto ging das nur über „Alles verkaufen“ –, dann den Assistenten öffnen. Jetzt: Stufe
anklicken, sehen was bleibt und was verkauft wird, „Wechseln“. TRAID lädt das Depot mit derselben Kasse neu und
handelt nur die Unterschiede (traid/levelswitch.py, traid/engine.py).
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from ..config import OFFERED_PRESETS, PRESET_FACTS_NOTE, PRESET_LIVE, RECOMMENDED_PRESET, RISK_PRESETS
from ..levelswitch import current_level, level_title
from ..models import Mode
from ..money import fmt_money
from .theme import S, XS, px, type_font

MARK = {"sell": "−", "keep": "=", "new": "+", "drop": "×", "manual": "·", "info": "i"}


def _money_short(value: float) -> str:
    return (f"{value / 1e6:.1f} Mio. €".replace(".", ",") if value >= 1e6
            else fmt_money(value, "EUR").replace(",00", ""))


class LevelSwitchDialog(tk.Toplevel):
    """Ergebnis: ``result`` = Schlüssel der gewählten Stufe (oder None bei Abbrechen)."""

    def __init__(self, app, preselect: str | None = None):
        super().__init__(app)
        self.app = app
        self.result: str | None = None
        pal = app.pal
        cfg = app.controller.cfg
        self.current = current_level(cfg)
        self.title("Stufe wechseln")
        self.configure(bg=pal["panel"])
        self.transient(app)
        self.resizable(False, False)
        frame = ttk.Frame(self, style="Inner.TFrame", padding=20)
        frame.pack(fill="both", expand=True)
        head = ttk.Frame(frame, style="Inner.TFrame")
        head.pack(fill="x")
        ttk.Label(head, text="Stufe wechseln", style="H2.TLabel").pack(side="left")
        mode = cfg.mode_enum
        if mode in (Mode.LIVE, Mode.BROKER_PAPER):
            ttk.Label(head, text="Echtes Geld" if mode is Mode.LIVE else "Demokonto",
                      style=f"Badge.{'live' if mode is Mode.LIVE else 'paper'}.TLabel").pack(side="right")
        now = f"Jetzt: {level_title(self.current)}. " if self.current else "Jetzt: eigene Auswahl. "
        ttk.Label(frame, text=now + "Dein Bestand bleibt – TRAID verkauft nur, was nicht zur neuen Stufe gehört, und "
                                    "handelt sonst nur die Unterschiede.", style="Muted.TLabel", wraplength=px(640),
                  justify="left").pack(anchor="w", pady=(XS, S))

        start = preselect if preselect in OFFERED_PRESETS else (self.current if self.current in OFFERED_PRESETS
                                                                else RECOMMENDED_PRESET)
        self.v_level = tk.StringVar(value=start)
        table = ttk.Frame(frame, style="Inner.TFrame")
        table.pack(fill="x")
        table.columnconfigure(1, weight=1)
        for col, text in ((2, "Start 2018"), (3, "Start 2022")):
            ttk.Label(table, text=text, style="Muted.TLabel", anchor="e").grid(row=0, column=col, sticky="e",
                                                                               padx=(16, 0))
        for row, key in enumerate(OFFERED_PRESETS, start=1):
            title, _, what = RISK_PRESETS[key]["name"].partition(" (")
            label = title + ("  – jetzt" if key == self.current else "")
            ttk.Radiobutton(table, text=label, value=key, variable=self.v_level, command=self._update).grid(
                row=row, column=0, sticky="w", pady=(6, 0))
            ttk.Label(table, text=what.rstrip(")"), style="Muted.TLabel").grid(row=row, column=1, sticky="w",
                                                                              padx=(12, 0), pady=(6, 0))
            for col, (value, dd) in zip((2, 3), PRESET_LIVE[key]):
                ttk.Label(table, text=f"{_money_short(value)}   −{dd} %", style="Panel.TLabel", anchor="e").grid(
                    row=row, column=col, sticky="e", padx=(16, 0), pady=(6, 0))
        ttk.Label(frame, style="Muted.TLabel", wraplength=px(640), justify="left", text=(
            "Was aus 10.000 € bis Ende November 2026 wurde und der größte Rückgang zwischendurch (Live-Simulation, "
            "Gebühren eingerechnet, vor Steuern). " + PRESET_FACTS_NOTE)).pack(anchor="w", pady=(S, 0))

        ttk.Separator(frame).pack(fill="x", pady=(12, 10))
        ttk.Label(frame, text="Was mit deinem Depot passiert", style="H2.TLabel").pack(anchor="w")
        self.preview = tk.Frame(frame, bg=pal["panel"])
        self.preview.pack(fill="x", pady=(S, 0))

        btns = ttk.Frame(frame, style="Inner.TFrame")
        btns.pack(fill="x", pady=(16, 0))
        ttk.Button(btns, text="Abbrechen", command=self.destroy).pack(side="right")
        self.ok = ttk.Button(btns, text="Wechseln", style="Accent.TButton", command=self._ok)
        self.ok.pack(side="right", padx=8)
        if mode is Mode.LIVE:
            ttk.Label(btns, text="Bei echtem Geld fragt TRAID danach noch nach PIN und ECHTGELD-Bestätigung.",
                      style="Muted.TLabel").pack(side="left")
        elif mode is Mode.BROKER_PAPER:
            ttk.Label(btns, text="Broker-Konto: geschützt mit deiner PIN (falls gesetzt).",
                      style="Muted.TLabel").pack(side="left")
        self.bind("<Escape>", lambda e: self.destroy())
        self._update()
        self.grab_set()
        self.wait_window()

    def _asset_name(self, symbol: str) -> str:
        from . import texts
        from .simple_overview import _plain_name
        snap = self.app.controller.snapshot()
        name = texts.short_name(snap, symbol, 30)
        return _plain_name(name) if name != symbol else texts.FRIENDLY.get(symbol, symbol)

    def _update(self):
        pal = self.app.pal
        for w in self.preview.winfo_children():
            w.destroy()
        key = self.v_level.get()
        try:
            plan = self.app.controller.level_plan(key, self._asset_name)
        except Exception as exc:                           # Vorschau darf den Wechsel nie blockieren
            plan = None
            tk.Label(self.preview, text=f"Vorschau nicht verfügbar: {exc}", bg=pal["panel"], fg=pal["muted"],
                     font=type_font("body"), anchor="w").pack(anchor="w")
        if plan is not None:
            colors = {"sell": pal["neg"], "keep": pal["fg"], "new": pal["accent"], "drop": pal["muted"],
                      "manual": pal["muted"], "info": pal["muted"]}
            for kind, text in plan.lines():
                row = tk.Frame(self.preview, bg=pal["panel"])
                row.pack(fill="x", pady=(0, XS))
                tk.Label(row, text=MARK[kind], width=2, bg=pal["panel"], fg=colors[kind], anchor="n",
                         font=type_font("body_strong")).pack(side="left", anchor="n")
                tk.Label(row, text=text, bg=pal["panel"], fg=pal["fg"] if kind != "info" else pal["muted"],
                         font=type_font("body"), justify="left", anchor="w", wraplength=px(600)).pack(
                    side="left", fill="x", expand=True)
        same = key == self.current
        self.ok.configure(text="Schon eingestellt" if same else f"Zu „{level_title(key)}“ wechseln")
        self.ok.state(["disabled"] if same else ["!disabled"])

    def _ok(self):
        key = self.v_level.get()
        if key == self.current or key not in OFFERED_PRESETS:
            return
        mode = self.app.controller.cfg.mode_enum
        if mode in (Mode.LIVE, Mode.BROKER_PAPER):
            from .pin_dialog import require_pin
            if not require_pin(self, self.app.pal, "Stufenwechsel bei einem Broker-Konto ist mit deiner PIN "
                                                   "geschützt."):
                return
        self.result = key
        self.destroy()
