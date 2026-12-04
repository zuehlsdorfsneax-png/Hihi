"""Einfache Übersicht: eine große Zahl, kurze Sätze, je Wert „gekauft für – jetzt wert – plus/minus“, ein Knopf.

Gedacht für den schnellen Blick: Was habe ich, was ist damit passiert, was ist es jetzt wert. Alle Kennzahlen,
Charts und Erklärungen bleiben in der genauen Übersicht (Umschalter oben).
"""
from __future__ import annotations

import tkinter as tk
from datetime import datetime
from decimal import Decimal
from tkinter import ttk

from ..engine import EngineState
from ..models import Side
from ..money import fmt_money, fmt_pct
from . import texts
from .theme import L, M, S, XL, XS, px, type_font


def _tone(pal: dict, value) -> str:
    if value is None or value == 0:
        return pal["muted"]
    return pal["pos"] if value > 0 else pal["neg"]


def when_text(ts: datetime) -> str:
    """„heute 08:20“, „gestern 08:20“ oder „07.06.2024“."""
    local = ts.astimezone()
    today = datetime.now().astimezone().date()
    if local.date() == today:
        return f"heute {local:%H:%M}"
    if (today - local.date()).days == 1:
        return f"gestern {local:%H:%M}"
    return f"{local:%d.%m.%Y}"


def money_lines(snap, account=None, baseline=(None, None)) -> dict:
    """Die Sätze der Geld-Karte – getrennt von der Oberfläche, damit sie testbar sind."""
    a = snap.account
    ccy = a.currency
    since = f"seit Kontoeröffnung am {account.created_date}" if account is not None else "seit dem Start"
    out = {
        "value": fmt_money(a.equity, ccy),
        "change": f"{fmt_money(a.net_pnl, ccy, True)} ({fmt_pct(a.net_pnl_pct, True, 1)}) {since}",
        "change_value": a.net_pnl,
        "paid": f"Eingezahlt: {fmt_money(a.deposits, ccy)}"
                + (" (virtuelles Geld)" if snap.mode.value == "paper" else ""),
    }
    parts = []
    day = texts.day_change(snap)
    if day is not None:
        parts.append(f"Heute: {fmt_money(day, ccy, True)}")
    last_value, last_seen = baseline
    if last_value is not None and last_seen and getattr(snap, "ticks", 1) > 0:
        delta = a.equity - Decimal(str(last_value))
        try:
            seen = when_text(datetime.fromisoformat(last_seen))
        except ValueError:
            seen = ""
        parts.append(f"seit deinem letzten Besuch ({seen}): {fmt_money(delta, ccy, True)}")
    out["recent"] = "  ·  ".join(parts)
    return out


def holding_lines(snap, rows: list[dict]) -> list[dict]:
    """Je gehaltenem Wert: Name, Börse, gekauft für, jetzt wert, plus/minus – plus Bargeld und Geliehenes."""
    from ..exchanges import venue_of
    a = snap.account
    out = []
    for r in rows:
        qty = r["qty"]
        if not qty:
            continue
        cost = abs(Decimal(str(qty))) * Decimal(str(r["avg"])) if r.get("avg") else None
        venue = venue_of(r["symbol"])
        kind = "auf fallende Kurse (Short)" if qty < 0 else ""
        out.append({"name": r["name"], "where": venue.label + (f" · {kind}" if kind else ""),
                    "cost": cost, "value": r["value"], "pnl": r.get("pnl"), "pct": r.get("pct")})
    if a.cash >= 0:
        out.append({"name": "Bargeld", "where": "nicht angelegt – wartet auf eine Gelegenheit", "cost": None,
                    "value": a.cash, "pnl": None, "pct": None})
    else:
        out.append({"name": "Geliehen (Hebel)", "where": "TRAID hat sich Geld geliehen, um mehr zu kaufen. Das "
                                                         "verdoppelt Gewinne und Verluste und kostet Zinsen.",
                    "cost": None, "value": a.cash, "pnl": None, "pct": None})
    return out


def event_sentences(snap, limit: int = 5) -> list[tuple[str, str]]:
    """Letzte Käufe/Verkäufe als ganze Sätze: („heute 08:20“, „Bitcoin für 3.523,37 € verkauft“)."""
    out = []
    ccy = snap.account.currency
    for f in reversed(snap.recent_fills[-limit:]):
        verb = "gekauft" if f.side is Side.BUY else "verkauft"
        name = texts.short_name(snap, f.symbol, 40)
        out.append((when_text(f.ts), f"{name} für {fmt_money(f.qty * f.price, ccy)} {verb}"))
    return out


def sleeve_line(snap, cfg) -> str:
    """Bausteine (z. B. Clever 3.0): wie viel gerade in welchem Teil eingesetzt ist – „Maximal-Regel 3.120 €
    eingesetzt (Rahmen 30 %) · Nur sehr sicher 6.540 € angelegt (Rahmen 70 %)“. Short-Wetten zählen mit ihrem
    Betrag (nicht als Minus). Leer, wenn die Stufe keine Bausteine hat."""
    from ..config import effective_config
    if snap is None or cfg is None:
        return ""
    eff = effective_config(cfg)
    if eff.strategy.name != "bausteine":
        return ""
    ccy = snap.account.currency
    parts = []
    for sl in eff.strategy.params["sleeves"]:
        held = [(s, p) for s, p in snap.account.positions.items() if s in sl["symbols"] and p.qty]
        value = sum((abs(p.qty) * p.last_price for _, p in held), Decimal(0))
        short = any(p.qty < 0 for _, p in held)
        verb = "angelegt" if sl.get("safe") else "eingesetzt"
        parts.append(f"{sl['name']} {fmt_money(value, ccy)} {verb}" + (" (davon Short)" if short else "")
                     + f" – Rahmen {float(sl['share']) * 100:.0f} %")
    return "Bausteine: " + "  ·  ".join(parts) + ". Was gerade keinen Trend hat, wartet als Bargeld."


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
        from .components import InfoBar
        from .widgets import ScrollFrame
        self.app = app
        pal = app.pal
        bar = ttk.Frame(self)
        bar.pack(side="bottom", fill="x", pady=(M, 0))
        self.button = ttk.Button(bar, text="Autopilot starten", style="Accent.TButton", command=self._toggle)
        self.button.pack(side="left")
        self.markets = ttk.Label(bar, text="", style="MutedBg.TLabel")
        self.markets.pack(side="left", padx=(L, 0))
        self.page = ScrollFrame(self, pal, stretch=True, autohide=True)
        self.page.pack(fill="both", expand=True)
        body = self.page.inner
        self.status = InfoBar(body, pal)
        self.status.pack(fill="x")

        self.money = tk.Frame(body, highlightthickness=1)
        self.money.pack(fill="x", pady=(M, 0))
        inner = tk.Frame(self.money, padx=XL, pady=L)
        inner.pack(fill="x")
        self.money_inner = inner
        self.l_title = tk.Label(inner, text="Dein Geld", font=type_font("body_strong"), anchor="w")
        self.l_value = tk.Label(inner, text="–", font=type_font("display"), anchor="w")
        self.l_change = tk.Label(inner, text="", font=type_font("subtitle"), anchor="w", justify="left")
        self.l_paid = tk.Label(inner, text="", font=type_font("body"), anchor="w")
        self.l_recent = tk.Label(inner, text="", font=type_font("body"), anchor="w", justify="left")
        for w in (self.l_title, self.l_value, self.l_change, self.l_paid, self.l_recent):
            w.pack(anchor="w", fill="x")
        self.l_paid.pack_configure(pady=(S, 0))
        inner.bind("<Configure>", lambda e: [w.configure(wraplength=max(e.width - 2 * XL, 160))
                                             for w in (self.l_change, self.l_recent)])

        self.have = ttk.Frame(body, style="Panel.TFrame", padding=(L, M))
        self.have.pack(fill="x", pady=(M, 0))
        ttk.Label(self.have, text="Was du hast", style="H2.TLabel").pack(anchor="w")
        self.sleeves = ttk.Label(self.have, text="", style="Muted.TLabel", wraplength=900, justify="left")
        self.sleeves.pack(anchor="w")
        self.have_rows = tk.Frame(self.have)
        self.have_rows.pack(fill="x", pady=(S, 0))

        self.events = ttk.Frame(body, style="Panel.TFrame", padding=(L, M))
        self.events.pack(fill="x", pady=(M, 0))
        ttk.Label(self.events, text="Was zuletzt passiert ist", style="H2.TLabel").pack(anchor="w")
        self.event_rows = tk.Frame(self.events)
        self.event_rows.pack(fill="x", pady=(S, 0))
        self._sig = None
        self.set_palette(pal)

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
        self.status.set_palette(pal)
        self.money.configure(bg=pal["panel"], highlightbackground=pal["border"])
        self.money_inner.configure(bg=pal["panel"])
        for w in (self.l_title, self.l_paid, self.l_recent):
            w.configure(bg=pal["panel"], fg=pal["muted"] if w is self.l_title else pal["fg"])
        self.l_value.configure(bg=pal["panel"], fg=pal["fg"])
        self.l_change.configure(bg=pal["panel"])
        for frame in (self.have_rows, self.event_rows):
            frame.configure(bg=pal["panel"])
        self._sig = None

    # ------------------------------------------------------------------ Anzeige
    def refresh(self, snap) -> None:
        pal = self.pal
        ctl = self.app.controller
        text, tone = status_sentence(snap, ctl.is_running)
        self.status.set(text, tone)
        working = ctl.is_running and snap is not None and snap.state is EngineState.RUNNING
        self.button.configure(text="Autopilot anhalten" if working else "Autopilot starten",
                              style="TButton" if working else "Accent.TButton")
        symbols = list(snap.names) if snap is not None else list(ctl.cfg.symbols)
        from .. import exchanges
        self.markets.configure(text="Börsen: " + "  ·  ".join(f"{name} {state}" for name, _, state in
                                                               exchanges.summary(symbols)) if symbols else "")
        if snap is None:
            self.l_value.configure(text="–")
            self.l_change.configure(text="Noch keine Zahlen – nach dem Start erscheinen sie hier.", fg=pal["muted"])
            self.l_paid.configure(text="")
            self.l_recent.configure(text="")
            self._rows([], [])
            return
        lines = money_lines(snap, getattr(self.app, "account", None), getattr(self.app, "visit_baseline",
                                                                               (None, None)))
        loading = getattr(snap, "ticks", 1) == 0
        self.l_value.configure(text=lines["value"] if not loading else "…")
        self.l_change.configure(text=lines["change"] if not loading else "Aktuelle Kurse werden geladen …",
                                fg=_tone(pal, lines["change_value"]) if not loading else pal["muted"])
        self.l_paid.configure(text=lines["paid"])
        self.l_recent.configure(text=lines["recent"] if not loading else "")
        from .components import holding_rows
        rows = holding_rows(snap, ctl.quotes_for_display(snap))
        self.sleeves.configure(text=sleeve_line(snap, ctl.cfg))
        self._rows(holding_lines(snap, rows), event_sentences(snap))

    def _rows(self, holdings: list[dict], events: list[tuple[str, str]]) -> None:
        sig = (tuple((h["name"], str(h["value"]), str(h["pnl"])) for h in holdings), tuple(events))
        if sig == self._sig:
            return
        self._sig = sig
        pal = self.pal
        for w in self.have_rows.winfo_children():
            w.destroy()
        for w in self.event_rows.winfo_children():
            w.destroy()
        ccy = self.app.controller.cfg.currency
        if holdings:
            heads = ("", "Gekauft für", "Jetzt wert", "Plus/Minus")
            for col, text in enumerate(heads):
                tk.Label(self.have_rows, text=text, bg=pal["panel"], fg=pal["muted"], font=type_font("caption"),
                         anchor="e" if col else "w").grid(row=0, column=col, sticky="ew", padx=(0 if col == 0 else L, 0))
            self.have_rows.columnconfigure(0, weight=1)
            for i, h in enumerate(holdings, start=1):
                cell = tk.Frame(self.have_rows, bg=pal["panel"])
                cell.grid(row=i, column=0, sticky="ew", pady=(S, 0))
                tk.Label(cell, text=h["name"], bg=pal["panel"], fg=pal["fg"], font=type_font("body_strong"),
                         anchor="w").pack(anchor="w")
                tk.Label(cell, text=h["where"], bg=pal["panel"], fg=pal["muted"], font=type_font("caption"),
                         anchor="w", justify="left", wraplength=px(420)).pack(anchor="w")
                values = (fmt_money(h["cost"], ccy) if h["cost"] is not None else "",
                          fmt_money(h["value"], ccy),
                          (f"{fmt_money(h['pnl'], ccy, True)}  {fmt_pct(h['pct'], True, 1)}"
                           if h["pnl"] is not None and h["pct"] is not None else ""))
                for col, text in enumerate(values, start=1):
                    fg = _tone(pal, h["pnl"]) if col == 3 else (pal["fg"] if col == 2 else pal["muted"])
                    tk.Label(self.have_rows, text=text, bg=pal["panel"], fg=fg,
                             font=type_font("body_strong" if col == 2 else "body"), anchor="e").grid(
                        row=i, column=col, sticky="ne", padx=(L, 0), pady=(S, 0))
        else:
            tk.Label(self.have_rows, text="Noch nichts gekauft.", bg=pal["panel"], fg=pal["muted"],
                     font=type_font("body"), anchor="w").pack(anchor="w")
        if events:
            for when, sentence in events:
                row = tk.Frame(self.event_rows, bg=pal["panel"])
                row.pack(fill="x", pady=(XS, 0))
                tk.Label(row, text=when, bg=pal["panel"], fg=pal["muted"], font=type_font("body"), width=16,
                         anchor="w").pack(side="left")
                tk.Label(row, text=sentence, bg=pal["panel"], fg=pal["fg"], font=type_font("body"),
                         anchor="w").pack(side="left", fill="x", expand=True)
        else:
            tk.Label(self.event_rows, text="Noch keine Käufe oder Verkäufe.", bg=pal["panel"], fg=pal["muted"],
                     font=type_font("body"), anchor="w").pack(anchor="w")
