"""Ansichten: Strategien & Backtest, Einstellungen."""
from __future__ import annotations

import copy
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from ..config import (ASSET_CLASSES, FLAG_FACTS, INTERVALS, MAXIMAL_TEXT, PRESET_FACTS, PRESETS, PROFILE_TEXT,
                      PROTECTION_OPTIONS,
                      OFFERED_PRESETS, RISK_FLAGS, RISK_PRESETS, RISK_SHARE_OPTIONS, SELF_CHECK_OPTIONS, STYLES,
                      AppConfig, AutopilotConfig,
                      risk_level)
from ..credentials import HAVE_KEYRING, alpaca_keys, mask, set_secret
from ..engine import EngineState
from ..fees import FEE_PROFILES
from ..models import Mode
from ..notify import EMAIL_PASSWORD
from ..money import fmt_money, fmt_pct
from ..strategies import available
from .views_main import View
from .pin_dialog import PinManager, require_pin
from .widgets import EquityChart, Form, ScrollFrame, Table, ToolTip

MODE_LABELS = {
    "paper": "Simulation mit Live-Kursen (kein Konto nötig)",
    "broker_paper": "Broker-Papierkonto (Alpaca/IBKR Demo)",
    "live": "ECHTGELD (Alpaca/IBKR)",
}
BROKER_LABELS = {"simulator": "Lokaler Simulator", "alpaca": "Alpaca (US-Aktien)", "ibkr": "Interactive Brokers",
                 "kraken": "Kraken (Krypto, nur echtes Geld)"}
DATA_LABELS = {"yahoo": "Yahoo Finance (kostenlos, inoffiziell)", "alpaca": "Alpaca Market Data (Schlüssel)",
               "ibkr": "Interactive Brokers (Echtzeit, Marktdaten-Abo)", "kraken": "Kraken (Krypto, Echtzeit)",
               "synthetic": "Synthetische Demo-Kurse (offline)", "csv": "CSV-Datei"}


CHURCH = {0.0: "keine", 0.08: "8 % (Bayern, Baden-Württ.)", 0.09: "9 % (andere Länder)"}
DENSITY_LABELS = {"auto": "Automatisch", "kompakt": "Kompakt", "normal": "Normal"}
NOTIFY_LABELS = {"": "Aus", "ntfy": "ntfy (App, ohne Konto)", "telegram": "Telegram-Bot", "email": "E-Mail"}


def _inv(d: dict, label: str) -> str:
    return next(k for k, v in d.items() if v == label)


class ParamEditor(ttk.Frame):
    """Dynamische Felder für die Parameter der gewählten Strategie."""

    def __init__(self, parent):
        super().__init__(parent, style="Inner.TFrame")
        self.vars: dict[str, tk.StringVar] = {}
        self.cls = None

    def load(self, key: str, params: dict) -> None:
        for w in self.winfo_children():
            w.destroy()
        self.vars.clear()
        self.cls = available().get(key)
        if self.cls is None:
            return
        ttk.Label(self, text=self.cls.description, style="Muted.TLabel", wraplength=360,
                  justify="left").grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 6))
        for i, p in enumerate((p for p in self.cls.params_spec if not p.research), start=1):
            var = tk.StringVar(value=str(params.get(p.name, p.default)))
            self.vars[p.name] = var
            ttk.Label(self, text=p.label, style="Panel.TLabel").grid(row=i, column=0, sticky="w", padx=(0, 10), pady=2)
            ttk.Entry(self, textvariable=var, width=12).grid(row=i, column=1, sticky="w", pady=2)

    def values(self) -> dict:
        out = {}
        for p in self.cls.params_spec if self.cls else ():
            if p.name not in self.vars:                 # nur-Forschung-Parameter: Standard (aus)
                continue
            text = self.vars[p.name].get().strip().replace(",", ".")
            out[p.name] = type(p.default)(float(text)) if isinstance(p.default, int) else float(text)
        return out


# ====================================================================== Strategien & Backtest
class StrategyView(View):
    title = "Strategien & Backtest"

    def __init__(self, parent, app):
        super().__init__(parent, app)
        left = ttk.Frame(self, style="Panel.TFrame", padding=14)
        left.pack(side="left", fill="y")
        right = ttk.Frame(self)
        right.pack(side="left", fill="both", expand=True, padx=(12, 0))

        ttk.Label(left, text="Backtest einrichten", style="H2.TLabel").grid(row=0, column=0, sticky="w")
        box = ttk.Frame(left, style="Inner.TFrame")
        box.grid(row=1, column=0, sticky="nsew", pady=(8, 0))
        form = Form(box)
        strategies = available()
        self.strat_var = tk.StringVar()
        self.strat_box = ttk.Combobox(box, textvariable=self.strat_var, state="readonly", width=30,
                                      values=[cls.title for cls in strategies.values()])
        self.strat_box.bind("<<ComboboxSelected>>", lambda e: self._load_params())
        form.add("Strategie", self.strat_box)
        self.params = ParamEditor(box)
        form.full(self.params)
        self.source = tk.StringVar()
        form.add("Kursquelle", ttk.Combobox(box, textvariable=self.source, state="readonly", width=30,
                                            values=[DATA_LABELS[k] for k in ("synthetic", "yahoo", "csv", "alpaca")]))
        csv_row = ttk.Frame(box, style="Inner.TFrame")
        self.csv_path = tk.StringVar()
        ttk.Entry(csv_row, textvariable=self.csv_path, width=24).pack(side="left", fill="x", expand=True)
        ttk.Button(csv_row, text="…", width=3, command=self._pick_csv).pack(side="left", padx=(4, 0))
        form.add("CSV-Datei", csv_row)
        self.symbols = tk.StringVar()
        form.add("Symbole", ttk.Entry(box, textvariable=self.symbols, width=30))
        self.interval = tk.StringVar()
        form.add("Intervall", ttk.Combobox(box, textvariable=self.interval, values=INTERVALS, state="readonly", width=8))
        self.days = tk.StringVar()
        form.add("Zeitraum (Tage)", ttk.Entry(box, textvariable=self.days, width=10))
        self.cash = tk.StringVar()
        form.add("Startkapital", ttk.Entry(box, textvariable=self.cash, width=12))
        self.fees = tk.StringVar()
        form.add("Gebühren", ttk.Combobox(box, textvariable=self.fees, state="readonly", width=30,
                                          values=[p.name for p in FEE_PROFILES.values()]))
        self.style_var = tk.StringVar()
        form.add("Handelsstil", ttk.Combobox(box, textvariable=self.style_var, state="readonly", width=30,
                                             values=list(STYLES.values())))
        self.short = tk.BooleanVar()
        form.add("Short", ttk.Checkbutton(box, text="Leerverkäufe erlauben", variable=self.short))
        self.leverage = tk.StringVar()
        form.add("Hebel", ttk.Entry(box, textvariable=self.leverage, width=8))
        self.compare = tk.BooleanVar(value=True)
        form.add("Vergleich", ttk.Checkbutton(box, text="Kaufen & Halten + Bargeld mitrechnen", variable=self.compare))
        btns = ttk.Frame(box, style="Inner.TFrame")
        self.run_btn = ttk.Button(btns, text="Backtest starten", style="Accent.TButton", command=self._run)
        self.run_btn.pack(side="left")
        ttk.Button(btns, text="Abbrechen", command=self.app.controller.cancel_backtest).pack(side="left", padx=6)
        form.full(btns, pady=(12, 4))
        self.progress = ttk.Progressbar(box, mode="determinate", maximum=100)
        form.full(self.progress)
        self.status = ttk.Label(box, text="", style="Muted.TLabel", wraplength=420)
        form.full(self.status)
        ttk.Button(box, text="Als Live-Strategie übernehmen", command=self._adopt).grid(
            row=form.row, column=0, columnspan=3, sticky="w", pady=(6, 0))

        res = ttk.Frame(right, style="Panel.TFrame", padding=10)
        res.pack(fill="x")
        ttk.Label(res, text="Ergebnisse (nach Kosten)", style="H2.TLabel").pack(anchor="w")
        self.table = Table(res, [("name", "Strategie", 150, "w"), ("end", "Endwert", 90, "e"),
                                 ("ret", "Rendite", 66, "e"), ("dd", "Rückgang", 76, "e"),
                                 ("sharpe", "Sharpe", 58, "e"), ("trades", "Trades", 56, "e"),
                                 ("win", "Treffer", 60, "e"), ("fees", "Kosten", 72, "e")], height=4, name="backtest")
        self.table.pack(fill="x", pady=(6, 0))
        # Hinweis zuerst unten festmachen, damit er bei kleinen Fenstern nicht abgeschnitten wird
        self.note = ttk.Label(right, style="MutedBg.TLabel", wraplength=560, justify="left", text=(
            "Ein Backtest zeigt, wie eine Regel in der Vergangenheit nach Kosten abgeschnitten hätte – "
            "keine Garantie für die Zukunft. Signale entstehen nach Balkenschluss, Ausführung frühestens zum "
            "nächsten Eröffnungskurs (keine Zukunftsdaten)."))
        self.note.pack(side="bottom", anchor="w", pady=(8, 0))
        chart_panel = ttk.Frame(right, style="Panel.TFrame", padding=10)
        chart_panel.pack(fill="both", expand=True, pady=(12, 0))
        self.chart = EquityChart(chart_panel, app.pal, height=3.2,
                                 empty_text="Noch kein Backtest – links einstellen und „Backtest starten“ drücken")
        self.chart.pack(fill="both", expand=True)
        self._results = []
        self.load_from_config()

    def load_from_config(self):
        cfg = self.app.controller.cfg
        strategies = available()
        cls = strategies.get(cfg.strategy.name) or next(iter(strategies.values()))
        self.strat_var.set(cls.title)
        self.params.load(cls.key, cfg.strategy.params if cls.key == cfg.strategy.name else {})
        self.source.set(DATA_LABELS.get(cfg.backtest.source, DATA_LABELS["synthetic"]))
        self.csv_path.set(cfg.backtest.csv_path)
        self.symbols.set(", ".join(cfg.symbols))
        self.interval.set(cfg.interval)
        self.days.set(str(cfg.backtest.days))
        self.cash.set(f"{cfg.starting_cash:g}")
        self.fees.set(FEE_PROFILES[cfg.fee_profile].name)
        self.style_var.set(STYLES[cfg.trading.style])
        self.short.set(cfg.trading.allow_short)
        self.leverage.set(f"{cfg.trading.leverage:g}")

    def on_palette(self, pal):
        self.chart.set_palette(pal)
        self.table.apply_palette(pal)

    def _strategy_key(self) -> str:
        return next(k for k, c in available().items() if c.title == self.strat_var.get())

    def _load_params(self):
        self.params.load(self._strategy_key(), {})

    def _pick_csv(self):
        path = filedialog.askopenfilename(filetypes=[("CSV", "*.csv"), ("Alle", "*.*")])
        if path:
            self.csv_path.set(path)
            self.source.set(DATA_LABELS["csv"])

    def _build_cfg(self) -> AppConfig:
        cfg = copy.deepcopy(self.app.controller.cfg)
        cfg.strategy.name = self._strategy_key()
        cfg.strategy.params = self.params.values()
        cfg.backtest.source = _inv(DATA_LABELS, self.source.get())
        cfg.backtest.csv_path = self.csv_path.get().strip()
        cfg.symbols = [s.strip() for s in self.symbols.get().split(",") if s.strip()]
        cfg.interval = self.interval.get()
        cfg.backtest.days = int(self.days.get())
        cfg.starting_cash = float(self.cash.get().replace(",", "."))
        cfg.fee_profile = next(k for k, p in FEE_PROFILES.items() if p.name == self.fees.get())
        cfg.trading.style = _inv(STYLES, self.style_var.get())
        cfg.trading.allow_short = self.short.get()
        lev = float(self.leverage.get().replace(",", "."))
        cfg.trading.leverage = lev
        cfg.risk.max_leverage = max(cfg.risk.max_leverage, lev)
        cfg.risk.max_position_pct = max(cfg.risk.max_position_pct, lev)
        return cfg

    def _run(self):
        try:
            cfg = self._build_cfg()
        except (ValueError, StopIteration) as exc:
            messagebox.showerror("Backtest", f"Ungültige Eingabe: {exc}")
            return
        runs = [(cfg.strategy.name, cfg.strategy.params)]
        if self.compare.get():
            for extra in ("buy_hold", "cash"):
                if extra != cfg.strategy.name:
                    runs.append((extra, {}))
        self.progress["value"] = 0
        self.status.configure(text="Starte …")
        self.run_btn.state(["disabled"])

        def progress(p, label):
            self.after(0, lambda: (self.progress.configure(value=p * 100),
                                   self.status.configure(text=f"{label}: {p * 100:.0f} %")))

        def done(results, warnings, error):
            self.after(0, lambda: self._show(results, warnings, error))
        err = self.app.controller.run_backtest(cfg, runs, progress, done)
        if err:
            self.run_btn.state(["!disabled"])
            messagebox.showerror("Backtest", err)

    def _show(self, results, warnings, error):
        self.run_btn.state(["!disabled"])
        self._results = results
        if error:
            self.status.configure(text=f"Fehler: {error}")
            messagebox.showerror("Backtest", error)
        else:
            text = "Fertig."
            if warnings:
                text += " Hinweise: " + "; ".join(warnings[:4])
            self.status.configure(text=text)
        cfg = self.app.controller.cfg
        rows, tags = [], []
        for r in results:
            m = r.metrics
            rows.append((r.strategy, fmt_money(m["end_value"], cfg.currency), fmt_pct(m["total_return"], True),
                         fmt_pct(m["max_drawdown"]), f"{m.get('sharpe', 0):.2f}", m.get("trades", 0),
                         fmt_pct(m["win_rate"]) if "win_rate" in m else "–",
                         fmt_money(m["fees"] + m["financing"], cfg.currency)))
            tags.append("pos" if m["total_return"] > 0 else ("neg" if m["total_return"] < 0 else "info"))
        self.table.set_rows(rows, tags)
        colors = ["line1", "line2", "muted", "warn"]
        self.chart.plot([(r.strategy[:40], r.equity_curve, colors[i % 4]) for i, r in enumerate(results)],
                        "Kapitalentwicklung")

    def _adopt(self):
        try:
            new = self._build_cfg()
        except (ValueError, StopIteration) as exc:
            messagebox.showerror("Übernehmen", str(exc))
            return
        cfg = copy.deepcopy(self.app.controller.cfg)
        cfg.strategy = new.strategy
        cfg.symbols, cfg.interval = new.symbols, new.interval
        cfg.trading.style, cfg.trading.allow_short = new.trading.style, new.trading.allow_short
        cfg.trading.leverage = new.trading.leverage
        cfg.risk.max_leverage, cfg.risk.max_position_pct = new.risk.max_leverage, new.risk.max_position_pct
        cfg.fee_profile = new.fee_profile
        errors = self.app.controller.save(cfg)
        if errors:
            messagebox.showerror("Übernehmen", "\n".join(errors))
        else:
            self.app.settings_view.load_from_config()
            messagebox.showinfo("Übernehmen", "Strategie und Parameter für den nächsten Lauf gespeichert.")


# ====================================================================== Einstellungen
class SettingsView(View):
    title = "Einstellungen"

    def __init__(self, parent, app):
        super().__init__(parent, app)
        self.scroll = ScrollFrame(self, app.pal)
        self.scroll.pack(fill="both", expand=True)
        body = self.scroll.inner
        self.v: dict[str, tk.Variable] = {}

        # Reiter statt einer langen Seite: Konto · Autopilot & Risiko · Benachrichtigungen · (Echtgeld) · Mehr ·
        # (Experte). Echtgeld nur bei Echtgeld-/Demokonten, Experte nur in der Expertenansicht.
        self.sections: list[tuple[ttk.LabelFrame, str]] = []
        self.current_tab = "konto"
        self._tab_keys: tuple = ()
        self.tab_bar = ttk.Frame(self)
        self.tab_bar.pack(fill="x", pady=(0, 8), before=self.scroll)
        self.tabs = None

        def section(title, tab):
            frame = ttk.LabelFrame(body, text=title, padding=12)
            frame.pack(fill="x", pady=(0, 12), padx=(0, 8))
            self.sections.append((frame, tab))
            return Form(frame), frame

        def entry(form, frame, key, label, hint="", width=14):
            var = tk.StringVar()
            self.v[key] = var
            form.add(label, ttk.Entry(frame, textvariable=var, width=width), hint)

        def combo(form, frame, key, label, values, hint="", width=40):
            var = tk.StringVar()
            self.v[key] = var
            box = ttk.Combobox(frame, textvariable=var, values=values, state="readonly", width=width)
            form.add(label, box, hint)
            return box

        def check(form, frame, key, label, text, hint=""):
            var = tk.BooleanVar()
            self.v[key] = var
            form.add(label, ttk.Checkbutton(frame, text=text, variable=var), hint)

        f, fr = section("Autopilot (reiner Auto-Modus)", "autopilot")
        check(f, fr, "ap_enabled", "Autopilot", "TRAID wählt Werte, Strategie und Zeitpunkt selbst",
              "Aus = Strategie und Symbole unten selbst festlegen (Expertenansicht)")
        quick = ttk.Frame(fr, style="Inner.TFrame")
        for i, key in enumerate(OFFERED_PRESETS):            # von ruhig nach riskant (Version 3.5)
            ttk.Button(quick, text=RISK_PRESETS[key]["name"], command=lambda k=key: self._risk_preset(k)).grid(
                row=i // 2, column=i % 2, sticky="we", padx=(0, 6), pady=(0, 4))   # 2 Spalten: nichts abgeschnitten
        f.add("Schnellwahl Risiko", quick).grid_configure(columnspan=2)   # darf die Hinweis-Spalte mitnutzen
        assets = ttk.Frame(fr, style="Inner.TFrame")
        for i, (key, ac) in enumerate(ASSET_CLASSES.items()):
            var = tk.BooleanVar()
            self.v[f"asset_{key}"] = var
            ttk.Checkbutton(assets, text=f"{ac['name']} ({ac['level']})", variable=var,
                            command=self._update_risk).grid(row=i // 2, column=i % 2, sticky="w", padx=(0, 24), pady=1)
        f.add("Darf kaufen", assets).grid_configure(columnspan=2)   # darf die Hinweis-Spalte mitnutzen
        flags = ttk.Frame(fr, style="Inner.TFrame")
        for key, (label, text) in RISK_FLAGS.items():
            var = tk.BooleanVar()
            self.v[f"flag_{key}"] = var
            cb = ttk.Checkbutton(flags, text=label, variable=var, command=self._update_risk)
            cb.pack(anchor="w")
            ToolTip(cb, f"{text}\n{FLAG_FACTS[key]}", lambda: self.app.pal)
        self.v["ap_turbo"] = tk.BooleanVar()       # nur noch für bestehende Turbo-Depots (Version 3.5 nicht mehr angeboten)
        self.v["ap_max"] = tk.BooleanVar()
        self.v["ap_mix"] = tk.DoubleVar()          # Bausteine-Stufen: Anteil der Maximal-Regel (Ruhig/Clever/Mutig)
        cb = ttk.Checkbutton(flags, text="Maximal: Hebel 2× nur in Gier-Phasen (Internet-Stimmung)",
                             variable=self.v["ap_max"], command=lambda: self._strategy_choice("ap_max"))
        cb.pack(anchor="w")
        ToolTip(cb, MAXIMAL_TEXT + "\n" + PRESET_FACTS["maximal"], lambda: self.app.pal)
        f.add("Zusätzlich erlauben", flags)
        self.risk_label = ttk.Label(fr, text="", style="H2.TLabel")
        f.add("Gesamtrisiko", self.risk_label)
        combo(f, fr, "ap_protect", "Gewinnsicherung", [label for label, _ in PROTECTION_OPTIONS.values()],
              "Begrenzt Verluste vom Jahreshoch; kostet etwas Rendite", width=40)
        share_box = combo(f, fr, "ap_share", "Anteil im Risiko", [label for label, _ in RISK_SHARE_OPTIONS.values()],
                          "Nur dieser Teil folgt der Strategie, der Rest bleibt Bargeld (so arbeitet „Clever“)",
                          width=40)
        share_box.bind("<<ComboboxSelected>>", lambda e: self._update_risk())
        sc_box = combo(f, fr, "ap_selfcheck", "Selbstkontrolle", [label for label, _ in SELF_CHECK_OPTIONS.values()],
                       "Schutz für unbekannte Lagen: liegt das Depot über 5 % unter seinem 200-Tage-Durchschnitt, "
                       "nur halbe Positionsgröße", width=40)
        ToolTip(sc_box, "\n\n".join(f"{label}: {text}" for label, text in SELF_CHECK_OPTIONS.values()),
                lambda: self.app.pal)
        check(f, fr, "ap_auto", "Automatisch starten", "beim Öffnen von TRAID losgehen (nicht bei Echtgeld)")
        check(f, fr, "ap_notify", "Hinweise", "Hinweisfenster bei Käufen, Verkäufen und Warnungen")
        btn_row = ttk.Frame(fr, style="Inner.TFrame")
        ttk.Button(btn_row, text="Einrichtungsassistent öffnen …", command=self.app.open_wizard).pack(side="left")
        ttk.Button(btn_row, text="Echtes Geld / Broker verbinden …", command=self.app.open_connect).pack(side="left", padx=8)
        ttk.Button(btn_row, text="Wert suchen …", command=self._open_search).pack(side="left")
        btn_row.grid(row=f.row, column=1, sticky="w", pady=(6, 0))
        f.row += 1

        f, fr = section("Konto", "konto")
        self.account_note = ttk.Label(fr, style="Muted.TLabel", wraplength=760, justify="left", text="")
        f.full(self.account_note, pady=(0, 6))
        self.mode_box = combo(f, fr, "mode", "Art", list(MODE_LABELS.values()),
                              "Simulation handelt virtuell mit echten Kursen. Echtgeld nur nach Bestätigung beim Start.")
        self.v["cash"] = tk.StringVar()
        self.cash_entry = ttk.Entry(fr, textvariable=self.v["cash"], width=14)
        row = f.row
        f.add("Startkapital (Simulation)", self.cash_entry)
        self.cash_hint = ttk.Label(fr, text="", style="Muted.TLabel", wraplength=260)
        self.cash_hint.grid(row=row, column=2, sticky="w", padx=(10, 0))
        combo(f, fr, "theme", "Darstellung", ["Hell", "Dunkel"], width=10)
        combo(f, fr, "density", "Dichte", list(DENSITY_LABELS.values()), "Kompakt: kleinere Zeilen und Abstände – "
              "gut für Laptops; Automatisch wählt nach Fenstergröße", width=24)

        f, fr = section("Markt und Daten", "experte")
        f.full(ttk.Label(fr, style="Muted.TLabel", wraplength=760, justify="left", text=(
            "Bei aktivem Autopilot legt TRAID Symbole, Markt, Intervall (Tageskurse) und Strategie selbst fest – "
            "die Felder Symbole/Markt/Intervall gelten dann nur für den Experten-Betrieb ohne Autopilot.")), pady=(0, 6))
        combo(f, fr, "data", "Kursquelle (live)", [DATA_LABELS[k] for k in ("yahoo", "ibkr", "kraken", "alpaca",
                                                                            "synthetic")],
              "IBKR: Xetra in Echtzeit statt ~15 Min. verzögert (TWS/Gateway + Marktdaten-Abo nötig)")
        combo(f, fr, "market", "Markt / Handelszeiten", ["XETRA", "NYSE", "24/7"], width=12)
        entry(f, fr, "symbols", "Symbole", "z. B. SAP.DE, BMW.DE (Yahoo) oder AAPL, MSFT (USA)", width=40)
        combo(f, fr, "interval", "Kursintervall", INTERVALS, "Daytrading: 1m–15m", width=8)
        combo(f, fr, "currency", "Währung", ["EUR", "USD"], width=8)
        combo(f, fr, "fees", "Gebührenprofil", [p.name for p in FEE_PROFILES.values()],
              "Welche Gebühren die Simulation rechnet (z. B. wie bei deinem Broker)")

        f, fr = section("Strategie", "experte")
        strat_box = combo(f, fr, "strategy", "Strategie", [c.title for c in available().values()])
        self.param_editor = ParamEditor(fr)
        f.full(self.param_editor)
        strat_box.bind("<<ComboboxSelected>>", lambda e: self.param_editor.load(
            next(k for k, c in available().items() if c.title == self.v["strategy"].get()), {}))

        f, fr = section("Handel", "experte")
        combo(f, fr, "style", "Handelsstil", list(STYLES.values()))
        entry(f, fr, "leverage", "Hebel (gewünscht)", "1 = ohne Kredit; max. siehe Risiko")
        check(f, fr, "short", "Leerverkauf", "Short-Positionen erlauben", "Broker muss Short freigeben (Kraken: Margin)")
        check(f, fr, "fractional", "Bruchstücke", "Bruchteile von Aktien erlauben")
        entry(f, fr, "poll", "Abfrageintervall (s)", "Wie oft neue Kurse geholt werden")
        entry(f, fr, "flatten", "Glattstellen vor Schluss (min)", "nur Daytrading")
        entry(f, fr, "noentry", "Keine neuen Positionen (min)", "nur Daytrading")
        entry(f, fr, "rebalance", "Umschicht-Schwelle", "0,1 = erst ab 10 % Abweichung")
        check(f, fr, "stoploss", "Stop-Loss", "automatischen Stop-Loss je Position verwenden")
        entry(f, fr, "stoploss_pct", "Stop-Loss %", "0,05 = 5 %")
        entry(f, fr, "takeprofit", "Take-Profit %", "0 = aus")

        f, fr = section("Risiko (Schutzgrenzen)", "experte")
        entry(f, fr, "max_lev", "Max. Hebel", "1–10; EU-Privatkunden meist max. 2 (Aktienmarge) bzw. 5 (CFD)")
        entry(f, fr, "max_pos", "Max. Position", "1,0 = 100 % des Depotwerts je Wert")
        entry(f, fr, "max_order", "Max. Orderwert", "0 = keine Grenze (Echtgeld: Pflicht)")
        entry(f, fr, "daily", "Tagesverlust-Stopp", "0,05 = 5 %")
        entry(f, fr, "dd", "Drawdown-Stopp", "0,25 = 25 %")
        entry(f, fr, "orders_day", "Orders pro Tag")
        entry(f, fr, "data_age", "Max. Kursalter (s)")
        check(f, fr, "pdt", "PDT-Schutz", "US Pattern-Day-Trader-Regel beachten (< 25.000 USD)")
        f2, fr2 = section("Simulation: Ausführung und Finanzierung", "experte")
        entry(f2, fr2, "spread", "Halber Spread (bps)", "3 = 0,03 %")
        entry(f2, fr2, "slip", "Slippage (bps)")
        entry(f2, fr2, "margin_rate", "Sollzins p. a.", "für Hebel (negatives Cash)")
        entry(f2, fr2, "borrow_rate", "Leihgebühr p. a.", "für Short-Positionen")
        entry(f2, fr2, "maint", "Mindestmarge", "0,25 = Margin Call unter 25 % Eigenkapital")
        entry(f2, fr2, "cash_rate", "Guthabenzins p. a.", "Zinsen auf Cash im Testbetrieb, z. B. 0,02 = 2 % (0 = aus)")

        f, fr = section("Echtgeld – so funktioniert es", "echtgeld")
        self.live_status = ttk.Frame(fr, style="Inner.TFrame")
        f.full(self.live_status)
        f.full(ttk.Label(fr, style="Panel.TLabel", wraplength=760, justify="left", text=(
            "Mit echtem Geld kauft und verkauft TRAID über die offizielle Schnittstelle deines Brokers. Aus Deutschland "
            "legal nutzbar:\n"
            "• Interactive Brokers (IBKR Ireland): Aktien und ETFs an der Xetra, Tradegate, den US-Börsen und u. a. in "
            "Tokio und Hongkong – je Börse ein Handelsrecht im IBKR-Konto nötig. US-ETFs (z. B. SPY) sind für "
            "Privatanleger in der EU nicht erlaubt (PRIIPs-Regel), stattdessen europäische ETFs (UCITS). TWS oder "
            "IB Gateway muss laufen. Wegen der Mindestgebühr erst ab einigen hundert Euro sinnvoll.\n"
            "• Kraken: Krypto rund um die Uhr, ab ca. 10 €. API-Schlüssel NIE mit Auszahlrecht anlegen.\n"
            "• Alpaca: nur US-Werte; ob Privatkonten aus Deutschland möglich sind, ist nicht bestätigt.")), pady=(6, 0))
        f.full(ttk.Label(fr, style="Muted.TLabel", wraplength=760, justify="left", text=(
            "Sicherheit: Start nur nach Tippen von „ECHTGELD“, TRAID setzt höchstens den Budget-Deckel ein, kein "
            "Auftrag über dem Höchstbetrag, Not-Aus jederzeit. Checkliste: 1) einige Wochen ein Simulations-Konto mit "
            "denselben Einstellungen, 2) Demokonto beim Broker, 3) Schlüssel ohne Auszahlrecht, 4) kleiner "
            "Budget-Deckel, 5) PIN festlegen, 6) Probehandel mit Mindestmenge.")), pady=(6, 0))
        live_btns = ttk.Frame(fr, style="Inner.TFrame")
        ttk.Button(live_btns, text="Broker verbinden, Budget-Deckel und Test …", style="Accent.TButton",
                   command=self.app.open_connect).pack(side="left")
        ttk.Button(live_btns, text="PIN festlegen / ändern …", command=self._manage_pin).pack(side="left", padx=8)
        f.full(live_btns, pady=(10, 0))

        f, fr = section("Broker-Verbindung", "echtgeld")
        combo(f, fr, "broker", "Broker", list(BROKER_LABELS.values()), "Simulation nutzt immer den lokalen Simulator")
        combo(f, fr, "alpaca_feed", "Alpaca-Datenfeed", ["iex", "sip"], "iex ist kostenlos", width=8)
        entry(f, fr, "ib_host", "IBKR Host")
        entry(f, fr, "ib_port", "IBKR Port", "TWS: Paper 7497 / Live 7496 · Gateway: 4002 / 4001")
        entry(f, fr, "ib_client", "IBKR Client-ID")
        entry(f, fr, "ib_primary", "IBKR Börse", "IBIS = Xetra, NASDAQ, NYSE …")
        entry(f, fr, "ib_ccy", "IBKR Währung")

        f, fr = section("API-Schlüssel (werden nicht in Dateien gespeichert)", "echtgeld")
        self.key_info = ttk.Label(fr, text="", style="Muted.TLabel", justify="left")
        f.full(self.key_info)
        for key, label in [("ALPACA_PAPER_KEY_ID", "Alpaca Paper Key-ID"), ("ALPACA_PAPER_SECRET", "Alpaca Paper Secret"),
                           ("ALPACA_LIVE_KEY_ID", "Alpaca LIVE Key-ID"), ("ALPACA_LIVE_SECRET", "Alpaca LIVE Secret"),
                           ("KRAKEN_KEY", "Kraken API-Key"), ("KRAKEN_SECRET", "Kraken Private Key")]:
            var = tk.StringVar()
            self.v[key] = var
            f.add(label, ttk.Entry(fr, textvariable=var, width=40, show="•"))
        ttk.Button(fr, text="Schlüssel speichern", command=self._save_keys).grid(row=f.row, column=1, sticky="w")
        f.row += 1

        f, fr = section("Sicherheit", "konto")
        pin_row = ttk.Frame(fr, style="Inner.TFrame")
        self.pin_label = ttk.Label(pin_row, text="", style="Panel.TLabel")
        self.pin_label.pack(side="left")
        ttk.Button(pin_row, text="PIN festlegen / ändern …", command=self._manage_pin).pack(side="left", padx=10)
        f.add("PIN", pin_row, "Schützt das Anmelden in dieses Konto, den Echtgeld-Start, Broker-Einstellungen und "
                              "das Aufheben von Sperren")

        f, fr = section("Sparplan und Steuern", "mehr")
        entry(f, fr, "sp_amount", "Sparplan (€ pro Monat)", "0 = aus. Testbetrieb: virtuelle Einzahlung; Broker: TRAID "
                                                           "darf um die Rate mehr einsetzen (überweisen musst du selbst)",
              width=10)
        entry(f, fr, "sp_day", "Am Tag im Monat", "1–28", width=6)
        check(f, fr, "tax_on", "Steuer-Schätzung", "Gewinn nach Abgeltungsteuer in Übersicht und Berichten anzeigen")
        entry(f, fr, "tax_allow", "Sparerpauschbetrag (€)", "1.000 € allein, 2.000 € verheiratet – abzüglich dessen, "
                                                           "was bei anderen Banken schon genutzt wird", width=10)
        combo(f, fr, "tax_church", "Kirchensteuer", list(CHURCH.values()), width=22)
        check(f, fr, "tax_partial", "Teilfreistellung", "30 % der Erträge aus Aktien-ETFs steuerfrei (gesetzlich)")
        entry(f, fr, "tax_personal", "Persönlicher Steuersatz (%)", "für Krypto/Gold-Gewinne unter 1 Jahr Haltedauer "
                                                                   "(Grenzsteuersatz inkl. Soli, meist 25–45 %); "
                                                                   "Freigrenze 1.000 € im Jahr", width=6)
        check(f, fr, "tax_hold", "Haltefrist abwarten", "Krypto/Gold mit Gewinn erst nach 1 Jahr verkaufen (dann "
                                                        "steuerfrei), außer der Kurs fällt unter den Einstand")

        f, fr = section("Nachrichten-Radar (Internet)", "mehr")
        check(f, fr, "nw_on", "Radar", "Schlagzeilen alle 15 Minuten nach Schlagwörtern durchsuchen (Google News, "
                                       "Cointelegraph, CoinDesk) – Warnung und Hinweise im Verlauf und aufs Handy")
        check(f, fr, "nw_block", "Kaufsperre bei Alarm", "Bei Alarm-Häufung zu einem Wert diesen nicht nachkaufen "
                                                         "(Verkaufen bleibt erlaubt)")
        entry(f, fr, "nw_threshold", "Alarm ab Meldungen", "so viele Alarm-Meldungen in 6 Stunden", width=6)
        entry(f, fr, "nw_hours", "Sperre (Stunden)", "", width=6)
        entry(f, fr, "nw_alarm", "Alarm-Wörter", "durch Komma getrennt", width=60)
        entry(f, fr, "nw_hype", "Hype-Wörter", "durch Komma getrennt – nur Hinweis, kein Kauf", width=60)

        f, fr = section("Benachrichtigungen aufs Handy", "benachrichtigung")
        f.full(ttk.Label(fr, style="Muted.TLabel", wraplength=760, justify="left", text=(
            "Alle drei Wege sind kostenlos und brauchen keine eigene TRAID-App. ntfy: kostenlose App „ntfy“ "
            "(iPhone und Android) installieren, das unten stehende Thema abonnieren – fertig, ohne Konto. Das Thema "
            "ist wie ein Passwort (wer es kennt, liest mit), deshalb ein zufälliger Name. Telegram: bei @BotFather "
            "einen Bot anlegen, Token hier speichern, dem Bot „/start“ schreiben, „Chat suchen“. E-Mail: Postfach-"
            "Zugang unten eintragen. SMS bietet TRAID nicht an – SMS-Dienste kosten je Nachricht Geld.")),
            pady=(0, 6))
        channel_box = combo(f, fr, "nt_channel", "Kanal", list(NOTIFY_LABELS.values()), width=30)
        channel_box.bind("<<ComboboxSelected>>", lambda e: self._show_channel_fields())
        self._nt_fields: dict[str, list] = {}                     # Kanal -> Widgets seiner Zeilen

        def rows_for(channel, first_row):
            self._nt_fields.setdefault(channel, []).extend(
                w for row in range(first_row, f.row) for w in fr.grid_slaves(row=row))
        check(f, fr, "nt_paused", "Stummschalten", "Vorübergehend keine Nachrichten senden",
              "Geht auch über die Handy-Webseite")
        first = f.row
        entry(f, fr, "nt_server", "ntfy-Server", "Standard: https://ntfy.sh", width=32)
        topic_row = ttk.Frame(fr, style="Inner.TFrame")
        self.v["nt_topic"] = tk.StringVar()
        ttk.Entry(topic_row, textvariable=self.v["nt_topic"], width=24).pack(side="left")
        ttk.Button(topic_row, text="Zufälliger Name", command=self._random_topic).pack(side="left", padx=8)
        f.add("ntfy-Thema", topic_row)
        rows_for("ntfy", first)
        first = f.row
        tg_row = ttk.Frame(fr, style="Inner.TFrame")
        self.v["TELEGRAM_BOT_TOKEN"] = tk.StringVar()
        ttk.Entry(tg_row, textvariable=self.v["TELEGRAM_BOT_TOKEN"], width=32, show="•").pack(side="left")
        ttk.Button(tg_row, text="Token speichern", command=self._save_tg_token).pack(side="left", padx=8)
        self.tg_info = ttk.Label(tg_row, text="", style="Muted.TLabel")
        self.tg_info.pack(side="left")
        f.add("Telegram-Bot-Token", tg_row)
        chat_row = ttk.Frame(fr, style="Inner.TFrame")
        self.v["nt_chat"] = tk.StringVar()
        ttk.Entry(chat_row, textvariable=self.v["nt_chat"], width=16).pack(side="left")
        ttk.Button(chat_row, text="Chat suchen", command=self._find_chat).pack(side="left", padx=8)
        f.add("Telegram-Chat-ID", chat_row)
        rows_for("telegram", first)
        first = f.row
        entry(f, fr, "em_server", "E-Mail: Postausgangsserver", "z. B. smtp.gmail.com, mail.gmx.net, "
                                                                 "smtp.web.de", width=32)
        entry(f, fr, "em_port", "E-Mail: Port", "587 (STARTTLS) oder 465 (SSL)", width=6)
        entry(f, fr, "em_user", "E-Mail: Benutzername", "meist die eigene Adresse", width=32)
        entry(f, fr, "em_to", "E-Mail: senden an", "leer = an dich selbst", width=32)
        pw_row = ttk.Frame(fr, style="Inner.TFrame")
        self.v[EMAIL_PASSWORD] = tk.StringVar()
        ttk.Entry(pw_row, textvariable=self.v[EMAIL_PASSWORD], width=24, show="•").pack(side="left")
        ttk.Button(pw_row, text="Passwort speichern", command=self._save_email_password).pack(side="left", padx=8)
        self.em_info = ttk.Label(pw_row, text="", style="Muted.TLabel")
        self.em_info.pack(side="left")
        f.add("E-Mail: Passwort", pw_row, "Bei Gmail ein App-Passwort nötig; wird sicher im Windows-"
                                           "Tresor gespeichert, nie in den Einstellungen")
        rows_for("email", first)
        what = ttk.Frame(fr, style="Inner.TFrame")
        for key, label in (("nt_trades", "Käufe/Verkäufe"), ("nt_problems", "Probleme und Warnungen"),
                           ("nt_daily", "Berichte")):
            self.v[key] = tk.BooleanVar()
            ttk.Checkbutton(what, text=label, variable=self.v[key]).pack(side="left", padx=(0, 14))
        f.add("Senden bei", what)
        test_row = ttk.Frame(fr, style="Inner.TFrame")
        ttk.Button(test_row, text="Testnachricht senden", command=self._test_notify).pack(side="left")
        self.nt_msg = ttk.Label(test_row, text="", style="Muted.TLabel")
        self.nt_msg.pack(side="left", padx=8)
        f.add("", test_row)

        f, fr = section("Handy-Webseite", "benachrichtigung")
        f.full(ttk.Label(fr, style="Muted.TLabel", wraplength=760, justify="left", text=(
            "Eine kleine Seite für dein Handy: Depotwert, plus/minus, was du hast, letzte Käufe – dazu Autopilot "
            "anhalten und Benachrichtigungen an/aus. Funktioniert, solange TRAID auf dem PC läuft. Handy im selben "
            "WLAN, Adresse unten im Handy-Browser öffnen; auf dem iPhone „Teilen → Zum Home-Bildschirm“, dann wirkt "
            "sie wie eine App. Von unterwegs: Tailscale (kostenlos) auf PC und Handy installieren und die "
            "Tailscale-Adresse des PCs statt der WLAN-Adresse verwenden. Echtgeld kann über die Seite nie gestartet "
            "werden.")), pady=(0, 6))
        check(f, fr, "web_on", "Handy-Webseite", "Einschalten", "Windows fragt evtl. einmal nach der Firewall – "
                                                                 "„Private Netzwerke“ erlauben")
        entry(f, fr, "web_port", "Port", "0 = automatisch (8765, beim zweiten Konto 8766 …)", width=6)
        code_row = ttk.Frame(fr, style="Inner.TFrame")
        self.v["web_token"] = tk.StringVar()
        ttk.Entry(code_row, textvariable=self.v["web_token"], width=18, state="readonly").pack(side="left")
        ttk.Button(code_row, text="Neuen Code erzeugen", command=self._new_web_token).pack(side="left", padx=8)
        f.add("Zugangscode", code_row, "Steht in der Adresse – wer sie kennt, sieht dein Depot. Neuer Code sperrt "
                                       "alte Adressen aus.")
        url_row = ttk.Frame(fr, style="Inner.TFrame")
        self.web_url = ttk.Label(url_row, text="", style="Panel.TLabel")
        self.web_url.pack(side="left")
        ttk.Button(url_row, text="Adresse kopieren", command=self._copy_web_url).pack(side="left", padx=8)
        f.add("Adresse", url_row)

        f, fr = section("Extras", "mehr")
        upd = ttk.Frame(fr, style="Inner.TFrame")
        self.v["ex_update"] = tk.BooleanVar()
        ttk.Checkbutton(upd, text="Beim Start nach neuer Version suchen", variable=self.v["ex_update"]).pack(side="left")
        ttk.Button(upd, text="Jetzt prüfen", command=lambda: self.app.check_update(manual=True)).pack(side="left", padx=8)
        f.add("Updates", upd)
        check(f, fr, "ex_tray", "Symbol neben der Uhr", "Beim Schließen im Infobereich weiterlaufen (Windows; Neustart "
                                                        "von TRAID nötig)")
        check(f, fr, "ex_awake", "Ruhezustand verhindern", "Solange TRAID handelt, schläft der PC nicht ein "
                                                           "(Bildschirm darf ausgehen) – wichtig für Krypto rund um die Uhr")
        check(f, fr, "ex_maker", "Kraken: Limit zuerst", "Erst Limit zum besten Kurs (Gebühr 0,25 % statt 0,40 %), "
                                                         "Rest nach 5 Minuten als Market; Not-Aus immer sofort")
        comp = ttk.Frame(fr, style="Inner.TFrame")
        for key in OFFERED_PRESETS:
            self.v[f"cmp_{key}"] = tk.BooleanVar()
            ttk.Checkbutton(comp, text=RISK_PRESETS[key]["name"].split(" (")[0],
                            variable=self.v[f"cmp_{key}"]).pack(side="left", padx=(0, 12))
        f.add("Vergleichsdepots", comp)
        f.full(ttk.Label(fr, style="Muted.TLabel", wraplength=760, justify="left", text=(
            "Angehakte Risikostufen laufen beim Start zusätzlich als virtuelle Depots mit echten Kursen und gleichem "
            "Startbetrag mit – ohne Hinweise und ohne Handy-Nachrichten. Vergleich unter „Vergleich“.")))

        bar = ttk.Frame(body)
        bar.pack(fill="x", pady=(4, 20))
        self._bar = bar
        ttk.Button(bar, text="Speichern", style="Accent.TButton", command=self._save).pack(side="left")
        ttk.Button(bar, text="Verwerfen", command=self.load_from_config).pack(side="left", padx=8)
        self.msg = ttk.Label(bar, text="", style="MutedBg.TLabel")
        self.msg.pack(side="left", padx=12)
        self.load_from_config()

    def on_palette(self, pal):
        self.scroll.set_palette(pal)
        if self.tabs is not None:
            self.tabs.set_palette(pal)

    def _strategy_choice(self, key: str):
        """Turbo und Maximal schließen sich aus."""
        other = "ap_max" if key == "ap_turbo" else "ap_turbo"
        if self.v[key].get():
            self.v[other].set(False)
        self._update_risk()

    def _risk_preset(self, key: str):
        preset = RISK_PRESETS[key]
        for k in ASSET_CLASSES:
            self.v[f"asset_{k}"].set(k in preset["assets"])
        for k in RISK_FLAGS:
            self.v[f"flag_{k}"].set(bool(preset[k]))
        self.v["ap_turbo"].set(preset.get("profile") == 3)
        self.v["ap_max"].set(preset.get("profile") == 4)
        self.v["ap_mix"].set(float(preset.get("mix", 0.0)))
        if "protection" in preset:
            self.v["ap_protect"].set(PROTECTION_OPTIONS[preset["protection"]][0])
        self.v["ap_share"].set(RISK_SHARE_OPTIONS[float(preset.get("risk_share", 1.0))][0])
        self._update_risk()

    def _share_value(self) -> float:
        label = self.v["ap_share"].get() if "ap_share" in self.v else ""
        return next((val for val, (text, _) in RISK_SHARE_OPTIONS.items() if text == label), 1.0)

    def _update_risk(self):
        ap = AutopilotConfig(assets=[k for k in ASSET_CLASSES if self.v[f"asset_{k}"].get()])
        for k in RISK_FLAGS:
            setattr(ap, k, bool(self.v[f"flag_{k}"].get()))
        ap.risk_share = self._share_value()
        ap.mix = float(self.v["ap_mix"].get())
        ap.profile = 4 if self.v["ap_max"].get() else 3 if self.v["ap_turbo"].get() else 1
        level, word = risk_level(ap)
        if self.v["ap_turbo"].get():
            word += " · Turbo"
        if self.v["ap_max"].get():
            word += " · Maximal"
        if ap.risk_share < 0.99:
            word += f" · nur {fmt_pct(ap.risk_share, digits=0)} im Risiko"
        from ..config import preset_sleeves
        sleeves = preset_sleeves(ap)
        if sleeves:
            word += " · Bausteine: " + " + ".join(f"{share * 100:.0f} % {RISK_PRESETS[k]['name'].split(' (')[0]}"
                                                  for k, share in sleeves)
        self.risk_label.configure(text=f"Risikostufe {level} von 5 · {word}")

    def on_show(self):
        self._apply_visibility()

    TAB_NAMES = {"konto": "Konto", "autopilot": "Autopilot & Risiko", "benachrichtigung": "Benachrichtigungen",
                 "echtgeld": "Echtgeld", "mehr": "Mehr", "experte": "Experte"}

    def _tab_list(self) -> list[str]:
        cfg = self.app.controller.cfg
        from ..config import active_account
        tabs = ["konto", "autopilot", "benachrichtigung"]
        # Echtgeld-Reiter nur bei Echtgeld-/Demokonten (ohne Konten: immer, die Art ist dort umstellbar)
        if cfg.mode != "paper" or not active_account():
            tabs.append("echtgeld")
        tabs.append("mehr")
        if cfg.ui_expert:
            tabs.append("experte")
        return tabs

    def _show_tab(self, key: str):
        self.current_tab = key
        self._apply_visibility()
        self.scroll.canvas.yview_moveto(0)

    def _apply_visibility(self):
        from .components import Segmented
        tabs = self._tab_list()
        if self.current_tab not in tabs:
            self.current_tab = tabs[0]
        if tuple(tabs) != self._tab_keys:
            self._tab_keys = tuple(tabs)
            if self.tabs is not None:
                self.tabs.destroy()
            self.tabs = Segmented(self.tab_bar, self.app.pal, [(k, self.TAB_NAMES[k]) for k in tabs],
                                  self.current_tab, self._show_tab)
            self.tabs.pack(side="left")
        self.tabs.set(self.current_tab)
        bar = self._bar
        bar.pack_forget()
        for frame, _ in self.sections:
            frame.pack_forget()
        for frame, tab in self.sections:
            if tab == self.current_tab:
                frame.pack(fill="x", pady=(0, 12), padx=(0, 8))
        bar.pack(fill="x", pady=(4, 20))
        self._update_live_status()

    def _account_fields(self, c) -> None:
        """Mit Konten: Art fest (Simulation und Echtgeld getrennt), Startkapital fest, sobald das Depot läuft."""
        from ..config import active_account
        account = getattr(self.app, "account", None)
        if not active_account() or account is None:
            self.account_note.configure(text="")
            self.mode_box.state(["!disabled", "readonly"])
            self.cash_entry.state(["!disabled"])
            self.cash_hint.configure(text="Virtuelles Geld für den Testbetrieb")
            return
        from ..accounts import KIND_LABEL
        self.account_note.configure(text=(
            f"Konto „{account.name}“ · {KIND_LABEL.get(c.mode, 'Simulation')} · eröffnet am {account.created_date}. "
            "Echtes Geld läuft immer in einem eigenen Konto (Kontenauswahl)."))
        self.mode_box.state(["disabled"])
        running_depot = self.app.controller.account_run_id() is not None
        if c.mode != "paper":
            self.cash_entry.state(["disabled"])
            self.cash_hint.configure(text="Bei Broker-Konten zählt der Budget-Deckel (Reiter Echtgeld)")
        elif running_depot:
            self.cash_entry.state(["disabled"])
            self.cash_hint.configure(text="Steht fest, seit das Depot läuft. Geld nachlegen oder abheben: Übersicht → "
                                          "Genau → „Testbetrag ändern“. Neu beginnen: Kontenauswahl → Zurücksetzen")
        else:
            self.cash_entry.state(["!disabled"])
            self.cash_hint.configure(text="Virtuelles Geld – gilt ab dem ersten Start des Autopiloten")

    def _update_live_status(self) -> None:
        """Ampel im Reiter Echtgeld: was steht, was fehlt noch."""
        frame = getattr(self, "live_status", None)
        if frame is None or self.current_tab != "echtgeld":
            return
        from .. import pin as pinlib
        from ..credentials import get_secret
        from ..money import fmt_money
        from .components import Pill
        for w in frame.winfo_children():
            w.destroy()
        c = self.app.controller.cfg
        broker = c.broker
        keys = {"kraken": bool(get_secret("KRAKEN_KEY") and get_secret("KRAKEN_SECRET")),
                "alpaca": all(alpaca_keys(c.mode == "live")),
                "ibkr": True}.get(broker, False)
        checks = [
            ("Art", {"live": "Echtgeld", "broker_paper": "Demokonto beim Broker"}.get(c.mode, "Simulation"),
             "live" if c.mode == "live" else ("paper" if c.mode == "broker_paper" else "sim")),
            ("Broker", BROKER_LABELS.get(broker, broker) if broker != "simulator" else "noch keiner", 
             "pos" if broker != "simulator" else "warn"),
            ("Zugang", ("TWS/IB Gateway muss laufen" if broker == "ibkr" else ("Schlüssel gespeichert" if keys
                                                                             else "Schlüssel fehlen")),
             "pos" if keys and broker != "simulator" else "warn"),
            ("Budget-Deckel", fmt_money(c.trading.capital_limit, c.currency) if c.trading.capital_limit else "fehlt",
             "pos" if c.trading.capital_limit else "warn"),
            ("Höchstbetrag je Auftrag", fmt_money(c.risk.max_order_value, c.currency) if c.risk.max_order_value
             else "fehlt", "pos" if c.risk.max_order_value else "warn"),
            ("PIN", "gesetzt" if pinlib.has_pin() else "keine", "pos" if pinlib.has_pin() else "warn"),
        ]
        for i, (label, value, tone) in enumerate(checks):
            ttk.Label(frame, text=label, style="Key.TLabel").grid(row=i, column=0, sticky="w", pady=1, padx=(0, 12))
            Pill(frame, self.app.pal, value, tone).grid(row=i, column=1, sticky="w", pady=1)

    def _update_key_info(self):
        pk, ps = alpaca_keys(False)
        lk, ls = alpaca_keys(True)
        store = "Windows-Anmeldeinformationsverwaltung" if HAVE_KEYRING else \
            "nur Sitzung bzw. Umgebungsvariablen ('pip install keyring' für dauerhaft)"
        from ..credentials import get_secret as _gs
        self.key_info.configure(text=f"Alpaca Paper: {mask(pk)} / {mask(ps)}\nAlpaca LIVE:  {mask(lk)} / {mask(ls)}\n"
                                     f"Kraken:       {mask(_gs('KRAKEN_KEY'))} / {mask(_gs('KRAKEN_SECRET'))}\n"
                                     f"Speicherort: {store}")
        from ..credentials import get_secret
        if hasattr(self, "tg_info"):
            self.tg_info.configure(text="gespeichert" if get_secret("TELEGRAM_BOT_TOKEN") else "nicht gesetzt")
        if hasattr(self, "em_info"):
            self.em_info.configure(text="gespeichert" if get_secret(EMAIL_PASSWORD) else "nicht gesetzt")

    def load_from_config(self):
        c = self.app.controller.cfg
        v = self.v
        v["ap_enabled"].set(c.autopilot.enabled)
        self._update_pin_info()
        for key in ASSET_CLASSES:
            v[f"asset_{key}"].set(key in c.autopilot.assets)
        for key in RISK_FLAGS:
            v[f"flag_{key}"].set(bool(getattr(c.autopilot, key)))
        v["ap_protect"].set(PROTECTION_OPTIONS.get(round(c.autopilot.protection, 2), PROTECTION_OPTIONS[0.0])[0])
        v["ap_turbo"].set(int(c.autopilot.profile) == 3)
        share = RISK_SHARE_OPTIONS.get(round(float(c.autopilot.risk_share or 1.0), 2))
        v["ap_share"].set(share[0] if share else RISK_SHARE_OPTIONS[1.0][0])
        v["ap_selfcheck"].set(SELF_CHECK_OPTIONS.get(c.autopilot.self_check, SELF_CHECK_OPTIONS["auto"])[0])
        v["ap_max"].set(int(c.autopilot.profile) == 4)
        v["ap_mix"].set(float(getattr(c.autopilot, "mix", 0.0) or 0.0))
        self._update_risk()
        v["ap_auto"].set(c.autopilot.auto_start)
        v["ap_notify"].set(c.autopilot.notify)
        v["mode"].set(MODE_LABELS.get(c.mode, MODE_LABELS["paper"]))
        self._account_fields(c)
        v["broker"].set(BROKER_LABELS[c.broker])
        v["data"].set(DATA_LABELS.get(c.data_provider, DATA_LABELS["yahoo"]))
        v["market"].set(c.market)
        v["symbols"].set(", ".join(c.symbols))
        v["interval"].set(c.interval)
        v["cash"].set(f"{c.starting_cash:g}")
        v["currency"].set(c.currency)
        v["fees"].set(FEE_PROFILES[c.fee_profile].name)
        v["theme"].set("Dunkel" if c.theme == "dark" else "Hell")
        v["density"].set(DENSITY_LABELS.get(getattr(c, "ui_density", "auto"), DENSITY_LABELS["auto"]))
        strategies = available()
        cls = strategies.get(c.strategy.name) or next(iter(strategies.values()))
        v["strategy"].set(cls.title)
        self.param_editor.load(cls.key, c.strategy.params)
        t = c.trading
        v["style"].set(STYLES[t.style])
        v["leverage"].set(f"{t.leverage:g}")
        v["short"].set(t.allow_short)
        v["fractional"].set(t.allow_fractional)
        v["poll"].set(str(t.poll_seconds))
        v["flatten"].set(str(t.intraday_flatten_minutes))
        v["noentry"].set(str(t.no_new_entries_minutes))
        v["rebalance"].set(f"{t.rebalance_threshold:g}")
        v["stoploss"].set(t.use_stop_loss)
        v["stoploss_pct"].set(f"{t.stop_loss_pct:g}")
        v["takeprofit"].set(f"{t.take_profit_pct:g}")
        r = c.risk
        v["max_lev"].set(f"{r.max_leverage:g}")
        v["max_pos"].set(f"{r.max_position_pct:g}")
        v["max_order"].set(f"{r.max_order_value:g}")
        v["daily"].set(f"{r.max_daily_loss_pct:g}")
        v["dd"].set(f"{r.max_drawdown_pct:g}")
        v["orders_day"].set(str(r.max_orders_per_day))
        v["data_age"].set(str(r.max_data_age_seconds))
        v["pdt"].set(r.pdt_protection)
        v["spread"].set(f"{c.execution.half_spread_bps:g}")
        v["slip"].set(f"{c.execution.slippage_bps:g}")
        v["margin_rate"].set(f"{c.financing.margin_rate_pa:g}")
        v["borrow_rate"].set(f"{c.financing.borrow_rate_pa:g}")
        v["maint"].set(f"{c.financing.maintenance_margin:g}")
        v["cash_rate"].set(f"{c.financing.cash_rate_pa:g}")
        v["alpaca_feed"].set(c.alpaca.feed)
        v["ib_host"].set(c.ibkr.host)
        v["ib_port"].set(str(c.ibkr.port))
        v["ib_client"].set(str(c.ibkr.client_id))
        v["ib_primary"].set(c.ibkr.primary_exchange)
        v["ib_ccy"].set(c.ibkr.currency)
        v["sp_amount"].set(f"{c.savings.amount:g}".replace(".", ","))
        v["sp_day"].set(str(c.savings.day))
        v["tax_on"].set(c.tax.enabled)
        v["tax_allow"].set(f"{c.tax.allowance:g}".replace(".", ","))
        v["tax_church"].set(CHURCH.get(round(c.tax.church_rate, 2), CHURCH[0.0]))
        v["tax_partial"].set(c.tax.partial_exemption)
        v["tax_hold"].set(c.tax.hold_for_tax_free)
        v["tax_personal"].set(f"{c.tax.personal_rate * 100:g}".replace(".", ","))
        v["nt_channel"].set(NOTIFY_LABELS.get(c.notify.channel, NOTIFY_LABELS[""]))
        v["nt_server"].set(c.notify.ntfy_server)
        v["nt_topic"].set(c.notify.ntfy_topic)
        v["nt_chat"].set(c.notify.telegram_chat_id)
        v["nt_trades"].set(c.notify.trades)
        v["nt_problems"].set(c.notify.problems)
        v["nt_daily"].set(c.notify.daily_report)
        v["nt_paused"].set(c.notify.paused)
        self._show_channel_fields()
        v["em_server"].set(c.notify.email_server)
        v["em_port"].set(str(c.notify.email_port))
        v["em_user"].set(c.notify.email_user)
        v["em_to"].set(c.notify.email_to)
        v["web_on"].set(c.web.enabled)
        v["web_port"].set(str(c.web.port))
        v["web_token"].set(c.web.token)
        self._update_web_url()
        v["nw_on"].set(c.news.enabled)
        v["nw_block"].set(c.news.block_buys)
        v["nw_threshold"].set(str(c.news.alarm_threshold))
        v["nw_hours"].set(str(c.news.block_hours))
        v["nw_alarm"].set(", ".join(c.news.alarm_words))
        v["nw_hype"].set(", ".join(c.news.hype_words))
        v["ex_update"].set(c.extras.update_check)
        v["ex_tray"].set(c.extras.tray)
        v["ex_awake"].set(c.extras.keep_awake)
        v["ex_maker"].set(c.extras.kraken_maker_first)
        for key in OFFERED_PRESETS:
            v[f"cmp_{key}"].set(key in c.extras.compare)
        self._update_key_info()
        self.msg.configure(text="")
        if hasattr(self, "_bar"):
            self._apply_visibility()

    def _collect(self) -> AppConfig:
        c = copy.deepcopy(self.app.controller.cfg)
        v = self.v

        def num(key, cast=float):
            text = str(v[key].get()).strip().replace(",", ".")
            return cast(float(text)) if cast is int else cast(text)
        c.autopilot.enabled = bool(v["ap_enabled"].get())
        c.autopilot.assets = [k for k in ASSET_CLASSES if v[f"asset_{k}"].get()]
        c.autopilot.protection = next(val for val, (label, _) in PROTECTION_OPTIONS.items()
                                      if label == v["ap_protect"].get())
        c.autopilot.risk_share = self._share_value()
        c.autopilot.mix = float(v["ap_mix"].get())
        c.autopilot.self_check = next((k for k, (label, _) in SELF_CHECK_OPTIONS.items()
                                       if label == v["ap_selfcheck"].get()), "auto")
        for key in RISK_FLAGS:
            setattr(c.autopilot, key, bool(v[f"flag_{key}"].get()))
        if v["ap_max"].get():
            c.autopilot.profile = 4
            c.autopilot.allow_leverage = True          # Maximal braucht Hebel (sonst nur halbe Größe)
        elif v["ap_turbo"].get():
            c.autopilot.profile = 3
        elif int(c.autopilot.profile) in (3, 4):
            c.autopilot.profile = 1
        c.autopilot.auto_start = bool(v["ap_auto"].get())
        c.autopilot.notify = bool(v["ap_notify"].get())
        c.savings.amount = max(0.0, num("sp_amount"))
        c.savings.day = max(1, min(28, num("sp_day", int)))
        c.tax.enabled = bool(v["tax_on"].get())
        c.tax.allowance = max(0.0, num("tax_allow"))
        c.tax.church_rate = next(k for k, label in CHURCH.items() if label == v["tax_church"].get())
        c.tax.partial_exemption = bool(v["tax_partial"].get())
        c.tax.hold_for_tax_free = bool(v["tax_hold"].get())
        c.tax.personal_rate = min(max(num("tax_personal"), 0.0), 60.0) / 100
        c.notify.channel = _inv(NOTIFY_LABELS, v["nt_channel"].get())
        c.notify.ntfy_server = v["nt_server"].get().strip() or "https://ntfy.sh"
        c.notify.ntfy_topic = v["nt_topic"].get().strip()
        c.notify.telegram_chat_id = v["nt_chat"].get().strip()
        c.notify.trades = bool(v["nt_trades"].get())
        c.notify.problems = bool(v["nt_problems"].get())
        c.notify.daily_report = bool(v["nt_daily"].get())
        c.notify.paused = bool(v["nt_paused"].get())
        c.notify.email_server = v["em_server"].get().strip()
        c.notify.email_port = num("em_port", int) if v["em_port"].get().strip() else 587
        c.notify.email_user = v["em_user"].get().strip()
        c.notify.email_to = v["em_to"].get().strip()
        if c.notify.channel == "email" and not (c.notify.email_server and c.notify.email_user):
            raise ValueError("Für E-Mail bitte Postausgangsserver und Benutzername eintragen")
        c.web.enabled = bool(v["web_on"].get())
        c.web.port = num("web_port", int) if v["web_port"].get().strip() else 0
        if c.web.port and not 1024 <= c.web.port <= 65535:
            raise ValueError("Port der Handy-Webseite: 0 oder 1024 bis 65535")
        c.web.token = v["web_token"].get().strip()
        if c.web.enabled and len(c.web.token) < 8:
            from ..webapp import new_token
            c.web.token = new_token()
            v["web_token"].set(c.web.token)
        c.news.enabled = bool(v["nw_on"].get())
        c.news.block_buys = bool(v["nw_block"].get())
        c.news.alarm_threshold = max(1, num("nw_threshold", int))
        c.news.block_hours = max(1, num("nw_hours", int))
        c.news.alarm_words = [w.strip() for w in str(v["nw_alarm"].get()).split(",") if w.strip()]
        c.news.hype_words = [w.strip() for w in str(v["nw_hype"].get()).split(",") if w.strip()]
        c.extras.update_check = bool(v["ex_update"].get())
        c.extras.tray = bool(v["ex_tray"].get())
        c.extras.keep_awake = bool(v["ex_awake"].get())
        c.extras.kraken_maker_first = bool(v["ex_maker"].get())
        c.extras.compare = [k for k in OFFERED_PRESETS if v[f"cmp_{k}"].get()]
        c.mode = _inv(MODE_LABELS, v["mode"].get())
        c.broker = _inv(BROKER_LABELS, v["broker"].get())
        if c.mode == Mode.PAPER.value:
            c.broker = "simulator"
        c.data_provider = _inv(DATA_LABELS, v["data"].get())
        c.market = v["market"].get()
        c.symbols = [s.strip() for s in v["symbols"].get().split(",") if s.strip()]
        c.interval = v["interval"].get()
        c.starting_cash = num("cash")
        c.currency = v["currency"].get()
        c.fee_profile = next(k for k, p in FEE_PROFILES.items() if p.name == v["fees"].get())
        c.theme = "dark" if v["theme"].get() == "Dunkel" else "light"
        c.ui_density = _inv(DENSITY_LABELS, v["density"].get()) if v["density"].get() else "auto"
        c.strategy.name = next(k for k, cl in available().items() if cl.title == v["strategy"].get())
        c.strategy.params = self.param_editor.values()
        t = c.trading
        t.style = _inv(STYLES, v["style"].get())
        t.leverage = num("leverage")
        t.allow_short = bool(v["short"].get())
        t.allow_fractional = bool(v["fractional"].get())
        t.poll_seconds = num("poll", int)
        t.intraday_flatten_minutes = num("flatten", int)
        t.no_new_entries_minutes = num("noentry", int)
        t.rebalance_threshold = num("rebalance")
        t.use_stop_loss = bool(v["stoploss"].get())
        t.stop_loss_pct = num("stoploss_pct")
        t.take_profit_pct = num("takeprofit")
        r = c.risk
        r.max_leverage = num("max_lev")
        r.max_position_pct = num("max_pos")
        r.max_order_value = num("max_order")
        r.max_daily_loss_pct = num("daily")
        r.max_drawdown_pct = num("dd")
        r.max_orders_per_day = num("orders_day", int)
        r.max_data_age_seconds = num("data_age", int)
        r.pdt_protection = bool(v["pdt"].get())
        c.execution.half_spread_bps = num("spread")
        c.execution.slippage_bps = num("slip")
        c.financing.margin_rate_pa = num("margin_rate")
        c.financing.borrow_rate_pa = num("borrow_rate")
        c.financing.maintenance_margin = num("maint")
        c.financing.cash_rate_pa = num("cash_rate")
        c.alpaca.feed = v["alpaca_feed"].get()
        c.ibkr.host = v["ib_host"].get().strip()
        c.ibkr.port = num("ib_port", int)
        c.ibkr.client_id = num("ib_client", int)
        c.ibkr.primary_exchange = v["ib_primary"].get().strip()
        c.ibkr.currency = v["ib_ccy"].get().strip()
        return c

    def _open_search(self):
        from .search_dialog import SearchDialog
        dlg = SearchDialog(self.app)
        self.wait_window(dlg)
        if dlg.changed:
            self.load_from_config()

    def _random_topic(self):
        from ..notify import random_topic
        self.v["nt_topic"].set(random_topic())

    def _save_tg_token(self):
        token = self.v["TELEGRAM_BOT_TOKEN"].get().strip()
        if not token:
            return
        where = set_secret("TELEGRAM_BOT_TOKEN", token)
        self.v["TELEGRAM_BOT_TOKEN"].set("")
        self._update_key_info()
        messagebox.showinfo("Telegram", f"Token gespeichert: {where}")

    def _show_channel_fields(self):
        """Nur die Felder des gewählten Kanals zeigen – ntfy, Telegram und E-Mail nicht alle auf einmal."""
        if not hasattr(self, "_nt_fields"):
            return
        chosen = _inv(NOTIFY_LABELS, self.v["nt_channel"].get()) if self.v["nt_channel"].get() else ""
        for channel, widgets in self._nt_fields.items():
            for widget in widgets:
                widget.grid() if channel == chosen else widget.grid_remove()

    def _save_email_password(self):
        password = self.v[EMAIL_PASSWORD].get()
        if not password:
            return
        where = set_secret(EMAIL_PASSWORD, password)
        self.v[EMAIL_PASSWORD].set("")
        self._update_key_info()
        messagebox.showinfo("E-Mail", f"Passwort gespeichert: {where}")

    def _new_web_token(self):
        from ..webapp import new_token
        if self.v["web_token"].get() and not messagebox.askyesno(
                "Handy-Webseite", "Neuen Zugangscode erzeugen? Die alte Adresse funktioniert danach nicht mehr – "
                                  "auf dem Handy die neue Adresse öffnen."):
            return
        self.v["web_token"].set(new_token())
        self._update_web_url()
        self.msg.configure(text="Neuer Code – bitte speichern")

    def _web_address(self) -> str:
        from ..config import active_account
        from ..webapp import default_port, local_ip
        token = self.v["web_token"].get()
        try:
            port = int(self.v["web_port"].get() or 0) or default_port(active_account())
        except ValueError:
            port = default_port(active_account())
        return f"http://{local_ip()}:{port}/?k={token}" if token else ""

    def _update_web_url(self):
        if not hasattr(self, "web_url"):
            return
        server = getattr(self.app, "web", None)
        if server is not None and server.running:
            self.web_url.configure(text=server.url() + "  (läuft)")
        elif self.v["web_on"].get():
            self.web_url.configure(text=self._web_address() + "  (nach dem Speichern)")
        else:
            self.web_url.configure(text="aus")

    def _copy_web_url(self):
        url = self._web_address()
        if not url:
            messagebox.showinfo("Handy-Webseite", "Erst einschalten und speichern – dann gibt es eine Adresse.")
            return
        self.clipboard_clear()
        self.clipboard_append(url)
        self.msg.configure(text="Adresse kopiert – z. B. per E-Mail oder Messenger an dich selbst schicken")

    def _find_chat(self):
        from ..credentials import get_secret
        from ..notify import TELEGRAM_TOKEN, TelegramChannel
        try:
            chats = TelegramChannel(get_secret(TELEGRAM_TOKEN), "x").find_chats()
        except Exception as exc:
            messagebox.showwarning("Telegram", f"Konnte keine Chats lesen: {exc}")
            return
        if not chats:
            messagebox.showinfo("Telegram", "Keine Nachricht gefunden. Bitte dem Bot in Telegram „/start“ schreiben "
                                            "und erneut suchen.")
            return
        chat_id, name = chats[-1]
        self.v["nt_chat"].set(chat_id)
        messagebox.showinfo("Telegram", f"Chat gefunden: {name} ({chat_id}). Jetzt speichern und Test senden.")

    def _test_notify(self):
        try:
            cfg = self._collect()
        except (ValueError, StopIteration) as exc:
            messagebox.showerror("Benachrichtigung", f"Ungültige Eingabe: {exc}")
            return
        self.nt_msg.configure(text="Sende …")
        import threading

        def work():
            ok, msg = self.app.controller.test_notification(cfg)
            self.after(0, lambda: self.nt_msg.configure(text=msg, foreground=self.app.pal["pos" if ok else "neg"]))
        threading.Thread(target=work, daemon=True).start()

    def _manage_pin(self):
        self.wait_window(PinManager(self, self.app.pal))
        self._update_pin_info()

    def _update_pin_info(self):
        from .. import pin as pinlib
        self.pin_label.configure(text="PIN ist gesetzt" if pinlib.has_pin() else "keine PIN gesetzt")

    @staticmethod
    def _needs_pin(old: AppConfig, new: AppConfig) -> bool:
        """Änderungen an Broker-/Echtgeld-Einstellungen brauchen die PIN (zurück zur Simulation nie)."""
        if new.mode_enum not in (Mode.LIVE, Mode.BROKER_PAPER):
            return False
        return (new.mode != old.mode or new.broker != old.broker or new.ibkr != old.ibkr
                or new.config_hash() != old.config_hash())

    def _save(self):
        try:
            cfg = self._collect()
        except (ValueError, StopIteration) as exc:
            messagebox.showerror("Einstellungen", f"Ungültige Eingabe: {exc}")
            return
        # nur fragen, wenn sich etwas am Handeln ändert – Benachrichtigungen, Handy-Seite, Farben gelten sofort
        ctl = self.app.controller
        trading_change = ctl.is_running and cfg.config_hash() != ctl.cfg.config_hash()
        reload_now = trading_change and ctl.account_mode
        if reload_now:
            # Konto (Simulation, Version 4.1): sofort übernehmen – Depot neu laden, Bestand und Kasse bleiben
            if not messagebox.askyesno("Speichern", "Geänderte Handelseinstellungen jetzt übernehmen?\n\nTRAID lädt "
                                                    "dein Konto dafür kurz neu – dein Bestand bleibt. Werte, die nicht "
                                                    "mehr zu den Einstellungen gehören, verkauft es zum nächsten "
                                                    "Handelszeitpunkt; sonst handelt es nur die Unterschiede."):
                return
        elif trading_change:
            if not messagebox.askyesno("Speichern", "Der Autopilot läuft. Geänderte Handelseinstellungen gelten erst "
                                                    "nach dem nächsten Start (Stopp, dann Start – dein Bestand bleibt "
                                                    "beim Broker). Trotzdem speichern?"):
                return
        if self._needs_pin(self.app.controller.cfg, cfg) and not require_pin(
                self, self.app.pal, "Broker- und Echtgeld-Einstellungen sind mit deiner PIN geschützt."):
            return
        errors = self.app.controller.save(cfg)
        if errors:
            messagebox.showerror("Einstellungen", "Bitte korrigieren:\n\n- " + "\n- ".join(errors))
            return
        self.msg.configure(text=f"Gespeichert (Version {cfg.config_hash()})")
        if reload_now:
            snap = ctl.snapshot()
            trade = snap is not None and snap.state is EngineState.RUNNING
            ctl.stop(flatten=False)
            self.app.after(300, lambda: self.app._reload_account(trade))
        self.app.apply_theme(cfg.theme)
        self.app._build_nav()
        self.app.strategy_view.load_from_config()
        ok, message = self.app.restart_web()
        if not ok:
            messagebox.showwarning("Handy-Webseite", message)
        self._update_web_url()

    def _save_keys(self):
        where = None
        for key in ("ALPACA_PAPER_KEY_ID", "ALPACA_PAPER_SECRET", "ALPACA_LIVE_KEY_ID", "ALPACA_LIVE_SECRET",
                    "KRAKEN_KEY", "KRAKEN_SECRET"):
            value = self.v[key].get().strip()
            if value:
                where = set_secret(key, value)
                self.v[key].set("")
        self._update_key_info()
        if where:
            messagebox.showinfo("API-Schlüssel", f"Gespeichert: {where}")
