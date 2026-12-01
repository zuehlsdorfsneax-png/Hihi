"""Wiederverwendbare Bausteine: Kennzahlkarte, Tabelle, Kapitalkurve, Formularzeilen."""
from __future__ import annotations

import tkinter as tk
from datetime import datetime
from tkinter import ttk

from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.dates import AutoDateLocator, ConciseDateFormatter
from matplotlib.figure import Figure
from matplotlib.ticker import FuncFormatter


class Card(ttk.Frame):
    def __init__(self, parent, title: str, hint: str = ""):
        super().__init__(parent, style="Panel.TFrame", padding=(14, 10))
        ttk.Label(self, text=title, style="Muted.TLabel").pack(anchor="w")
        self.value = ttk.Label(self, text="–", style="KPI.TLabel")
        self.value.pack(anchor="w", pady=(2, 0))
        self.sub = ttk.Label(self, text=hint, style="Muted.TLabel")
        self.sub.pack(anchor="w")

    def set(self, text: str, sub: str | None = None, tone: str | None = None) -> None:
        style = {"pos": "KPIPos.TLabel", "neg": "KPINeg.TLabel"}.get(tone or "", "KPI.TLabel")
        self.value.configure(text=text, style=style)
        if sub is not None:
            self.sub.configure(text=sub)


class Table(ttk.Frame):
    """Treeview mit Scrollbalken, Sortierung per Klick auf die Spaltenüberschrift."""

    def __init__(self, parent, columns: list[tuple[str, str, int, str]], height: int = 12):
        super().__init__(parent, style="Inner.TFrame")
        self.keys = [c[0] for c in columns]
        self.tree = ttk.Treeview(self, columns=self.keys, show="headings", height=height, selectmode="browse")
        for key, title, width, anchor in columns:
            self.tree.heading(key, text=title, command=lambda k=key: self._sort(k))
            self.tree.column(key, width=width, anchor=anchor, stretch=True)
        vsb = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        self._sort_state: dict[str, bool] = {}
        self._signature = None

    def set_rows(self, rows: list[tuple], tags: list[str] | None = None, iids: list[str] | None = None) -> None:
        signature = (tuple(rows), tuple(tags or ()))
        if signature == self._signature:
            return
        self._signature = signature
        selected = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        for i, row in enumerate(rows):
            kw = {"values": row}
            if tags:
                kw["tags"] = (tags[i],)
            if iids:
                kw["iid"] = iids[i]
            self.tree.insert("", "end", **kw)
        for iid in selected:
            if self.tree.exists(iid):
                self.tree.selection_set(iid)

    def selected_values(self) -> tuple | None:
        sel = self.tree.selection()
        if not sel:
            return None
        return self.tree.item(sel[0], "values")

    def _sort(self, key: str) -> None:
        reverse = self._sort_state.get(key, False)
        items = [(self.tree.set(i, key), i) for i in self.tree.get_children("")]

        def conv(v):
            text = str(v).replace("€", "").replace("$", "").replace("%", "").replace("x", "").strip()
            text = text.replace(".", "").replace(",", ".").replace("+", "")
            try:
                return (0, float(text))
            except ValueError:
                return (1, str(v))
        items.sort(key=lambda t: conv(t[0]), reverse=reverse)
        for idx, (_, iid) in enumerate(items):
            self.tree.move(iid, "", idx)
        self._sort_state[key] = not reverse

    def apply_palette(self, pal: dict) -> None:
        self.tree.tag_configure("pos", foreground=pal["pos"])
        self.tree.tag_configure("neg", foreground=pal["neg"])
        self.tree.tag_configure("warn", foreground=pal["warn"])
        self.tree.tag_configure("error", foreground=pal["neg"])
        self.tree.tag_configure("trade", foreground=pal["accent"])
        self.tree.tag_configure("muted", foreground=pal["muted"])
        self.tree.tag_configure("info", foreground=pal["fg"])


def _euro(v, _pos=None) -> str:
    return f"{v:,.0f}".replace(",", ".")


class EquityChart(ttk.Frame):
    def __init__(self, parent, pal: dict, height: float = 3.0):
        super().__init__(parent, style="Inner.TFrame")
        self.pal = pal
        self.fig = Figure(figsize=(7, height), dpi=100)
        self.ax = self.fig.add_subplot(111)
        self.canvas = FigureCanvasTkAgg(self.fig, master=self)
        self.canvas.get_tk_widget().pack(fill="both", expand=True)
        self._signature = None
        self._style_axes()

    def _style_axes(self) -> None:
        pal = self.pal
        self.fig.patch.set_facecolor(pal["chart_bg"])
        self.ax.set_facecolor(pal["chart_bg"])
        for side in ("top", "right"):
            self.ax.spines[side].set_visible(False)
        for side in ("left", "bottom"):
            self.ax.spines[side].set_color(pal["border"])
        self.ax.tick_params(colors=pal["muted"], labelsize=8)
        self.ax.grid(True, color=pal["chart_grid"], linewidth=0.8)
        self.ax.yaxis.set_major_formatter(FuncFormatter(_euro))

    def set_palette(self, pal: dict) -> None:
        self.pal = pal
        self._signature = None

    def plot(self, series: list[tuple[str, list[tuple[datetime, float]], str]], title: str = "") -> None:
        sig = (title, tuple((label, len(pts), pts[-1] if pts else None) for label, pts, _ in series),
               id(self.pal))
        if sig == self._signature:
            return
        self._signature = sig
        self.ax.clear()
        self._style_axes()
        has_data = False
        for label, points, color_key in series:
            if len(points) < 2:
                continue
            has_data = True
            xs = [p[0] for p in points]
            ys = [float(p[1]) for p in points]
            self.ax.plot(xs, ys, label=label, color=self.pal.get(color_key, color_key), linewidth=1.4,
                         linestyle="--" if color_key == "line2" else "-")
        if has_data:
            locator = AutoDateLocator()
            self.ax.xaxis.set_major_locator(locator)
            self.ax.xaxis.set_major_formatter(ConciseDateFormatter(locator))
            leg = self.ax.legend(loc="upper left", fontsize=8, frameon=False)
            for text in leg.get_texts():
                text.set_color(self.pal["fg"])
        else:
            self.ax.text(0.5, 0.5, "Noch keine Daten – Lauf starten oder Backtest ausführen",
                         ha="center", va="center", color=self.pal["muted"], transform=self.ax.transAxes, fontsize=9)
            self.ax.set_xticks([])
            self.ax.set_yticks([])
        if title:
            self.ax.set_title(title, loc="left", fontsize=10, color=self.pal["fg"], fontweight="bold")
        self.fig.tight_layout()
        self.canvas.draw_idle()


class Form:
    """Einfaches Raster-Formular: label | widget | hinweis."""

    def __init__(self, parent):
        self.parent = parent
        self.row = 0
        parent.columnconfigure(1, weight=1)

    def add(self, label: str, widget: tk.Widget, hint: str = "") -> tk.Widget:
        ttk.Label(self.parent, text=label, style="Panel.TLabel").grid(row=self.row, column=0, sticky="w",
                                                                    padx=(0, 10), pady=3)
        widget.grid(row=self.row, column=1, sticky="ew", pady=3)
        if hint:
            ttk.Label(self.parent, text=hint, style="Muted.TLabel", wraplength=320).grid(
                row=self.row, column=2, sticky="w", padx=(10, 0))
        self.row += 1
        return widget

    def full(self, widget: tk.Widget, pady=6) -> tk.Widget:
        widget.grid(row=self.row, column=0, columnspan=3, sticky="ew", pady=pady)
        self.row += 1
        return widget


class ScrollFrame(ttk.Frame):
    """Vertikal scrollbarer Bereich (für lange Formulare)."""

    def __init__(self, parent, pal: dict):
        super().__init__(parent)
        self.canvas = tk.Canvas(self, highlightthickness=0, bg=pal["bg"])
        self.vsb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = ttk.Frame(self.canvas)
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._win, width=e.width))
        self.canvas.configure(yscrollcommand=self.vsb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.vsb.pack(side="right", fill="y")
        self.canvas.bind_all("<MouseWheel>", self._wheel, add="+")
        self.canvas.bind_all("<Button-4>", lambda e: self._scroll(-1), add="+")
        self.canvas.bind_all("<Button-5>", lambda e: self._scroll(1), add="+")

    def _scroll(self, units: int) -> None:
        if self.winfo_ismapped():
            self.canvas.yview_scroll(units, "units")

    def _wheel(self, event) -> None:
        if self.winfo_ismapped():
            self.canvas.yview_scroll(int(-event.delta / 120) or (-1 if event.delta > 0 else 1), "units")

    def set_palette(self, pal: dict) -> None:
        self.canvas.configure(bg=pal["bg"])
