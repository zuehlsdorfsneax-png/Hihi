"""Bausteine für die aufgefrischte Oberfläche: Mini-Kurve, Kennzahl-Karte, Status-Pille und eine Werte-Tabelle mit
Live-Kursen (Farbblitz bei Kursänderung)."""
from __future__ import annotations

import tkinter as tk
from decimal import Decimal

from ..money import fmt_money, fmt_pct, fmt_qty
from .theme import ui_font


class Sparkline(tk.Canvas):
    """Kleine Verlaufskurve ohne Achsen – mit Fläche darunter."""

    def __init__(self, parent, pal: dict, width=220, height=46, bg_key="panel"):
        super().__init__(parent, width=width, height=height, highlightthickness=0, borderwidth=0,
                         bg=pal[bg_key])
        self.pal, self.bg_key = pal, bg_key
        self._values: list[float] = []
        self.bind("<Configure>", lambda e: self._draw())

    def set_palette(self, pal: dict) -> None:
        self.pal = pal
        self.configure(bg=pal[self.bg_key])
        self._draw()

    def set(self, values: list[float]) -> None:
        values = [float(v) for v in values if v is not None]
        if len(values) > 300:                        # nur die Form zählt: ausdünnen
            step = len(values) / 300
            values = [values[int(i * step)] for i in range(300)] + [values[-1]]
        if values == self._values:
            return
        self._values = values
        self._draw()

    def _draw(self) -> None:
        self.delete("all")
        v = self._values
        w, h = max(self.winfo_width(), 10), max(self.winfo_height(), 10)
        if len(v) < 2:
            return
        lo, hi = min(v), max(v)
        span = (hi - lo) or abs(hi) * 0.01 or 1.0
        pad = 3
        pts = [(pad + i * (w - 2 * pad) / (len(v) - 1), h - pad - (x - lo) / span * (h - 2 * pad))
               for i, x in enumerate(v)]
        color = self.pal["pos"] if v[-1] >= v[0] else self.pal["neg"]
        soft = self.pal["pos_soft"] if v[-1] >= v[0] else self.pal["neg_soft"]
        poly = [(pts[0][0], h)] + pts + [(pts[-1][0], h)]
        self.create_polygon(*[c for p in poly for c in p], fill=soft, outline="")
        self.create_line(*[c for p in pts for c in p], fill=color, width=2, smooth=True)
        self.create_oval(pts[-1][0] - 3, pts[-1][1] - 3, pts[-1][0] + 3, pts[-1][1] + 3, fill=color, outline="")


class StatCard(tk.Frame):
    """Kennzahl-Karte: kleiner Titel, große Zahl, Unterzeile, farbiger Streifen links."""

    def __init__(self, parent, pal: dict, title: str, accent_key: str = "accent", tip: str | None = None,
                 value_size: int = 17):
        super().__init__(parent, bg=pal["panel"], highlightbackground=pal["border"], highlightthickness=1)
        self.pal, self.accent_key = pal, accent_key
        self.stripe = tk.Frame(self, bg=pal[accent_key], width=4)
        self.stripe.pack(side="left", fill="y")
        body = tk.Frame(self, bg=pal["panel"], padx=14, pady=10)
        body.pack(side="left", fill="both", expand=True)
        self.body = body
        self.title = tk.Label(body, text=title.upper(), bg=pal["panel"], fg=pal["muted"], font=ui_font(8, True),
                              anchor="w")
        self.title.pack(anchor="w")
        self.value = tk.Label(body, text="–", bg=pal["panel"], fg=pal["fg"], font=ui_font(value_size, True),
                              anchor="w")
        self.value.pack(anchor="w", pady=(2, 0))
        self.sub = tk.Label(body, text="", bg=pal["panel"], fg=pal["muted"], font=ui_font(9), anchor="w",
                            justify="left")
        self.sub.pack(anchor="w")
        if tip:
            from .widgets import ToolTip
            ToolTip(self.title, tip, lambda: self.pal)

    def set(self, value: str, sub: str = "", tone: str | None = None) -> None:
        self.value.configure(text=value, fg=self.pal[tone] if tone else self.pal["fg"])
        self.sub.configure(text=sub)

    def set_palette(self, pal: dict) -> None:
        self.pal = pal
        self.configure(bg=pal["panel"], highlightbackground=pal["border"])
        self.stripe.configure(bg=pal[self.accent_key])
        for w in (self.body, self.title, self.value, self.sub):
            w.configure(bg=pal["panel"])
        self.title.configure(fg=pal["muted"])
        self.sub.configure(fg=pal["muted"])


class Pill(tk.Label):
    """Kleine farbige Marke, z. B. „● Markt offen“ oder „Hebel 2x“."""

    def __init__(self, parent, pal: dict, text: str = "", tone: str = "muted"):
        super().__init__(parent, text=text, font=ui_font(9, True), padx=10, pady=3)
        self.pal = pal
        self.set(text, tone)

    def set(self, text: str, tone: str = "muted") -> None:
        self.tone = tone
        bg = self.pal.get(f"{tone}_soft", self.pal["chip"])
        fg = self.pal.get(tone, self.pal["fg"]) if tone != "muted" else self.pal["muted"]
        self.configure(text=text, bg=bg, fg=fg)

    def set_palette(self, pal: dict) -> None:
        self.pal = pal
        self.set(self.cget("text"), self.tone)


# ---------------------------------------------------------------------------------------------- Werte-Tabelle
COLUMNS = (("Wert", 26, "w"), ("Status", 18, "w"), ("Stück", 11, "e"), ("Einstand", 11, "e"),
           ("Kurs jetzt", 15, "e"), ("Heute", 8, "e"), ("Wert €", 12, "e"), ("Gewinn", 17, "e"), ("Anteil", 10, "w"))


class HoldingsTable(tk.Frame):
    """Was TRAID gerade hält und wo die Kurse stehen – mit Farbblitz, wenn sich ein Kurs ändert."""

    def __init__(self, parent, pal: dict, show_watch: bool = True):
        super().__init__(parent, bg=pal["panel"])
        self.pal = pal
        self.show_watch = show_watch
        self._rows: dict[str, dict] = {}
        self._prices: dict[str, Decimal] = {}
        self._sig = None
        self.columnconfigure(0, weight=3)
        for i in range(1, len(COLUMNS)):
            self.columnconfigure(i, weight=1)
        self._header()

    def _header(self) -> None:
        for i, (title, width, anchor) in enumerate(COLUMNS):
            tk.Label(self, text=title, bg=self.pal["panel"], fg=self.pal["muted"], font=ui_font(8, True),
                     anchor=anchor, width=width).grid(row=0, column=i, sticky="ew", padx=4, pady=(0, 4))

    def set_palette(self, pal: dict) -> None:
        self.pal = pal
        self.configure(bg=pal["panel"])
        for w in self.winfo_children():
            w.destroy()
        self._rows.clear()
        self._sig = None
        self._header()

    def update_rows(self, rows: list[dict], currency: str) -> None:
        """rows: symbol, name, qty, avg, price, day_pct, value, pnl, pct, share, chips [(text, tone)]."""
        if not self.show_watch:
            rows = [r for r in rows if r["qty"]]
        sig = tuple(r["symbol"] for r in rows)
        if sig != self._sig:
            for w in self.winfo_children():
                if int(w.grid_info().get("row", 0)) > 0:
                    w.destroy()
            self._rows.clear()
            self._sig = sig
            if not rows:
                tk.Label(self, text="Noch keine Werte – nach dem Start erscheinen sie hier.", bg=self.pal["panel"],
                         fg=self.pal["muted"], anchor="w").grid(row=1, column=0, columnspan=len(COLUMNS), sticky="w",
                                                                padx=4, pady=6)
            for n, r in enumerate(rows, start=1):
                self._rows[r["symbol"]] = self._make_row(n, r)
        for r in rows:
            self._fill(self._rows[r["symbol"]], r, currency)

    def _make_row(self, n: int, r: dict) -> dict:
        bg = self.pal["stripe"] if n % 2 == 0 else self.pal["panel"]
        cells = {}
        name = tk.Frame(self, bg=bg)
        name.grid(row=n, column=0, sticky="nsew")
        cells["name"] = tk.Label(name, bg=bg, fg=self.pal["fg"], font=ui_font(10, True), anchor="w")
        cells["name"].pack(anchor="w", padx=6, pady=(4, 0))
        cells["symbol"] = tk.Label(name, bg=bg, fg=self.pal["muted"], font=ui_font(8), anchor="w")
        cells["symbol"].pack(anchor="w", padx=6, pady=(0, 4))
        chips = tk.Frame(self, bg=bg)
        chips.grid(row=n, column=1, sticky="nsew")
        cells["chips"] = chips
        for key, col in (("qty", 2), ("avg", 3), ("price", 4), ("day", 5), ("value", 6), ("pnl", 7)):
            lbl = tk.Label(self, bg=bg, fg=self.pal["fg"], font=ui_font(10, key in ("price", "value")), anchor="e")
            lbl.grid(row=n, column=col, sticky="nsew", ipadx=6)
            cells[key] = lbl
        share = tk.Canvas(self, bg=bg, height=18, width=80, highlightthickness=0)
        share.grid(row=n, column=8, sticky="nsew", padx=(6, 4))
        cells["share"] = share
        cells["bg"] = bg
        return cells

    def _fill(self, c: dict, r: dict, ccy: str) -> None:
        pal = self.pal
        c["name"].configure(text=r["name"][:34])
        c["symbol"].configure(text=r["symbol"] + (f" · seit {r['since']}" if r.get("since") else ""))
        chips = r.get("chips") or []
        old = [(w.cget("text")) for w in c["chips"].winfo_children()]
        if old != [t for t, _ in chips]:
            for w in c["chips"].winfo_children():
                w.destroy()
            for text, tone in chips:
                Pill(c["chips"], pal, text, tone).pack(side="left", padx=(4, 0), pady=6)
        qty = r["qty"]
        c["qty"].configure(text=fmt_qty(qty) if qty else "–", fg=pal["fg"] if qty else pal["muted"])
        c["avg"].configure(text=fmt_money(r["avg"], ccy) if r.get("avg") else "–", fg=pal["muted"])
        price = r.get("price")
        prev = self._prices.get(r["symbol"])
        c["price"].configure(text=fmt_money(price, ccy) if price is not None else "–")
        if price is not None and prev is not None and price != prev:
            self._flash(c["price"], "pos" if price > prev else "neg", c["bg"])
        if price is not None:
            self._prices[r["symbol"]] = price
        day = r.get("day_pct")
        c["day"].configure(text=fmt_pct(day, True) if day is not None else "–",
                           fg=pal["pos"] if day and day > 0 else (pal["neg"] if day and day < 0 else pal["muted"]))
        c["value"].configure(text=fmt_money(r["value"], ccy) if qty else "–")
        pnl, pct = r.get("pnl"), r.get("pct")
        if pnl is not None and pct is not None:
            c["pnl"].configure(text=f"{fmt_money(pnl, ccy, True)}  {fmt_pct(pct, True)}",
                               fg=pal["pos"] if pnl > 0 else (pal["neg"] if pnl < 0 else pal["muted"]))
        else:
            c["pnl"].configure(text="–", fg=pal["muted"])
        cv = c["share"]
        cv.delete("all")
        share = float(r.get("share") or 0)
        w = max(cv.winfo_width(), 80)
        if share > 0:
            cv.create_rectangle(0, 6, w - 30, 13, fill=pal["chip"], outline="")
            cv.create_rectangle(0, 6, (w - 30) * min(share, 1.0), 13, fill=pal["accent"], outline="")
            cv.create_text(w - 2, 9, text=f"{share * 100:.0f} %", anchor="e", fill=pal["muted"], font=ui_font(8))

    def _flash(self, label: tk.Label, tone: str, bg: str) -> None:
        label.configure(bg=self.pal[f"{tone}_soft"], fg=self.pal[tone])
        label.after(900, lambda: label.winfo_exists() and label.configure(bg=bg, fg=self.pal["fg"]))


def holding_rows(snap, quotes: dict | None = None) -> list[dict]:
    """Zeilen für die Werte-Tabelle aus dem Engine-Zustand – mit Anzeige-Kursen, wenn die frischer sind."""
    from . import texts
    if snap is None:
        return []
    a = snap.account
    quotes = quotes or {}
    rows = []
    first_buy = {}
    for f in snap.recent_fills:
        first_buy.setdefault(f.symbol, f.ts)
    for sym in list(dict.fromkeys(list(snap.names) + list(a.positions))):
        pos = a.positions.get(sym)
        price, pts = snap.last_prices.get(sym, (None, None))
        q = quotes.get(sym)
        if q is not None and (pts is None or q[1] > pts):
            price = q[0]
        hist = snap.history.get(sym) or []
        prev = None
        if hist:
            last_ts = hist[-1][0]
            today = (pts or last_ts).date() if (pts or last_ts) else None
            prior = [v for t, v in hist if today is None or t.date() < today]
            prev = prior[-1] if prior else None
        day_pct = (Decimal(str(price)) / Decimal(str(prev)) - 1) if price is not None and prev else None
        qty = pos.qty if pos and pos.qty else 0
        chips = []
        if qty:
            value = abs(qty) * Decimal(str(price)) if price is not None else pos.market_value
            sign = 1 if qty > 0 else -1
            pnl = (Decimal(str(price)) - pos.avg_price) * qty if price is not None and pos.avg_price else None
            pct = (Decimal(str(price)) / pos.avg_price - 1) * sign if price is not None and pos.avg_price else None
            chips.append(("Short", "neg") if qty < 0 else ("Gehalten", "pos"))
            share = value / a.equity if a.equity > 0 else 0
            if share > 1.05:
                chips.append((f"Hebel {share:.1f}x", "warn"))
        else:
            value, pnl, pct, share = Decimal(0), None, None, 0
            chips.append(("beobachtet", "muted"))
        if texts.is_real_pending(snap, sym, snap.pending.get(sym)):
            chips.append(("Auftrag zur Eröffnung", "accent"))
        since = None
        if qty and pos is not None and getattr(pos, "opened_at", None):
            since = pos.opened_at.astimezone().strftime("%d.%m.%Y")
        rows.append({"symbol": sym, "name": texts.short_name(snap, sym), "qty": qty,
                     "avg": pos.avg_price if qty else None, "price": price, "day_pct": day_pct, "value": value,
                     "pnl": pnl, "pct": pct, "share": share, "chips": chips, "since": since})
    rows.sort(key=lambda r: (0 if r["qty"] else 1, -float(r["value"] or 0)))
    return rows
