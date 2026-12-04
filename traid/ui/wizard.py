"""Einrichtungsassistent: in 4 Schritten zum laufenden Autopiloten."""
from __future__ import annotations

import copy
import re
import tkinter as tk
from tkinter import messagebox, ttk

from ..config import (ASSET_CLASSES, FLAG_FACTS, MAXIMAL_TEXT, PRESET_FACTS, PROTECTION_OPTIONS, RISK_FLAGS,
                      OFFERED_PRESETS, PRESET_FACTS_NOTE, PRESET_LIVE, RECOMMENDED_PRESET, RISK_PRESETS,
                      RISK_SHARE_OPTIONS,
                      AutopilotConfig, matching_preset, risk_level)
from ..fees import FEE_PROFILES

STRATEGY_WORDS = {3: "Turbo (Supertrend je Wert)", 4: "Maximal (Supertrend, Hebel nach Stimmung)"}
from ..money import D, fmt_money
from .theme import px, ui_font
from .widgets import ScrollFrame

MODES = [
    ("paper", "Testbetrieb mit virtuellem Geld (empfohlen)",
     "Echte Börsenkurse live, aber nur gerechnetes Geld. Kein Konto, keine Einzahlung, kein Risiko."),
    ("broker_paper", "Broker-Demokonto", "Demokonto bei Interactive Brokers oder Alpaca – echte Orderabwicklung "
                                         "ohne echtes Geld."),
    ("live", "Echtes Geld", "Echte Aufträge über Interactive Brokers oder Alpaca. Erst nach Wochen im Testbetrieb! "
                            "TRAID nutzt dann höchstens den Budget-Deckel."),
]


def parse_amount(text: str) -> float:
    """'10.000' / '10.000,50' / '10000.5' / '0,10' -> float (deutsche Tausenderpunkte erkannt)."""
    t = text.strip().replace(" ", "").replace("€", "")
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"-?\d{1,3}(\.\d{3})+", t):
        t = t.replace(".", "")
    return float(t)


def stars_text(level: int, word: str) -> str:
    return f"Risikostufe {level} von 5 · {word}"


class SetupWizard(tk.Toplevel):
    STEPS = ["1/4 · Wie soll TRAID handeln?", "2/4 · Mit welchem Betrag?", "3/4 · Was darf TRAID kaufen? (Risiko)",
             "4/4 · Zusammenfassung"]

    def __init__(self, app, start_step: int = 0):
        super().__init__(app)
        self.app = app
        self.cfg = copy.deepcopy(app.controller.cfg)
        # Mit Konten gehört die Art (Simulation/Demokonto/Echtgeld) fest zum Konto – hier nicht mehr umstellbar
        self.account = getattr(app, "account", None)
        self.result = False
        self.title("TRAID einrichten")
        self.configure(bg=app.pal["bg"])
        self.transient(app)
        height = min(780, self.winfo_screenheight() - 80)
        width = min(px(860), self.winfo_screenwidth() - 40)     # mitwachsen bei Windows-Skalierung 125/150 %
        self.geometry(f"{width}x{height}")
        self.minsize(700, 480)
        self.step = max(0, min(3, int(start_step)))
        self._traces: list[tuple[tk.Variable, str]] = []
        ap = self.cfg.autopilot
        self.v_mode = tk.StringVar(value=self.cfg.mode if self.cfg.mode != "backtest" else "paper")
        self.v_broker = tk.StringVar(value=self.cfg.broker if self.cfg.broker != "simulator" else "ibkr")
        self.v_cash = tk.StringVar(value=f"{self.cfg.starting_cash:g}".replace(".", ","))
        self.v_cap = tk.StringVar(value=f"{self.cfg.trading.capital_limit or 50:g}".replace(".", ","))
        self.v_fees = tk.StringVar(value=FEE_PROFILES[self.cfg.fee_profile].name)
        self.v_assets = {k: tk.BooleanVar(value=k in ap.assets) for k in ASSET_CLASSES}
        self.v_flags = {k: tk.BooleanVar(value=bool(getattr(ap, k))) for k in RISK_FLAGS}
        self.v_protect = tk.DoubleVar(value=float(ap.protection))
        self.v_share = tk.DoubleVar(value=float(ap.risk_share or 1.0))
        self.v_turbo = tk.BooleanVar(value=int(ap.profile) == 3)
        self.v_max = tk.BooleanVar(value=int(ap.profile) == 4)
        self.v_mix = tk.DoubleVar(value=float(getattr(ap, "mix", 0.0) or 0.0))
        self.v_auto = tk.BooleanVar(value=ap.auto_start)
        self.v_notify = tk.BooleanVar(value=ap.notify)

        self.header = ttk.Label(self, text="", style="Title.TLabel")
        self.header.pack(anchor="w", padx=20, pady=(16, 0))
        self.hint = ttk.Label(self, text="", style="MutedBg.TLabel", wraplength=760, justify="left")
        self.hint.pack(anchor="w", padx=20)
        # Knöpfe zuerst unten verankern – sie bleiben auch auf kleinen Bildschirmen sichtbar
        nav = ttk.Frame(self)
        nav.pack(side="bottom", fill="x", padx=20, pady=(0, 16))
        self.scroll = ScrollFrame(self, app.pal)
        self.scroll.pack(fill="both", expand=True, padx=20, pady=12)
        self.body = ttk.Frame(self.scroll.inner, style="Panel.TFrame", padding=18)
        self.body.pack(fill="both", expand=True)
        self.back = ttk.Button(nav, text="← Zurück", command=lambda: self.go(-1))
        self.back.pack(side="left")
        self.next = ttk.Button(nav, text="Weiter →", style="Accent.TButton", command=lambda: self.go(1))
        self.next.pack(side="right")
        ttk.Button(nav, text="Abbrechen", command=self.destroy).pack(side="right", padx=8)
        self.render()
        self.grab_set()

    # ------------------------------------------------------------------ Hilfen
    def _ap(self) -> AutopilotConfig:
        ap = copy.deepcopy(self.cfg.autopilot)
        ap.assets = [k for k, v in self.v_assets.items() if v.get()]
        for k, v in self.v_flags.items():
            setattr(ap, k, bool(v.get()))
        ap.protection = float(self.v_protect.get())
        ap.risk_share = float(self.v_share.get())
        ap.mix = float(self.v_mix.get())
        if self.v_max.get():
            ap.profile = 4
            ap.allow_leverage = True                   # Maximal braucht Hebel
        elif self.v_turbo.get():
            ap.profile = 3
        elif int(ap.profile) in (3, 4):
            ap.profile = 1
        return ap

    def _fee_warning(self) -> str:
        try:
            budget = parse_amount(self.v_cash.get() if self.v_mode.get() == "paper" else self.v_cap.get())
        except ValueError:
            return ""
        profile = next((p for p in FEE_PROFILES.values() if p.name == self.v_fees.get()), None)
        if not profile or budget <= 0:
            return ""
        per_position = D(str(budget)) / 4
        fee = profile.fee(per_position)
        if per_position <= 0 or fee / per_position < D("0.02"):
            return ""
        return (f"Hinweis: Bei {fmt_money(D(str(budget)))} verteilt auf ca. 4 Werte kostet jede Order "
                f"{fmt_money(fee)} = {fee / per_position * 100:.0f} % des Einsatzes. Für einen Test mit "
                "Kleinstbeträgen „Gebührenfrei (Test)“ wählen – sonst fressen Gebühren alles auf.")

    def _radio(self, var, value, title, text):
        frame = ttk.Frame(self.body, style="Inner.TFrame")
        frame.pack(fill="x", pady=4)
        ttk.Radiobutton(frame, text=title, value=value, variable=var).pack(anchor="w")
        ttk.Label(frame, text=text, style="Muted.TLabel", wraplength=700, justify="left").pack(anchor="w", padx=(24, 0))

    # ------------------------------------------------------------------ Schritte
    def go(self, delta: int):
        if delta > 0 and self.step == 1:
            try:
                amount = parse_amount(self.v_cash.get() if self.v_mode.get() == "paper" else self.v_cap.get())
                if amount < 0.01:
                    raise ValueError
            except ValueError:
                messagebox.showwarning("Betrag", "Bitte einen Betrag ab 0,01 € eingeben.", parent=self)
                return
        if delta > 0 and self.step == 2 and not self._ap().assets:
            messagebox.showwarning("Risiko", "Bitte mindestens eine Anlageklasse ankreuzen.", parent=self)
            return
        if delta > 0 and self.step == 3:
            self.finish()
            return
        self.step = max(0, min(3, self.step + delta))
        self.render()

    def render(self):
        for var, tid in self._traces:          # Beobachter des alten Schritts lösen (Widgets werden gelöscht)
            try:
                var.trace_remove("write", tid)
            except tk.TclError:
                pass
        self._traces.clear()
        for w in self.body.winfo_children():
            w.destroy()
        self.header.configure(text=self.STEPS[self.step])
        self.back.state(["disabled"] if self.step == 0 else ["!disabled"])
        self.next.configure(text="Speichern und Autopilot starten" if self.step == 3 else "Weiter →")
        getattr(self, f"_step{self.step}")()
        self.scroll.canvas.yview_moveto(0)

    def _step0(self):
        self.hint.configure(text="Für deinen Echtzeittest: „Testbetrieb mit virtuellem Geld“. Die Kurse sind echt und "
                                 "live, das Geld wird nur gerechnet – du zahlst nichts ein.")
        if self.account is not None:
            self.hint.configure(text=f"Die Art gehört fest zum Konto „{self.account.name}“. Für eine andere Art lege "
                                     "in der Kontenauswahl ein eigenes Konto an – so bleiben Simulation und Echtgeld "
                                     "sauber getrennt.")
        for key, title, text in MODES:
            if self.account is None or key == self.v_mode.get():
                self._radio(self.v_mode, key, title, text)
        row = ttk.Frame(self.body, style="Inner.TFrame")
        row.pack(anchor="w", pady=(12, 0))
        ttk.Label(row, text="Broker (für Demokonto/echtes Geld):", style="Panel.TLabel").pack(side="left")
        ttk.Combobox(row, textvariable=self.v_broker, values=["kraken", "ibkr", "alpaca"], state="readonly",
                     width=10).pack(side="left", padx=8)
        ttk.Label(self.body, style="Muted.TLabel", wraplength=700, justify="left", text=(
            "Kraken: Krypto, ab ca. 10 € sinnvoll (Gebühr 0,40 %, Mindestauftrag ca. 3–4 € je Wert), kein Demokonto. "
            "Interactive Brokers: Xetra und US-Börsen, TWS/IB Gateway muss laufen, wegen Mindestgebühr erst ab "
            "einigen hundert Euro sinnvoll. Alpaca: nur US-Werte. Verbindung und Testauftrag prüfen: Einstellungen → "
            "„Echtes Geld / Broker verbinden“ (es wird nichts gekauft).")).pack(anchor="w", pady=(6, 0))

    def _step1(self):
        paper = self.v_mode.get() == "paper"
        self.hint.configure(text=("Beliebiger Testbetrag – auch 0,10 € funktioniert. TRAID kauft dann Bruchteile, "
                                  "z. B. 5 Cent eines ETFs. Du kannst später virtuell nachlegen oder abheben.")
                            if paper else
                            "Der Budget-Deckel begrenzt, wie viel TRAID von deinem Konto nutzen darf – egal wie viel "
                            "darauf liegt. Für den ersten Echtgeld-Test klein anfangen (z. B. 20–50 €).")
        row = ttk.Frame(self.body, style="Inner.TFrame")
        row.pack(anchor="w")
        ttk.Label(row, text="Testbetrag (virtuell):" if paper else "Budget-Deckel:", style="Panel.TLabel").pack(side="left")
        entry = ttk.Entry(row, textvariable=self.v_cash if paper else self.v_cap, width=14, font=ui_font(13))
        entry.pack(side="left", padx=8)
        ttk.Label(row, text="€", style="Panel.TLabel").pack(side="left")
        quick = ttk.Frame(self.body, style="Inner.TFrame")
        quick.pack(anchor="w", pady=(8, 0))
        for amount in ("0,10", "1", "10", "100", "1000", "10000"):
            ttk.Button(quick, text=f"{amount} €", width=8,
                       command=lambda a=amount: (self.v_cash if paper else self.v_cap).set(a)).pack(side="left", padx=(0, 6))
        row2 = ttk.Frame(self.body, style="Inner.TFrame")
        row2.pack(anchor="w", pady=(16, 0))
        ttk.Label(row2, text="Gebühren rechnen wie bei:", style="Panel.TLabel").pack(side="left")
        ttk.Combobox(row2, textvariable=self.v_fees, state="readonly", width=48,
                     values=[p.name for p in FEE_PROFILES.values()]).pack(side="left", padx=8)
        warn = ttk.Label(self.body, text="", style="Muted.TLabel", wraplength=700, justify="left",
                         foreground=self.app.pal["neg"])
        warn.pack(anchor="w", pady=(10, 0))
        fix = ttk.Button(self.body, text="Gebührenfrei (Test) verwenden",
                         command=lambda: self.v_fees.set(FEE_PROFILES["zero"].name))

        def update(*_):
            text = self._fee_warning()
            warn.configure(text=text)
            if text:
                fix.pack(anchor="w", pady=(4, 0))
            else:
                fix.pack_forget()
        for var in (self.v_cash, self.v_cap, self.v_fees):
            self._traces.append((var, var.trace_add("write", update)))
        update()

    def _step2(self):
        self.hint.configure(text="Wähle, wie stark dein Depot schwanken darf. Die Zahlen sind gemessen – "
                                 "keine Vorhersage, Gewinn ist nicht garantiert.")
        current = self._matching_preset()
        self.v_level = tk.StringVar(value=current if current in OFFERED_PRESETS else "")
        table = ttk.Frame(self.body, style="Inner.TFrame")
        table.pack(fill="x")
        table.columnconfigure(1, weight=1)
        for col, text in ((2, "Start 2018"), (3, "Start 2022")):
            ttk.Label(table, text=text, style="Muted.TLabel", anchor="e").grid(row=0, column=col, sticky="e",
                                                                               padx=(16, 0))
        for row, key in enumerate(OFFERED_PRESETS, start=1):   # von ruhig nach riskant
            title, _, what = RISK_PRESETS[key]["name"].partition(" (")
            ttk.Radiobutton(table, text=title + ("  – empfohlen" if key == RECOMMENDED_PRESET else ""),
                            value=key, variable=self.v_level, command=lambda k=key: self._apply_preset(k)).grid(
                row=row, column=0, sticky="w", pady=(6, 0))
            ttk.Label(table, text=what.rstrip(")"), style="Muted.TLabel").grid(row=row, column=1, sticky="w",
                                                                              padx=(12, 0), pady=(6, 0))
            for col, (value, dd) in zip((2, 3), PRESET_LIVE[key]):
                money = (f"{value / 1e6:.1f} Mio. €".replace(".", ",") if value >= 1e6
                         else fmt_money(value, "EUR").replace(",00", ""))
                ttk.Label(table, text=f"{money}   −{dd} %", style="Panel.TLabel", anchor="e").grid(
                    row=row, column=col, sticky="e", padx=(16, 0), pady=(6, 0))
        ttk.Label(self.body, style="Muted.TLabel", wraplength=px(700), justify="left", text=(
            "Was aus 10.000 € bis Ende November 2026 wurde, daneben der größte Rückgang zwischendurch. "
            "Live-Simulation über den echten Programmablauf, Gebühren eingerechnet, vor Steuern. Maximal-Regel = Trendfolge auf Nasdaq-100, Bitcoin und Ether: kauft im "
            "Aufwärtstrend, verkauft, wenn der Trend kippt. Sicher = Geldmarkt, Staatsanleihen, Gold. "
            + PRESET_FACTS_NOTE)).pack(anchor="w", pady=(10, 0))
        self.meter = ttk.Label(self.body, text="", style="H2.TLabel")
        self.meter.pack(anchor="w", pady=(12, 0))
        self.fact = ttk.Label(self.body, text="", style="Muted.TLabel", wraplength=700, justify="left")
        self.fact.pack(anchor="w")
        ttk.Separator(self.body).pack(fill="x", pady=(12, 8))
        self.custom = ttk.Frame(self.body, style="Inner.TFrame")
        self.custom_btn = ttk.Button(self.body, text="", command=self._toggle_custom)
        self.custom_btn.pack(anchor="w")
        self._custom_open = not self.v_level.get()          # eigene Auswahl: gleich aufgeklappt
        body, self.body = self.body, self.custom              # Häkchen-Liste in den Klappbereich bauen
        try:
            self._custom_controls()
        finally:
            self.body = body
        self._show_custom()
        self._update_meter()

    def _toggle_custom(self):
        self._custom_open = not self._custom_open
        self._show_custom()

    def _show_custom(self):
        if self._custom_open:
            self.custom.pack(fill="x", pady=(8, 0))
            self.custom_btn.configure(text="Selbst zusammenstellen ▾")
        else:
            self.custom.pack_forget()
            self.custom_btn.configure(text="Selbst zusammenstellen ▸")

    def _custom_controls(self):
        ttk.Label(self.body, style="Muted.TLabel", wraplength=px(700), justify="left", text=(
            "Für Fortgeschrittene: Hake an, was TRAID kaufen darf. Gemessen sind nur die fünf Stufen oben.")).pack(
            anchor="w", pady=(0, 6))
        grid = ttk.Frame(self.body, style="Inner.TFrame")
        grid.pack(fill="x", pady=(12, 0))
        visible = [(k, a) for k, a in ASSET_CLASSES.items() if k != "eigene" or self.cfg.custom_assets]
        for i, (key, ac) in enumerate(visible):
            ttk.Checkbutton(grid, text=f"{ac['name']}  ({ac['level']})", variable=self.v_assets[key],
                            command=self._update_meter).grid(row=i, column=0, sticky="w", pady=1)
            ttk.Label(grid, text=ac["text"], style="Muted.TLabel", wraplength=px(330)).grid(row=i, column=1, sticky="w", padx=12)
        ttk.Separator(self.body).pack(fill="x", pady=8)
        for key, (label, text) in RISK_FLAGS.items():
            ttk.Checkbutton(self.body, text=label, variable=self.v_flags[key], command=self._update_meter).pack(anchor="w")
            ttk.Label(self.body, text=f"{text} {FLAG_FACTS[key]}", style="Muted.TLabel", wraplength=700,
                      justify="left").pack(anchor="w", padx=(24, 0))
        ttk.Checkbutton(self.body, text="Maximal: Hebel 2× nur in Gier-Phasen (Internet-Stimmung)", variable=self.v_max,
                        command=lambda: self._choice(self.v_max, self.v_turbo)).pack(anchor="w")
        ttk.Label(self.body, text=f"{MAXIMAL_TEXT} {PRESET_FACTS['maximal']}", style="Muted.TLabel", wraplength=700,
                  justify="left").pack(anchor="w", padx=(24, 0))
        ttk.Separator(self.body).pack(fill="x", pady=8)
        prow = ttk.Frame(self.body, style="Inner.TFrame")
        prow.pack(anchor="w")
        ttk.Label(prow, text="Gewinnsicherung:", style="Panel.TLabel").pack(side="left", padx=(0, 8))
        for value, (label, _) in PROTECTION_OPTIONS.items():
            ttk.Radiobutton(prow, text=label, value=value, variable=self.v_protect,
                            command=self._update_meter).pack(side="left", padx=(0, 10))
        self.protect_fact = ttk.Label(self.body, text="", style="Muted.TLabel", wraplength=700, justify="left")
        self.protect_fact.pack(anchor="w", padx=(24, 0))
        srow = ttk.Frame(self.body, style="Inner.TFrame")
        srow.pack(anchor="w", pady=(8, 0))
        ttk.Label(srow, text="Anteil im Risiko:", style="Panel.TLabel").pack(side="left", padx=(0, 8))
        for value, (label, _) in RISK_SHARE_OPTIONS.items():
            ttk.Radiobutton(srow, text=label, value=value, variable=self.v_share,
                            command=self._update_meter).pack(side="left", padx=(0, 10))
        self.share_fact = ttk.Label(self.body, text="", style="Muted.TLabel", wraplength=700, justify="left")
        self.share_fact.pack(anchor="w", padx=(24, 0))

    def render_cleanup(self):
        for var, tid in self._traces:
            try:
                var.trace_remove("write", tid)
            except tk.TclError:
                pass
        self._traces.clear()

    def _apply_preset(self, key: str):
        preset = RISK_PRESETS[key]
        for k, v in self.v_assets.items():
            v.set(k in preset["assets"])
        for k, v in self.v_flags.items():
            v.set(bool(preset[k]))
        self.v_turbo.set(preset.get("profile") == 3)
        self.v_max.set(preset.get("profile") == 4)
        self.v_mix.set(float(preset.get("mix", 0.0)))
        if "protection" in preset:
            self.v_protect.set(preset["protection"])
        self.v_share.set(float(preset.get("risk_share", 1.0)))
        self._update_meter()

    def _matching_preset(self) -> str | None:
        return matching_preset(self._ap())

    def _choice(self, var, other):
        """Turbo und Maximal schließen sich aus."""
        if var.get():
            other.set(False)
        self._update_meter()

    def _update_meter(self):
        ap = self._ap()
        level, word = risk_level(ap)
        self.meter.configure(text=f"Gesamtrisiko: {stars_text(level, word)}")
        key = self._matching_preset()
        if hasattr(self, "v_level"):
            self.v_level.set(key if key in OFFERED_PRESETS else "")
        self.fact.configure(text="" if key in OFFERED_PRESETS else (
            f"{PRESET_FACTS[key]}" if key else "Eigene Auswahl – gemessen sind nur die fünf Stufen oben."))
        protect = PROTECTION_OPTIONS.get(round(float(self.v_protect.get()), 2), ("", ""))
        self.protect_fact.configure(text=protect[1] + " Bei Verlusten schichtet TRAID schrittweise in Cash um und "
                                    "steigt bei Erholung wieder ein. Kurslücken können die Grenze überschreiten.")
        share = RISK_SHARE_OPTIONS.get(round(float(self.v_share.get()), 2))
        if hasattr(self, "share_fact"):
            self.share_fact.configure(text=share[1] if share else "")

    def _step3(self):
        self.hint.configure(text="Alles lässt sich später unter Einstellungen ändern.")
        ap = self._ap()
        mode_title = dict((k, t) for k, t, _ in MODES)[self.v_mode.get()]
        paper = self.v_mode.get() == "paper"
        level, word = risk_level(ap)
        lines = [
            f"Betriebsart:   {mode_title}" + ("" if paper else f" über {self.v_broker.get().upper()}"),
            (f"Testbetrag:    {self.v_cash.get()} € (virtuell)" if paper else f"Budget-Deckel: {self.v_cap.get()} €"),
            f"Gebühren:      {self.v_fees.get()}",
            f"Erlaubt:       {', '.join(ASSET_CLASSES[a]['name'] for a in ap.assets)}",
            f"Zusätzlich:    {', '.join(RISK_FLAGS[k][0] for k in RISK_FLAGS if getattr(ap, k)) or '–'}",
            f"Gewinnsicherung: {PROTECTION_OPTIONS.get(round(ap.protection, 2), ('Aus', ''))[0]}",
            f"Anteil im Risiko: {RISK_SHARE_OPTIONS.get(round(ap.risk_share, 2), (f'{ap.risk_share * 100:.0f} %', ''))[0]}",
            f"Strategie:     {STRATEGY_WORDS.get(int(ap.profile), 'Autopilot wählt selbst')}",
            f"Gesamtrisiko:  {stars_text(level, word)}",
        ]
        ttk.Label(self.body, text="\n".join(lines), style="Panel.TLabel", justify="left", font=ui_font(11),
                  wraplength=740).pack(anchor="w")
        ttk.Checkbutton(self.body, text="Beim Öffnen von TRAID automatisch weitermachen (nicht bei echtem Geld)",
                        variable=self.v_auto).pack(anchor="w", pady=(16, 0))
        ttk.Checkbutton(self.body, text="Hinweisfenster bei Käufen, Verkäufen und Warnungen anzeigen",
                        variable=self.v_notify).pack(anchor="w")
        ttk.Label(self.body, style="Muted.TLabel", wraplength=740, justify="left", text=(
            "So geht es weiter: TRAID lädt mehrere Jahre Kursgeschichte, bewertet alle Strategien nur mit vergangenen "
            "Daten und richtet das Depot aus. Danach prüft es täglich nach Börsenschluss, handelt zur nächsten "
            "Eröffnung und schreibt jeden Tag einen Bericht (Menü „Berichte“): was passiert ist, was schieflief und "
            "was es daraus lernt. Du musst nichts weiter tun – der PC muss nur laufen.")).pack(anchor="w", pady=(14, 0))

    def finish(self):
        self.render_cleanup()
        cfg = self.cfg
        cfg.mode = self.v_mode.get()
        cfg.broker = "simulator" if cfg.mode == "paper" else self.v_broker.get()
        cfg.data_provider = "yahoo"
        if cfg.broker == "kraken":
            if cfg.mode != "live":
                messagebox.showerror("Einrichten", "Kraken hat kein Demokonto – bitte „Testbetrieb“ zum Üben oder "
                                                   "„Echtes Geld“ wählen.", parent=self)
                return
            cfg.market, cfg.currency, cfg.data_provider = "24/7", "EUR", "kraken"
            cfg.fee_profile = "kraken"
        if cfg.mode == "paper":
            cfg.starting_cash = parse_amount(self.v_cash.get())
        else:
            cfg.trading.capital_limit = parse_amount(self.v_cap.get())
            cfg.risk.max_order_value = max(1.0, round(cfg.trading.capital_limit, 2))
        if cfg.broker != "kraken":
            cfg.fee_profile = next(k for k, p in FEE_PROFILES.items() if p.name == self.v_fees.get())
        ap = self._ap()
        ap.enabled = True
        ap.auto_start = bool(self.v_auto.get())
        ap.notify = bool(self.v_notify.get())
        cfg.autopilot = ap
        errors = self.app.controller.save(cfg)
        if errors:
            messagebox.showerror("Einrichten", "Bitte korrigieren:\n\n- " + "\n- ".join(errors), parent=self)
            return
        self.result = True
        self.destroy()
