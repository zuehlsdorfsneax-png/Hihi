"""Einfache Ansichten: Übersicht in Alltagssprache und Kurs-Charts mit Kauf-/Verkaufsmarkierungen."""
from __future__ import annotations

import tkinter as tk
from datetime import datetime
from tkinter import messagebox, ttk

from ..engine import EngineState
from ..models import Side
from ..money import fmt_money, fmt_pct, fmt_qty
from . import texts
from .views_main import View, local
from .theme import contrast_fg, ui_font
from .widgets import EquityChart, PriceChart, ToolTip


class OverviewView(View):
    title = "Übersicht"

    def __init__(self, parent, app):
        super().__init__(parent, app)
        # Statusband
        self.status = tk.Label(self, text="", anchor="w", padx=14, pady=8, font=ui_font(11, True))
        self.status.pack(fill="x")

        from .components import HoldingsTable, Sparkline, StatCard
        top = ttk.Frame(self)
        top.pack(fill="x", pady=(12, 0))
        big = tk.Frame(top, bg=app.pal["panel"], highlightbackground=app.pal["border"], highlightthickness=1)
        big.pack(side="left", fill="both", expand=True)
        self.big = big
        self.big_stripe = tk.Frame(big, bg=app.pal["accent"], width=5)
        self.big_stripe.pack(side="left", fill="y")
        inner = tk.Frame(big, bg=app.pal["panel"], padx=18, pady=12)
        inner.pack(side="left", fill="both", expand=True)
        self.big_inner = inner
        self.big_title = tk.Label(inner, text="DEIN DEPOT", font=ui_font(8, True), anchor="w")
        self.big_title.pack(anchor="w")
        row = tk.Frame(inner, bg=app.pal["panel"])
        row.pack(fill="x")
        self.big_row = row
        self.value = tk.Label(row, text="–", font=ui_font(28, True), anchor="w")
        self.value.pack(side="left")
        self.spark = Sparkline(row, app.pal, width=240, height=52)
        self.spark.pack(side="right", padx=(16, 0))
        self.gain = tk.Label(inner, text="", font=ui_font(12, True), anchor="w")
        self.gain.pack(anchor="w")
        self.sub = tk.Label(inner, text="", font=ui_font(9), anchor="w")
        self.sub.pack(anchor="w", pady=(2, 0))
        self.c_today = StatCard(top, app.pal, "Heute", "paper", tip="Veränderung seit Handelsbeginn heute")
        self.c_invested = StatCard(top, app.pal, "Investiert", "accent",
                                   tip="Anteil des Depots, der gerade in Wertpapieren steckt")
        self.c_costs = StatCard(top, app.pal, "Kosten bisher", "warn",
                                tip="Gebühren, Zinsen und Leihgebühren seit Start")
        self.c_tax = StatCard(top, app.pal, "Steuer (Schätzung)", "neg",
                              tip="Abgeltungsteuer + Soli (+ Kirchensteuer) und Krypto/Gold unter 1 Jahr zum "
                                  "persönlichen Satz auf realisierte Gewinne in diesem Jahr nach Sparerpauschbetrag, "
                                  "plus Steuer, die beim Verkauf aller Werte heute anfiele. Keine Steuerberatung – "
                                  "einstellbar unter Einstellungen.")
        for c in (self.c_today, self.c_invested, self.c_costs, self.c_tax):
            c.pack(side="left", fill="y", padx=(12, 0))

        # unten fest: Knopfleiste und Werte (zuerst packen, damit sie nie abgeschnitten werden)
        bar = ttk.Frame(self)
        bar.pack(side="bottom", fill="x", pady=(12, 0))
        hold = ttk.Frame(self, style="Panel.TFrame", padding=10)
        hold.pack(side="bottom", fill="x", pady=(12, 0))
        head = ttk.Frame(hold, style="Inner.TFrame")
        head.pack(fill="x")
        ttk.Label(head, text="Deine Werte – was TRAID hält und wo die Kurse stehen", style="H2.TLabel").pack(
            side="left")
        self.quote_note = ttk.Label(head, text="", style="Muted.TLabel")
        self.quote_note.pack(side="right")
        self.holdings = HoldingsTable(hold, app.pal)
        self.holdings.pack(fill="x", pady=(6, 0))

        middle = ttk.Frame(self)
        middle.pack(fill="both", expand=True, pady=(12, 0))
        left = ttk.Frame(middle, style="Panel.TFrame", padding=14)
        left.pack(side="left", fill="both", expand=False)
        self.report_hint = tk.Label(left, text="", anchor="w", cursor="hand2", font=ui_font(10, True))
        self.report_hint.pack(side="bottom", anchor="w", fill="x", pady=(10, 0))
        self.report_hint.bind("<Button-1>", lambda e: self.app.show("reports"))
        ttk.Label(left, text="Was macht TRAID gerade?", style="H2.TLabel").pack(anchor="w")
        self.explain = tk.Text(left, wrap="word", borderwidth=0, highlightthickness=0, width=58, height=12,
                               font=ui_font(10), cursor="arrow")
        self.explain.pack(fill="both", expand=True, pady=(8, 0))
        right = ttk.Frame(middle, style="Panel.TFrame", padding=10)
        right.pack(side="left", fill="both", expand=True, padx=(12, 0))
        self.trades = tk.Frame(right)
        self.trades.pack(side="bottom", anchor="w", fill="x", pady=(6, 0))
        ttk.Label(right, text="Letzte Käufe und Verkäufe", style="H2.TLabel").pack(side="bottom", anchor="w",
                                                                                 pady=(8, 0))
        ttk.Label(right, text="Entwicklung deines Depots", style="H2.TLabel").pack(anchor="w")
        self.chart = EquityChart(right, app.pal, height=2.0)
        self.chart.empty_text = "Die Kurve entsteht ab dem Start – der Depotwert wird laufend erfasst."
        self.chart.pack(fill="both", expand=True)

        self.btn_start = ttk.Button(bar, text="▶  Autopilot starten", style="Accent.TButton", command=app.start_run)
        self.btn_pause = ttk.Button(bar, text="⏸  Pause", command=self._toggle_pause)
        self.btn_stop = ttk.Button(bar, text="■  Stopp", command=app.stop_run)
        self.btn_sell = ttk.Button(bar, text="Alles verkaufen", command=app.flatten_all)
        self.btn_setup = ttk.Button(bar, text="⚙  Einrichten …", command=app.open_wizard)
        self.btn_cash = ttk.Button(bar, text="± Testbetrag ändern …", command=self._cash)
        ToolTip(self.btn_cash, "Virtuelles Geld nachlegen oder abheben (nur im Testbetrieb). Zählt nicht als "
                               "Gewinn oder Verlust.", lambda: self.app.pal)
        for b in (self.btn_start, self.btn_pause, self.btn_stop, self.btn_sell):
            b.pack(side="left", padx=(0, 8))
        self.btn_setup.pack(side="right")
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
                self.report_hint.configure(text="📄 Noch kein Tagesbericht – entsteht automatisch.", fg=pal["muted"],
                                           bg=pal["panel"])
                return
            latest = reports[0]
            entry = next((j for j in reversed(load_journal(latest.parent.name)) if j.get("day") == latest.stem), {})
            problems = entry.get("problems", [])
            text = (f"⚠ Bericht {latest.stem}: {len(problems)} Auffälligkeit(en) – ansehen →" if problems
                    else f"✓ Bericht {latest.stem}: keine Probleme – ansehen →")
            self.report_hint.configure(text=text, fg=pal["warn"] if problems else pal["pos"], bg=pal["panel"])
        except Exception:
            pass

    def _toggle_pause(self):
        snap = self.app.controller.snapshot()
        if snap and snap.state is EngineState.PAUSED:
            self.app.controller.resume()
        else:
            self.app.controller.pause()

    def on_palette(self, pal):
        self.chart.set_palette(pal)
        for w in (self.big, self.big_inner, self.big_row, self.value, self.gain, self.sub, self.big_title):
            w.configure(bg=pal["panel"])
        self.big.configure(highlightbackground=pal["border"])
        self.big_stripe.configure(bg=pal["accent"])
        self.value.configure(fg=pal["fg"])
        self.big_title.configure(fg=pal["muted"])
        self.sub.configure(fg=pal["muted"])
        self.spark.set_palette(pal)
        for c in (self.c_today, self.c_invested, self.c_costs, self.c_tax):
            c.set_palette(pal)
        self.trades.configure(bg=pal["panel"])
        self.explain.configure(bg=pal["panel"], fg=pal["fg"])
        self._explained = None
        self.holdings.set_palette(pal)
        self._tsig = None
        self._sig = None

    def refresh(self, snap):
        pal = self.app.pal
        ctl = self.app.controller
        cfg = ctl.cfg
        running = ctl.is_running
        text, tone = texts.status_line(snap, cfg, running)
        bg = {"muted": pal["border"], "warn": pal["warn"], "neg": pal["neg"]}.get(tone, pal.get(tone, pal["accent"]))
        fg = pal["fg"] if tone == "muted" else contrast_fg(bg)
        self.status.configure(text=text, bg=bg, fg=fg)
        self.btn_start.state(["disabled"] if running else ["!disabled"])
        for b in (self.btn_pause, self.btn_stop, self.btn_sell):
            b.state(["!disabled"] if running and snap else ["disabled"])
        if snap:
            self.btn_pause.configure(text="▶  Fortsetzen" if snap.state is EngineState.PAUSED else "⏸  Pause")
        explanation = "\n\n".join("• " + line for line in texts.explain(snap, cfg))
        if explanation != getattr(self, "_explained", None):
            self._explained = explanation
            top = self.explain.yview()[0]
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
            self.chart.plot([])
            self._render_holdings(None)
            self._render_trades(None)
            return
        a = snap.account
        ccy = a.currency
        self.value.configure(text=fmt_money(a.equity, ccy))
        color = pal["pos"] if a.net_pnl > 0 else (pal["neg"] if a.net_pnl < 0 else pal["muted"])
        word = "Gewinn" if a.net_pnl > 0 else ("Verlust" if a.net_pnl < 0 else "±0")
        self.gain.configure(text=f"{word} {fmt_money(a.net_pnl, ccy, signed=True)}  ({fmt_pct(a.net_pnl_pct, True)}) "
                                 f"seit Start", fg=color)
        self.sub.configure(text=f"Startkapital {fmt_money(a.deposits, ccy)} · realisiert "
                                f"{fmt_money(a.realized_pnl, ccy, True)} · offen {fmt_money(a.unrealized_pnl, ccy, True)}")
        day = texts.day_change(snap)
        self.c_today.set(fmt_money(day, ccy, True) if day is not None else "–",
                         fmt_pct(day / (a.equity - day), True) if day and a.equity - day else "",
                         "pos" if day and day > 0 else ("neg" if day and day < 0 else None))
        inv = (a.long_value + a.short_value) / a.equity if a.equity > 0 else 0
        self.c_invested.set(fmt_pct(inv, digits=0), f"Cash {fmt_money(a.cash, ccy)}" if a.cash >= 0 else
                            f"Kredit {fmt_money(-a.cash, ccy)}", "warn" if inv > 1.05 else None)
        self.c_costs.set(fmt_money(a.fees_paid + a.financing_paid, ccy),
                         f"Gebühren {fmt_money(a.fees_paid, ccy)}")
        self._render_tax(snap)
        self.spark.set([float(v) for _, v in snap.equity_curve[-400:]])
        self.chart.plot([("Depotwert", snap.equity_curve, "line1")])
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
        self.c_tax.set(fmt_money(total, snap.account.currency), f"davon {year}: {fmt_money(due, snap.account.currency)}")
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
        pal = self.app.pal
        lines = texts.trade_lines(snap, limit=5) if snap else []
        sig = tuple(lines) + (id(pal),)
        if sig == getattr(self, "_tsig", None):
            return
        self._tsig = sig
        for w in self.trades.winfo_children():
            w.destroy()
        if not lines:
            tk.Label(self.trades, text="Noch keine Käufe oder Verkäufe.", bg=pal["panel"], fg=pal["muted"]).pack(anchor="w")
            return
        for text, tone in lines:
            row = tk.Frame(self.trades, bg=pal["panel"])
            row.pack(fill="x", pady=1)
            tk.Label(row, text="▲" if tone == "pos" else "▼", bg=pal[f"{tone}_soft"], fg=pal[tone],
                     font=ui_font(9, True), width=2).pack(side="left")
            tk.Label(row, text=text, bg=pal["panel"], fg=pal["fg"], anchor="w", justify="left",
                     wraplength=760).pack(side="left", padx=(6, 0))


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
        ttk.Label(bar, text="▲ grün = Kauf · ▼ rot = Verkauf · gestrichelt = 200-Tage-Durchschnitt (Trendlinie)",
                  style="MutedBg.TLabel").pack(side="right")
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
        held = f"Gehalten: {fmt_qty(pos.qty)} Stück" if pos else "Nicht investiert"
        self.note.configure(text=f"{held}. Aktuelle Einschätzung: {reason or '–'}")
