"""Ansichten: Dashboard, Handel, Positionen, Transaktionen, Risiko, Aktivität."""
from __future__ import annotations

import csv
import tkinter as tk
from datetime import datetime, timezone
from tkinter import filedialog, messagebox, ttk

from ..engine import EngineSnapshot, EngineState, ManualOrderRequest
from ..models import Event, Mode, OrderType, Side, TimeInForce
from ..config import drawdown_limit
from ..money import D, fmt_factor, fmt_money, fmt_pct, fmt_price
from .texts import display_qty
from .theme import type_font
from .widgets import Card, EquityChart, Form, KeyValues, Table


def local(ts: datetime | None, fmt: str = "%d.%m.%Y %H:%M:%S") -> str:
    if ts is None:
        return "–"
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    return ts.astimezone().strftime(fmt)


def tone(value) -> str:
    if value is None:
        return ""
    return "pos" if value > 0 else ("neg" if value < 0 else "")


class View(ttk.Frame):
    title = ""

    def __init__(self, parent, app):
        super().__init__(parent, padding=(24, 16))
        self.app = app

    def refresh(self, snap: EngineSnapshot | None) -> None:  # pragma: no cover - Standard
        pass

    def on_palette(self, pal: dict) -> None:
        pass

    def on_show(self) -> None:
        pass


# ====================================================================== Dashboard
class DashboardView(View):
    title = "Dashboard"

    def __init__(self, parent, app):
        super().__init__(parent, app)
        # Version 3.6: Kennzahlen in EINER Fläche nebeneinander (statt einer Reihe einzelner Kacheln)
        cards = ttk.Frame(self, style="Panel.TFrame", padding=(16, 12))
        cards.pack(fill="x")
        self.cards = {}
        tips = {"equity": "Alles zusammen: Wertpapiere zum aktuellen Kurs plus Bargeld (geliehenes Geld abgezogen).",
                "pnl": "Gewinn oder Verlust seit Kontoeröffnung – nach allen Gebühren und Zinsen.",
                "cash": "Nicht angelegtes Geld. Ein Minus heißt: TRAID hat sich Geld geliehen (Hebel).",
                "exposure": "Wert der gekauften Positionen (Long) und der leerverkauften (Short, auf fallende Kurse).",
                "lev": "Wertpapiere geteilt durch Depotwert. 1,0× = nur eigenes Geld, 2,0× = doppelt so viel.",
                "dd": "Der größte Verlust vom bisherigen Höchststand des Depots."}
        from .widgets import ToolTip
        for i, (key, title) in enumerate([("equity", "Depotwert"), ("pnl", "Gewinn/Verlust netto"),
                                          ("cash", "Bargeld"), ("exposure", "Long / Short"),
                                          ("lev", "Hebel"), ("dd", "Max. Rückgang")]):
            card = Card(cards, title, flat=True)
            card.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 16, 0))
            cards.columnconfigure(i, weight=1)
            self.cards[key] = card
            ToolTip(card, tips[key], lambda: self.app.pal)

        panel = ttk.Frame(self, style="Panel.TFrame", padding=10)
        panel.pack(fill="both", expand=True, pady=(12, 0))
        head = ttk.Frame(panel, style="Inner.TFrame")
        head.pack(fill="x")
        ttk.Label(head, text="Kapitalentwicklung", style="H2.TLabel").pack(side="left")
        self.chart_hint = ttk.Label(head, text="", style="Muted.TLabel")
        self.chart_hint.pack(side="right")
        self.chart = EquityChart(panel, app.pal, height=2.8)
        self.chart.pack(fill="both", expand=True)

        controls = ttk.Frame(self)
        controls.pack(fill="x", pady=(12, 0))
        self.btn_start = ttk.Button(controls, text="Start", style="Accent.TButton", command=app.start_run)
        self.btn_pause = ttk.Button(controls, text="Pause", command=self._toggle_pause)
        self.btn_stop = ttk.Button(controls, text="Stopp", command=app.stop_run)
        self.btn_flat = ttk.Button(controls, text="Alles schließen", command=app.flatten_all)
        self.btn_kill = ttk.Button(controls, text="NOT-AUS", style="Danger.TButton", command=app.kill_switch)
        for b in (self.btn_start, self.btn_pause, self.btn_stop, self.btn_flat):
            b.pack(side="left", padx=(0, 8))
        self.btn_kill.pack(side="left", padx=(16, 0))
        self.mode_label = ttk.Label(controls, text="", style="MutedBg.TLabel")
        self.mode_label.pack(side="right")

        sig_panel = ttk.Frame(self, style="Panel.TFrame", padding=10)
        sig_panel.pack(fill="x", pady=(12, 0))
        ttk.Label(sig_panel, text="Signale und Kurse", style="H2.TLabel").pack(anchor="w")
        self.signals = Table(sig_panel, [("symbol", "Symbol", 110, "w"), ("price", "Kurs", 90, "e"),
                                         ("age", "Kurszeit", 140, "w"), ("pos", "Position", 90, "e"),
                                         ("target", "Ziel", 70, "center"), ("reason", "Begründung", 360, "w")],
                             height=4, name="signale")
        self.signals.pack(fill="x", pady=(6, 0))

    def _toggle_pause(self):
        snap = self.app.controller.snapshot()
        if snap and snap.state is EngineState.PAUSED:
            self.app.controller.resume()
        else:
            self.app.controller.pause()

    def on_palette(self, pal):
        self.chart.set_palette(pal)
        self.signals.apply_palette(pal)

    def refresh(self, snap):
        running = self.app.controller.is_running
        self.btn_start.state(["disabled"] if running else ["!disabled"])
        for b in (self.btn_pause, self.btn_stop, self.btn_flat, self.btn_kill):
            b.state(["!disabled"] if running and snap else ["disabled"])
        from ..config import effective_config
        cfg = effective_config(self.app.controller.cfg)       # was wirklich gehandelt wird (Autopilot-Stufe)
        from ..config import RISK_PRESETS, matching_preset
        ap = self.app.controller.cfg.autopilot
        key = matching_preset(ap) if ap.enabled and ap.assets else None
        what = (f"Stufe {RISK_PRESETS[key]['name'].split(' (')[0]}" if key else
                "Autopilot, eigene Auswahl" if ap.enabled else f"Strategie {cfg.strategy.name}")
        self.mode_label.configure(text=f"{cfg.mode_enum.label} · {what} · {len(cfg.symbols)} Werte · "
                                       f"{'Tageskurse' if cfg.interval == '1d' else cfg.interval}")
        if snap is None:
            for c in self.cards.values():
                c.set("–", "")
            self.chart.plot([], "")
            self.signals.set_rows([])
            return
        self.btn_pause.configure(text="Fortsetzen" if snap.state is EngineState.PAUSED else "Pause")
        a = snap.account
        ccy = a.currency
        self.cards["equity"].set(fmt_money(a.equity, ccy), f"Start {fmt_money(a.deposits, ccy)}")
        self.cards["pnl"].set(fmt_money(a.net_pnl, ccy, signed=True),
                              f"{fmt_pct(a.net_pnl_pct, signed=True)} · offen {fmt_money(a.unrealized_pnl, ccy, True)}",
                              tone(a.net_pnl))
        self.cards["cash"].set(fmt_money(a.cash, ccy), f"Kaufkraft {fmt_money(a.buying_power, ccy)}",
                               "neg" if a.cash < 0 else None)
        self.cards["exposure"].set(f"{fmt_money(a.long_value, ccy)}", f"Short {fmt_money(a.short_value, ccy)}")
        lev = a.leverage
        self.cards["lev"].set(fmt_factor(lev), f"erlaubt {fmt_factor(snap.max_leverage, 1)}",
                              "neg" if lev > snap.max_leverage else None)
        dd = snap.risk.get("drawdown") or 0
        self.cards["dd"].set(fmt_pct(dd), "vom Höchststand" + (" · gesperrt" if snap.risk.get("locked") else ""),
                             "neg" if snap.risk.get("locked") else None)
        self.chart.plot([("Depotwert", snap.equity_curve, "line1")])
        self.chart_hint.configure(text=f"Stand {local(snap.ts, '%H:%M:%S')} · Lauf {snap.run_id or '–'}")
        rows, tags = [], []
        for symbol in cfg.symbols:
            price, pts = snap.last_prices.get(symbol, (None, None))
            target, reason = snap.signals.get(symbol, (None, ""))
            pos = snap.account.positions.get(symbol)
            rows.append((symbol, fmt_price(price), local(pts), display_qty(pos.qty, symbol) if pos else "0",
                         "–" if target is None else fmt_pct(target, True, 0), reason))
            tags.append("info")                      # Zeilen neutral: Vorzeichen zeigt die Richtung
        self.signals.set_rows(rows, tags)


# ====================================================================== Handel
class TradeView(View):
    title = "Handel"
    ACTIONS = [("buy", "Kaufen (Long)"), ("sell", "Verkaufen"), ("short", "Leerverkauf (Short)"),
               ("cover", "Eindecken (Short schließen)")]

    def __init__(self, parent, app):
        super().__init__(parent, app)
        outer = ttk.Frame(self)
        outer.pack(fill="both", expand=True)
        ticket = ttk.Frame(outer, style="Panel.TFrame", padding=16)
        ticket.pack(side="left", fill="y")
        ttk.Label(ticket, text="Order aufgeben", style="H2.TLabel").grid(row=0, column=0, columnspan=3, sticky="w")
        inner = ttk.Frame(ticket, style="Inner.TFrame")
        inner.grid(row=1, column=0, sticky="nsew", pady=(10, 0))
        form = Form(inner)
        self.symbol = tk.StringVar()
        self.symbol_box = ttk.Combobox(inner, textvariable=self.symbol, width=18)
        form.add("Symbol", self.symbol_box)
        self.action = tk.StringVar(value="buy")
        act = ttk.Frame(inner, style="Inner.TFrame")
        self.action_buttons = {}
        for key, label in self.ACTIONS:
            rb = ttk.Radiobutton(act, text=label, value=key, variable=self.action)
            rb.pack(anchor="w")
            self.action_buttons[key] = rb
        form.add("Aktion", act)
        self.qty_mode = tk.StringVar(value="amount")       # Betrag in € ist verständlicher als Stückzahlen
        qm = ttk.Frame(inner, style="Inner.TFrame")
        ttk.Radiobutton(qm, text="Betrag in €", value="amount", variable=self.qty_mode).pack(side="left")
        ttk.Radiobutton(qm, text="Stück", value="qty", variable=self.qty_mode).pack(side="left", padx=(10, 0))
        form.add("Menge in", qm)
        self.qty = tk.StringVar(value="100")
        form.add("Menge / Betrag", ttk.Entry(inner, textvariable=self.qty, width=18))
        self.preview = ttk.Label(inner, text="", style="Panel.TLabel", wraplength=360, justify="left")
        form.full(self.preview, pady=(4, 4))
        self.otype = tk.StringVar(value="Market")
        form.add("Ordertyp", ttk.Combobox(inner, textvariable=self.otype, state="readonly", width=16,
                                          values=["Market", "Limit", "Stop", "Stop-Limit"]))
        self.limit = tk.StringVar()
        form.add("Limit", ttk.Entry(inner, textvariable=self.limit, width=18), "nur Limit/Stop-Limit")
        self.stop = tk.StringVar()
        form.add("Stop", ttk.Entry(inner, textvariable=self.stop, width=18), "nur Stop/Stop-Limit")
        self.tif = tk.StringVar(value="Tag")
        form.add("Gültigkeit", ttk.Combobox(inner, textvariable=self.tif, state="readonly", width=16,
                                            values=["Tag", "Bis auf Widerruf"]))
        self.send_btn = ttk.Button(inner, text="Order prüfen und senden", style="Accent.TButton", command=self._send)
        form.full(self.send_btn, pady=(14, 4))
        self.result = ttk.Label(inner, text="", style="Muted.TLabel", wraplength=360)
        form.full(self.result)

        info = ttk.Frame(outer, style="Panel.TFrame", padding=16)
        info.pack(side="left", fill="both", expand=True, padx=(12, 0))
        ttk.Label(info, text="Kontext", style="H2.TLabel").pack(anchor="w")
        self.info = KeyValues(info, notes_below=True)
        self.info.pack(anchor="w", fill="x", pady=(8, 0))
        self.info_note = ttk.Label(info, text="", style="Muted.TLabel", wraplength=480, justify="left")
        self.info_note.pack(anchor="w")
        ttk.Label(info, text="Hinweise", style="Panel.TLabel", font=type_font("body_strong")).pack(
            anchor="w", pady=(24, 0))
        ttk.Label(info, style="Muted.TLabel", wraplength=480, justify="left", text=(
            "• Jede Order läuft durch dieselbe Risikoprüfung wie die Automatik (Hebel, Cash, Tagesverlust).\n"
            "• Short = Verkauf geliehener Aktien; Gewinn bei fallenden Kursen, Verlust theoretisch unbegrenzt.\n"
            "• Hebel > 1 bedeutet Kredit: Sollzinsen fallen an und ein Margin Call kann zwangsweise schließen.\n"
            "• Läuft eine Strategie, kann sie deine Position beim nächsten Signal wieder anpassen. "
            "Für reines Handtrading Strategie „Nur manuell“ wählen.")).pack(anchor="w", pady=(4, 0))

    def on_show(self):
        self.symbol_box.configure(values=self.app.controller.cfg.symbols)
        if not self.symbol.get() and self.app.controller.cfg.symbols:
            self.symbol.set(self.app.controller.cfg.symbols[0])

    def refresh(self, snap):
        cfg = self.app.controller.cfg
        running = snap is not None and snap.state is EngineState.RUNNING
        self.send_btn.state(["!disabled"] if running else ["disabled"])
        short_ok = cfg.trading.allow_short
        for key in ("short", "cover"):
            self.action_buttons[key].state(["!disabled"] if short_ok else ["disabled"])
        if not short_ok and self.action.get() in ("short", "cover"):
            self.action.set("buy")
        if snap is None or not running:
            self.info.set([])
            self.preview.configure(text="")
            self.info_note.configure(text=(
                "Handeln geht nur, solange der Autopilot läuft: Übersicht → „Autopilot starten“. Der Autopilot kann "
                "deine Käufe beim nächsten Signal wieder anpassen – wer nur selbst handeln will, wählt in den "
                "Einstellungen (Experte → Strategie) „Nur manuell“."))
            if snap is None:
                return
        else:
            self.info_note.configure(text="")
        a = snap.account
        sym = self.symbol.get().strip()
        price, pts = snap.last_prices.get(sym, (None, None))
        pos = a.positions.get(sym)
        from ..exchanges import venue_of, status
        cur = {"EUR": "€", "USD": "$"}.get(a.currency, a.currency)
        venue = venue_of(sym) if sym else None
        open_, state = status(venue) if venue else (False, "")
        self.info.set([
            ("Wert", f"{snap.names.get(sym, sym) or '–'}" + (f" · {venue.label}" if venue else "")),
            ("Börse", f"{state} ({venue.hours_berlin()} deutsche Zeit)" if venue else "–",
             "Außerhalb der Handelszeit wird der Auftrag zur nächsten Eröffnung ausgeführt."),
            ("Kurs jetzt", f"{fmt_price(price)} {cur}  ({local(pts)})" if price is not None else "–"),
            ("Im Bestand", f"{display_qty(pos.qty, sym)} Stück ({pos.direction})" if pos and pos.qty else "nichts"),
            ("Bargeld", fmt_money(a.cash, a.currency)) if a.cash >= 0 else
            ("Geliehen (Hebel)", fmt_money(-a.cash, a.currency), "Geld, das TRAID sich für Käufe geliehen hat – "
                                                                "kostet Zinsen."),
            ("Kaufkraft", fmt_money(a.buying_power, a.currency),
             "So viel kannst du höchstens kaufen (Bargeld plus erlaubter Kredit)."),
            ("Hebel aktuell", f"{fmt_factor(a.leverage)} (höchstens {fmt_factor(snap.max_leverage, 1)})"
             if a.equity > 0 else "–"),
        ])
        self._preview(price, a.currency)

    def _preview(self, price, ccy: str) -> None:
        """„Du kaufst ca. 3,1 Stück zu je 1.058,80 € = 3.282,28 € + ca. 1,00 € Gebühr“."""
        from ..fees import get_fee_profile
        from .wizard import parse_amount
        try:
            value = D(str(parse_amount(self.qty.get())))
        except Exception:
            self.preview.configure(text="")
            return
        if price is None or value <= 0:
            self.preview.configure(text="")
            return
        price = D(str(price))
        qty = value if self.qty_mode.get() == "qty" else value / price
        notional = qty * price
        fee = get_fee_profile(self.app.controller.cfg.fee_profile).fee(notional)
        verb = {"buy": "kaufst", "sell": "verkaufst", "short": "verkaufst leer", "cover": "deckst ein"}[
            self.action.get()]
        sym = self.symbol.get().strip()
        cur = {"EUR": "€", "USD": "$"}.get(ccy, ccy)
        self.preview.configure(text=f"Vorschau: Du {verb} ca. {display_qty(qty, sym)} Stück zu je "
                                    f"{fmt_price(price)} {cur} = {fmt_money(notional, ccy)} + ca. "
                                    f"{fmt_money(fee, ccy)} Gebühr.")

    def _send(self):
        from .wizard import parse_amount
        try:
            value = D(str(parse_amount(self.qty.get())))      # deutsche Schreibweise: 1.000 / 0,5
            if value <= 0:
                raise ValueError
        except ValueError:
            self.result.configure(text="Bitte eine positive Menge bzw. einen Betrag eingeben.")
            return
        otype = {"Market": OrderType.MARKET, "Limit": OrderType.LIMIT, "Stop": OrderType.STOP,
                 "Stop-Limit": OrderType.STOP_LIMIT}[self.otype.get()]
        try:
            limit = D(self.limit.get()) if self.limit.get().strip() else None
            stop = D(self.stop.get()) if self.stop.get().strip() else None
        except ValueError:
            self.result.configure(text="Limit/Stop ist keine gültige Zahl.")
            return
        req = ManualOrderRequest(
            symbol=self.symbol.get().strip(), action=self.action.get(),
            qty=value if self.qty_mode.get() == "qty" else None,
            amount=value if self.qty_mode.get() == "amount" else None,
            order_type=otype, limit_price=limit, stop_price=stop,
            tif=TimeInForce.DAY if self.tif.get() == "Tag" else TimeInForce.GTC)
        action_label = dict(self.ACTIONS)[req.action]
        text = (f"{action_label}: {self.qty.get()} {'Stück' if req.qty else self.app.controller.cfg.currency} "
                f"{req.symbol} ({self.otype.get()})")
        live = self.app.controller.cfg.mode_enum is Mode.LIVE
        if live:
            ok = messagebox.askyesno("ECHTGELD-Order bestätigen",
                                     f"{text}\n\nDiese Order wird mit ECHTEM GELD ausgeführt. Senden?", icon="warning")
        else:
            ok = messagebox.askyesno("Order bestätigen", f"{text}\n\nSenden?")
        if not ok:
            return
        success, msg = self.app.controller.manual_order(req)
        self.result.configure(text=msg, foreground=self.app.pal["pos" if success else "neg"])


# ====================================================================== Positionen
class PositionsView(View):
    title = "Positionen"

    def __init__(self, parent, app):
        super().__init__(parent, app)
        panel = ttk.Frame(self, style="Panel.TFrame", padding=10)
        panel.pack(fill="both", expand=True)
        self.table = Table(panel, [("symbol", "Symbol", 110, "w"), ("dir", "Richtung", 80, "center"),
                                   ("qty", "Menge", 90, "e"), ("avg", "Einstand", 100, "e"),
                                   ("last", "Kurs", 100, "e"), ("mv", "Marktwert", 120, "e"),
                                   ("pnl", "Offener G/V", 120, "e"), ("pct", "G/V %", 80, "e")], height=14, name="positionen")
        self.table.pack(fill="both", expand=True)
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(10, 0))
        ttk.Button(bar, text="Ausgewählte Position schließen", command=self._close).pack(side="left")
        self.summary = ttk.Label(bar, text="", style="MutedBg.TLabel")
        self.summary.pack(side="right")

    def on_palette(self, pal):
        self.table.apply_palette(pal)

    def refresh(self, snap):
        if snap is None:
            self.table.set_rows([])
            return
        rows, tags, iids = [], [], []
        ccy = snap.account.currency
        for sym, p in sorted(snap.account.positions.items()):
            pct = (p.last_price - p.avg_price) / p.avg_price * (1 if p.qty > 0 else -1) if p.avg_price and p.last_price else None
            rows.append((sym, p.direction, display_qty(p.qty, sym), fmt_price(p.avg_price),
                         fmt_price(p.last_price) if p.last_price else "–", fmt_money(p.market_value, ccy),
                         fmt_money(p.unrealized_pnl, ccy, True), fmt_pct(pct, True) if pct is not None else "–"))
            tags.append("info")                      # neutral: Gewinn/Verlust steht mit Vorzeichen in der Zeile
            iids.append(sym)
        self.table.set_rows(rows, tags, iids)
        a = snap.account
        self.summary.configure(text=f"{len(rows)} Positionen · Long {fmt_money(a.long_value, ccy)} · "
                                    f"Short {fmt_money(a.short_value, ccy)} · offen {fmt_money(a.unrealized_pnl, ccy, True)}")

    def _close(self):
        values = self.table.selected_values()
        if not values:
            messagebox.showinfo("Position schließen", "Bitte zuerst eine Position auswählen.")
            return
        symbol, direction = values[0], values[1]
        snap = self.app.controller.snapshot()
        pos = snap.account.positions.get(symbol) if snap else None
        if pos is None or not pos.qty:
            messagebox.showinfo("Position schließen", "Diese Position ist bereits geschlossen.")
            return
        qty = abs(pos.qty)                           # genaue Menge – die Anzeige ist gerundet
        action = "sell" if pos.qty > 0 else "cover"
        if not messagebox.askyesno("Position schließen",
                                   f"{symbol}: {direction} {display_qty(qty, symbol)} zum Marktpreis schließen?"):
            return
        ok, msg = self.app.controller.manual_order(ManualOrderRequest(symbol, action, qty=qty))
        if not ok:
            messagebox.showwarning("Position schließen", msg)


# ====================================================================== Transaktionen
class TransactionsView(View):
    title = "Transaktionen"

    def __init__(self, parent, app):
        super().__init__(parent, app)
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(0, 8))
        ttk.Label(bar, text="Filter Symbol:", style="MutedBg.TLabel").pack(side="left")
        self.filter = tk.StringVar()
        ttk.Entry(bar, textvariable=self.filter, width=14).pack(side="left", padx=(6, 12))
        self.status_filter = tk.StringVar(value="Alle")
        ttk.Combobox(bar, textvariable=self.status_filter, state="readonly", width=14,
                     values=["Alle", "Ausgeführt", "Offen", "Abgelehnt", "Storniert"]).pack(side="left")
        ttk.Button(bar, text="CSV exportieren", command=self._export).pack(side="right")
        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True)
        f1 = ttk.Frame(nb, style="Panel.TFrame", padding=6)
        f2 = ttk.Frame(nb, style="Panel.TFrame", padding=6)
        nb.add(f1, text="Ausführungen")
        nb.add(f2, text="Aufträge")
        self.fills = Table(f1, [("ts", "Zeit", 150, "w"), ("symbol", "Symbol", 90, "w"), ("side", "Seite", 70, "center"),
                                ("qty", "Menge", 80, "e"), ("price", "Preis", 90, "e"), ("value", "Kurswert", 110, "e"),
                                ("fee", "Gebühr", 80, "e"), ("pnl", "Realisiert", 100, "e"), ("tag", "Auslöser", 150, "w")],
                           height=16, name="ausfuehrungen")
        self.fills.pack(fill="both", expand=True)
        self.orders = Table(f2, [("ts", "Zeit", 150, "w"), ("id", "Auftrag", 140, "w"), ("symbol", "Symbol", 90, "w"),
                                 ("side", "Seite", 70, "center"), ("qty", "Menge", 80, "e"), ("type", "Typ", 80, "center"),
                                 ("status", "Status", 90, "center"), ("avg", "Ø Preis", 90, "e"),
                                 ("reason", "Grund / Hinweis", 300, "w")], height=16, name="auftraege")
        self.orders.pack(fill="both", expand=True)
        self._fill_rows: list[tuple] = []
        self._tick = 0

    def on_palette(self, pal):
        self.fills.apply_palette(pal)
        self.orders.apply_palette(pal)

    def refresh(self, snap):
        self._tick += 1
        run_id = snap.run_id if snap else None
        if not run_id or self._tick % 2:
            return
        store = self.app.controller.store
        sym = self.filter.get().strip().upper()
        ccy = snap.account.currency
        rows, tags = [], []
        for r in reversed(store.fill_rows(run_id)[-2000:]):
            if sym and sym not in r["symbol"].upper():
                continue
            qty, price = D(r["qty"]), D(r["price"])
            pnl = D(r["realized_pnl"]) if r["realized_pnl"] else None
            rows.append((local(datetime.fromisoformat(r["ts"])), r["symbol"],
                         "Kauf" if r["side"] == "buy" else "Verkauf", display_qty(qty, r["symbol"]), fmt_price(price),
                         fmt_money(qty * price, ccy), fmt_money(D(r["fee"]), ccy),
                         fmt_money(pnl, ccy, True) if pnl else "", r["tag"] or ""))
            tags.append("info")
        self.fills.set_rows(rows, tags)
        self._fill_rows = rows
        status_map = {"Ausgeführt": ("filled",), "Offen": ("open", "new", "partially_filled"),
                      "Abgelehnt": ("rejected",), "Storniert": ("canceled", "expired")}
        wanted = status_map.get(self.status_filter.get())
        orows, otags = [], []
        for o in store.orders(run_id, limit=2000):
            if sym and sym not in o.symbol.upper():
                continue
            if wanted and o.status.value not in wanted:
                continue
            orows.append((local(o.created_at), o.id, o.symbol, "Kauf" if o.side is Side.BUY else "Verkauf",
                          display_qty(o.qty, o.symbol), o.type.value, o.status.value,
                          fmt_price(o.avg_fill_price) if o.avg_fill_price else "", o.reason))
            # Farbe nur für Abweichungen: abgelehnt rot, storniert/abgelaufen grau – Ausgeführtes neutral
            otags.append({"rejected": "error", "canceled": "muted", "expired": "muted"}.get(o.status.value, "info"))
        self.orders.set_rows(orows, otags)

    def _export(self):
        snap = self.app.controller.snapshot()
        if not snap or not snap.run_id:
            messagebox.showinfo("Export", "Kein Lauf vorhanden.")
            return
        path = filedialog.asksaveasfilename(defaultextension=".csv", initialfile=f"traid-{snap.run_id}.csv",
                                            filetypes=[("CSV", "*.csv")])
        if not path:
            return
        store = self.app.controller.store
        run = store.get_run(snap.run_id) or {}
        with open(path, "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.writer(fh, delimiter=";")
            w.writerow(["# Lauf", snap.run_id, "Modus", run.get("mode"), "Konfiguration", run.get("config_hash"),
                        "Daten", run.get("data_hash") or ""])
            w.writerow(["Zeit (UTC)", "Symbol", "Seite", "Menge", "Preis", "Gebühr", "Realisiert", "Auslöser", "Ausführungs-ID"])
            for r in store.fill_rows(snap.run_id):
                w.writerow([r["ts"], r["symbol"], r["side"], r["qty"].replace(".", ","), r["price"].replace(".", ","),
                            r["fee"].replace(".", ","), (r["realized_pnl"] or "").replace(".", ","), r["tag"], r["fill_id"]])
            a = snap.account
            w.writerow([])
            w.writerow(["Depotwert", str(a.equity).replace(".", ","), "Cash", str(a.cash).replace(".", ","),
                        "Gebühren", str(a.fees_paid).replace(".", ","), "Zinsen/Leihe", str(a.financing_paid).replace(".", ",")])
        messagebox.showinfo("Export", f"Gespeichert: {path}")


# ====================================================================== Risiko
class RiskView(View):
    title = "Risiko"

    def __init__(self, parent, app):
        super().__init__(parent, app)
        cards = ttk.Frame(self)
        cards.pack(fill="x")
        self.cards = {}
        for i, (key, title) in enumerate([("dd", "Rückgang vom Höchststand"), ("day", "Ergebnis heute"),
                                          ("lev", "Hebel"), ("orders", "Orders heute")]):
            c = Card(cards, title)
            c.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 8, 0))
            cards.columnconfigure(i, weight=1)
            self.cards[key] = c
        panel = ttk.Frame(self, style="Panel.TFrame", padding=14)
        panel.pack(fill="both", expand=True, pady=(12, 0))
        head = ttk.Frame(panel, style="Inner.TFrame")
        head.pack(fill="x")
        ttk.Label(head, text="Aktive Grenzen", style="H2.TLabel").pack(side="left")
        ttk.Button(head, text="Grenzen ändern …", command=self._edit).pack(side="right")
        ttk.Label(panel, style="Muted.TLabel", wraplength=900, justify="left", text=(
            "Schutzgrenzen legen fest, wie viel TRAID höchstens riskieren darf. Sie greifen automatisch – du musst "
            "nichts tun. Wird eine Grenze erreicht, kauft TRAID nichts Neues mehr; Verkaufen bleibt immer erlaubt.")
        ).pack(anchor="w", pady=(4, 0))
        self.limits = KeyValues(panel)
        self.limits.pack(anchor="w", fill="x", pady=(8, 0))
        self.lock = ttk.Label(panel, text="", style="Panel.TLabel", wraplength=700, justify="left")
        self.lock.pack(anchor="w", pady=(14, 6))
        self.reset_btn = ttk.Button(panel, text="Sperre aufheben", command=self._reset)
        self.reset_btn.pack(anchor="w")
        ttk.Label(panel, style="Muted.TLabel", wraplength=700, justify="left", text=(
            "Ein Prozentlimit garantiert keinen Mindestdepotwert: Kurslücken (z. B. über Nacht) können darüber "
            "hinausgehen.")).pack(anchor="w", pady=(16, 0))

    def _edit(self):
        """Zu den Grenzen in den Einstellungen (Reiter Experte)."""
        self.app.show("settings")
        self.app.settings_view._show_tab("experte")

    def _reset(self):
        if messagebox.askyesno("Sperre aufheben", "Risikosperre wirklich aufheben? Neue Positionen werden wieder erlaubt."):
            from .pin_dialog import require_pin
            if self.app.controller.cfg.mode_enum in (Mode.LIVE, Mode.BROKER_PAPER) and not require_pin(
                    self, self.app.pal, "Risikosperre bei einem Broker-Konto aufheben."):
                return
            self.app.controller.reset_risk()

    def refresh(self, snap):
        from ..config import drawdown_limit
        cfg = self.app.controller.cfg
        r = cfg.risk
        dd_limit = drawdown_limit(self.app.controller.effective)
        self.limits.set([
            ("Höchster Hebel", f"{fmt_factor(r.max_leverage, 1)} (gewünscht {fmt_factor(cfg.trading.leverage, 1)})",
             "Wie viel geliehenes Geld TRAID höchstens nutzen darf. 1,0× = nur dein eigenes Geld."),
            ("Leerverkauf", "erlaubt" if cfg.trading.allow_short else "gesperrt",
             "Auf fallende Kurse setzen (Short). Steigt der Kurs, sind die Verluste nach oben offen."),
            ("Größte Position", f"{fmt_pct(r.max_position_pct, digits=0)} des Depotwerts",
             "So viel vom Depot darf höchstens in einem einzigen Wert stecken."),
            ("Größter Orderwert", fmt_money(D(str(r.max_order_value)), cfg.currency) if r.max_order_value
             else "keine Grenze", "Kein einzelner Auftrag wird größer als dieser Betrag (bei Echtgeld Pflicht)."),
            ("Tagesverlust-Stopp", fmt_pct(r.max_daily_loss_pct, digits=1),
             "Fällt das Depot an einem Tag stärker, kauft TRAID bis morgen nichts Neues."),
            ("Rückgang-Stopp", f"{fmt_pct(dd_limit, digits=1)} (Sperre bis Freigabe)"
             + (" – im Testbetrieb an die Risikostufe angepasst" if dd_limit > r.max_drawdown_pct else ""),
             "Fällt das Depot so weit unter seinen Höchststand, sperrt TRAID neue Käufe, bis du sie hier freigibst."),
            ("Orders pro Tag", str(r.max_orders_per_day), "Schutz vor Fehlern: mehr Aufträge am Tag werden blockiert."),
            ("Höchstes Kursalter", f"{r.max_data_age_seconds} s",
             "Ältere Kurse gelten als veraltet – dann wird nicht gekauft."),
            ("Stop-Loss je Position", fmt_pct(cfg.trading.stop_loss_pct, digits=1) if cfg.trading.use_stop_loss
             else "aus", "Verkauft einen Wert, wenn er so weit unter den Einstand fällt."),
            ("PDT-Schutz (USA)", "an" if r.pdt_protection else "aus",
             "US-Regel für Konten unter 25.000 $: höchstens 3 Tagesgeschäfte in 5 Tagen."),
        ])
        if snap is None:
            for c in self.cards.values():
                c.set("–", "")
            self.lock.configure(text="")
            self.reset_btn.state(["disabled"])
            return
        rs = snap.risk
        self.cards["dd"].set(fmt_pct(rs.get("drawdown") or 0), f"Grenze {fmt_pct(dd_limit, digits=0)}",
                             "neg" if (rs.get("drawdown") or 0) > 0 else None)
        day = rs.get("daily_pnl_pct") or 0
        self.cards["day"].set(fmt_pct(day, True), f"Grenze {fmt_pct(-r.max_daily_loss_pct, digits=1)}", tone(day))
        a = snap.account
        self.cards["lev"].set(fmt_factor(a.leverage) if a.equity > 0 else "–",
                              f"Brutto {fmt_money(a.gross_exposure, a.currency)}")
        self.cards["orders"].set(str(rs.get("orders_today", 0)), f"Daytrades 5 Tage: {rs.get('day_trades_5d', 0)}")
        if rs.get("locked"):
            self.lock.configure(text=f"Gesperrt: {rs.get('lock_reason')}", foreground=self.app.pal["neg"])
            self.reset_btn.state(["!disabled"])
        else:
            self.lock.configure(text="Keine Sperre aktiv", foreground=self.app.pal["pos"])
            self.reset_btn.state(["disabled"])


# ====================================================================== Aktivität
def important_event(e) -> bool:
    """Für „Wichtiges“: Käufe/Verkäufe, Warnungen, Fehler, Risiko-Sperren, Start/Stopp – keine Daten-/Signalzeilen."""
    if e.category == "fill" or e.level in ("warn", "error") or e.category == "risk":
        return True
    if (getattr(e, "data", None) or {}).get("kind") == "umstellung":
        return True                                   # Stufenwechsel: was verkauft wird und wann er fertig ist
    return e.category == "system" and any(w in e.message for w in ("gestartet", "gestoppt", "angehalten",
                                                                   "fortgesetzt", "NOT-AUS"))


def event_text(e) -> str:
    """Ereignis als Satz: Ausführungen ohne Kürzel („Verkauft – Ether: 4,2718 Stück zu je 458,59 € …“)."""
    if e.category == "fill":
        from .simple_overview import fill_toast
        nice = fill_toast(e.data or {})
        if nice:
            return f"{nice[0]} – {nice[1]}".replace("\n", " · ")
    if e.category == "system" and e.message.startswith("Lauf ") and " gestartet" in e.message:
        return "Autopilot gestartet"
    return e.message


class ActivityView(View):
    title = "Aktivität"
    FILTERS = {"Wichtiges": "wichtig", "Alle": None, "Fehler & Warnungen": ("error", "warn"), "Handel": ("trade",),
               "Daten": "data", "Risiko": "risk", "System": "system"}

    def __init__(self, parent, app):
        super().__init__(parent, app)
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(0, 8))
        self.filter = tk.StringVar(value="Wichtiges")      # Käufe, Verkäufe, Warnungen – ohne Datenzeilen
        ttk.Combobox(bar, textvariable=self.filter, state="readonly", width=20,
                     values=list(self.FILTERS)).pack(side="left")
        self.filter.trace_add("write", lambda *_: self._render())
        ttk.Button(bar, text="Logdatei öffnen", command=self._open_log).pack(side="right")
        panel = ttk.Frame(self, style="Panel.TFrame", padding=6)
        panel.pack(fill="both", expand=True)
        self.table = Table(panel, [("ts", "Zeit", 150, "w"), ("level", "Stufe", 70, "center"),
                                   ("cat", "Kategorie", 90, "center"), ("msg", "Ereignis", 700, "w")], height=20, name="aktivitaet")
        self.table.pack(fill="both", expand=True)
        self.events: list[Event] = []

    def on_palette(self, pal):
        self.table.apply_palette(pal)

    def add(self, event: Event) -> None:
        self.events.append(event)
        if len(self.events) > 3000:
            self.events = self.events[-2000:]

    def on_show(self):
        self._render()

    def refresh(self, snap):
        self._render()

    def _render(self):
        f = self.FILTERS[self.filter.get()]
        expert = bool(getattr(self.app.controller.cfg, "ui_expert", False))
        cols = ("ts", "level", "cat", "msg") if expert else ("ts", "msg")
        if tuple(self.table.tree.cget("displaycolumns")) != cols:
            self.table.tree.configure(displaycolumns=cols)   # einfache Ansicht: nur Zeit und Satz
        rows, tags = [], []
        for e in reversed(self.events[-1500:]):
            if f == "wichtig" and not important_event(e):
                continue
            if isinstance(f, tuple) and e.level not in f:
                continue
            if isinstance(f, str) and f != "wichtig" and e.category != f:
                continue
            rows.append((local(e.ts), {"info": "Info", "warn": "Warnung", "error": "FEHLER",
                                       "trade": "Handel"}.get(e.level, e.level), e.category,
                         event_text(e) if f == "wichtig" else e.message))
            tags.append(e.level)
        self.table.set_rows(rows, tags)

    def _open_log(self):
        import os
        import subprocess
        import sys
        from ..config import app_home
        path = app_home() / "logs"
        try:
            if sys.platform.startswith("win"):
                os.startfile(path)  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(path)])
            else:
                subprocess.Popen(["xdg-open", str(path)])
        except Exception:
            messagebox.showinfo("Logdatei", str(path))
