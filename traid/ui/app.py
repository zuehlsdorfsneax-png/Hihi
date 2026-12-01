"""TRAID-Hauptfenster (Tkinter/ttk).

Nur der UI-Thread zeichnet. Die Engine läuft in einem eigenen Worker-Thread;
das Fenster liest alle 500 ms einen unveränderlichen Snapshot und die neuen
Ereignisse aus einer Queue.
"""
from __future__ import annotations

import queue
import sys
import tkinter as tk
from tkinter import messagebox, ttk

from .. import __version__
from ..config import app_home, settings_path
from ..controller import Controller
from ..engine import LIVE_CONFIRM_WORD, EngineState
from ..logsetup import setup_logging
from ..models import Mode
from ..money import fmt_money, fmt_pct
from .theme import apply_theme
from .views_main import (ActivityView, DashboardView, PositionsView, RiskView, TradeView, TransactionsView, local)
from .views_settings import SettingsView, StrategyView
from .views_reports import ReportsView
from .views_simple import ChartView, OverviewView
from .widgets import Toast
from .wizard import SetupWizard


class LiveConfirmDialog(tk.Toplevel):
    """Ausdrückliche Bestätigung vor jedem Echtgeld-Start."""

    def __init__(self, app: "TraidApp"):
        super().__init__(app)
        self.result = False
        self.title("Echtgeld-Handel bestätigen")
        self.configure(bg=app.pal["panel"])
        self.transient(app)
        self.resizable(False, False)
        cfg = app.controller.effective
        frame = ttk.Frame(self, style="Inner.TFrame", padding=20)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="⚠  ECHTGELD", style="Badge.live.TLabel").pack(anchor="w")
        r = cfg.risk
        text = (
            f"TRAID wird gleich selbstständig Aufträge mit ECHTEM GELD über {cfg.broker.upper()} senden.\n\n"
            f"Symbole: {', '.join(cfg.symbols)}   ·   Intervall: {cfg.interval}\n"
            f"Strategie: {cfg.strategy.name} {cfg.strategy.params or ''}\n"
            f"Stil: {cfg.trading.style}   ·   Hebel: {cfg.trading.leverage:g}x (max {r.max_leverage:g}x)   ·   "
            f"Short: {'ja' if cfg.trading.allow_short else 'nein'}\n"
            f"Budget-Deckel: {fmt_money(cfg.trading.capital_limit, cfg.currency)} – mehr setzt TRAID nicht ein   ·   "
            f"Max. Orderwert: {fmt_money(r.max_order_value, cfg.currency)}   ·   Tagesverlust-Stopp: "
            f"{fmt_pct(r.max_daily_loss_pct)}   ·   Drawdown-Stopp: {fmt_pct(r.max_drawdown_pct)}\n\n"
            "• Verluste sind möglich – mit Hebel oder Short auch über das eingesetzte Kapital hinaus.\n"
            "• Eine Strategie, die im Backtest gut aussah, kann live verlieren.\n"
            "• Der Rechner muss laufen und online sein; prüfe Aufträge regelmäßig beim Broker.\n"
            "• Du bist für Kontoberechtigung, Steuern und die Einhaltung der Broker-Bedingungen verantwortlich.\n"
            f"• NOT-AUS jederzeit im Dashboard oder durch Anlegen der Datei {app_home() / 'STOP'}.")
        ttk.Label(frame, text=text, style="Panel.TLabel", justify="left", wraplength=620).pack(anchor="w", pady=(12, 10))
        self.understood = tk.BooleanVar()
        ttk.Checkbutton(frame, text="Ich habe das verstanden und handle auf eigenes Risiko.",
                        variable=self.understood).pack(anchor="w")
        row = ttk.Frame(frame, style="Inner.TFrame")
        row.pack(anchor="w", pady=(10, 0))
        ttk.Label(row, text=f"Zum Bestätigen „{LIVE_CONFIRM_WORD}“ eintippen:", style="Panel.TLabel").pack(side="left")
        self.word = tk.StringVar()
        entry = ttk.Entry(row, textvariable=self.word, width=14)
        entry.pack(side="left", padx=8)
        btns = ttk.Frame(frame, style="Inner.TFrame")
        btns.pack(anchor="e", pady=(16, 0))
        ttk.Button(btns, text="Abbrechen", command=self.destroy).pack(side="right")
        ttk.Button(btns, text="Echtgeld-Lauf starten", style="Danger.TButton", command=self._ok).pack(side="right", padx=8)
        entry.focus_set()
        self.grab_set()
        self.wait_window()

    def _ok(self):
        if not self.understood.get() or self.word.get().strip() != LIVE_CONFIRM_WORD:
            messagebox.showwarning("Bestätigung", f"Bitte Häkchen setzen und „{LIVE_CONFIRM_WORD}“ eintippen.",
                                   parent=self)
            return
        self.result = True
        self.destroy()


class TraidApp(tk.Tk):
    NAV_SIMPLE = [("overview", "Übersicht"), ("charts", "Charts"), ("reports", "Berichte"), ("activity", "Verlauf"),
                  ("settings", "Einstellungen")]
    NAV_EXPERT = [("overview", "Übersicht"), ("dashboard", "Dashboard"), ("charts", "Charts"), ("trade", "Handel"),
                  ("positions", "Positionen"), ("transactions", "Transaktionen"),
                  ("strategies", "Strategien & Backtest"), ("risk", "Risiko"), ("reports", "Berichte"),
                  ("activity", "Aktivität"), ("settings", "Einstellungen")]

    def __init__(self, controller: Controller | None = None):
        super().__init__()
        first_start = not settings_path().exists()
        self.controller = controller or Controller()
        self.title(f"TRAID {__version__}")
        self.geometry("1320x860")
        self.minsize(1100, 700)
        self.pal = apply_theme(self, self.controller.cfg.theme)
        self._build()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.bind_all("<Control-Key-1>", lambda e: self.show("overview"))
        self.bind_all("<F5>", lambda e: self.start_run())
        self.after(300, self._poll)
        cfg = self.controller.cfg
        if first_start and controller is None:
            self.after(600, self.open_wizard)
        elif cfg.autopilot.enabled and cfg.autopilot.auto_start and cfg.mode_enum is not Mode.LIVE:
            self.after(1200, lambda: self.start_run(auto=True))

    # ------------------------------------------------------------------ Aufbau
    def _build(self):
        self.sidebar = ttk.Frame(self, style="Sidebar.TFrame", padding=(10, 16))
        self.sidebar.pack(side="left", fill="y")
        ttk.Label(self.sidebar, text="TRAID", style="Brand.TLabel").pack(anchor="w", padx=8, pady=(0, 18))
        self.nav_frame = ttk.Frame(self.sidebar, style="Sidebar.TFrame")
        self.nav_frame.pack(fill="x")
        self.nav_buttons = {}
        self.expert_btn = ttk.Button(self.sidebar, text="", style="Nav.TButton", command=self.toggle_expert)
        self.expert_btn.pack(side="bottom", fill="x", pady=(0, 10))
        ttk.Label(self.sidebar, text=f"Version {__version__}\nDaten: {app_home()}", style="SidebarMuted.TLabel",
                  wraplength=170, justify="left").pack(side="bottom", anchor="w", padx=8, pady=(0, 10))

        main = ttk.Frame(self)
        main.pack(side="left", fill="both", expand=True)
        header = ttk.Frame(main, padding=(18, 14, 18, 0))
        header.pack(fill="x")
        self.title_label = ttk.Label(header, text="", style="Title.TLabel")
        self.title_label.pack(side="left")
        self.mode_badge = ttk.Label(header, text="", style="Badge.sim.TLabel")
        self.mode_badge.pack(side="right")
        self.state_label = ttk.Label(header, text="", style="MutedBg.TLabel")
        self.state_label.pack(side="right", padx=12)

        self.content = ttk.Frame(main)
        self.content.pack(fill="both", expand=True)
        self.views = {
            "overview": OverviewView(self.content, self),
            "charts": ChartView(self.content, self),
            "reports": ReportsView(self.content, self),
            "dashboard": DashboardView(self.content, self),
            "trade": TradeView(self.content, self),
            "positions": PositionsView(self.content, self),
            "transactions": TransactionsView(self.content, self),
            "strategies": StrategyView(self.content, self),
            "risk": RiskView(self.content, self),
            "activity": ActivityView(self.content, self),
            "settings": SettingsView(self.content, self),
        }
        self.strategy_view = self.views["strategies"]
        self.settings_view = self.views["settings"]
        self.activity_view = self.views["activity"]
        for v in self.views.values():
            v.on_palette(self.pal)
        self.current = None
        self._build_nav()
        self.show("overview")

    def _build_nav(self):
        for w in self.nav_frame.winfo_children():
            w.destroy()
        self.nav_buttons = {}
        expert = self.controller.cfg.ui_expert
        for key, label in (self.NAV_EXPERT if expert else self.NAV_SIMPLE):
            b = ttk.Button(self.nav_frame, text=label, style="Nav.TButton", command=lambda k=key: self.show(k))
            b.pack(fill="x", pady=1)
            self.nav_buttons[key] = b
        self.expert_btn.configure(text="◧  Einfache Ansicht" if expert else "◨  Expertenansicht")
        if self.current in self.nav_buttons:
            self.nav_buttons[self.current].configure(style="NavActive.TButton")

    def toggle_expert(self):
        cfg = self.controller.cfg
        cfg.ui_expert = not cfg.ui_expert
        from ..config import save_config
        save_config(cfg, self.controller.config_path)
        self._build_nav()
        self.settings_view.load_from_config()
        if self.current not in self.nav_buttons:
            self.show("overview")

    def open_wizard(self):
        if self.controller.is_running:
            messagebox.showinfo("Einrichten", "Bitte zuerst den laufenden Autopiloten stoppen.")
            return
        dlg = SetupWizard(self)
        self.wait_window(dlg)
        if dlg.result:
            self.settings_view.load_from_config()
            self.strategy_view.load_from_config()
            self.show("overview")
            self.start_run()

    def open_connect(self):
        if self.controller.is_running:
            messagebox.showinfo("Broker verbinden", "Bitte zuerst den laufenden Autopiloten stoppen.")
            return
        from .connect import ConnectDialog
        dlg = ConnectDialog(self)
        self.wait_window(dlg)
        if dlg.result:
            self.settings_view.load_from_config()

    def show(self, key: str):
        if self.current:
            self.views[self.current].pack_forget()
            if self.current in self.nav_buttons:
                self.nav_buttons[self.current].configure(style="Nav.TButton")
        self.current = key
        view = self.views[key]
        view.pack(fill="both", expand=True)
        if key in self.nav_buttons:
            self.nav_buttons[key].configure(style="NavActive.TButton")
        self.title_label.configure(text=view.title)
        view.on_show()
        view.refresh(self.controller.snapshot())

    def apply_theme(self, name: str):
        self.pal = apply_theme(self, name)
        for v in self.views.values():
            v.on_palette(self.pal)
        self.views[self.current].refresh(self.controller.snapshot())

    # ------------------------------------------------------------------ Steuerung
    def start_run(self, auto: bool = False):
        cfg = self.controller.cfg
        if cfg.mode_enum is Mode.BACKTEST:
            self.show("strategies")
            return
        confirmed = False
        if cfg.mode_enum is Mode.LIVE:
            dlg = LiveConfirmDialog(self)
            if not dlg.result:
                return
            confirmed = True
        resume = None
        previous = self.controller.resumable_run()
        if previous and auto:
            resume = previous["id"]          # Auto-Start: geprüft fortsetzen, ohne Rückfrage
        elif previous and not confirmed:
            answer = messagebox.askyesnocancel(
                "Lauf fortsetzen?",
                f"Der Simulationslauf {previous['id']} vom {previous['created_at'][:16].replace('T', ' ')} wurde nicht "
                "ordentlich beendet.\n\nJa = fortsetzen (Kassenbuch wird geprüft, Start pausiert)\n"
                "Nein = neuen Lauf mit Startkapital beginnen")
            if answer is None:
                return
            if answer:
                resume = previous["id"]
            else:
                self.controller.store.set_run_status(previous["id"], "abandoned")
        err = self.controller.start(live_confirmed=confirmed, resume_run_id=resume)
        if err:
            messagebox.showerror("Start", err)
        elif auto and resume:
            # nach geprüftem Wiederanlauf automatisch weiterhandeln
            self.after(4000, self.controller.resume)

    def stop_run(self):
        if messagebox.askyesno("Stopp", "Lauf stoppen? Offene Aufträge werden storniert, Positionen bleiben bestehen."):
            self.controller.stop(flatten=False)

    def flatten_all(self):
        live = self.controller.cfg.mode_enum is Mode.LIVE
        if messagebox.askyesno("Alles schließen", "Alle Positionen zum Marktpreis schließen und den Lauf stoppen?"
                               + ("\n\nACHTUNG: Echtgeld-Konto!" if live else ""), icon="warning"):
            self.controller.stop(flatten=True)

    def kill_switch(self):
        if messagebox.askyesno("NOT-AUS", "NOT-AUS: alle Aufträge stornieren, ALLE Positionen sofort schließen "
                                          "und den Lauf beenden?", icon="warning"):
            self.controller.kill()

    # ------------------------------------------------------------------ Aktualisierung
    def _poll(self):
        try:
            while True:
                ev = self.controller.events.get_nowait()
                self.activity_view.add(ev)
                if ev.level == "error" and ev.category in ("system", "risk"):
                    self.bell()
                self._notify(ev)
        except queue.Empty:
            pass
        snap = self.controller.snapshot()
        cfg = self.controller.cfg
        mode = snap.mode if snap else cfg.mode_enum
        kind = {Mode.LIVE: "live", Mode.BROKER_PAPER: "paper"}.get(mode, "sim")
        self.mode_badge.configure(text=f"  {mode.label.upper()}  ", style=f"Badge.{kind}.TLabel")
        if snap:
            state = snap.state.label
            if self.controller.is_running is False and snap.state in (EngineState.RUNNING, EngineState.PAUSED):
                state = "Beendet"
            market = "Markt offen" if snap.market_open else "Markt geschlossen"
            self.state_label.configure(text=f"{state} · {market} · {local(snap.ts, '%H:%M:%S')}")
        else:
            self.state_label.configure(text="Verbinde …" if self.controller.is_running else "Bereit – noch kein Lauf")
        try:
            self.views[self.current].refresh(snap)
        except Exception as exc:  # Anzeige darf nie den Handel stören
            self.state_label.configure(text=f"Anzeigefehler: {exc}")
        self.after(500, self._poll)

    def _notify(self, ev):
        if not self.controller.cfg.autopilot.notify:
            return
        if ev.category == "fill":
            text = ev.message.replace("Ausgeführt: ", "")
            snap = self.controller.snapshot()
            if snap:
                for sym, name in snap.names.items():
                    if f" {sym} " in text and name != sym:
                        text = text.replace(f" {sym} ", f" {name} ({sym}) ")
            Toast(self, "Ausgeführt", text, self.pal, "pos" if "Kauf" in ev.message else "neg")
        elif ev.level == "error" or (ev.level == "warn" and ev.category == "risk"):
            Toast(self, "Achtung", ev.message, self.pal, "warn", seconds=12)

    def _on_close(self):
        if self.controller.is_running:
            live = self.controller.cfg.mode_enum is Mode.LIVE
            if not messagebox.askyesno(
                    "Beenden", "Ein Lauf ist aktiv. Beim Beenden wird er gestoppt (Positionen bleiben bestehen"
                    + (", beim Broker weiterhin offen!" if live else "") + "). Wirklich beenden?"):
                return
        self.controller.shutdown()
        self.destroy()


def main() -> None:
    setup_logging()
    if sys.platform.startswith("win"):
        try:  # scharfe Darstellung bei 125/150 % Skalierung
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    app = TraidApp()
    app.mainloop()


if __name__ == "__main__":
    main()
