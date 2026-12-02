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
        self.empty_text = "Noch keine Daten – Lauf starten oder Backtest ausführen"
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
        for n, (label, points, color_key) in enumerate(series):
            if len(points) < 2:
                continue
            has_data = True
            xs = [p[0] for p in points]
            ys = [float(p[1]) for p in points]
            color = self.pal.get(color_key, color_key)
            self.ax.plot(xs, ys, label=label, color=color, linewidth=1.9 if n == 0 else 1.3,
                         linestyle="--" if color_key == "line2" else "-")
            if n == 0:                                  # Fläche unter der Hauptkurve
                lo = min(ys)
                self.ax.fill_between(xs, ys, [lo - (max(ys) - lo) * 0.05] * len(ys), color=color, alpha=0.10,
                                     linewidth=0)
        if has_data:
            locator = AutoDateLocator()
            self.ax.xaxis.set_major_locator(locator)
            self.ax.xaxis.set_major_formatter(ConciseDateFormatter(locator))
            leg = self.ax.legend(loc="upper left", fontsize=8, frameon=False)
            for text in leg.get_texts():
                text.set_color(self.pal["fg"])
        else:
            self.ax.text(0.5, 0.5, self.empty_text,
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


class ToolTip:
    """Kurzer Erklärtext beim Überfahren mit der Maus."""

    def __init__(self, widget: tk.Widget, text: str, pal_getter=None):
        self.widget, self.text, self.pal_getter = widget, text, pal_getter
        self.tip: tk.Toplevel | None = None
        widget.bind("<Enter>", self._show, add="+")
        widget.bind("<Leave>", self._hide, add="+")

    def _show(self, _event=None):
        if self.tip or not self.text:
            return
        pal = self.pal_getter() if self.pal_getter else {"panel": "#ffffff", "fg": "#14262c", "border": "#d2dcda"}
        x = self.widget.winfo_rootx() + 12
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 4
        self.tip = tk.Toplevel(self.widget)
        self.tip.wm_overrideredirect(True)
        self.tip.wm_geometry(f"+{x}+{y}")
        tk.Label(self.tip, text=self.text, justify="left", wraplength=340, bg=pal["panel"], fg=pal["fg"],
                 relief="solid", borderwidth=1, padx=8, pady=6).pack()

    def _hide(self, _event=None):
        if self.tip:
            self.tip.destroy()
            self.tip = None


class Toast:
    """Kleines Hinweisfenster unten rechts, verschwindet nach einigen Sekunden."""
    _open: list["Toast"] = []

    def __init__(self, root: tk.Tk, title: str, text: str, pal: dict, tone: str = "sim", seconds: int = 7):
        self.win = tk.Toplevel(root)
        self.win.wm_overrideredirect(True)
        try:
            self.win.attributes("-topmost", True)
        except tk.TclError:
            pass
        bar = pal.get(tone, pal["accent"])
        frame = tk.Frame(self.win, bg=pal["panel"], highlightbackground=bar, highlightthickness=2)
        frame.pack(fill="both", expand=True)
        from .theme import ui_font
        tk.Label(frame, text=title, bg=pal["panel"], fg=bar, font=ui_font(10, True),
                 anchor="w").pack(fill="x", padx=12, pady=(8, 0))
        tk.Label(frame, text=text, bg=pal["panel"], fg=pal["fg"], wraplength=320, justify="left",
                 anchor="w").pack(fill="x", padx=12, pady=(2, 10))
        self.win.update_idletasks()
        Toast._open = [t for t in Toast._open if t.win.winfo_exists()]
        offset = sum(t.win.winfo_height() + 8 for t in Toast._open)
        w, h = 360, self.win.winfo_reqheight()
        x = root.winfo_screenwidth() - w - 24
        y = root.winfo_screenheight() - h - 60 - offset
        self.win.wm_geometry(f"{w}x{h}+{x}+{y}")
        Toast._open.append(self)
        self.win.bind("<Button-1>", lambda e: self.close())
        root.after(seconds * 1000, self.close)

    def close(self):
        if self.win.winfo_exists():
            self.win.destroy()


class PriceChart(ttk.Frame):
    """Kursverlauf eines Wertes mit 200-Tage-Linie und Kauf-/Verkaufsmarkierungen."""

    def __init__(self, parent, pal: dict, height: float = 3.6):
        super().__init__(parent, style="Inner.TFrame")
        self.pal = pal
        self.fig = Figure(figsize=(7, height), dpi=100)
        self.ax = self.fig.add_subplot(111)
        self.canvas = FigureCanvasTkAgg(self.fig, master=self)
        self.canvas.get_tk_widget().pack(fill="both", expand=True)
        self._signature = None

    def set_palette(self, pal: dict) -> None:
        self.pal = pal
        self._signature = None

    def plot(self, title: str, points: list, buys: list, sells: list, sma: int = 200, currency: str = "EUR"):
        sig = (title, len(points), points[-1] if points else None, len(buys), len(sells), id(self.pal))
        if sig == self._signature:
            return
        self._signature = sig
        pal = self.pal
        ax = self.ax
        ax.clear()
        self.fig.patch.set_facecolor(pal["chart_bg"])
        ax.set_facecolor(pal["chart_bg"])
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        for side in ("left", "bottom"):
            ax.spines[side].set_color(pal["border"])
        ax.tick_params(colors=pal["muted"], labelsize=8)
        ax.grid(True, color=pal["chart_grid"], linewidth=0.8)
        if len(points) < 2:
            ax.text(0.5, 0.5, "Noch keine Kursdaten", ha="center", va="center", color=pal["muted"],
                    transform=ax.transAxes)
            ax.set_xticks([])
            ax.set_yticks([])
            self.canvas.draw_idle()
            return
        xs = [p[0] for p in points]
        ys = [float(p[1]) for p in points]
        ax.plot(xs, ys, color=pal["line1"], linewidth=1.3, label="Kurs")
        if len(ys) > sma:
            import numpy as np
            arr = np.array(ys)
            avg = np.convolve(arr, np.ones(sma) / sma, mode="valid")
            ax.plot(xs[sma - 1:], avg, color=pal["line2"], linewidth=1.1, linestyle="--",
                    label=f"{sma}-Tage-Durchschnitt" if sma == 200 else f"Durchschnitt {sma}")
        if buys:
            ax.scatter([b[0] for b in buys], [float(b[1]) for b in buys], marker="^", s=70, color=pal["pos"],
                       zorder=5, label="Kauf", edgecolors="white", linewidths=0.6)
        if sells:
            ax.scatter([s[0] for s in sells], [float(s[1]) for s in sells], marker="v", s=70, color=pal["neg"],
                       zorder=5, label="Verkauf", edgecolors="white", linewidths=0.6)
        locator = AutoDateLocator()
        ax.xaxis.set_major_locator(locator)
        ax.xaxis.set_major_formatter(ConciseDateFormatter(locator))
        ax.set_title(title, loc="left", fontsize=10, color=pal["fg"], fontweight="bold")
        leg = ax.legend(loc="upper left", fontsize=8, frameon=False)
        for text in leg.get_texts():
            text.set_color(pal["fg"])
        self.fig.tight_layout()
        self.canvas.draw_idle()
