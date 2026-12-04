"""Bausteine für die aufgefrischte Oberfläche: Mini-Kurve, Kennzahl-Karte, Status-Pille und eine Werte-Tabelle mit
Live-Kursen (Farbblitz bei Kursänderung)."""
from __future__ import annotations

import tkinter as tk
from decimal import Decimal

from ..money import fmt_factor, fmt_money, fmt_pct
from .texts import display_qty
from .theme import L, M, S, XS, px, type_font, ui_font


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
        color, soft = self.pal["line1"], self.pal["accent_soft"]      # neutral: Gewinn/Verlust steht als Text daneben
        poly = [(pts[0][0], h)] + pts + [(pts[-1][0], h)]
        self.create_polygon(*[c for p in poly for c in p], fill=soft, outline="")
        self.create_line(*[c for p in pts for c in p], fill=color, width=2, smooth=True)
        self.create_oval(pts[-1][0] - 3, pts[-1][1] - 3, pts[-1][0] + 3, pts[-1][1] + 3, fill=color, outline="")


class StatCard(tk.Frame):
    """Kennzahl-Karte: kleine Beschriftung, große Zahl, Unterzeile (Windows-11-Karte: Fläche + feine Linie)."""

    def __init__(self, parent, pal: dict, title: str, accent_key: str = "accent", tip: str | None = None,
                 value_size: int = 18, flat: bool = False):
        # flat: ohne eigene Linie und Innenabstand – als Kennzahl-Block innerhalb einer anderen Karte
        super().__init__(parent, bg=pal["panel"], highlightbackground=pal["border"], highlightthickness=0 if flat else 1)
        self.pal, self.accent_key = pal, accent_key
        body = tk.Frame(self, bg=pal["panel"], padx=0 if flat else L, pady=0 if flat else M)
        body.pack(side="left", fill="both", expand=True)
        self.body = body
        self.title = tk.Label(body, text=title, bg=pal["panel"], fg=pal["muted"], font=type_font("caption"),
                              anchor="w")
        self.title.pack(anchor="w")
        self.value = tk.Label(body, text="–", bg=pal["panel"], fg=pal["fg"], font=ui_font(value_size, True),
                              anchor="w")
        self.value.pack(anchor="w", pady=(2, 0))
        self.sub = tk.Label(body, text="", bg=pal["panel"], fg=pal["muted"], font=type_font("caption"), anchor="w",
                            justify="left", wraplength=px(150))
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
        for w in (self.body, self.title, self.value, self.sub):
            w.configure(bg=pal["panel"])
        self.title.configure(fg=pal["muted"])
        self.sub.configure(fg=pal["muted"])


class Pill(tk.Label):
    """Kleine Marke mit heller Fläche und farbiger Schrift, z. B. „Gehalten“ oder „Hebel 1,5×“."""

    def __init__(self, parent, pal: dict, text: str = "", tone: str = "muted"):
        super().__init__(parent, text=text, font=type_font("caption"), padx=S, pady=2)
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


# ---------------------------------------------------------------------------------------------- Käufe/Verkäufe
class TradeList(tk.Frame):
    """Letzte Käufe und Verkäufe: je Zeile ein schmaler Farbstrich (Kauf grün, Verkauf rot – die Bedeutung steht
    zusätzlich als Wort davor), Zeitpunkt, Name und rechtsbündig der Betrag. Ist die Liste schmal, wird der Name
    gekürzt, nie der Betrag; Details (Stückzahl, Kurs) im Tooltip. Zeigt nur so viele Zeilen, wie vollständig
    hineinpassen – keine halb abgeschnittenen Zeilen am unteren Rand."""

    def __init__(self, parent, pal: dict, empty_text: str, width: int = 1, height: int = 120):
        super().__init__(parent, bg=pal["panel"], width=width, height=height)
        self.pal, self.empty_text = pal, empty_text
        self.pack_propagate(False)          # Größe kommt vom Platz in der Karte, nicht von der Zeilenzahl
        self._data: list[tuple] = []
        self._rows: list[tk.Frame] = []
        self._sig = None
        self.bind("<Configure>", lambda e: self._fit())
        self._build()

    def set_rows(self, rows: list[tuple[str, str, str, str, str]]) -> None:
        """rows: (Zeitpunkt, Text, Betrag, Farbton, Details) – siehe texts.trade_rows."""
        sig = tuple(rows)
        if sig == self._sig:
            return
        self._sig = sig
        self._data = list(rows)
        self._build()

    def set_palette(self, pal: dict) -> None:
        self.pal = pal
        self.configure(bg=pal["panel"])
        self._build()

    def _build(self) -> None:
        from .widgets import ToolTip
        pal = self.pal
        for w in self.winfo_children():
            w.destroy()
        self._rows = []
        if not self._data:
            tk.Label(self, text=self.empty_text, bg=pal["panel"], fg=pal["muted"], anchor="w",
                     font=type_font("body")).pack(anchor="w")
            return
        for when, text, amount, tone, detail in self._data:
            row = tk.Frame(self, bg=pal["panel"])
            tk.Frame(row, bg=pal[tone], width=3, height=px(16)).pack(side="left")
            # feste Breite in Zeichen: Namen beginnen in jeder Zeile an derselben Stelle
            tk.Label(row, text=when, bg=pal["panel"], fg=pal["muted"], anchor="w", font=type_font("body"),
                     width=len(when)).pack(side="left", padx=(S, 0))
            tk.Label(row, text=amount, bg=pal["panel"], fg=pal["fg"], anchor="e", font=type_font("body")).pack(
                side="right", padx=(S, 0))
            name = tk.Label(row, text=text, bg=pal["panel"], fg=pal["fg"], anchor="w", font=type_font("body"))
            name.pack(side="left", fill="x", expand=True, padx=(M, 0))
            name.full_text = text
            name.bind("<Configure>", lambda e, lbl=name: self._elide(lbl))
            ToolTip(name, detail, lambda: self.pal)
            self._rows.append(row)
        self.update_idletasks()             # Zeilenhöhen berechnen lassen
        self._fit()

    @staticmethod
    def _elide(label: tk.Label) -> None:
        """Zu lange Namen mit „…“ kürzen statt mitten im Buchstaben abzuschneiden (der volle Text steht im Tooltip)."""
        full = label.full_text
        inset = 2 * (int(label.cget("padx")) + int(label.cget("bd")) + int(label.cget("highlightthickness")))
        room = label.winfo_width() - inset
        font = label.cget("font")

        def width(text: str) -> int:
            return int(label.tk.call("font", "measure", font, "-displayof", label, text))
        if room <= 1 or width(full) <= room:
            text = full
        else:
            lo, hi = 0, len(full)
            while lo < hi:                                # längster Anfang, der samt „…“ hineinpasst
                mid = (lo + hi + 1) // 2
                if width(full[:mid].rstrip() + "…") <= room:
                    lo = mid
                else:
                    hi = mid - 1
            text = full[:lo].rstrip() + "…"
        if label.cget("text") != text:
            label.configure(text=text)

    def _fit(self) -> None:
        """Zeilen von oben einblenden, solange sie ganz hineinpassen; danach alle weiteren ausblenden."""
        height = self.winfo_height()
        used, full = 0, height <= 1
        for row in self._rows:
            need = row.winfo_reqheight() + 2
            if not full and used + need <= height:
                used += need
                if not row.winfo_manager():
                    row.pack(fill="x", pady=1)
            else:
                full = True
                if row.winfo_manager():
                    row.pack_forget()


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
        self._narrow = False
        self._header()
        self.bind("<Configure>", self._on_width, add="+")

    #: Spalten, die bei schmaler Tabelle wegfallen (Einstand, Heute, Anteil) – Name, Status, Kurs, Wert, Gewinn bleiben
    OPTIONAL = (3, 5, 8)

    def _on_width(self, event) -> None:
        if event.widget is not self:
            return
        narrow = event.width < px(860)
        if narrow != self._narrow:
            self._narrow = narrow
            self._apply_narrow()

    def _apply_narrow(self) -> None:
        for w in self.winfo_children():
            if getattr(w, "_optional", False):
                w.grid_remove() if self._narrow else w.grid()
        for col in self.OPTIONAL:
            self.columnconfigure(col, weight=0 if self._narrow else 1, minsize=0)

    def _header(self) -> None:
        for i, (title, width, anchor) in enumerate(COLUMNS):
            lbl = tk.Label(self, text=title, bg=self.pal["panel"], fg=self.pal["muted"], font=type_font("caption"),
                           anchor=anchor, width=width)
            lbl.grid(row=0, column=i, sticky="ew", padx=XS, pady=(0, XS))
            lbl._optional = i in self.OPTIONAL
        if getattr(self, "_narrow", False):
            self._apply_narrow()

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
            if self._narrow:
                self._apply_narrow()
        for r in rows:
            self._fill(self._rows[r["symbol"]], r, currency)

    def _make_row(self, n: int, r: dict) -> dict:
        bg = self.pal["stripe"] if n % 2 == 0 else self.pal["panel"]
        cells = {}
        name = tk.Frame(self, bg=bg)
        name.grid(row=n, column=0, sticky="nsew")
        cells["name"] = tk.Label(name, bg=bg, fg=self.pal["fg"], font=type_font("body_strong"), anchor="w")
        cells["name"].pack(anchor="w", padx=S, pady=(XS, 0))
        cells["symbol"] = tk.Label(name, bg=bg, fg=self.pal["muted"], font=type_font("caption"), anchor="w")
        cells["symbol"].pack(anchor="w", padx=S, pady=(0, XS))
        chips = tk.Frame(self, bg=bg)
        chips.grid(row=n, column=1, sticky="nsew")
        cells["chips"] = chips
        from .widgets import ToolTip
        # Warum TRAID den Wert so hält (Grund des letzten Signals) – beim Darüberfahren über Name und Status
        cells["tips"] = [ToolTip(w, "", lambda: self.pal) for w in (name, chips)]
        for key, col in (("qty", 2), ("avg", 3), ("price", 4), ("day", 5), ("value", 6), ("pnl", 7)):
            lbl = tk.Label(self, bg=bg, fg=self.pal["fg"], font=type_font("body_strong" if key in ("price", "value")
                                                                             else "body"), anchor="e")
            lbl.grid(row=n, column=col, sticky="nsew", ipadx=6)
            lbl._optional = col in self.OPTIONAL
            cells[key] = lbl
        share = tk.Canvas(self, bg=bg, height=18, width=80, highlightthickness=0)
        share.grid(row=n, column=8, sticky="nsew", padx=(6, 4))
        share._optional = True
        share.share_value = 0.0
        share.bind("<Configure>", lambda e, cv=share: self._draw_share(cv))   # nach jeder Größenänderung neu
        cells["share"] = share
        cells["bg"] = bg
        return cells

    def _fill(self, c: dict, r: dict, ccy: str) -> None:
        pal = self.pal
        c["name"].configure(text=r["name"][:34])
        from ..exchanges import venue_of
        venue = venue_of(r["symbol"])
        c["symbol"].configure(text=venue.name + (f" · seit {r['since']}" if r.get("since") else ""))
        why = (r.get("reason") or "").strip()
        tip = f"{r['symbol']} · Handelsplatz: {venue.label}, {venue.hours_berlin()} (deutsche Zeit)"
        if why:
            tip = f"Warum so: {why}\n{tip}"
        for t in c.get("tips", []):
            t.text = tip
        chips = r.get("chips") or []
        old = [(w.cget("text")) for w in c["chips"].winfo_children()]
        if old != [t for t, _ in chips]:
            for w in c["chips"].winfo_children():
                w.destroy()
            for text, tone in chips:
                Pill(c["chips"], pal, text, tone).pack(side="left", padx=(XS, 0), pady=XS + 2)
        qty = r["qty"]
        c["qty"].configure(text=display_qty(qty, r["symbol"]) if qty else "–", fg=pal["fg"] if qty else pal["muted"])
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
        c["share"].share_value = float(r.get("share") or 0)
        self._draw_share(c["share"])

    def _draw_share(self, cv: tk.Canvas) -> None:
        """Anteil am Depot: Zahl rechts, davor ein schmaler Balken – senkrecht mittig in der (zweizeiligen) Zeile
        und in der echten Zellbreite, damit die Prozentzahl nie abgeschnitten wird."""
        cv.delete("all")
        share = getattr(cv, "share_value", 0.0)
        if share <= 0:
            return
        pal = self.pal
        w, mid = max(cv.winfo_width(), 60), max(cv.winfo_height(), 18) / 2
        text = cv.create_text(w - 2, mid, text=f"{share * 100:.0f} %", anchor="e", fill=pal["muted"],
                              font=type_font("caption"))
        box = cv.bbox(text)
        track = max((box[0] if box else w - 34) - S, 8)
        cv.create_rectangle(0, mid - 3, track, mid + 3, fill=pal["chip"], outline="")
        cv.create_rectangle(0, mid - 3, track * min(share, 1.0), mid + 3, fill=pal["accent"], outline="")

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
            chips.append(("Short", "warn") if qty < 0 else ("Gehalten", "accent"))
            share = value / a.equity if a.equity > 0 else 0
            if share > 1.05:
                chips.append((f"Hebel {fmt_factor(share, 1)}", "warn"))
        else:
            value, pnl, pct, share = Decimal(0), None, None, 0
            chips.append(("beobachtet", "muted"))
        if texts.is_real_pending(snap, sym, snap.pending.get(sym)):
            chips.append(("Auftrag offen", "warn"))       # wird zur nächsten Börsen-Eröffnung ausgeführt
        since = None
        if qty and pos is not None and getattr(pos, "opened_at", None):
            since = pos.opened_at.astimezone().strftime("%d.%m.%Y")
        target, reason = (snap.signals.get(sym) or (None, ""))[:2]
        rows.append({"symbol": sym, "name": texts.short_name(snap, sym), "qty": qty,
                     "avg": pos.avg_price if qty else None, "price": price, "day_pct": day_pct, "value": value,
                     "pnl": pnl, "pct": pct, "share": share, "chips": chips, "since": since,
                     "reason": reason or "", "target": target})
    rows.sort(key=lambda r: (0 if r["qty"] else 1, -float(r["value"] or 0)))
    return rows


# ---------------------------------------------------------------------------------------------- Navigation
class NavItem(tk.Frame):
    """Eintrag der Navigationsleiste wie unter Windows 11: Symbol + Text; die Auswahl zeigt eine hellere Fläche und
    einen kurzen Strich in der Akzentfarbe links. Mit Tab erreichbar, Enter/Leertaste öffnet."""

    def __init__(self, parent, pal: dict, text: str, icon_name: str | None, command):
        super().__init__(parent, bg=pal["sidebar"], cursor="hand2", takefocus=1, highlightthickness=1,
                         highlightbackground=pal["sidebar"], highlightcolor=pal["accent"])
        self.pal, self.icon_name, self.command = pal, icon_name, command
        self.selected = self.hover = False
        self.bar = tk.Frame(self, width=px(3), height=px(16), bg=pal["sidebar"])
        self.bar.pack(side="left", padx=(XS, 0))
        self.bar.pack_propagate(False)
        self.icon = tk.Label(self, bg=pal["sidebar"], borderwidth=0)
        self.icon.pack(side="left", padx=(S + 2, 0))
        self.label = tk.Label(self, text=text, bg=pal["sidebar"], fg=pal["sidebar_fg"], font=type_font("body"),
                              anchor="w")
        self.label.pack(side="left", fill="x", expand=True, padx=(M, S), pady=S)
        for w in (self, self.bar, self.icon, self.label):
            w.bind("<Button-1>", lambda e: self.command())
            w.bind("<Enter>", self._enter)
            w.bind("<Leave>", self._leave)
        self.bind("<Return>", lambda e: self.command())
        self.bind("<space>", lambda e: self.command())
        self._render()

    def configure_text(self, text: str) -> None:
        self.label.configure(text=text)

    def set_compact(self, compact: bool) -> None:
        """Schmales Fenster: nur das Symbol zeigen (Text als Tooltip) – wie die kompakte Navigation von Windows 11."""
        if compact and self.label.winfo_manager():
            self.label.pack_forget()
            if not hasattr(self, "_tip"):
                from .widgets import ToolTip
                self._tip = ToolTip(self, "", lambda: self.pal)
            self._tip.text = self.label.cget("text")
            self.icon.pack_configure(padx=(S + 2, S + 2), pady=S)
        elif not compact and not self.label.winfo_manager():
            self.icon.pack_configure(padx=(S + 2, 0), pady=0)
            self.label.pack(side="left", fill="x", expand=True, padx=(M, S), pady=S)
            if hasattr(self, "_tip"):
                self._tip.text = ""

    def set_dense(self, dense: bool) -> None:
        """Kompakte Darstellung: niedrigere Zeilen, damit alle Einträge auch auf 768 Pixel Höhe passen."""
        pad = XS if dense else S
        if self.label.winfo_manager():
            self.label.pack_configure(pady=pad)
        else:
            self.icon.pack_configure(pady=pad)

    def set_selected(self, selected: bool) -> None:
        if selected != self.selected:
            self.selected = selected
            self._render()

    def set_palette(self, pal: dict) -> None:
        self.pal = pal
        self._render()

    def _enter(self, _e=None):
        if not self.hover:
            self.hover = True
            self._render()

    def _leave(self, e):
        w = self.winfo_containing(e.x_root, e.y_root)
        if w is None or not str(w).startswith(str(self)):
            self.hover = False
            self._render()

    def _render(self) -> None:
        pal = self.pal
        bg = pal["sidebar_active"] if self.selected else (pal["hover"] if self.hover else pal["sidebar"])
        self.configure(bg=bg, highlightbackground=pal["sidebar"], highlightcolor=pal["accent"])
        self.bar.configure(bg=pal["accent"] if self.selected else bg)
        for w in (self.icon, self.label):
            w.configure(bg=bg)
        self.label.configure(fg=pal["sidebar_fg"])
        if self.icon_name:
            from .icons import icon
            img = icon(self.icon_name, px(16), pal["sidebar_fg"])
            self.icon.configure(image=img or "")
            self.icon.image = img
            if img is None:
                self.icon.pack_forget()            # ohne Bild nur Text (kein leeres Zeichenfeld)


class InfoBar(tk.Frame):
    """Hinweisleiste wie die InfoBar von Windows 11: helle Fläche in der Signalfarbe, Symbol, Text."""

    TONES = {"muted": ("info", "muted", "chip"), "info": ("info", "accent", "accent_soft"),
             "accent": ("info", "accent", "accent_soft"), "sim": ("info", "accent", "accent_soft"),
             "paper": ("info", "accent", "accent_soft"), "pos": ("success", "pos", "pos_soft"),
             "warn": ("warning", "warn", "warn_soft"), "neg": ("error", "neg", "neg_soft"),
             "live": ("error", "live", "live_soft")}

    def __init__(self, parent, pal: dict):
        super().__init__(parent, bg=pal["chip"], highlightthickness=1, highlightbackground=pal["border"])
        self.pal = pal
        self.tone = "muted"
        self.icon = tk.Label(self, bg=pal["chip"])
        self.icon.pack(side="left", padx=(M, 0), pady=S)
        self.text = tk.Label(self, text="", bg=pal["chip"], fg=pal["fg"], font=type_font("body_strong"), anchor="w",
                             justify="left")
        self.text.pack(side="left", fill="x", expand=True, padx=(S + 2, M), pady=S)

    def set(self, text: str, tone: str = "muted") -> None:
        self.tone = tone
        name, fg_key, bg_key = self.TONES.get(tone, self.TONES["info"])
        pal = self.pal
        bg = pal[bg_key]
        self.configure(bg=bg, highlightbackground=pal["border"] if tone == "muted" else bg)
        from .icons import icon
        img = icon(name, px(16), pal[fg_key] if fg_key != "muted" else pal["muted"],
                   on=pal["panel"] if fg_key != "muted" else pal["chip"])
        self.icon.configure(image=img or "", bg=bg)
        self.icon.image = img
        self.text.configure(text=text, bg=bg, fg=pal["fg"])

    def set_palette(self, pal: dict) -> None:
        self.pal = pal
        self.set(self.text.cget("text"), self.tone)


# ---------------------------------------------------------------------------------------------- Umschalter
class Segmented(tk.Frame):
    """Umschalter mit zwei bis drei Teilen (wie „SelectorBar“ in Windows 11): die Auswahl hat eine helle
    Akzentfläche und einen Strich darunter, die anderen Teile sind neutral. Tastatur: Tab + Enter/Leertaste."""

    def __init__(self, parent, pal: dict, options: list[tuple[str, str]], value: str, command):
        super().__init__(parent, bg=pal["bg"])
        self.pal, self.command, self.value = pal, command, value
        self.items: dict[str, tk.Label] = {}
        for key, text in options:
            lbl = tk.Label(self, text=text, font=type_font("body"), padx=M, pady=XS + 2, cursor="hand2",
                           takefocus=1, highlightthickness=1)
            lbl.pack(side="left", padx=(0, XS))
            lbl.bind("<Button-1>", lambda e, k=key: self.set(k, notify=True))
            lbl.bind("<Return>", lambda e, k=key: self.set(k, notify=True))
            lbl.bind("<space>", lambda e, k=key: self.set(k, notify=True))
            self.items[key] = lbl
        self._paint()

    def set(self, key: str, notify: bool = False) -> None:
        changed = key != self.value
        self.value = key
        self._paint()
        if notify and changed:
            self.command(key)

    def _paint(self) -> None:
        pal = self.pal
        for key, lbl in self.items.items():
            on = key == self.value
            lbl.configure(bg=pal["accent_soft"] if on else pal["bg"], fg=pal["accent"] if on else pal["fg"],
                          font=type_font("body_strong" if on else "body"),
                          highlightbackground=pal["accent"] if on else pal["stroke"], highlightcolor=pal["accent"])

    def set_palette(self, pal: dict) -> None:
        self.pal = pal
        self.configure(bg=pal["bg"])
        self._paint()
