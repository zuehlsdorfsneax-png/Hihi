"""Einfache Ansichten: Übersicht in Alltagssprache und Kurs-Charts mit Kauf-/Verkaufsmarkierungen."""
from __future__ import annotations

import tkinter as tk
from datetime import datetime
from tkinter import messagebox, ttk

from ..engine import EngineState
from ..models import Side
from ..money import fmt_money, fmt_pct
from . import texts
from .views_main import View, local
from .theme import L, M, S, XS, px, type_font, ui_font
from .widgets import PriceChart, ScrollFrame, ToolTip


class OverviewView(View):
    title = "Übersicht"

    def __init__(self, parent, app):
        super().__init__(parent, app)
        from .components import HoldingsTable, InfoBar, Segmented, Sparkline, StatCard, TradeList
        from .simple_overview import SimpleOverview
        # Version 3.6: nur noch EINE Übersicht (früher Umschalter „Einfach/Genau“ – zwei Schalter für dieselbe Frage
        # neben der Expertenansicht waren verwirrend). Alle Kennzahlen: Expertenansicht → Dashboard.
        modebar = ttk.Frame(self)
        self.mode = Segmented(modebar, app.pal, [("einfach", "Einfach"), ("genau", "Genau")], "einfach",
                              self._set_mode)
        self.simple = SimpleOverview(self, app)
        self.detail = ttk.Frame(self)
        # unten fest: Knopfleiste (zuerst packen, damit sie nie abgeschnitten wird); darüber eine rollbare Seite –
        # bei kleinen Fenstern oder 125–150 % Windows-Skalierung wird gerollt statt gequetscht
        bar = ttk.Frame(self.detail)
        bar.pack(side="bottom", fill="x", pady=(12, 0))
        self.page = ScrollFrame(self.detail, app.pal, stretch=True, autohide=True)
        self.page.pack(fill="both", expand=True)
        body = self.page.inner
        # Hinweisleiste (wie die InfoBar von Windows 11): Farbe nur, wenn es etwas zu beachten gibt
        self.status = InfoBar(body, app.pal)
        self.status.pack(fill="x")
        top = ttk.Frame(body)
        top.pack(fill="x", pady=(M, 0))
        big = tk.Frame(top, bg=app.pal["panel"], highlightbackground=app.pal["border"], highlightthickness=1)
        self.big = big
        inner = tk.Frame(big, bg=app.pal["panel"], padx=L + 4, pady=M)
        inner.pack(side="left", fill="both", expand=True)
        self.big_inner = inner
        self.big_title = tk.Label(inner, text="Dein Depot", font=type_font("body_strong"), anchor="w")
        self.big_title.pack(anchor="w")
        row = tk.Frame(inner, bg=app.pal["panel"])
        row.pack(fill="x")
        self.big_row = row
        self.value = tk.Label(row, text="–", font=type_font("display"), anchor="w")
        self.value.pack(side="left")
        self.spark = Sparkline(row, app.pal, width=200, height=52)
        self.spark.pack(side="right", fill="x", expand=True, padx=(16, 0))
        self.gain = tk.Label(inner, text="", font=type_font("subtitle"), anchor="w", justify="left")
        self.gain.pack(anchor="w", fill="x")
        self.sub = tk.Label(inner, text="", font=type_font("caption"), anchor="w", justify="left")
        self.sub.pack(anchor="w", fill="x", pady=(2, 0))
        # lange Zeilen umbrechen statt abschneiden, wenn die Karte schmal wird
        inner.bind("<Configure>", lambda e: [w.configure(wraplength=max(e.width - 2 * (L + 4), 120))
                                             for w in (self.gain, self.sub)])
        self.c_today = StatCard(top, app.pal, "Heute", "paper",
                                tip="Wie viel dein Depot heute gewonnen oder verloren hat – verglichen mit dem Stand "
                                    "zum Tagesbeginn.")
        self.c_invested = StatCard(top, app.pal, "In Wertpapieren", "accent",
                                   tip="Welcher Teil deines Geldes gerade in Aktien, ETFs oder Krypto steckt. Der Rest "
                                       "ist Bargeld. Über 100 % heißt: TRAID hat sich Geld geliehen (Hebel) – das "
                                       "verdoppelt Gewinne und Verluste und kostet Zinsen.")
        self.c_costs = StatCard(top, app.pal, "Kosten bisher", "warn",
                                tip="Was das Handeln bisher gekostet hat: Ordergebühren beim Kaufen und Verkaufen, "
                                    "dazu Zinsen für geliehenes Geld und Leihgebühren bei Short.")
        self.c_tax = StatCard(top, app.pal, "Steuer (Schätzung)", "neg",
                              tip="Abgeltungsteuer + Soli (+ Kirchensteuer) und Krypto/Gold unter 1 Jahr zum "
                                  "persönlichen Satz auf realisierte Gewinne in diesem Jahr nach Sparerpauschbetrag, "
                                  "plus Steuer, die beim Verkauf aller Werte heute anfiele. Keine Steuerberatung – "
                                  "einstellbar unter Einstellungen.")
        # Kennzahlen zuerst (von rechts) packen: wird es eng, gibt die große Karte nach (Mini-Kurve schrumpft)
        for c in (self.c_tax, self.c_costs, self.c_invested, self.c_today):
            c.pack(side="right", fill="y", padx=(M, 0))
        big.pack(side="left", fill="both", expand=True)

        hold = ttk.Frame(body, style="Panel.TFrame", padding=10)
        hold.pack(side="bottom", fill="x", pady=(12, 0))
        head = ttk.Frame(hold, style="Inner.TFrame")
        head.pack(fill="x")
        ttk.Label(head, text="Deine Werte – was TRAID hält und wo die Kurse stehen", style="H2.TLabel").pack(
            side="left")
        self.quote_note = ttk.Label(head, text="", style="Muted.TLabel")
        self.quote_note.pack(side="right")
        self.holdings = HoldingsTable(hold, app.pal)
        self.holdings.pack(fill="x", pady=(6, 0))

        middle = ttk.Frame(body)
        middle.pack(fill="both", expand=True, pady=(12, 0))
        left = ttk.Frame(middle, style="Panel.TFrame", padding=(L, M))
        left.pack(side="left", fill="both", expand=False)
        self.report_hint = tk.Label(left, text="", anchor="w", cursor="hand2", font=type_font("body_strong"))
        self.report_hint.pack(side="bottom", anchor="w", fill="x", pady=(10, 0))
        self.report_hint.bind("<Button-1>", lambda e: self.app.show("reports"))
        ttk.Label(left, text="Was macht TRAID gerade?", style="H2.TLabel").pack(anchor="w")
        self.explain = tk.Text(left, wrap="word", borderwidth=0, highlightthickness=0, width=58, height=7,
                               font=type_font("body"), cursor="arrow", spacing1=1, spacing3=3)
        # Bildlaufleiste nur, wenn der Text nicht ganz hineinpasst (statt abgeschnittener letzter Zeile)
        self.explain_sb = ttk.Scrollbar(left, orient="vertical", command=self.explain.yview)
        self.explain.configure(yscrollcommand=self._explain_scrolled)
        self.explain.pack(fill="both", expand=True, pady=(8, 0))
        # rechts: letzte Käufe/Verkäufe. Der Depotverlauf steht als Mini-Kurve oben in „Dein Depot“ und groß unter
        # „Charts“ – ein zweites, gestauchtes Diagramm hier wäre auf Laptop-Bildschirmen nur ein schmaler Streifen.
        right = ttk.Frame(middle, style="Panel.TFrame", padding=(L, M))
        right.pack(side="left", fill="both", expand=True, padx=(M, 0))
        ttk.Label(right, text="Letzte Käufe und Verkäufe", style="H2.TLabel").pack(anchor="w")
        self.trades = TradeList(right, app.pal, "Noch keine Käufe oder Verkäufe.", height=px(150))
        self.trades.pack(anchor="w", fill="both", expand=True, pady=(S, 0))

        self.btn_start = ttk.Button(bar, text="Autopilot starten", style="Accent.TButton", command=app.start_run)
        self.btn_pause = ttk.Button(bar, text="Pause", command=self._toggle_pause)
        self.btn_stop = ttk.Button(bar, text="Stopp", command=app.stop_run)
        self.btn_sell = ttk.Button(bar, text="Alles verkaufen …", command=app.flatten_all)
        self.btn_setup = ttk.Button(bar, text="Einrichten …", command=app.open_wizard)
        self.btn_level = ttk.Button(bar, text="Stufe wechseln …", command=app.open_level_switch)
        ToolTip(self.btn_level, "Andere Stufe wählen, ohne alles zu verkaufen: Gemeinsame Werte bleiben, TRAID "
                                "handelt nur die Unterschiede. Vorher siehst du, was verkauft wird.",
                lambda: self.app.pal)
        self.btn_cash = ttk.Button(bar, text="Testbetrag ändern …", command=self._cash)
        ToolTip(self.btn_cash, "Virtuelles Geld nachlegen oder abheben (nur im Testbetrieb). Zählt nicht als "
                               "Gewinn oder Verlust.", lambda: self.app.pal)
        for b in (self.btn_start, self.btn_pause, self.btn_stop, self.btn_sell):
            b.pack(side="left", padx=(0, 8))
        self.btn_setup.pack(side="right")
        self.btn_level.pack(side="right", padx=(0, 8))
        self.btn_cash.pack(side="right", padx=(0, 8))
        ToolTip(self.btn_start, "Startet den reinen Auto-Modus: TRAID lädt Kurse, wählt die Strategie und "
                                "kauft/verkauft selbstständig.", lambda: self.app.pal)
        ToolTip(self.btn_pause, "Keine neuen Aufträge. Bestehende Positionen bleiben.", lambda: self.app.pal)
        ToolTip(self.btn_sell, "Verkauft alle Positionen zum aktuellen Kurs und stoppt den Autopiloten.",
                lambda: self.app.pal)
        self._sig = None

    def _cash(self):
        from tkinter import simpledialog
        from .wizard import parse_amount
        text = simpledialog.askstring("Testbetrag ändern", "Virtuellen Betrag einzahlen (z. B. 5 oder 0,10)\n"
                                      "oder mit Minus abheben (z. B. -2,50):", parent=self)
        if not text:
            return
        try:
            amount = parse_amount(text.replace("−", "-"))
        except ValueError:
            messagebox.showwarning("Testbetrag", "Bitte eine Zahl eingeben.")
            return
        ok, msg = self.app.controller.cash_transfer(amount)
        (messagebox.showinfo if ok else messagebox.showwarning)("Testbetrag", msg)

    def _update_report_hint(self):
        import time as _time
        now = _time.monotonic()
        if now - getattr(self, "_hint_at", 0) < 20:
            return
        self._hint_at = now
        pal = self.app.pal
        try:
            from ..report import list_reports, load_journal
            reports = list_reports()
            if not reports:
                self.report_hint.configure(text="Noch kein Tagesbericht – er entsteht automatisch.", fg=pal["muted"],
                                           bg=pal["panel"], font=type_font("caption"))
                return
            latest = reports[0]
            entry = next((j for j in reversed(load_journal(latest.parent.name)) if j.get("day") == latest.stem), {})
            problems = entry.get("problems", [])
            text = (f"Bericht {latest.stem}: {len(problems)} Auffälligkeit(en) – ansehen" if problems
                    else f"Bericht {latest.stem}: keine Probleme – ansehen")
            self.report_hint.configure(text=text, fg=pal["warn"] if problems else pal["accent"], bg=pal["panel"],
                                       font=type_font("body_strong"))
        except Exception:
            pass

    def _set_mode(self, key: str) -> None:
        from ..config import save_config
        cfg = self.app.controller.cfg
        cfg.ui_overview = key
        save_config(cfg, self.app.controller.config_path)
        self.mode.set(key)
        self._apply_mode()
        self.refresh(self.app.controller.snapshot())

    def _apply_mode(self) -> None:
        simple = True                                  # Version 3.6: immer die neue Übersicht
        if simple:
            self.detail.pack_forget()
            self.simple.pack(fill="both", expand=True)
        else:
            self.simple.pack_forget()
            self.detail.pack(fill="both", expand=True)

    def _toggle_pause(self):
        snap = self.app.controller.snapshot()
        if snap and snap.state is EngineState.PAUSED:
            self.app.controller.resume()
        else:
            self.app.controller.pause()

    def _explain_scrolled(self, first, last) -> None:
        self.explain_sb.set(first, last)
        # nur einblenden (Ausblenden beim nächsten neuen Text) – sonst kann die Leiste beim Umbrechen flackern
        if (float(first) > 0 or float(last) < 1) and not self.explain_sb.winfo_manager():
            self.explain_sb.pack(side="right", fill="y", pady=(8, 0), before=self.explain)

    def on_palette(self, pal):
        self.mode.set_palette(pal)
        self.simple.set_palette(pal)
        self.page.set_palette(pal)
        for w in (self.big, self.big_inner, self.big_row, self.value, self.gain, self.sub, self.big_title):
            w.configure(bg=pal["panel"])
        self.big.configure(highlightbackground=pal["border"])
        self.status.set_palette(pal)
        self.value.configure(fg=pal["fg"])
        self.big_title.configure(fg=pal["muted"])
        self.sub.configure(fg=pal["muted"])
        self.spark.set_palette(pal)
        for c in (self.c_today, self.c_invested, self.c_costs, self.c_tax):
            c.set_palette(pal)
        self.trades.set_palette(pal)
        self.explain.configure(bg=pal["panel"], fg=pal["fg"])
        self._explained = None
        self.holdings.set_palette(pal)
        self._sig = None

    def refresh(self, snap):
        if not self.simple.winfo_manager() and not self.detail.winfo_manager():
            self._apply_mode()
        if self.app.controller.cfg.ui_overview != "genau":
            self.simple.refresh(snap)
            return
        pal = self.app.pal
        ctl = self.app.controller
        cfg = ctl.cfg
        running = ctl.is_running
        text, tone = texts.status_line(snap, cfg, running)
        self.status.set(text, tone)
        self.btn_start.state(["disabled"] if running else ["!disabled"])
        for b in (self.btn_pause, self.btn_stop, self.btn_sell):
            b.state(["!disabled"] if running and snap else ["disabled"])
        if snap:
            self.btn_pause.configure(text="Fortsetzen" if snap.state is EngineState.PAUSED else "Pause")
        explanation = "\n\n".join("• " + line for line in texts.explain(snap, cfg))
        if explanation != getattr(self, "_explained", None):
            self._explained = explanation
            top = self.explain.yview()[0]
            self.explain_sb.pack_forget()
            self.explain.configure(state="normal")
            self.explain.delete("1.0", "end")
            self.explain.insert("end", explanation)
            self.explain.configure(state="disabled")
            self.explain.yview_moveto(top)
        self._update_report_hint()
        self.btn_cash.state(["!disabled"] if running and snap and cfg.mode == "paper" else ["disabled"])
        if snap is None:
            self.value.configure(text="–")
            self.gain.configure(text="Noch nicht gestartet", fg=pal["muted"])
            self.sub.configure(text="")
            for c in (self.c_today, self.c_invested, self.c_costs, self.c_tax):
                c.set("–")
            self.spark.set([])
            self._render_holdings(None)
            self._render_trades(None)
            return
        a = snap.account
        ccy = a.currency
        from .simple_overview import money_lines
        account = getattr(self.app, "account", None)
        since = f"seit Kontoeröffnung am {account.created_date}" if account is not None else "seit dem Start"
        if getattr(snap, "ticks", 1) == 0:
            # gerade geöffnet: alte Kurse vom letzten Kauf – lieber kurz warten als eine springende Zahl zeigen
            self.value.configure(text="…")
            self.gain.configure(text="Aktuelle Kurse werden geladen …", fg=pal["muted"])
        else:
            self.value.configure(text=fmt_money(a.equity, ccy))
            color = pal["pos"] if a.net_pnl > 0 else (pal["neg"] if a.net_pnl < 0 else pal["muted"])
            word = "Gewinn" if a.net_pnl > 0 else ("Verlust" if a.net_pnl < 0 else "±0")
            self.gain.configure(text=f"{word} {fmt_money(a.net_pnl, ccy, signed=True)}  "
                                     f"({fmt_pct(a.net_pnl_pct, True)}) {since}", fg=color)
        recent = money_lines(snap, account, getattr(self.app, "visit_baseline", (None, None)))["recent"]
        visit = next((p for p in recent.split("  ·  ") if p.startswith("seit deinem")), "")
        self.sub.configure(text=f"Eingezahlt {fmt_money(a.deposits, ccy)} · durch Verkäufe gesichert "
                                f"{fmt_money(a.realized_pnl, ccy, True)} · noch nicht verkauft "
                                f"{fmt_money(a.unrealized_pnl, ccy, True)}" + (f" · {visit}" if visit else ""))
        day = texts.day_change(snap)
        self.c_today.set(fmt_money(day, ccy, True) if day is not None else "–",
                         fmt_pct(day / (a.equity - day), True) if day and a.equity - day else "",
                         "pos" if day and day > 0 else ("neg" if day and day < 0 else None))
        inv = (a.long_value + a.short_value) / a.equity if a.equity > 0 else 0
        self.c_invested.set(fmt_pct(inv, digits=0), f"Bargeld {fmt_money(a.cash, ccy)}" if a.cash >= 0 else
                            f"geliehen {fmt_money(-a.cash, ccy)} (Hebel)", "warn" if inv > 1.05 else None)
        self.c_costs.set(fmt_money(a.fees_paid + a.financing_paid, ccy),
                         f"Gebühren {fmt_money(a.fees_paid, ccy)} · Zinsen {fmt_money(a.financing_paid, ccy)}")
        self._render_tax(snap)
        self.spark.set([float(v) for _, v in snap.equity_curve[-400:]])
        self._render_holdings(snap)
        self._render_trades(snap)

    def _render_tax(self, snap):
        pal = self.app.pal
        result = self.app.controller.tax_estimate(snap)
        if result is None:
            self.c_tax.set("aus" if not self.app.controller.cfg.tax.enabled else "–")
            return
        year = snap.ts.astimezone().year
        due = result.year(year).gesamt
        total = due + result.latent
        ccy = snap.account.currency
        if total <= 0:
            allowance = self.app.controller.cfg.tax.allowance
            self.c_tax.set(fmt_money(0, ccy), f"unter dem Freibetrag ({fmt_money(allowance, ccy)})")
        else:
            self.c_tax.set(fmt_money(total, ccy), f"davon für {year} fällig: {fmt_money(due, ccy)}")
        a = snap.account
        if a.net_pnl > 0 and total > 0:
            after = a.net_pnl - total
            self.gain.configure(text=self.gain.cget("text") + f"  ·  nach Steuern ≈ {fmt_money(after, a.currency, True)}")

    def _render_holdings(self, snap):
        from .components import holding_rows
        quotes = self.app.controller.quotes_for_display(snap)
        ccy = snap.account.currency if snap else "EUR"
        self.holdings.update_rows(holding_rows(snap, quotes), ccy)
        if snap is not None and quotes:
            newest = max((ts for _, ts in quotes.values() if ts is not None), default=None)
            self.quote_note.configure(text=f"Kurse aktualisiert {newest.astimezone():%H:%M:%S} · alle 20 s"
                                      if newest else "")
        else:
            self.quote_note.configure(text="")

    def _render_trades(self, snap):
        # so viele, wie in die Karte passen (TradeList blendet überzählige Zeilen aus)
        self.trades.set_rows(texts.trade_rows(snap, limit=12) if snap else [])


class ChartView(View):
    title = "Charts"

    def __init__(self, parent, app):
        super().__init__(parent, app)
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(0, 8))
        ttk.Label(bar, text="Wert:", style="MutedBg.TLabel").pack(side="left")
        self.choice = tk.StringVar()
        self.box = ttk.Combobox(bar, textvariable=self.choice, state="readonly", width=60)
        self.box.pack(side="left", padx=8)
        ttk.Label(bar, text="▲ grün = Kauf · ▼ rot = Verkauf", style="MutedBg.TLabel").pack(side="right")
        panel = ttk.Frame(self, style="Panel.TFrame", padding=10)
        panel.pack(fill="both", expand=True)
        self.chart = PriceChart(panel, app.pal)
        self.chart.pack(fill="both", expand=True)
        self.note = ttk.Label(self, text="", style="MutedBg.TLabel", wraplength=900, justify="left")
        self.note.pack(anchor="w", pady=(8, 0))
        self._map: dict[str, str] = {}

    def on_palette(self, pal):
        self.chart.set_palette(pal)

    def refresh(self, snap):
        if snap is None:
            self.chart.plot("Noch kein Lauf", [], [], [])
            return
        options = {f"{texts.short_name(snap, s, 60)} ({s})": s for s in snap.names}
        if list(options) != list(self._map):
            self._map = options
            self.box.configure(values=list(options))
            if self.choice.get() not in options and options:
                self.choice.set(next(iter(options)))
        symbol = self._map.get(self.choice.get())
        if not symbol:
            return
        points = list(snap.history.get(symbol, []))
        last = snap.last_prices.get(symbol)
        if last and points and last[1] > points[-1][0]:
            points.append((last[1], last[0]))
        fills = self.app.controller.store.fills(snap.run_id) if snap.run_id else []
        buys = [(f.ts, f.price) for f in fills if f.symbol == symbol and f.side is Side.BUY]
        sells = [(f.ts, f.price) for f in fills if f.symbol == symbol and f.side is Side.SELL]
        sma = 200 if snap.interval == "1d" else 50
        self.chart.plot(texts.short_name(snap, symbol, 60), points, buys, sells, sma=sma)
        target, reason = snap.signals.get(symbol, (None, ""))
        pos = snap.account.positions.get(symbol)
        held = f"Gehalten: {texts.display_qty(pos.qty, symbol)} Stück" if pos else "Nicht investiert"
        self.note.configure(text=f"{held}. Aktuelle Einschätzung: {reason or '–'}\nSo liest du den Chart: Die "
                                 f"Linie ist der Kurs. Grüne Dreiecke = TRAID hat gekauft, rote = verkauft. Die "
                                 f"gestrichelte Linie ist der Durchschnitt der letzten {sma} Kurse – liegt der Kurs "
                                 f"darüber, gilt der Trend als steigend.")
