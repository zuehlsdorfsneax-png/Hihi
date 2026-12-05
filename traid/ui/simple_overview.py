"""Übersicht (Version 3.6): Depotwert, Aufteilung, Bestand, letzte Aufträge – sachlich, ohne Banner und Kärtchen.

Aufbau wie ein Kontoauszug: oben der Wert mit Veränderung und Verlauf, darunter Tabellen mit Spaltenköpfen.
Short-Positionen stehen mit negativem Betrag in der Liste – so ergeben Bestand und Bargeld zusammen den Depotwert.
Alle Kennzahlen für Fortgeschrittene stehen in der Expertenansicht unter „Dashboard“.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from ..engine import EngineState
from ..money import fmt_money, fmt_pct
from ..summary import event_sentences, holding_lines, money_lines  # noqa: F401  (auch von hier importiert)
from .theme import L, M, S, XL, XS, px, type_font


def _tone(pal: dict, value) -> str:
    if value is None or value == 0:
        return pal["muted"]
    return pal["pos"] if value > 0 else pal["neg"]


def status_sentence(snap, running: bool) -> tuple[str, str]:
    if snap is None:
        if running:
            return "Dein Konto wird geladen …", "muted"
        return "Der Autopilot ist aus. Drücke „Autopilot starten“, dann kauft und verkauft TRAID selbst.", "muted"
    if getattr(snap, "ticks", 1) == 0:
        return "Aktuelle Kurse werden geladen …", "muted"
    if snap.state is EngineState.RUNNING:
        return "Der Autopilot arbeitet: TRAID kauft und verkauft selbst, wenn sich der Trend dreht.", "sim"
    if snap.state is EngineState.PAUSED:
        return "Autopilot aus – TRAID verfolgt deine Werte, kauft und verkauft aber nicht.", "muted"
    return "Der Autopilot ist aus.", "muted"


class SimpleOverview(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent)
        from .components import Sparkline
        from .widgets import ScrollFrame
        self.app = app
        pal = app.pal
        bar = ttk.Frame(self)
        bar.pack(side="bottom", fill="x", pady=(M, 0))
        self.button = ttk.Button(bar, text="Autopilot starten", style="Accent.TButton", command=self._toggle)
        self.button.pack(side="left")
        self.hint = ttk.Label(bar, text="", style="MutedBg.TLabel")
        self.hint.pack(side="left", padx=(L, 0))
        # Version 4.1: Stufe wechseln, ohne alles zu verkaufen – mit Vorschau auf den Bestand
        self.level_btn = ttk.Button(bar, text="Stufe wechseln …", command=app.open_level_switch)
        self.level_btn.pack(side="right")
        self.page = ScrollFrame(self, pal, stretch=True, autohide=True)
        self.page.pack(fill="both", expand=True)
        body = self.page.inner

        # Kopf: Wert links, Verlauf rechts
        self.head = tk.Frame(body, highlightthickness=1)
        self.head.pack(fill="x")
        left = tk.Frame(self.head, padx=XL, pady=L)
        left.pack(side="left", fill="both", expand=True)
        right = tk.Frame(self.head, padx=XL, pady=L)
        right.pack(side="right", fill="y")
        self.head_parts = (left, right)
        self.l_title = tk.Label(left, text="Depotwert", font=type_font("caption"), anchor="w")
        self.l_value = tk.Label(left, text="–", font=type_font("display"), anchor="w")
        self.l_change = tk.Label(left, text="", font=type_font("subtitle"), anchor="w", justify="left")
        self.l_paid = tk.Label(left, text="", font=type_font("body"), anchor="w", justify="left")
        for w in (self.l_title, self.l_value, self.l_change, self.l_paid):
            w.pack(anchor="w", fill="x")
        self.l_paid.pack_configure(pady=(XS, 0))
        left.bind("<Configure>", lambda e: [w.configure(wraplength=max(e.width - 2 * XL, 160))
                                            for w in (self.l_change, self.l_paid)])
        self.spark = Sparkline(right, pal, width=px(240), height=px(72))
        self.spark.pack(anchor="e")
        self.l_spark = tk.Label(right, text="", font=type_font("caption"), anchor="e")
        self.l_spark.pack(anchor="e", fill="x")

        self.alloc = self._section(body, "Aufteilung")
        self.alloc_rows = tk.Frame(self.alloc)
        self.alloc_rows.pack(fill="x", pady=(S, 0))
        self.have = self._section(body, "Bestand")
        self.have_rows = tk.Frame(self.have)
        self.have_rows.pack(fill="x", pady=(S, 0))
        self.events = self._section(body, "Letzte Käufe und Verkäufe")
        self.event_rows = tk.Frame(self.events)
        self.event_rows.pack(fill="x", pady=(S, 0))
        self._sig = None
        self.set_palette(pal)

    @staticmethod
    def _section(body, title: str) -> ttk.Frame:
        frame = ttk.Frame(body, style="Panel.TFrame", padding=(L, M))
        frame.pack(fill="x", pady=(M, 0))
        ttk.Label(frame, text=title, style="H2.TLabel").pack(anchor="w")
        return frame

    # ------------------------------------------------------------------ Bedienung
    def _toggle(self):
        snap = self.app.controller.snapshot()
        if self.app.controller.is_running and snap is not None and snap.state is EngineState.RUNNING:
            self.app.stop_run()
        else:
            self.app.start_run()

    def set_palette(self, pal: dict) -> None:
        self.pal = pal
        self.page.set_palette(pal)
        self.head.configure(bg=pal["panel"], highlightbackground=pal["border"])
        for w in self.head_parts:
            w.configure(bg=pal["panel"])
        self.l_title.configure(bg=pal["panel"], fg=pal["muted"])
        self.l_value.configure(bg=pal["panel"], fg=pal["fg"])
        self.l_change.configure(bg=pal["panel"])
        self.l_paid.configure(bg=pal["panel"], fg=pal["muted"])
        self.l_spark.configure(bg=pal["panel"], fg=pal["muted"])
        self.spark.set_palette(pal)
        for frame in (self.alloc_rows, self.have_rows, self.event_rows):
            frame.configure(bg=pal["panel"])
        self._sig = None

    # ------------------------------------------------------------------ Anzeige
    def refresh(self, snap) -> None:
        pal = self.pal
        ctl = self.app.controller
        working = ctl.is_running and snap is not None and snap.state is EngineState.RUNNING
        self.button.configure(text="Autopilot anhalten" if working else "Autopilot starten",
                              style="TButton" if working else "Accent.TButton")
        text, _ = status_sentence(snap, ctl.is_running)
        self.hint.configure(text="" if working else text)
        from ..levelswitch import current_level, level_title
        key = current_level(ctl.cfg)
        self.level_btn.configure(text=f"Stufe {level_title(key)} · wechseln …" if key else "Stufe wählen …")
        if snap is None:
            self.l_value.configure(text="–")
            self.l_change.configure(text="Noch keine Zahlen – nach dem Start erscheinen sie hier.", fg=pal["muted"])
            self.l_paid.configure(text="")
            self.spark.set([])
            self.l_spark.configure(text="")
            self._render([], [], [], snap)
            return
        lines = money_lines(snap, getattr(self.app, "account", None), getattr(self.app, "visit_baseline",
                                                                               (None, None)))
        loading = getattr(snap, "ticks", 1) == 0
        self.l_value.configure(text=lines["value"] if not loading else "…")
        self.l_change.configure(text=lines["change"] if not loading else "Aktuelle Kurse werden geladen …",
                                fg=_tone(pal, lines["change_value"]) if not loading else pal["muted"])
        extra = lines["recent"].replace("  ·  ", " · ")
        self.l_paid.configure(text=lines["paid"] + (f" · {extra}" if extra and not loading else ""))
        curve = [float(v) for _, v in (snap.equity_curve or [])[-400:]]
        self.spark.set(curve)
        if len(snap.equity_curve or []) >= 2:
            self.l_spark.configure(text=f"Verlauf seit {snap.equity_curve[-min(400, len(snap.equity_curve))][0]
                                                       .astimezone():%d.%m.%Y}")
        else:
            self.l_spark.configure(text="Verlauf erscheint nach den ersten Kursen")
        from .components import holding_rows
        rows = holding_rows(snap, ctl.quotes_for_display(snap))
        self._render(allocation_rows(snap, ctl.cfg), holding_lines(snap, rows), event_rows(snap), snap)

    def _render(self, alloc: list[tuple], holdings: list[dict], events: list[tuple], snap) -> None:
        sig = (tuple(alloc), tuple((h["name"], str(h["value"]), str(h["pnl"])) for h in holdings), tuple(events))
        if sig == self._sig:
            return
        self._sig = sig
        pal = self.pal
        for frame in (self.alloc_rows, self.have_rows, self.event_rows):
            for w in frame.winfo_children():
                w.destroy()
        ccy = self.app.controller.cfg.currency
        if alloc:
            self.alloc.pack(fill="x", pady=(M, 0), before=self.have)
            _table(self.alloc_rows, pal, ("Teil", "Ziel", "Jetzt angelegt", ""),
                   [(name, target, value, note) for name, target, value, note in alloc], numeric=(1, 2))
        else:
            self.alloc.pack_forget()
        if holdings:
            table = []
            for h in holdings:
                short = "Short" in h["where"]
                value = -abs(h["value"]) if short and h["value"] is not None else h["value"]
                result = (f"{fmt_money(h['pnl'], ccy, True)}  ({fmt_pct(h['pct'], True, 1)})"
                          if h["pnl"] is not None and h["pct"] is not None else "")
                name = h["name"] + (" · Short" if short else "")
                table.append((name, fmt_money(h["cost"], ccy) if h["cost"] is not None else "",
                              fmt_money(value, ccy), result, _tone(pal, h["pnl"])))
            _table(self.have_rows, pal, ("Wert", "Einstand", "Jetzt", "Ergebnis"),
                   [r[:4] for r in table], numeric=(1, 2, 3), tones={i: r[4] for i, r in enumerate(table)},
                   tone_col=3)
            tk.Label(self.have_rows, text="Short = Wette auf fallende Kurse; der Betrag zählt gegen das Depot. "
                                          "Bestand und Bargeld ergeben zusammen den Depotwert." if any(
                                              "Short" in h["where"] for h in holdings) else "",
                     bg=pal["panel"], fg=pal["muted"], font=type_font("caption"), anchor="w", justify="left"
                     ).grid(row=len(table) + 2, column=0, columnspan=4, sticky="w", pady=(S, 0))
        else:
            tk.Label(self.have_rows, text="Noch nichts gekauft.", bg=pal["panel"], fg=pal["muted"],
                     font=type_font("body"), anchor="w").pack(anchor="w")
        if events:
            _table(self.event_rows, pal, ("Wert", "Auftrag", "Betrag", "Zeit"),
                   [(name, kind, amount, when) for when, kind, name, amount in events], numeric=(2, 3))
        else:
            tk.Label(self.event_rows, text="Noch keine Käufe oder Verkäufe.", bg=pal["panel"], fg=pal["muted"],
                     font=type_font("body"), anchor="w").pack(anchor="w")


def _table(frame, pal, heads, rows, numeric=(), tones=None, tone_col=None) -> None:
    """Schlichte Tabelle: Spaltenköpfe, feine Linie, Zahlen rechtsbündig."""
    tones = tones or {}
    frame.columnconfigure(0, weight=1)
    for col, text in enumerate(heads):
        tk.Label(frame, text=text, bg=pal["panel"], fg=pal["muted"], font=type_font("caption"),
                 anchor="e" if col in numeric else "w").grid(row=0, column=col, sticky="ew",
                                                             padx=(0 if col == 0 else L, 0))
    tk.Frame(frame, bg=pal["border"], height=1).grid(row=1, column=0, columnspan=len(heads), sticky="ew",
                                                     pady=(XS, 0))
    for i, row in enumerate(rows):
        for col, text in enumerate(row):
            fg = tones.get(i, pal["fg"]) if col == tone_col else (pal["fg"] if col in (0, 2) else pal["muted"])
            tk.Label(frame, text=text, bg=pal["panel"], fg=fg,
                     font=type_font("body_strong" if col == 0 else "body"),
                     anchor="e" if col in numeric else "w").grid(row=i + 2, column=col, sticky="ew",
                                                                 padx=(0 if col == 0 else L, 0), pady=(S, 0))


def allocation_rows(snap, cfg) -> list[tuple[str, str, str, str]]:
    """Aufteilung bei Stufen aus Bausteinen: (Teil, Ziel, jetzt angelegt, Hinweis)."""
    from decimal import Decimal
    from ..config import effective_config
    eff = effective_config(cfg)
    if snap is None or eff.strategy.name != "bausteine":
        return []
    ccy = snap.account.currency
    equity = snap.account.equity or Decimal(1)
    out = []
    for sl in eff.strategy.params["sleeves"]:
        held = [p for s, p in snap.account.positions.items() if s in sl["symbols"] and p.qty]
        value = sum((abs(p.qty) * p.last_price for p in held), Decimal(0))
        from . import texts
        what = "Geldmarkt, Anleihen, Gold" if sl.get("safe") else ", ".join(
            _plain_name(texts.short_name(snap, s, 24)) for s in sl["symbols"][:3])
        note = "kein Aufwärtstrend – wartet als Bargeld" if value == 0 else (
            "davon Short" if any(p.qty < 0 for p in held) else "")
        out.append((f"{sl['name']} ({what})", f"{float(sl['share']) * 100:.0f} %",
                    f"{fmt_money(value, ccy)} ({float(value / equity) * 100:.0f} %)", note))
    return out


def _plain_name(name: str) -> str:
    """„iShares NASDAQ 100 UCITS ETF“ → „Nasdaq-100“; Krypto-Paare ohne Währung."""
    low = name.lower()
    if "nasdaq" in low:
        return "Nasdaq-100"
    if name.upper().startswith("BTC"):
        return "Bitcoin"
    if name.upper().startswith("ETH"):
        return "Ether"
    return name.split(" (")[0]


def event_rows(snap, limit: int = 6) -> list[tuple[str, str, str, str]]:
    """Letzte Aufträge als Tabellenzeilen: (Zeit, Kauf/Verkauf, Wert, Betrag)."""
    from ..models import Side
    from ..ui import texts
    out = []
    ccy = snap.account.currency
    for f in reversed(snap.recent_fills[-limit:]):
        out.append((f"{f.ts.astimezone():%d.%m. %H:%M}", "Kauf" if f.side is Side.BUY else "Verkauf",
                    texts.short_name(snap, f.symbol, 40), fmt_money(f.qty * f.price, ccy)))
    return out


def fill_toast(data: dict, snap=None) -> tuple[str, str] | None:
    """Hinweis zu einer Ausführung in Alltagssprache: („Verkauft“, „Ether: 4,2718 Stück zu je 458,59 € …“)."""
    from decimal import Decimal, InvalidOperation

    from ..money import fmt_price
    from ..ui import texts
    try:
        sym, qty, price = data["symbol"], Decimal(data["qty"]), Decimal(data["price"])
        fee, realized = Decimal(data.get("fee", "0")), Decimal(data.get("realized", "0"))
    except (KeyError, InvalidOperation, TypeError):
        return None
    ccy = data.get("ccy", "EUR")
    unit = {"EUR": "€", "USD": "$"}.get(ccy, ccy)
    kind = data.get("kind", "")
    title = {"Short": "Short eröffnet", "Eindecken": "Short geschlossen"}.get(
        kind, "Gekauft" if data.get("side") == "Kauf" else "Verkauft")
    amount = qty.quantize(Decimal("1")) if qty >= 100 else qty.quantize(Decimal("0.0001")).normalize()
    text = (f"{_plain_name(texts.short_name(snap, sym, 40))}: {f'{amount:f}'.replace('.', ',')} Stück zu je "
            f"{fmt_price(price)} {unit} = {fmt_money(qty * price, ccy)}")
    if realized:
        text += f"\nErgebnis {fmt_money(realized, ccy, signed=True)}"
    if fee:
        text += f" · Gebühr {fmt_money(fee, ccy)}" if realized else f"\nGebühr {fmt_money(fee, ccy)}"
    if kind == "Short":
        text += " · Wette auf fallende Kurse"
    return title, text
