"""TRAID-Hauptfenster (Tkinter/ttk).

Nur der UI-Thread zeichnet. Die Engine läuft in einem eigenen Worker-Thread;
das Fenster liest alle 500 ms einen unveränderlichen Snapshot und die neuen
Ereignisse aus einer Queue.
"""
from __future__ import annotations

import copy
from datetime import datetime
import queue
from pathlib import Path
import sys
import tkinter as tk
from tkinter import messagebox, ttk

from .. import __version__
from ..config import app_home, base_home, settings_path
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
        try:                       # Version 4.1: Verkäufe nach einem Stufenwechsel nie überraschend mit echtem Geld
            from ..levelswitch import leftover_candidates
            leaving = leftover_candidates(app.controller.store, app.controller.cfg)
        except Exception:
            leaving = []
        if leaving:
            text += ("\n\nStufenwechsel: Diese von TRAID gekauften Werte gehören nicht mehr zu den Einstellungen und "
                     f"werden beim nächsten Handelszeitpunkt verkauft: {', '.join(leaving)}. Deine eigenen Bestände "
                     "beim Broker bleiben unberührt.")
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
                  ("reports", "Berichte", "doc"), ("activity", "Verlauf", "pulse"),
                  ("settings", "Einstellungen", "gear")]
    NAV_EXPERT = [("overview", "Übersicht", "home"), ("dashboard", "Dashboard", "grid"), ("charts", "Charts", "chart"),
                  ("trade", "Handel", "trade"), ("positions", "Positionen", "list"),
                  ("transactions", "Transaktionen", "receipt"), ("strategies", "Strategien & Backtest", "target"),
                  ("timetravel", "Zeitreise", "clock"), ("risk", "Risiko", "shield"), ("compare", "Vergleich", "swap"),
                  ("news", "Nachrichten", "news"), ("reports", "Berichte", "doc"), ("activity", "Aktivität", "pulse"),
                  ("settings", "Einstellungen", "gear")]

    def __init__(self, controller: Controller | None = None, account=None, web=None):
        super().__init__()
        #: neue Oberfläche (Version 4.0): dieses Fenster bleibt unsichtbar und arbeitet im Hintergrund
        self.web_ui = web
        if web is not None:
            self.withdraw()
        first_start = not settings_path().exists()
        self.account = account                    # traid.accounts.Account (None = ohne Konten, z. B. Tests)
        self.logout_requested = False
        self._meta_at = 0.0
        self._known_run: str | None = None
        self._want_trading = False                # Autopilot soll handeln, sobald der Kontolauf geladen ist
        # Vergleich „seit deinem letzten Besuch“: Wert und Zeitpunkt beim letzten Schließen
        self.visit_baseline = (account.last_value, account.last_seen) if account is not None else (None, None)
        self.controller = controller or Controller()
        self.title(f"TRAID – {account.name}" if account else f"TRAID {__version__}")
        self.pal = apply_theme(self, self.controller.cfg.theme)
        self._fit_to_screen()
        self._build()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.bind_all("<Control-Key-1>", lambda e: self.show("overview"))
        self.bind_all("<F5>", lambda e: self.start_run())
        self._poll_id = self.after(300, self._poll)
        self._clock_id = self.after(1000, self._tick_clock)
        self._web_id = self.after(100, self._web_loop) if web is not None else None
        cfg = self.controller.cfg
        self._tray_cmds: "queue.Queue[str]" = queue.Queue()
        self.tray = None
        self._tray_hint_shown = False
        if cfg.extras.tray and sys.platform.startswith("win") and controller is None:
            from .tray import Tray
            tray = Tray(self._tray_cmds)
            if tray.start():
                self.tray = tray
        # Handy-Webseite (nur wenn eingeschaltet): Befehle kommen über eine Warteschlange in den UI-Takt
        self._web_cmds: "queue.Queue[str]" = queue.Queue()
        self.web = None
        if cfg.web.enabled:
            self.after(800, self._start_web_quietly)
        if cfg.extras.update_check and controller is None:
            self.after(5000, lambda: self.check_update(manual=False))
        if account is not None and not account.needs_setup and self.controller.account_mode:
            self.after(700, self._watch)          # Konto öffnen: Bestand und aktuelle Kurse, ohne zu handeln
        if account is not None and account.needs_setup and controller is None:
            # neues Konto: Art und Startkapital stehen fest – der Assistent fragt nur noch den Rest
            self.after(600, lambda: self.open_wizard(start_step=2 if account.mode == "paper" else 1))
        elif first_start and controller is None:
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
        brand = ttk.Label(self.sidebar, text="TRAID", style="Brand.TLabel")
        brand.pack(anchor="w", padx=M)
        if self.account is not None:
            self._build_account_box(M, XL)
            under = self.account_box
        else:
            under = ttk.Label(self.sidebar, text="Autopilot für dein Depot", style="BrandSub.TLabel")
            under.pack(anchor="w", padx=M, pady=(0, XL))
        self.nav_frame = ttk.Frame(self.sidebar, style="Sidebar.TFrame")
        self.nav_frame.pack(fill="x")
        self.nav_buttons = {}
        self.expert_btn = NavItem(self.sidebar, self.pal, "", "panel", self.toggle_expert)
        self.expert_btn.pack(side="bottom", fill="x", pady=(S, 0))
        self.version_label = ttk.Label(self.sidebar, text=f"Version {__version__}", style="SidebarMuted.TLabel")
        self.version_label.pack(side="bottom", anchor="w", padx=M)
        from .widgets import ToolTip
        ToolTip(self.version_label, f"Daten und Protokolle: {app_home()}", lambda: self.pal)
        # im schmalen Fenster ausgeblendet (Seitenleiste nur mit Symbolen) – später an derselben Stelle zurück
        self._wide_only = [brand, under, self.version_label]
        for w in self._wide_only:
            info = dict(w.pack_info())
            info.pop("in", None)
            if w is not self.version_label:
                info["before"] = self.nav_frame
            w._pack_opts = info

        main = ttk.Frame(self)
        main.pack(side="left", fill="both", expand=True)
        header = ttk.Frame(main, padding=(24, 16, 24, 0))
        header.pack(fill="x")
        self.title_label = ttk.Label(header, text="", style="Title.TLabel")
        self.title_label.pack(side="left")
        self.mode_badge = ttk.Label(header, text="", style="Badge.sim.TLabel")
        self.mode_badge.pack(side="right")
        from .components import Pill
        self.clock_pill = Pill(header, self.pal, "", "muted")     # Version 3.6: nicht angezeigt (Windows-Uhr genügt)
        self.market_pill = Pill(header, self.pal, "", "muted")
        self.market_pill.pack(side="right", padx=(16, 16))
        self.state_label = ttk.Label(header, text="", style="MutedBg.TLabel")
        self.state_label.pack(side="right", padx=0)

        # Jede Seite rollt, wenn das Fenster zu klein ist (statt Inhalte unten abzuschneiden)
        from .widgets import ScrollFrame
        self.content_scroll = ScrollFrame(main, self.pal, stretch=True, autohide=True)
        self.content_scroll.pack(fill="both", expand=True)
        self.content = self.content_scroll.inner
        self._compact = False
        self.bind("<Configure>", self._on_resize, add="+")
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

    # ------------------------------------------------------------------ Fenstergröße
    def _fit_to_screen(self):
        """Startgröße nach Bildschirm (passt auch bei 125–150 % Windows-Skalierung), kleine Mindestgröße – jede Seite
        rollt, statt abgeschnitten zu werden."""
        from .theme import px
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        w, h = min(px(1320), sw - 40), min(px(860), sh - 90)
        self.geometry(f"{w}x{h}+{max(0, (sw - w) // 2)}+{max(0, (sh - h) // 3)}")
        self.minsize(min(px(720), sw - 40), min(px(480), sh - 90))

    def _on_resize(self, event):
        if event.widget is not self:
            return
        from .theme import px
        compact = event.width < px(980)
        if compact != self._compact:
            self._set_compact(compact)
        self._size = (event.width, event.height)
        self._apply_density()

    def _want_dense(self) -> bool:
        """Kompakte Darstellung: per Einstellung oder automatisch bei kleinen Fenstern (Laptop 1366×768, 150 %)."""
        from .theme import px
        mode = getattr(self.controller.cfg, "ui_density", "auto")
        if mode in ("kompakt", "normal"):
            return mode == "kompakt"
        w, h = getattr(self, "_size", (self.winfo_width(), self.winfo_height()))
        return h < px(840) or w < px(1180)

    def _apply_density(self, force: bool = False) -> None:
        from .theme import px
        dense = self._want_dense()
        if dense == getattr(self, "_dense", None) and not force:
            return
        self._dense = dense
        for item in (*self.nav_buttons.values(), self.expert_btn):
            item.set_dense(dense)
        ttk.Style(self).configure("Treeview", rowheight=px(22) if dense else px(28))
        for v in self.views.values():
            fn = getattr(v, "on_density", None)
            if fn:
                fn(dense)

    def _set_compact(self, compact: bool):
        """Schmales Fenster: Seitenleiste nur mit Symbolen (Namen erscheinen beim Darüberfahren)."""
        from .theme import px
        self._compact = compact
        self.sidebar.configure(width=px(64) if compact else px(236))
        for item in (*self.nav_buttons.values(), self.expert_btn):
            item.set_compact(compact)
            item.set_dense(getattr(self, "_dense", False))
        for w in getattr(self, "_wide_only", []):
            if compact:
                w.pack_forget()
            else:
                w.pack(**w._pack_opts)
        # Kopfzeile: im schmalen Fenster nur Titel, Börsen und Betriebsart (Uhr und Status überlappten sonst)
        for w, opts in ((self.state_label, {"side": "right", "padx": 0}),):
            if compact:
                w.pack_forget()
            elif not w.winfo_manager():
                w.pack(**opts)

    # ------------------------------------------------------------------ Konto
    def _build_account_box(self, padx: int, gap: int):
        from .components import Pill
        from .theme import XS
        box = ttk.Frame(self.sidebar, style="Sidebar.TFrame")
        box.pack(fill="x", padx=padx, pady=(XS, gap))
        self.account_box = box
        self.account_name = ttk.Label(box, text="", style="SidebarStrong.TLabel")
        self.account_name.pack(anchor="w")
        row = ttk.Frame(box, style="Sidebar.TFrame")
        row.pack(anchor="w", pady=(XS, 0))
        self.account_pill = Pill(row, self.pal, "", "sim")
        self.account_pill.pack(side="left")
        self.account_menu_btn = ttk.Button(row, text="Konto wechseln …", style="Small.TButton",
                                           command=self._account_menu)
        self.account_menu_btn.pack(side="left", padx=(XS * 2, 0))
        self._refresh_account_box()

    def _refresh_account_box(self):
        if self.account is None or not hasattr(self, "account_name"):
            return
        from ..accounts import KIND_LABEL
        mode = self.controller.cfg.mode
        self.account_name.configure(text=self.account.name)
        self.account_pill.set(KIND_LABEL.get(mode, "Simulation"),
                              {"live": "live", "broker_paper": "paper"}.get(mode, "sim"))
        self.title(f"TRAID – {self.account.name}")

    def _account_menu(self):
        menu = tk.Menu(self, tearoff=False)
        menu.add_command(label="Weiteres Konto in neuem Fenster öffnen …", command=self.open_other_account)
        menu.add_command(label="Für den Server exportieren … (läuft dann ohne PC)", command=self.export_for_server)
        if self.web_ui is None:
            menu.add_command(label="Zur neuen Oberfläche wechseln …", command=self.switch_to_new_ui)
        menu.add_separator()
        menu.add_command(label="Abmelden (zur Kontenauswahl)", command=self.logout)
        btn = self.account_menu_btn
        try:
            menu.tk_popup(btn.winfo_rootx(), btn.winfo_rooty() + btn.winfo_height())
        finally:
            menu.grab_release()

    def switch_to_new_ui(self):
        """Klassische Ansicht → neue Oberfläche (Version 4.0): Einstellung merken und neu anmelden."""
        from ..webui.host import set_preference
        set_preference("neu")
        if messagebox.askyesno("Neue Oberfläche", "TRAID startet ab jetzt mit der neuen Oberfläche. Jetzt wechseln? "
                                                   "Der Autopilot hält dafür kurz an; dein Bestand bleibt."):
            self.logout_requested = True
            self._close_account()

    def export_for_server(self):
        """Konto als Datei für einen Server (docs/SERVER.md): dort läuft es rund um die Uhr, auch wenn der PC aus ist."""
        from tkinter import filedialog
        from ..accounts import AccountError, export_account
        if self.account is None:
            return
        path = filedialog.asksaveasfilename(parent=self, title="Konto für den Server exportieren",
                                            defaultextension=".zip", initialfile=f"{self.account.id}.zip",
                                            filetypes=[("TRAID-Konto", "*.zip")])
        if not path:
            return
        try:
            export_account(self.account.id, Path(path))
        except (AccountError, OSError) as exc:
            messagebox.showerror("Export", f"Export fehlgeschlagen: {exc}", parent=self)
            return
        stop = messagebox.askyesno(
            "Konto auf dem Server weiterführen",
            f"Gespeichert: {path}\n\nSo geht es weiter (Anleitung: docs/SERVER.md):\n"
            "1. Datei auf den Server kopieren\n"
            f"2. python -m traid konto-import {Path(path).name}\n"
            f"3. Dienst starten: sudo systemctl enable --now traid@{self.account.id}\n\n"
            "Autopilot hier am PC jetzt anhalten? (Empfohlen – sonst laufen zwei Depots auseinander. Kontostand und "
            "Kurse bleiben hier sichtbar.)", parent=self)
        if stop and self.controller.is_running:
            self._want_trading = False
            self.controller.pause()
            self._toast("Läuft jetzt auf dem Server", "Der Autopilot ist hier am PC angehalten.", "sim")

    def open_other_account(self):
        from ..accounts import launch_window
        try:
            launch_window(None)
        except Exception as exc:
            messagebox.showerror("Weiteres Konto", f"Neues Fenster konnte nicht gestartet werden: {exc}")

    def logout(self):
        if self.controller.is_running and not messagebox.askyesno(
                "Abmelden", "Der Autopilot läuft. Beim Abmelden hört er auf zu handeln – dein Bestand bleibt im Konto "
                            "gespeichert und ist beim nächsten Anmelden wieder da. Abmelden?"):
            return
        self.logout_requested = True
        self._close_account()

    def _remember_account(self, snap=None) -> None:
        """Wert und plus/minus für die Kontenauswahl merken."""
        if self.account is None:
            return
        snap = snap if snap is not None else self.controller.snapshot()
        try:
            from .. import accounts as acc
            if snap is not None:
                acc.update_snapshot(self.account.id, value=snap.account.equity, pnl=snap.account.net_pnl)
            else:
                acc.update_snapshot(self.account.id)
        except Exception:
            pass

    def _build_nav(self):
        from .components import NavItem
        for w in self.nav_frame.winfo_children():
            w.destroy()
        self.nav_buttons = {}
        expert = self.controller.cfg.ui_expert
        self.nav_labels = {key: label for key, label, _ in (self.NAV_EXPERT if expert else self.NAV_SIMPLE)}
        for key, label, icon_name in (self.NAV_EXPERT if expert else self.NAV_SIMPLE):
            b = NavItem(self.nav_frame, self.pal, label, icon_name, lambda k=key: self.show(k))
            b.pack(fill="x", pady=1)
            if getattr(self, "_compact", False):
                b.set_compact(True)
            if getattr(self, "_dense", False):
                b.set_dense(True)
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

    def open_wizard(self, start_step: int = 0):
        ctl = self.controller
        if ctl.is_running:
            if not ctl.account_mode:
                messagebox.showinfo("Einrichten", "Bitte zuerst den Autopiloten mit „Stopp“ anhalten – dein Bestand "
                                                  "bleibt beim Broker.\n\nNur die Stufe ändern geht auch im laufenden "
                                                  "Betrieb: „Stufe wechseln …“.")
                return
            # Konto (Simulation): kurz anhalten statt „Alles verkaufen“ – Bestand und Kasse bleiben (Version 4.1)
            snap = ctl.snapshot()
            trade = snap is not None and snap.state is EngineState.RUNNING
            ctl.stop(flatten=False)
            self._when_stopped(lambda: self._run_wizard(start_step, reload_trade=trade))
            return
        self._run_wizard(start_step)

    def _when_stopped(self, then, tries: int = 0) -> None:
        if self.controller.is_running and tries < 150:
            self.after(200, lambda: self._when_stopped(then, tries + 1))
            return
        then()

    def _run_wizard(self, start_step: int = 0, reload_trade: bool | None = None):
        if self.web_ui is not None:
            self.deiconify()                     # Assistent braucht ein sichtbares Hauptfenster
        dlg = SetupWizard(self, start_step=start_step)
        self.wait_window(dlg)
        if self.web_ui is not None and self._web_window_alive():
            self.withdraw()
        if dlg.result and self.account is not None:
            from .. import accounts as acc
            acc.update_snapshot(self.account.id, seen=False, needs_setup=False)
            self.account = acc.get_account(self.account.id) or self.account
            self._refresh_account_box()
        if dlg.result:
            self.settings_view.load_from_config()
            self.strategy_view.load_from_config()
            self.show("overview")
            self.start_run()
        elif reload_trade is not None and self.controller.account_mode:
            self._reload_account(reload_trade)  # abgebrochen: Depot wieder laden – wie vorher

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
        self.after_idle(lambda: self._apply_density(force=True))   # Zeilenhöhe nach dem Theme wieder kompakt
        self.clock_pill.set_palette(self.pal)
        self.market_pill.set_palette(self.pal)
        for item in (*self.nav_buttons.values(), self.expert_btn):
            item.set_palette(self.pal)
        self.content_scroll.set_palette(self.pal)
        if hasattr(self, "account_pill"):
            self.account_pill.set_palette(self.pal)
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
        if self.controller.account_mode:
            self._start_account_trading()
            return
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

    def _watch(self):
        """Konto geöffnet: Bestand laden und Kurse verfolgen (pausiert, kein Handel)."""
        err = self.controller.watch()
        if err:
            self.state_label.configure(text=f"Konto konnte nicht geladen werden: {err}")

    def _start_account_trading(self):
        """Autopilot starten: Kontolauf laden (falls noch nicht geschehen) und handeln lassen."""
        if self.controller.is_running:
            snap = self.controller.snapshot()
            if snap is not None and snap.state is EngineState.PAUSED:
                self.controller.resume()
            else:
                self._want_trading = True         # lädt gerade – handeln, sobald der Bestand geprüft ist
            return
        err = self.controller.start()
        if err:
            messagebox.showerror("Start", err)
            return
        self._want_trading = True                 # fortgesetzter Kontolauf startet pausiert -> dann handeln

    def stop_run(self):
        if self.controller.account_mode:
            # Konto: Autopilot anhalten, Bestand und Kursverfolgung bleiben – wie ein echtes Depot
            self._want_trading = False
            self.controller.pause()
            self._toast("Autopilot angehalten", "TRAID kauft und verkauft nicht mehr. Dein Bestand bleibt im Konto, "
                                                "die Kurse werden weiter verfolgt.", "sim")
            return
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
            info, msg = check(base_home(), force=manual)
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
                if cmd == "show" and self.web_ui is not None:
                    self._reopen_web_window()
                    continue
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
        self._clock_id = self.after(1000 - now.microsecond // 1000 % 1000 or 1000, self._tick_clock)

    # ------------------------------------------------------------------ Handy-Webseite
    def restart_web(self) -> tuple[bool, str]:
        """Server passend zu den Einstellungen (neu) starten oder beenden. Gibt (ok, Adresse oder Fehler) zurück."""
        from ..config import active_account
        from ..webapp import MobileServer, build_status, default_port
        if self.web is not None:
            self.web.stop()
            self.web = None
        web = self.controller.cfg.web
        if not web.enabled:
            return True, "aus"
        port = web.port or default_port(active_account())
        try:
            server = MobileServer(port, web.token, lambda: build_status(self), self._web_command)
        except ValueError as exc:
            return False, str(exc)
        ok, message = server.start()
        if ok:
            self.web = server
        return ok, message

    def _start_web_quietly(self):
        ok, message = self.restart_web()
        # die Adresse enthält den Zugangscode – deshalb nicht ins Protokoll (Diagnosepakete werden weitergegeben)
        self.controller._push("info" if ok else "warn", "system",
                              f"Handy-Webseite läuft auf Port {self.web.port} – Adresse unter Einstellungen → "
                              "Benachrichtigungen" if ok else f"Handy-Webseite: {message}")

    def _web_command(self, cmd: str) -> tuple[bool, str]:
        """Aus dem Server-Thread: nur prüfen und einreihen – ausgeführt wird im UI-Takt (_handle_web)."""
        snap = self.controller.snapshot()
        if cmd == "resume":
            if self.controller.cfg.mode != "paper":
                return False, "Echtgeld und Demokonto nur am PC starten – zur Sicherheit."
            if snap is not None and snap.state is EngineState.RUNNING:
                return True, "Der Autopilot arbeitet bereits."
        if cmd == "pause" and (snap is None or snap.state is not EngineState.RUNNING):
            return True, "Der Autopilot ist schon aus."
        self._web_cmds.put(cmd)
        return True, {"pause": "Autopilot wird angehalten …", "resume": "Autopilot wird fortgesetzt …",
                      "notify_on": "Benachrichtigungen sind wieder an.",
                      "notify_off": "Benachrichtigungen sind stumm."}[cmd]

    def _handle_web(self):
        try:
            while True:
                cmd = self._web_cmds.get_nowait()
                if cmd == "pause":
                    self._want_trading = False
                    self.controller.pause()
                    self._toast("Autopilot angehalten", "Über die Handy-Webseite angehalten. Dein Bestand bleibt, "
                                                        "die Kurse werden weiter verfolgt.", "sim")
                elif cmd == "resume" and self.controller.cfg.mode == "paper":
                    if self.controller.account_mode:
                        self._start_account_trading()
                    elif self.controller.is_running:
                        self.controller.resume()
                    else:
                        self.start_run(auto=True)
                elif cmd in ("notify_on", "notify_off"):
                    cfg = copy.deepcopy(self.controller.cfg)
                    cfg.notify.paused = cmd == "notify_off"
                    self.controller.save(cfg)
                    if "settings" in self.views:
                        self.views["settings"].v["nt_paused"].set(cfg.notify.paused)
        except queue.Empty:
            pass

    def _poll(self):
        self._handle_tray()
        self._handle_web()
        try:
            while True:
                ev = self.controller.events.get_nowait()
                self.activity_view.add(ev)
                if self.web_ui is not None:
                    self.web_ui.add_event(ev)
                if ev.level == "error" and ev.category in ("system", "risk"):
                    self.bell()
                self._notify(ev)
        except queue.Empty:
            pass
        snap = self.controller.snapshot()
        cfg = self.controller.cfg
        if snap is not None and snap.run_id and snap.run_id != self._known_run:
            self._known_run = snap.run_id
            self.controller.remember_account_run(snap.run_id)
        if self._want_trading and snap is not None:
            if snap.state is EngineState.PAUSED:
                self.controller.resume()
            if snap.state in (EngineState.PAUSED, EngineState.RUNNING):
                self._want_trading = False       # nur einmal – späteres Pausieren durch dich bleibt bestehen
        mode = snap.mode if snap else cfg.mode_enum
        kind = {Mode.LIVE: "live", Mode.BROKER_PAPER: "paper"}.get(mode, "sim")
        self.mode_badge.configure(text=mode.label, style=f"Badge.{kind}.TLabel")
        if snap:
            state = snap.state.label
            if self.controller.account_mode and snap.state is EngineState.PAUSED:
                state = "Autopilot aus – Kurse werden verfolgt"
            if self.controller.is_running is False and snap.state in (EngineState.RUNNING, EngineState.PAUSED):
                state = "Beendet"
            from .. import exchanges
            venues = exchanges.summary(list(snap.names))
            if venues:
                self.market_pill.set("  ·  ".join(f"{name} {state}" for name, _, state in venues[:3]), "muted")
            else:
                self.market_pill.set("Börse offen" if snap.market_open else "Börse geschlossen", "muted")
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
        import time
        if self.account is not None and snap is not None and time.monotonic() - self._meta_at > 60:
            self._meta_at = time.monotonic()
            self._remember_account(snap)
        self._poll_id = self.after(500, self._poll)

    def _notify(self, ev):
        if not self.controller.cfg.autopilot.notify:
            return
        if ev.category == "fill" and not ev.message.startswith("Ausgeführt:"):
            self._toast("Dividende" if "Dividende" in ev.message else "Kapitalmaßnahme", ev.message, "pos")
        elif ev.category == "fill":
            from .simple_overview import fill_toast
            nice = fill_toast(ev.data or {}, self.controller.snapshot())
            title, text = nice or ("Ausgeführt", ev.message.replace("Ausgeführt: ", ""))
            self._toast(title, text, "info", replace=True)
        elif ev.category == "alert":
            self._toast("Alarm", ev.message.replace("Alarm: ", ""), "warn", seconds=15)
        elif ev.level == "error" or (ev.level == "warn" and ev.category == "risk"):
            self._toast("Achtung", ev.message, "warn", seconds=12)

    def _toast(self, title, text, tone, seconds=8, replace=False):
        if self.web_ui is not None:              # neue Oberfläche zeigt den Hinweis; verdeckt: Windows-Hinweis
            self.web_ui.toast(title, text, tone)
            if self.tray is not None and self.web_ui.page_hidden():
                self.tray.notify(title, text)
            return
        if self.tray is not None and self.state() == "withdrawn":
            self.tray.notify(title, text)        # Fenster ist im Infobereich: Windows-Hinweis statt Fenster
            return
        Toast(self, title, text, self.pal, tone, seconds=seconds, replace=replace)

    # ------------------------------------------------------------------ neue Oberfläche (Version 4.0)
    def _web_window_alive(self) -> bool:
        win = getattr(self.web_ui, "window", None) if self.web_ui is not None else None
        return win is not None and win.alive()

    def _web_loop(self):
        """Befehle der neuen Oberfläche alle 100 ms ausführen; Fenster geschlossen → wie „Schließen“."""
        try:
            self.web_ui.process(self)
            win = self.web_ui.window
            if win is not None and not win.alive() and not getattr(self, "_web_closed_handled", False):
                self._web_closed_handled = True
                self._web_window_closed()
        except Exception:
            import logging
            logging.getLogger("traid.ui").exception("Takt der neuen Oberfläche")
        try:
            if self.winfo_exists():
                self._web_id = self.after(100, self._web_loop)
        except tk.TclError:                       # Fenster wurde eben geschlossen
            pass

    def _web_window_closed(self):
        if self.tray is not None and self.controller.is_running:
            self.tray.notify("TRAID läuft weiter", "Der Autopilot arbeitet im Hintergrund. Öffnen oder beenden über "
                                                   "das Symbol neben der Uhr.")
            return
        self._close_account()

    def _reopen_web_window(self):
        from ..webui.window import open_window
        if self._web_window_alive():
            self.web_ui.window.focus()
            return
        win = open_window(self.web_ui.url, self.web_ui)
        if win is None:                          # Fenster geht nicht mehr auf: klassische Ansicht zeigen
            self.deiconify()
            self.lift()
            return
        self.web_ui.window = win
        self._web_closed_handled = False

    def stop_file_exists(self) -> bool:
        return (app_home() / "STOP").exists()

    def web_command(self, name: str, p: dict) -> tuple[int, dict]:
        """Befehl der neuen Oberfläche – läuft im Takt dieses Fensters (wie ein Knopfdruck)."""
        ctl = self.controller
        cfg = ctl.cfg
        if name == "autopilot":
            action = p.get("action")
            if action == "pause":
                self._want_trading = False
                ctl.pause()
                return 200, {"message": "Autopilot angehalten. Dein Bestand bleibt, die Kurse werden weiter verfolgt."}
            if action != "start":
                return 400, {"error": "unbekannt"}
            if cfg.mode_enum is not Mode.PAPER:
                # Echtgeld/Demokonto: Bestätigung mit „ECHTGELD“, Häkchen und PIN wie bisher im klassischen Fenster
                self.deiconify()
                self.lift()
                self.focus_force()
                self.after(50, self.start_run)
                return 202, {"message": "Bitte den Start im Fenster „TRAID – klassisch“ bestätigen (Echtgeld-Schutz)."}
            if self.stop_file_exists():
                (app_home() / "STOP").unlink(missing_ok=True)       # Simulation: Not-Aus ohne PIN aufheben
            if ctl.account_mode:
                if ctl.is_running:
                    snap = ctl.snapshot()
                    if snap is not None and snap.state is EngineState.PAUSED:
                        ctl.resume()
                    else:
                        self._want_trading = True
                    return 200, {"message": "Autopilot arbeitet."}
                err = ctl.start()
                if err:
                    return 409, {"error": err}
                self._want_trading = True
                return 200, {"message": "Autopilot startet …"}
            err = ctl.start(resume_run_id=(ctl.resumable_run() or {}).get("id"))
            return (409, {"error": err}) if err else (200, {"message": "Autopilot startet …"})
        if name == "notaus":
            ctl.kill()
            return 200, {"message": "NOT-AUS ausgelöst: Aufträge storniert, Positionen werden geschlossen."}
        if name == "settings":
            return self._web_settings(p)
        if name == "level":
            code, message = self.web_level(str(p.get("key", "")))
            return code, ({"message": message} if code in (200, 202) else {"error": message})
        if name == "expert":
            self.set_expert(bool(p.get("on")))
            on = bool(ctl.cfg.ui_expert)
            return 200, {"expert": on, "message": "Expertenansicht an." if on else "Expertenansicht aus."}
        if name == "trade":
            return self._web_trade(p)
        if name == "assets":
            return self._web_assets(p)
        if name == "alerts":
            new = copy.deepcopy(cfg)
            try:
                from ..alerts import clean_alerts
                new.alerts = clean_alerts(p.get("alerts") or [])
            except ValueError as exc:
                return 400, {"error": str(exc)}
            errors = ctl.save(new)
            return (400, {"error": "; ".join(errors)}) if errors else (200, {"message": "Alarme gespeichert."})
        if name == "classic":
            page = str(p.get("page") or "")
            self.deiconify()
            self.lift()
            self.focus_force()
            if page in self.views:
                if page not in self.nav_buttons and not cfg.ui_expert:
                    self.toggle_expert()
                self.show(page)
            return 200, {"message": "Klassische Ansicht geöffnet."}
        if name == "logout":
            self.logout_requested = True
            self.after(50, self._close_account)
            return 200, {"message": "Abgemeldet."}
        if name == "quit":
            self.after(50, self._close_account)
            return 200, {"message": "TRAID wird beendet."}
        if name == "report":
            kind = p.get("kind", "tag")
            if kind == "tag":
                ok, msg = ctl.make_report()
            else:
                ok, msg = ctl.make_period_report("woche" if kind == "woche" else "monat")
            if not ok:
                return 409, {"error": msg}
            from ..report import reports_dir
            try:
                rel = Path(msg).resolve().relative_to(reports_dir().resolve()).as_posix()
            except ValueError:
                rel = ""
            return 200, {"name": rel, "message": "Bericht erstellt."}
        if name in ("reports/open", "folder"):
            from .views_reports import open_path
            from ..report import reports_dir
            if name == "folder":
                target = {"berichte": reports_dir(), "daten": app_home()}.get(p.get("which"), reports_dir())
            else:
                target = self.web_ui.report_path(str(p.get("name", "")))
                if target is None:
                    return 404, {"error": "Bericht nicht gefunden."}
            open_path(target)
            return 200, {"message": "Geöffnet."}
        return 404, {"error": "unbekannt"}

    def _reload_account(self, trade: bool, tries: int = 0) -> None:
        if self.controller.is_running and tries < 150:
            self.after(200, lambda: self._reload_account(trade, tries + 1))
            return
        err = self.controller.watch()
        if err:
            self._toast("Konto neu laden", err, "warn")
        elif trade:
            self._want_trading = True            # handelt weiter, sobald der Bestand geprüft ist

    # ------------------------------------------------------------------ Stufe wechseln (Version 4.1)
    def switch_level(self, key: str, live_confirmed: bool = False, saved: bool = False) -> tuple[int, str]:
        """Stufe wechseln, ohne alles zu verkaufen: speichern und das Depot mit derselben Kasse neu laden.

        Gemeinsame Werte bleiben, Werte der alten Stufe verkauft TRAID zum nächsten Handelszeitpunkt, gehandelt werden
        nur die Unterschiede (traid/levelswitch.py, traid/engine.py). Läuft nichts, gilt die Stufe ab dem nächsten
        Start. Echtes Geld nur mit ``live_confirmed`` (ECHTGELD-Bestätigung im klassischen Fenster).
        Rückgabe: (HTTP-Status, Meldung) – auch für die neue Oberfläche."""
        from ..config import OFFERED_PRESETS
        from ..levelswitch import current_level, level_title, with_level
        ctl = self.controller
        if key not in OFFERED_PRESETS:
            return 400, "Unbekannte Stufe."
        if not saved and current_level(ctl.cfg) == key:
            return 200, f"„{level_title(key)}“ ist schon eingestellt."
        return self.switch_config(None if saved else with_level(ctl.cfg, key), f"Stufe „{level_title(key)}“",
                                  "nicht zur neuen Stufe gehört", live_confirmed)

    def switch_config(self, new_cfg, title: str, leaving: str = "nicht mehr dazugehört",
                      live_confirmed: bool = False) -> tuple[int, str]:
        """Neue Handelseinstellungen übernehmen, ohne alles zu verkaufen (Stufe oder eigene Häkchen, Version 4.2).
        ``new_cfg`` None = schon gespeichert. Läuft das Depot, wird es mit derselben Kasse neu geladen."""
        ctl = self.controller
        snap = ctl.snapshot()
        running = ctl.is_running
        trading = running and snap is not None and snap.state is EngineState.RUNNING
        if running and ctl.cfg.mode_enum is Mode.LIVE and not live_confirmed:
            return 403, "Echtes Geld: Änderung nur mit ECHTGELD-Bestätigung im klassischen Fenster."
        if new_cfg is not None:
            errors = ctl.save(new_cfg)
            if errors:
                return 400, "; ".join(errors)
        self._settings_changed()
        if not running:
            return 200, f"{title} gespeichert – gilt ab dem nächsten Start des Autopiloten."
        ctl.stop(flatten=False)
        if ctl.account_mode:
            self.after(300, lambda: self._reload_account(trading))
        else:
            self.after(300, lambda: self._restart_after_level(trading, live_confirmed))
        return 200, (f"{title} eingestellt. Dein Bestand bleibt – TRAID verkauft nur, was {leaving}, und handelt "
                     "sonst nur die Unterschiede.")

    # ------------------------------------------------------------------ Expertenansicht der neuen Oberfläche (4.2)
    def set_expert(self, on: bool) -> None:
        cfg = self.controller.cfg
        if bool(cfg.ui_expert) == bool(on):
            return
        self.toggle_expert()                       # speichert, baut die klassische Navigation neu

    def _web_trade(self, p: dict) -> tuple[int, dict]:
        """Handel von Hand aus der neuen Oberfläche. Echtes Geld: klassisches Fenster mit ECHTGELD-Rückfrage."""
        from decimal import Decimal
        from ..engine import ManualOrderRequest
        from ..models import OrderType
        from .wizard import parse_amount
        ctl = self.controller
        symbol = str(p.get("symbol", "")).strip().upper()
        action, unit = str(p.get("action", "buy")), str(p.get("unit", "amount"))
        if not symbol or len(symbol) > 24 or action not in ("buy", "sell", "short", "cover") \
                or unit not in ("amount", "qty"):
            return 400, {"error": "Auftrag unvollständig."}
        try:
            value = Decimal(str(parse_amount(str(p.get("value", "")))))
            limit = Decimal(str(parse_amount(str(p["limit"])))) if str(p.get("limit") or "").strip() else None
        except (ValueError, ArithmeticError):
            return 400, {"error": "Bitte eine gültige Zahl eingeben (z. B. 500 oder 0,5)."}
        if value <= 0 or (limit is not None and limit <= 0):
            return 400, {"error": "Bitte einen Betrag größer als 0 eingeben."}
        if ctl.cfg.mode_enum is Mode.LIVE:
            self.after(50, lambda: self._open_classic_trade(symbol, action, unit, value))
            return 202, {"message": "Echtes Geld: Bitte den Auftrag im klassischen Fenster prüfen und bestätigen."}
        if not ctl.is_running or ctl.snapshot() is None:
            return 409, {"error": "Das Konto wird noch geladen – bitte gleich noch einmal versuchen."}
        req = ManualOrderRequest(symbol=symbol, action=action, qty=value if unit == "qty" else None,
                                 amount=value if unit == "amount" else None,
                                 order_type=OrderType.LIMIT if limit else OrderType.MARKET, limit_price=limit)
        ok, msg = ctl.manual_order(req)
        if not ok:
            return 409, {"error": msg}
        text = {"ausgeführt": "Ausgeführt.", "übermittelt": "Übermittelt – wird ausgeführt, sobald die Börse offen "
                                                             "ist bzw. das Limit erreicht ist."}.get(msg, msg)
        return 200, {"message": text}

    def _open_classic_trade(self, symbol: str, action: str, unit: str, value) -> None:
        """Echtes Geld: Handel-Seite der klassischen Ansicht vorausgefüllt öffnen – senden erst nach Rückfrage dort."""
        self.deiconify()
        self.lift()
        if not self.controller.cfg.ui_expert:
            self.toggle_expert()
        self.show("trade")
        view = self.views["trade"]
        view.symbol.set(symbol)
        view.action.set(action)
        view.qty_mode.set(unit)
        view.qty.set(format(value.normalize(), "f").replace(".", ","))     # 50 statt 50,0

    def _web_assets(self, p: dict) -> tuple[int, dict]:
        """Häkchen „was der Autopilot kaufen darf“ übernehmen (wie Stufenwechsel: Bestand bleibt)."""
        from ..webui.bridge import selection_config
        ctl = self.controller
        new_cfg, err = selection_config(ctl.cfg, p)
        if err:
            return 400, {"error": err}
        if ctl.cfg.mode_enum is not Mode.PAPER:
            def classic():
                self.deiconify()
                self.lift()
                if not ctl.cfg.ui_expert:
                    self.toggle_expert()
                self.show("settings")
            self.after(50, classic)
            return 202, {"message": "Broker-Konto: Bitte in der klassischen Ansicht unter Einstellungen ändern – "
                                    "geschützt mit deiner PIN."}
        if new_cfg.autopilot == ctl.cfg.autopilot:
            return 200, {"message": "Diese Auswahl ist schon eingestellt."}
        from ..levelswitch import current_level, level_title
        key = current_level(new_cfg)
        title = f"Stufe „{level_title(key)}“" if key else "Neue Auswahl"
        code, message = self.switch_config(new_cfg, title)
        return code, ({"message": message} if code == 200 else {"error": message})

    def _restart_after_level(self, trading: bool, live_confirmed: bool, tries: int = 0) -> None:
        """Broker-Konto nach dem Stufenwechsel wieder anlaufen lassen – angehalten, wenn es vorher angehalten war."""
        if self.controller.is_running and tries < 150:
            self.after(200, lambda: self._restart_after_level(trading, live_confirmed, tries + 1))
            return
        err = self.controller.start(live_confirmed=live_confirmed, paused=not trading)
        if err:
            self._toast("Stufenwechsel", f"Neustart fehlgeschlagen: {err}", "warn", seconds=12)

    def _settings_changed(self) -> None:
        """Nach geänderten Einstellungen: Ansichten und Kontenauswahl auf den neuen Stand bringen."""
        for view in (getattr(self, "settings_view", None), getattr(self, "strategy_view", None)):
            try:
                if view is not None:
                    view.load_from_config()
            except Exception:
                pass
        if self.account is not None:
            from .. import accounts as acc
            self.account = acc.get_account(self.account.id) or self.account
            try:
                self._refresh_account_box()
            except Exception:
                pass

    def open_level_switch(self, preselect: str | None = None) -> None:
        """Klassisches Fenster: Stufe mit Vorschau wählen (auch aus der neuen Oberfläche für Broker-Konten)."""
        from .level_dialog import LevelSwitchDialog
        from ..levelswitch import current_level, level_title, with_level
        if self.web_ui is not None:
            self.deiconify()
            self.lift()
        dlg = LevelSwitchDialog(self, preselect)
        if self.web_ui is not None and self._web_window_alive():
            self.withdraw()
        key = dlg.result
        if not key:
            return
        ctl = self.controller
        if ctl.cfg.mode_enum is Mode.LIVE and ctl.is_running:
            # erst speichern (die Bestätigung zeigt so die neue Stufe), dann ECHTGELD bestätigen – sonst zurück
            old = copy.deepcopy(ctl.cfg)
            before = current_level(old)
            errors = ctl.save(with_level(ctl.cfg, key))
            if errors:
                messagebox.showerror("Stufe wechseln", "Bitte korrigieren:\n\n- " + "\n- ".join(errors), parent=self)
                return
            if not LiveConfirmDialog(self).result:
                ctl.save(old)
                self._settings_changed()
                self._toast("Stufenwechsel abgebrochen", f"Es bleibt bei „{level_title(before)}“.", "sim")
                return
            code, message = self.switch_level(key, live_confirmed=True, saved=True)
        else:
            code, message = self.switch_level(key)
        self._toast("Stufe gewechselt" if code == 200 else "Stufe wechseln", message,
                    "pos" if code == 200 else "warn", seconds=10)

    def web_level(self, key: str) -> tuple[int, str]:
        """Stufe wechseln aus der neuen Oberfläche: Simulation direkt, Broker-Konten im klassischen Fenster (PIN,
        bei echtem Geld zusätzlich ECHTGELD-Bestätigung) – die neue Oberfläche startet nie selbst echtes Geld."""
        from ..config import OFFERED_PRESETS
        if key not in OFFERED_PRESETS:
            return 400, "Unbekannte Stufe."
        if self.controller.cfg.mode_enum is not Mode.PAPER:
            self.after(50, lambda: self.open_level_switch(key))
            return 202, "Bitte im klassischen Fenster bestätigen (Broker-Konto, mit PIN-Schutz)."
        return self.switch_level(key)

    def _web_settings(self, p: dict) -> tuple[int, dict]:
        ctl = self.controller
        if "level" in p:
            # Stufe wechseln (Version 4.1): eigener Weg, damit nichts anderes dabei überschrieben wird
            code, message = self.web_level(str(p["level"]))
            if code not in (200, 202):
                return code, {"error": message}
            if len(p) == 1:
                return code, {"message": message}
        cfg = copy.deepcopy(ctl.cfg)
        if "notify" in p and isinstance(p["notify"], dict):
            n = p["notify"]
            for key, attr in (("trades", "trades"), ("problems", "problems"), ("daily", "daily_report"),
                              ("paused", "paused")):
                if key in n:
                    setattr(cfg.notify, attr, bool(n[key]))
        if "theme" in p and p["theme"] in ("light", "dark", "system", "hell", "dunkel"):
            cfg.theme = {"hell": "light", "dunkel": "dark"}.get(p["theme"], p["theme"])
        errors = ctl.save(cfg)
        if errors:
            return 400, {"error": "; ".join(errors)}
        if self.account is not None:
            from .. import accounts as acc
            self.account = acc.get_account(self.account.id) or self.account
        try:
            self.apply_theme(cfg.theme)
        except Exception:
            pass
        return 200, {"message": "Gespeichert."}

    def _on_close(self):
        if self.web_ui is not None and self._web_window_alive():
            self.withdraw()                      # klassische Ansicht zu – die neue Oberfläche bleibt offen
            return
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
        self._close_account()

    def _close_account(self):
        # geplante Aktualisierungen abbrechen – sonst laufen sie nach dem Schließen ins Leere
        for aid in (getattr(self, "_poll_id", None), getattr(self, "_clock_id", None),
                    getattr(self, "_web_id", None)):
            if aid:
                try:
                    self.after_cancel(aid)
                except tk.TclError:
                    pass
        self._remember_account()
        if getattr(self, "web", None) is not None:
            self.web.stop()
            self.web = None
        self.controller.shutdown()
        if self.tray is not None:
            self.tray.stop()
        self.destroy()


def main(account_id: str | None = None, classic: bool | None = None) -> None:
    """Start: Kontenauswahl (Anmelde-Fenster), dann das Hauptfenster des gewählten Kontos.

    Version 4.0: Standard ist die neue Oberfläche im eigenen Fenster (traid/webui). Geht sie nicht auf – oder ist
    „klassisch“ gewählt (``--klassisch`` oder Einstellung) –, startet die klassische Ansicht wie bisher.
    Mit ``account_id`` (Kommandozeile ``--konto``, z. B. aus „Weiteres Konto öffnen“) direkt dieses Konto. Nach
    „Abmelden“ erscheint wieder die Kontenauswahl."""
    import logging
    from .. import accounts as acc
    from ..config import set_active_account
    log = logging.getLogger("traid.ui")
    if sys.platform.startswith("win"):
        try:  # scharfe Darstellung bei 125/150 % Skalierung
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    if account_id is None:
        set_active_account(None)
        setup_logging()
        try:
            moved = acc.migrate_legacy()
            if moved is not None:
                log.info("Bisheriges Depot als Konto „%s“ (%s) übernommen", moved.name, moved.id)
        except Exception:
            log.exception("Übernahme des bisherigen Depots fehlgeschlagen")
    if classic is None:
        from ..webui.host import preference
        classic = preference() == "klassisch"
    if not classic:
        try:
            from ..webui.host import run as run_web
            if run_web(account_id):
                return
            log.info("Neue Oberfläche nicht verfügbar – klassische Ansicht")
        except Exception:
            log.exception("Neue Oberfläche fehlgeschlagen – klassische Ansicht")
    while True:
        if account_id is None:
            from .login import pick_account
            account_id = pick_account()
            if account_id is None:
                return
        lock = acc.AccountLock(account_id)
        if not lock.acquire():
            _info_box("Schon geöffnet", "Dieses Konto ist bereits in einem anderen TRAID-Fenster geöffnet.")
            account_id = None
            continue
        try:
            set_active_account(account_id)
            setup_logging()
            app = TraidApp(account=acc.get_account(account_id))
            app.mainloop()
            logout = getattr(app, "logout_requested", False)
            # geschlossenes Fenster im Hauptthread aufräumen (Tk darf nicht aus einem Engine-Thread entsorgt werden)
            del app
            import gc
            gc.collect()
        finally:
            lock.release()
        if not logout:
            return
        account_id = None
        set_active_account(None)
        setup_logging()
        from ..webui.host import preference
        if preference() == "neu":                     # „Zur neuen Oberfläche wechseln“
            main(None, classic=False)
            return


def _info_box(title: str, text: str) -> None:
    root = tk.Tk()
    root.withdraw()
    messagebox.showinfo(title, text, parent=root)
    root.destroy()


if __name__ == "__main__":
    main()
