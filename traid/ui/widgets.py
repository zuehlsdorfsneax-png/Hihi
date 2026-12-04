"""Wiederverwendbare Bausteine: Kennzahlkarte, Tabelle, Kapitalkurve, Formularzeilen."""
from __future__ import annotations

import re
import tkinter as tk
from datetime import datetime
from tkinter import ttk

from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.dates import AutoDateLocator, ConciseDateFormatter
from matplotlib.figure import Figure
from matplotlib.ticker import FuncFormatter


class Card(ttk.Frame):
    """Kennzahl-Karte (Dashboard) – gleiche Maße und Schrift wie components.StatCard."""

    def __init__(self, parent, title: str, hint: str = "", flat: bool = False):
        # flat (Version 3.6): Kennzahl ohne eigenen Kasten – mehrere stehen ruhig nebeneinander in EINER Fläche
        super().__init__(parent, style="Inner.TFrame" if flat else "Panel.TFrame", padding=(0, 0) if flat else (16, 12))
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


def _table_prefs_path():
    from ..config import base_home
    return base_home() / "tabellen.json"


def load_table_prefs() -> dict:
    import json
    try:
        return json.loads(_table_prefs_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_table_prefs(prefs: dict) -> None:
    import json
    try:
        path = _table_prefs_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(prefs, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass


class Table(ttk.Frame):
    """Treeview mit Scrollbalken, Sortierung per Klick auf die Spaltenüberschrift.

    Version 3.0: Spaltenbreite nach Inhalt (keine breiten Leerräume, nichts abgeschnitten), nur die letzte Textspalte
    nimmt den freien Platz. Rechtsklick auf die Überschrift: Spalten ein-/ausblenden – gemerkt je Tabelle (``name``)."""

    def __init__(self, parent, columns: list[tuple[str, str, int, str]], height: int = 12, name: str | None = None):
        super().__init__(parent, style="Inner.TFrame")
        self.keys = [c[0] for c in columns]
        self.titles = {c[0]: c[1] for c in columns}
        self.anchors = {c[0]: c[3] for c in columns}
        self.base_width = {c[0]: c[2] for c in columns}
        self.name = name
        self.tree = ttk.Treeview(self, columns=self.keys, show="headings", height=height, selectmode="browse")
        for key, title, width, anchor in columns:
            self.tree.heading(key, text=title, anchor=anchor, command=lambda k=key: self._sort(k))
            self.tree.column(key, width=width, minwidth=40, anchor=anchor, stretch=False)
        self.hidden: set[str] = set(load_table_prefs().get(name, {}).get("hidden", [])) if name else set()
        self.hidden &= set(self.keys[1:])                     # die erste Spalte bleibt immer sichtbar
        self._apply_columns()
        for seq in ("<Button-3>", "<Button-2>"):
            self.tree.bind(seq, self._menu, add="+")
        vsb = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        # waagrecht nur bei Bedarf (schmales Fenster): Spalten werden nicht abgeschnitten, sondern seitlich gerollt
        self.hsb = ttk.Scrollbar(self, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=self._xscrolled)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        self._sort_state: dict[str, bool] = {}
        self._signature = None

    def _xscrolled(self, first, last) -> None:
        self.hsb.set(first, last)
        need = float(first) > 0 or float(last) < 1
        if need and not self.hsb.winfo_manager():
            self.hsb.grid(row=1, column=0, sticky="ew")
        elif not need and self.hsb.winfo_manager():
            self.hsb.grid_remove()

    # ------------------------------------------------------------------ Spalten (3.0)
    def _visible(self) -> list[str]:
        return [k for k in self.keys if k not in self.hidden]

    def _apply_columns(self) -> None:
        self.tree.configure(displaycolumns=self._visible())
        self.autofit()

    def autofit(self) -> None:
        """Spaltenbreite nach Überschrift und Inhalt (erste 300 Zeilen); die letzte Textspalte füllt den Rest."""
        import tkinter.font as tkfont
        style = ttk.Style(self)
        try:
            body = tkfont.Font(font=style.lookup("Treeview", "font") or "TkDefaultFont")
            head = tkfont.Font(font=style.lookup("Treeview.Heading", "font") or "TkDefaultFont")
        except tk.TclError:
            return
        rows = [self.tree.item(i, "values") for i in self.tree.get_children("")[:300]]
        visible = self._visible()
        for key in visible:
            idx = self.keys.index(key)
            need = head.measure(self.titles[key]) + 28
            for values in rows:
                if idx < len(values):
                    need = max(need, body.measure(str(values[idx])) + 20)
            if not rows:
                need = max(need, min(self.base_width[key], 160))
            self.tree.column(key, width=min(need, 460), stretch=False)
        stretch = next((k for k in reversed(visible) if self.anchors[k] == "w"), visible[-1] if visible else None)
        if stretch is not None:
            self.tree.column(stretch, stretch=True)

    def _menu(self, event) -> None:
        if self.tree.identify_region(event.x, event.y) not in ("heading", "separator", "cell", "nothing"):
            return
        menu = tk.Menu(self, tearoff=0)
        for key in self.keys[1:]:
            var = tk.BooleanVar(value=key not in self.hidden)
            menu.add_checkbutton(label=self.titles[key], variable=var, command=lambda k=key: self.toggle_column(k))
            menu._vars = getattr(menu, "_vars", []) + [var]
        menu.add_separator()
        menu.add_command(label="Alle Spalten zeigen", command=self.show_all_columns)
        menu.add_command(label="Spaltenbreite anpassen", command=self.autofit)
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def toggle_column(self, key: str) -> None:
        if key == self.keys[0]:
            return
        self.hidden ^= {key}
        self._save_columns()

    def show_all_columns(self) -> None:
        self.hidden.clear()
        self._save_columns()

    def _save_columns(self) -> None:
        self._apply_columns()
        if self.name:
            prefs = load_table_prefs()
            prefs.setdefault(self.name, {})["hidden"] = sorted(self.hidden)
            save_table_prefs(prefs)

    def set_rows(self, rows: list[tuple], tags: list[str] | None = None, iids: list[str] | None = None) -> None:
        signature = (tuple(rows), tuple(tags or ()))
        if signature == self._signature:
            return
        refit = len(rows) != len(self._signature[0]) if self._signature else True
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
        if refit or len(rows) <= 60:
            self.autofit()

    def selected_values(self) -> tuple | None:
        sel = self.tree.selection()
        if not sel:
            return None
        return self.tree.item(sel[0], "values")

    def _sort(self, key: str) -> None:
        reverse = self._sort_state.get(key, False)
        items = [(self.tree.set(i, key), i) for i in self.tree.get_children("")]

        def conv(v):
            text = str(v).replace("€", "").replace("$", "").replace("%", "").replace("×", "").replace("x", "").strip()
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


class KeyValues(ttk.Frame):
    """Liste „Bezeichnung – Wert“ in der normalen Schrift (statt eines Textblocks in Festbreitenschrift); optional mit
    einer dritten Spalte „Was das heißt“ in grauer Schrift."""

    def __init__(self, parent, notes_below: bool = False):
        super().__init__(parent, style="Inner.TFrame")
        self.notes_below = notes_below          # schmale Felder: Erklärung unter dem Wert statt daneben
        self.columnconfigure(1 if notes_below else 2, weight=1)
        self._cells: list[tuple] = []

    def set(self, items: list[tuple]) -> None:
        for i, item in enumerate(items):
            key, value = item[0], item[1]
            note = item[2] if len(item) > 2 else ""
            if i == len(self._cells):
                k = ttk.Label(self, style="Key.TLabel")
                k.grid(row=i, column=0, sticky="nw", padx=(0, 24), pady=2)
                if self.notes_below:
                    holder = ttk.Frame(self, style="Inner.TFrame")
                    holder.grid(row=i, column=1, sticky="nw", pady=2)
                    v = ttk.Label(holder, style="Panel.TLabel", justify="left", wraplength=320)
                    v.pack(anchor="w")
                    n = ttk.Label(holder, style="Muted.TLabel", justify="left", wraplength=320)
                    self._cells.append((k, v, n, holder))
                else:
                    v = ttk.Label(self, style="Panel.TLabel", justify="left", wraplength=360)
                    n = ttk.Label(self, style="Muted.TLabel", justify="left", wraplength=460)
                    v.grid(row=i, column=1, sticky="nw", pady=2)
                    n.grid(row=i, column=2, sticky="nw", padx=(24, 0), pady=(4, 2))
                    self._cells.append((k, v, n))
            cells = self._cells[i]
            cells[0].configure(text=key)
            cells[1].configure(text=value)
            cells[2].configure(text=note)
            if self.notes_below:
                if note and not cells[2].winfo_manager():
                    cells[2].pack(anchor="w")
                elif not note and cells[2].winfo_manager():
                    cells[2].pack_forget()
        for cells in self._cells[len(items):]:
            for w in cells:
                w.destroy()
        del self._cells[len(items):]


def _euro(v, _pos=None) -> str:
    return f"{v:,.0f}".replace(",", ".")


_MONTHS_DE = {"Mar": "Mär", "May": "Mai", "Oct": "Okt", "Dec": "Dez"}
_MONTH_RE = re.compile(r"\b(" + "|".join(_MONTHS_DE) + r")\b")


def _de(text: str) -> str:
    return _MONTH_RE.sub(lambda m: _MONTHS_DE[m.group(1)], text)


class GermanDateFormatter(ConciseDateFormatter):
    """Knappe Datumsachse mit deutschen Monatsnamen und Tag-Monat-Reihenfolge (5. Mär statt Mar-05)."""

    def __init__(self, locator):
        super().__init__(locator, formats=["%Y", "%b", "%d.", "%H:%M", "%H:%M", "%S.%f"],
                         zero_formats=["", "%Y", "%b", "%d. %b", "%H:%M", "%H:%M"],
                         offset_formats=["", "%Y", "%b %Y", "%d. %b %Y", "%d. %b %Y", "%d. %b %Y %H:%M"])

    def format_ticks(self, values):
        return [_de(t) for t in super().format_ticks(values)]

    def get_offset(self):
        return _de(super().get_offset())

    def __call__(self, x, pos=None):
        return _de(super().__call__(x, pos))


def date_axis(ax) -> None:
    locator = AutoDateLocator()
    ax.xaxis.set_major_locator(locator)
    ax.xaxis.set_major_formatter(GermanDateFormatter(locator))


class EquityChart(ttk.Frame):
    def __init__(self, parent, pal: dict, height: float = 3.0, empty_text: str | None = None):
        super().__init__(parent, style="Inner.TFrame")
        self.pal = pal
        self.fig = Figure(figsize=(7, height), dpi=100)
        self.ax = self.fig.add_subplot(111)
        self.canvas = FigureCanvasTkAgg(self.fig, master=self)
        self.canvas.get_tk_widget().pack(fill="both", expand=True)
        self._signature = None
        self.empty_text = empty_text or "Noch keine Depotwerte – die Kurve beginnt mit dem ersten gespeicherten Wert"
        self._style_axes()
        self.plot([])                                   # leerer Zustand mit Hinweis statt nackter 0–1-Achsen

    def _style_axes(self) -> None:
        pal = self.pal
        self.fig.patch.set_facecolor(pal["chart_bg"])
        self.ax.set_facecolor(pal["chart_bg"])
        for side in ("top", "right", "left"):             # nur waagerechte Hilfslinien, keine Rahmen (wenig Tinte)
            self.ax.spines[side].set_visible(False)
        self.ax.spines["bottom"].set_color(pal["border"])
        self.ax.tick_params(colors=pal["muted"], labelsize=9, length=0)
        self.ax.grid(True, axis="y", color=pal["chart_grid"], linewidth=0.8)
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
            date_axis(self.ax)
            leg = self.ax.legend(loc="upper left", fontsize=9, frameon=False)
            for text in leg.get_texts():
                text.set_color(self.pal["fg"])
        else:
            self.ax.text(0.5, 0.5, self.empty_text,
                         ha="center", va="center", color=self.pal["muted"], transform=self.ax.transAxes, fontsize=9)
            self.ax.set_xticks([])
            self.ax.set_yticks([])
        if title:
            self.ax.set_title(title, loc="left", fontsize=11, color=self.pal["fg"], fontweight="semibold")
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
            ttk.Label(self.parent, text=hint, style="Muted.TLabel", wraplength=260).grid(
                row=self.row, column=2, sticky="w", padx=(10, 0))
        self.row += 1
        return widget

    def full(self, widget: tk.Widget, pady=6) -> tk.Widget:
        widget.grid(row=self.row, column=0, columnspan=3, sticky="ew", pady=pady)
        self.row += 1
        return widget


class ScrollFrame(ttk.Frame):
    """Vertikal scrollbarer Bereich.

    ``stretch``: der Inhalt ist mindestens so hoch wie der sichtbare Bereich – Karten mit ``expand`` wachsen in großen
    Fenstern mit; in kleinen Fenstern (oder bei 125–150 % Windows-Skalierung) rollt die Seite, statt Inhalte zu
    quetschen und abzuschneiden. ``autohide``: Bildlaufleiste nur, wenn der Inhalt nicht ganz hineinpasst."""

    def __init__(self, parent, pal: dict, stretch: bool = False, autohide: bool = False):
        super().__init__(parent)
        self.stretch, self.autohide = stretch, autohide
        self.canvas = tk.Canvas(self, highlightthickness=0, bg=pal["bg"], yscrollincrement=24)
        self.vsb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        if stretch:
            # Die Höhe NICHT fest setzen (sonst meldet Tk keine Größenänderung des Inhalts mehr: wächst er, wird er
            # gequetscht; schrumpft er, rollt man ins Leere). Stattdessen gibt ein unsichtbarer Abstandhalter die
            # sichtbare Höhe als Mindesthöhe vor – der Halter ist so hoch wie das Größere von beiden.
            self._holder = ttk.Frame(self.canvas)
            self._strut = ttk.Frame(self._holder, width=1, height=1)
            self._strut.pack(side="left", fill="y")
            self._strut_h = 1
            self.inner = ttk.Frame(self._holder)
            self.inner.pack(side="left", fill="both", expand=True)
            window = self._holder
        else:
            self.inner = ttk.Frame(self.canvas)
            window = self.inner
        self._win = self.canvas.create_window((0, 0), window=window, anchor="nw")
        window.bind("<Configure>", lambda e: self._sync())
        self.canvas.bind("<Configure>", lambda e: self._sync())
        self.canvas.configure(yscrollcommand=self.vsb.set)
        if not autohide:
            self.vsb.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.canvas.bind_all("<MouseWheel>", self._wheel, add="+")
        self.canvas.bind_all("<Button-4>", lambda e: self._scroll(e, -1), add="+")
        self.canvas.bind_all("<Button-5>", lambda e: self._scroll(e, 1), add="+")

    def _sync(self) -> None:
        width, visible = self.canvas.winfo_width(), self.canvas.winfo_height()
        need = self.inner.winfo_reqheight()
        if self.stretch:
            if visible > 1 and visible != self._strut_h:
                self._strut_h = visible
                self._strut.configure(height=visible)    # Mindesthöhe = sichtbare Höhe
            self.canvas.itemconfigure(self._win, width=width)
            self.canvas.configure(scrollregion=(0, 0, width, max(visible, need)))
        else:
            self.canvas.itemconfigure(self._win, width=width)
            self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        if self.autohide and visible > 1:
            overflow = need > visible + 1
            if overflow and not self.vsb.winfo_manager():
                self.vsb.pack(side="right", fill="y", before=self.canvas)
            elif not overflow and self.vsb.winfo_manager():
                self.vsb.pack_forget()
                self.canvas.yview_moveto(0)

    def _mine(self, widget) -> bool:
        """Mausrad gilt dieser Fläche: sichtbar, gleiches Fenster und kein eigener Bildlauf des Widgets darunter."""
        if not self.winfo_ismapped() or not isinstance(widget, tk.Misc):
            return False
        try:
            if widget.winfo_toplevel() is not self.winfo_toplevel():
                return False
            if isinstance(widget, (tk.Text, tk.Listbox, ttk.Treeview)):
                first, last = widget.yview()
                if first > 0 or last < 1:              # Liste/Text rollt selbst
                    return False
        except tk.TclError:
            return False
        return True

    def _scroll(self, event, units: int) -> None:
        if self._mine(event.widget):
            self.canvas.yview_scroll(units, "units")

    def _wheel(self, event) -> None:
        if self._mine(event.widget):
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
        from .theme import type_font
        tk.Label(self.tip, text=self.text, justify="left", wraplength=340, bg=pal["panel"], fg=pal["fg"],
                 highlightthickness=1, highlightbackground=pal["stroke"], borderwidth=0, padx=10, pady=7,
                 font=type_font("caption")).pack()

    def _hide(self, _event=None):
        if self.tip:
            self.tip.destroy()
            self.tip = None


class Toast:
    """Kleines Hinweisfenster unten rechts, verschwindet nach einigen Sekunden."""
    _open: list["Toast"] = []

    def __init__(self, root: tk.Tk, title: str, text: str, pal: dict, tone: str = "sim", seconds: int = 7,
                 replace: bool = False):
        if replace:                     # Käufe/Verkäufe: nur die neueste Meldung zeigen, keinen Stapel
            for t in [t for t in Toast._open if t.replaceable]:
                t.close()
        self.replaceable = replace
        self.win = tk.Toplevel(root)
        self.win.wm_overrideredirect(True)
        try:
            self.win.attributes("-topmost", True)
        except tk.TclError:
            pass
        # wie eine Windows-Benachrichtigung: neutrale Karte, feine Linie, Symbol in der Signalfarbe
        frame = tk.Frame(self.win, bg=pal["panel"], highlightbackground=pal["stroke"], highlightthickness=1)
        frame.pack(fill="both", expand=True)
        from .icons import icon
        from .theme import px, type_font
        name = {"pos": "success", "neg": "error", "warn": "warning", "live": "error"}.get(tone, "info")
        color = pal.get({"success": "pos", "error": "neg", "warning": "warn"}.get(name, "accent"), pal["accent"])
        img = icon(name, px(16), color, on=pal["panel"])
        head = tk.Frame(frame, bg=pal["panel"])
        head.pack(fill="x", padx=16, pady=(12, 0))
        if img is not None:
            tk.Label(head, image=img, bg=pal["panel"]).pack(side="left", padx=(0, 8))
            self._img = img
        tk.Label(head, text=title, bg=pal["panel"], fg=pal["fg"], font=type_font("body_strong"),
                 anchor="w").pack(side="left", fill="x")
        tk.Label(frame, text=text, bg=pal["panel"], fg=pal["fg"], wraplength=px(340), justify="left",
                 font=type_font("body"), anchor="w").pack(fill="x", padx=16, pady=(4, 14))
        self.win.update_idletasks()
        Toast._open = [t for t in Toast._open if t.win.winfo_exists()]
        text_w = px(380)
        offset = sum(t.win.winfo_height() + 8 for t in Toast._open)
        w, h = text_w, self.win.winfo_reqheight()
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
        for side in ("top", "right", "left"):
            ax.spines[side].set_visible(False)
        ax.spines["bottom"].set_color(pal["border"])
        ax.tick_params(colors=pal["muted"], labelsize=9, length=0)
        ax.grid(True, axis="y", color=pal["chart_grid"], linewidth=0.8)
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
                       zorder=5, label="Kauf", edgecolors=pal["chart_bg"], linewidths=0.8)
        if sells:
            ax.scatter([s[0] for s in sells], [float(s[1]) for s in sells], marker="v", s=70, color=pal["neg"],
                       zorder=5, label="Verkauf", edgecolors=pal["chart_bg"], linewidths=0.8)
        date_axis(ax)
        ax.set_title(title, loc="left", fontsize=11, color=pal["fg"], fontweight="semibold")
        leg = ax.legend(loc="upper left", fontsize=9, frameon=False)
        for text in leg.get_texts():
            text.set_color(pal["fg"])
        self.fig.tight_layout()
        self.canvas.draw_idle()
