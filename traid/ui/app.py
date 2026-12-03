"""TRAID-Hauptfenster (Tkinter/ttk).

Nur der UI-Thread zeichnet. Die Engine läuft in einem eigenen Worker-Thread;
das Fenster liest alle 500 ms einen unveränderlichen Snapshot und die neuen
Ereignisse aus einer Queue.
"""
from __future__ import annotations

from datetime import datetime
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
from .views_compare import CompareView
from .views_news import NewsView
from .views_timetravel import TimeTravelView
from .views_simple import ChartView, OverviewView
from .pin_dialog import require_pin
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
        ttk.Label(frame, text="Echtgeld", style="Badge.live.TLabel").pack(anchor="w")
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
        from .. import pin as pinlib
        self.pin = tk.StringVar()
        self.need_pin = pinlib.has_pin()
        if self.need_pin:
            prow = ttk.Frame(frame, style="Inner.TFrame")
            prow.pack(anchor="w", pady=(8, 0))
            ttk.Label(prow, text="PIN:", style="Panel.TLabel").pack(side="left")
            ttk.Entry(prow, textvariable=self.pin, show="•", width=10).pack(side="left", padx=8)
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
        if self.need_pin:
            from .. import pin as pinlib
            try:
                ok = pinlib.verify(self.pin.get().strip())
            except pinlib.PinError as exc:
                messagebox.showwarning("PIN", str(exc), parent=self)
                return
            if not ok:
                self.pin.set("")
                messagebox.showwarning("PIN", "Falsche PIN.", parent=self)
                return
        self.result = True
        self.destroy()


class TraidApp(tk.Tk):
    #: Navigation: (Ansicht, Text, Symbol aus icons.py) – ein Symbolsatz, keine gemischten Unicode-Zeichen
    NAV_SIMPLE = [("overview", "Übersicht", "home"), ("charts", "Charts", "chart"),
                  ("timetravel", "Zeitreise", "clock"), ("compare", "Vergleich", "swap"),
                  ("news", "Nachrichten", "news"), ("reports", "Berichte", "doc"),
                  ("activity", "Verlauf", "pulse"), ("settings", "Einstellungen", "gear")]
    NAV_EXPERT = [("overview", "Übersicht", "home"), ("dashboard", "Dashboard", "grid"), ("charts", "Charts", "chart"),
                  ("trade", "Handel", "trade"), ("positions", "Positionen", "list"),
                  ("transactions", "Transaktionen", "receipt"), ("strategies", "Strategien & Backtest", "target"),
                  ("timetravel", "Zeitreise", "clock"), ("risk", "Risiko", "shield"), ("compare", "Vergleich", "swap"),
                  ("news", "Nachrichten", "news"), ("reports", "Berichte", "doc"), ("activity", "Aktivität", "pulse"),
                  ("settings", "Einstellungen", "gear")]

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
        self.after(1000, self._tick_clock)
        cfg = self.controller.cfg
        self._tray_cmds: "queue.Queue[str]" = queue.Queue()
        self.tray = None
        self._tray_hint_shown = False
        if cfg.extras.tray and sys.platform.startswith("win") and controller is None:
            from .tray import Tray
            tray = Tray(self._tray_cmds)
            if tray.start():
                self.tray = tray
        if cfg.extras.update_check and controller is None:
            self.after(5000, lambda: self.check_update(manual=False))
        if first_start and controller is None:
            self.after(600, self.open_wizard)
        elif cfg.autopilot.enabled and cfg.autopilot.auto_start and cfg.mode_enum is not Mode.LIVE:
            self.after(1200, lambda: self.start_run(auto=True))

    # ------------------------------------------------------------------ Aufbau
    def _build(self):
        from .components import NavItem
        from .theme import L, M, S, XL, px
        self.sidebar = ttk.Frame(self, style="Sidebar.TFrame", padding=(S, L, S, M), width=px(236))
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)
        ttk.Label(self.sidebar, text="TRAID", style="Brand.TLabel").pack(anchor="w", padx=M)
        ttk.Label(self.sidebar, text="Autopilot für dein Depot", style="BrandSub.TLabel").pack(anchor="w", padx=M,
                                                                                              pady=(0, XL))
        self.nav_frame = ttk.Frame(self.sidebar, style="Sidebar.TFrame")
        self.nav_frame.pack(fill="x")
        self.nav_buttons = {}
        self.expert_btn = NavItem(self.sidebar, self.pal, "", "panel", self.toggle_expert)
        self.expert_btn.pack(side="bottom", fill="x", pady=(S, 0))
        self.version_label = ttk.Label(self.sidebar, text=f"Version {__version__}", style="SidebarMuted.TLabel")
        self.version_label.pack(side="bottom", anchor="w", padx=M)
        from .widgets import ToolTip
        ToolTip(self.version_label, f"Daten und Protokolle: {app_home()}", lambda: self.pal)

        main = ttk.Frame(self)
        main.pack(side="left", fill="both", expand=True)
        header = ttk.Frame(main, padding=(24, 16, 24, 0))
        header.pack(fill="x")
        self.title_label = ttk.Label(header, text="", style="Title.TLabel")
        self.title_label.pack(side="left")
        self.mode_badge = ttk.Label(header, text="", style="Badge.sim.TLabel")
        self.mode_badge.pack(side="right")
        from .components import Pill
        self.clock_pill = Pill(header, self.pal, "", "muted")
        self.clock_pill.pack(side="right", padx=(8, 0))
        self.market_pill = Pill(header, self.pal, "", "muted")
        self.market_pill.pack(side="right", padx=(8, 0))
        self.state_label = ttk.Label(header, text="", style="MutedBg.TLabel")
        self.state_label.pack(side="right", padx=12)

        self.content = ttk.Frame(main)
        self.content.pack(fill="both", expand=True)
        self.views = {
            "overview": OverviewView(self.content, self),
            "charts": ChartView(self.content, self),
            "reports": ReportsView(self.content, self),
            "compare": CompareView(self.content, self),
            "news": NewsView(self.content, self),
            "timetravel": TimeTravelView(self.content, self),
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
        from .components import NavItem
        for w in self.nav_frame.winfo_children():
            w.destroy()
        self.nav_buttons = {}
        expert = self.controller.cfg.ui_expert
        self.nav_labels = {key: label for key, label, _ in (self.NAV_EXPERT if expert else self.NAV_SIMPLE)}
        for key, label, icon_name in (self.NAV_EXPERT if expert else self.NAV_SIMPLE):
            if key == "compare" and not self.controller.cfg.extras.compare and not expert:
                continue                     # einfache Ansicht: nur wenn Vergleichsdepots eingerichtet sind
            b = NavItem(self.nav_frame, self.pal, label, icon_name, lambda k=key: self.show(k))
            b.pack(fill="x", pady=1)
            self.nav_buttons[key] = b
        self.expert_btn.configure_text("Einfache Ansicht" if expert else "Expertenansicht")
        if self.current in self.nav_buttons:
            self.nav_buttons[self.current].set_selected(True)

    def toggle_expert(self):
        cfg = self.controller.cfg
        cfg.ui_expert = not cfg.ui_expert
        from ..config import save_config
        save_config(cfg, self.controller.config_path)
        self._build_nav()
        self.settings_view.load_from_config()
        if self.current not in self.nav_buttons:
            self.show("overview")
        else:
            self.title_label.configure(text=self.nav_labels.get(self.current, self.views[self.current].title))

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
        if not require_pin(self, self.pal, "Broker-Zugang und echtes Geld sind mit deiner PIN geschützt."):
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
                self.nav_buttons[self.current].set_selected(False)
        self.current = key
        view = self.views[key]
        view.pack(fill="both", expand=True)
        if key in self.nav_buttons:
            self.nav_buttons[key].set_selected(True)
        # Seitentitel = Name in der Navigation (z. B. „Verlauf“ in der einfachen Ansicht)
        self.title_label.configure(text=self.nav_labels.get(key, view.title))
        view.on_show()
        view.refresh(self.controller.snapshot())

    def apply_theme(self, name: str):
        self.pal = apply_theme(self, name)
        self.clock_pill.set_palette(self.pal)
        self.market_pill.set_palette(self.pal)
        for item in (*self.nav_buttons.values(), self.expert_btn):
            item.set_palette(self.pal)
        for v in self.views.values():
            v.on_palette(self.pal)
        self.views[self.current].refresh(self.controller.snapshot())

    # ------------------------------------------------------------------ Steuerung
    def start_run(self, auto: bool = False):
        cfg = self.controller.cfg
        if cfg.mode_enum is Mode.BACKTEST:
            self.show("strategies")
            return
        stop_file = app_home() / "STOP"
        if stop_file.exists():
            if auto or not messagebox.askyesno(
                    "Not-Aus aktiv", f"Die Not-Aus-Datei {stop_file} ist vorhanden – jeder Lauf würde sofort wieder "
                                     "beendet.\n\nNot-Aus aufheben (Datei löschen) und starten?", icon="warning"):
                return
            if cfg.mode_enum in (Mode.LIVE, Mode.BROKER_PAPER) and not require_pin(
                    self, self.pal, "Not-Aus aufheben bei einem Broker-Konto."):
                return
            stop_file.unlink(missing_ok=True)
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
            when = previous['created_at'][:16].replace('T', ' ')
            reason = ("wurde beim Schließen von TRAID unterbrochen" if previous["status"] == "interrupted"
                      else "wurde nicht ordentlich beendet")
            answer = messagebox.askyesnocancel(
                "Lauf fortsetzen?",
                f"Der Testlauf {previous['id']} vom {when} {reason}.\n\nJa = fortsetzen (empfohlen; Kassenbuch wird "
                "geprüft, danach geht es automatisch weiter)\nNein = neuen Lauf mit Startkapital beginnen")
            if answer is None:
                return
            if answer:
                resume = previous["id"]
            else:
                self.controller.store.set_run_status(previous["id"], "abandoned")
        err = self.controller.start(live_confirmed=confirmed, resume_run_id=resume)
        if err:
            messagebox.showerror("Start", err)
        elif resume:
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

    # ------------------------------------------------------------------ Updates und Infobereich
    def check_update(self, manual: bool = False):
        import threading
        from ..updates import check

        def work():
            info, msg = check(app_home(), force=manual)
            self.after(0, lambda: self._update_result(info, msg, manual))
        threading.Thread(target=work, name="traid-update", daemon=True).start()

    def _update_result(self, info, msg, manual):
        if info is None:
            if manual:
                messagebox.showinfo("Updates", msg)
            return
        notes = info.notes.strip()
        if messagebox.askyesno("Neue Version", f"{msg}\n\n{notes[:600]}\n\nDownload-Seite öffnen? Deine Daten und "
                                               "Einstellungen bleiben beim Installieren erhalten."):
            import webbrowser
            webbrowser.open(info.url)

    def _handle_tray(self):
        try:
            while True:
                cmd = self._tray_cmds.get_nowait()
                if cmd in ("show", "kill", "quit"):
                    self.deiconify()
                    self.lift()
                    self.focus_force()
                if cmd == "toggle_pause":
                    snap = self.controller.snapshot()
                    if snap and snap.state is EngineState.PAUSED:
                        self.controller.resume()
                    else:
                        self.controller.pause()
                elif cmd == "kill":
                    self.kill_switch()
                elif cmd == "quit":
                    self._quit()
        except queue.Empty:
            pass
        if self.tray is not None:
            now = getattr(self, "_tray_status_at", 0)
            import time
            if time.monotonic() - now > 5:
                self._tray_status_at = time.monotonic()
                snap = self.controller.snapshot()
                if snap:
                    a = snap.account
                    self.tray.set_status(f"TRAID – {snap.state.label} – Depot {fmt_money(a.equity, a.currency)} "
                                         f"({fmt_money(a.net_pnl, a.currency, True)})")
                else:
                    self.tray.set_status("TRAID – bereit")

    # ------------------------------------------------------------------ Aktualisierung
    WEEKDAYS = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")

    def _tick_clock(self):
        """Uhr im Sekundentakt (unabhängig davon, wann zuletzt Kurse kamen)."""
        now = datetime.now().astimezone()
        self.clock_pill.configure(text=f"{self.WEEKDAYS[now.weekday()]} {now:%d.%m.%Y}  {now:%H:%M:%S}")
        view = self.views.get(self.current) if self.current else None
        if view is not None and hasattr(view, "tick"):
            try:
                view.tick()
            except Exception:
                pass
        self.after(1000 - now.microsecond // 1000 % 1000 or 1000, self._tick_clock)

    def _poll(self):
        self._handle_tray()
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
        self.mode_badge.configure(text=mode.label, style=f"Badge.{kind}.TLabel")
        if snap:
            state = snap.state.label
            if self.controller.is_running is False and snap.state in (EngineState.RUNNING, EngineState.PAUSED):
                state = "Beendet"
            self.market_pill.set("Börse offen" if snap.market_open else "Börse geschlossen",
                                 "pos" if snap.market_open else "muted")
            age = (datetime.now(snap.ts.tzinfo) - snap.ts).total_seconds() if snap.ts.tzinfo else 0
            fresh = "gerade eben" if age < 90 else f"vor {int(age // 60)} Min." if age < 3600 else \
                f"um {local(snap.ts, '%H:%M')}"
            self.state_label.configure(text=f"{state} · Kurse {fresh}")
        else:
            self.market_pill.set("Bereit", "muted")
            self.state_label.configure(text="Verbinde …" if self.controller.is_running else "Noch kein Lauf")
        try:
            self.views[self.current].refresh(snap)
        except Exception as exc:  # Anzeige darf nie den Handel stören
            self.state_label.configure(text=f"Anzeigefehler: {exc}")
        self.after(500, self._poll)

    def _notify(self, ev):
        if not self.controller.cfg.autopilot.notify:
            return
        if ev.category == "fill" and not ev.message.startswith("Ausgeführt:"):
            self._toast("Dividende" if "Dividende" in ev.message else "Kapitalmaßnahme", ev.message, "pos")
        elif ev.category == "fill":
            text = ev.message.replace("Ausgeführt: ", "")
            snap = self.controller.snapshot()
            if snap:
                for sym, name in snap.names.items():
                    if f" {sym} " in text and name != sym:
                        text = text.replace(f" {sym} ", f" {name} ({sym}) ")
            self._toast("Ausgeführt", text, "pos" if "Kauf" in ev.message else "neg")
        elif ev.level == "error" or (ev.level == "warn" and ev.category == "risk"):
            self._toast("Achtung", ev.message, "warn", seconds=12)

    def _toast(self, title, text, tone, seconds=8):
        if self.tray is not None and self.state() == "withdrawn":
            self.tray.notify(title, text)        # Fenster ist im Infobereich: Windows-Hinweis statt Fenster
            return
        Toast(self, title, text, self.pal, tone, seconds=seconds)

    def _on_close(self):
        if self.tray is not None and self.controller.is_running:
            self.withdraw()                  # läuft im Infobereich weiter
            if not self._tray_hint_shown:
                self._tray_hint_shown = True
                self.tray.notify("TRAID läuft weiter", "Der Autopilot arbeitet im Hintergrund. Öffnen oder beenden "
                                                       "über das Symbol neben der Uhr.")
            return
        self._quit()

    def _quit(self):
        if self.controller.is_running:
            live = self.controller.cfg.mode_enum is Mode.LIVE
            if not messagebox.askyesno(
                    "Beenden", "Ein Lauf ist aktiv. Beim Beenden wird er gestoppt (Positionen bleiben bestehen"
                    + (", beim Broker weiterhin offen!" if live else "") + "). Wirklich beenden?"):
                return
        self.controller.shutdown()
        if self.tray is not None:
            self.tray.stop()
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
