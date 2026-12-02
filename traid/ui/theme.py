"""Farben und ttk-Stile (hell/dunkel) nach dem Entwurf im Fahrplan (S. 14)."""
from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

PALETTES = {
    "light": {
        "bg": "#eef3f2", "panel": "#ffffff", "sidebar": "#12303a", "sidebar_fg": "#d7e6e3",
        "sidebar_active": "#1f4b55", "fg": "#14262c", "muted": "#5b6f74", "border": "#d2dcda",
        "accent": "#0f6e64", "accent_fg": "#ffffff", "pos": "#0f7a3d", "neg": "#b3261e",
        "warn": "#9a6200", "live": "#b3261e", "paper": "#1d5fa8", "sim": "#0f6e64",
        "chart_bg": "#ffffff", "chart_grid": "#e3e9e8", "line1": "#14262c", "line2": "#2f5cb4",
        "select": "#cfe5e1", "entry": "#ffffff",
        # Vergleichsdepots: feste Reihenfolge, geprüft auf Farbfehlsichtigkeit (Legende + Tabelle als Entlastung)
        "cmp1": "#257de0", "cmp2": "#f47230", "cmp3": "#00b894", "cmp4": "#f2a600", "cmp5": "#ee7fac",
    },
    "dark": {
        "bg": "#0f1a1e", "panel": "#16252b", "sidebar": "#0a1316", "sidebar_fg": "#c6d6d3",
        "sidebar_active": "#1d3a42", "fg": "#e4eeec", "muted": "#93a7a4", "border": "#2a3d43",
        "accent": "#2fa896", "accent_fg": "#081215", "pos": "#4cc27e", "neg": "#ff7a70",
        "warn": "#e0a640", "live": "#ff6b61", "paper": "#6aa5ef", "sim": "#2fa896",
        "chart_bg": "#16252b", "chart_grid": "#25373d", "line1": "#e4eeec", "line2": "#6aa5ef",
        "select": "#24474f", "entry": "#1c2e35",
        "cmp1": "#338ced", "cmp2": "#e76624", "cmp3": "#00a888", "cmp4": "#d28e05", "cmp5": "#e24d8b",
    },
}


_FAMILY = "Segoe UI"


def ui_font(size: int = 10, bold: bool = False) -> tuple:
    """Schrift in der Systemfamilie (Segoe UI unter Windows)."""
    return (_FAMILY, size, "bold") if bold else (_FAMILY, size)


def apply_theme(root: tk.Misc, name: str) -> dict:
    global _FAMILY
    pal = PALETTES.get(name, PALETTES["light"])
    style = ttk.Style(root)
    style.theme_use("clam")
    base = tkfont.nametofont("TkDefaultFont")
    base.configure(size=10)
    fam = base.actual("family")
    _FAMILY = fam
    root.configure(bg=pal["bg"])
    style.configure(".", background=pal["bg"], foreground=pal["fg"], fieldbackground=pal["entry"],
                    bordercolor=pal["border"], lightcolor=pal["border"], darkcolor=pal["border"],
                    troughcolor=pal["bg"], focuscolor=pal["accent"], insertcolor=pal["fg"])
    style.configure("TFrame", background=pal["bg"])
    style.configure("Panel.TFrame", background=pal["panel"], relief="solid", borderwidth=1)
    style.configure("Inner.TFrame", background=pal["panel"], borderwidth=0)
    style.configure("Sidebar.TFrame", background=pal["sidebar"])
    style.configure("TLabel", background=pal["bg"], foreground=pal["fg"])
    style.configure("Panel.TLabel", background=pal["panel"], foreground=pal["fg"])
    style.configure("Muted.TLabel", background=pal["panel"], foreground=pal["muted"], font=(fam, 9))
    style.configure("MutedBg.TLabel", background=pal["bg"], foreground=pal["muted"], font=(fam, 9))
    style.configure("Title.TLabel", background=pal["bg"], foreground=pal["fg"], font=(fam, 17, "bold"))
    style.configure("H2.TLabel", background=pal["panel"], foreground=pal["fg"], font=(fam, 11, "bold"))
    style.configure("KPI.TLabel", background=pal["panel"], foreground=pal["fg"], font=(fam, 16, "bold"))
    style.configure("KPIPos.TLabel", background=pal["panel"], foreground=pal["pos"], font=(fam, 16, "bold"))
    style.configure("KPINeg.TLabel", background=pal["panel"], foreground=pal["neg"], font=(fam, 16, "bold"))
    style.configure("Brand.TLabel", background=pal["sidebar"], foreground="#ffffff", font=(fam, 18, "bold"))
    style.configure("SidebarMuted.TLabel", background=pal["sidebar"], foreground=pal["sidebar_fg"], font=(fam, 8))
    style.configure("Nav.TButton", background=pal["sidebar"], foreground=pal["sidebar_fg"], borderwidth=0,
                    anchor="w", padding=(14, 8), focuscolor=pal["sidebar_active"])
    style.map("Nav.TButton", background=[("active", pal["sidebar_active"]), ("focus", pal["sidebar_active"])],
              foreground=[("active", "#ffffff")])
    style.configure("NavActive.TButton", background=pal["sidebar_active"], foreground="#ffffff", borderwidth=0,
                    anchor="w", padding=(14, 8))
    style.configure("TButton", padding=(12, 6), background=pal["panel"], foreground=pal["fg"])
    style.map("TButton", background=[("active", pal["select"]), ("disabled", pal["bg"])],
              foreground=[("disabled", pal["muted"])])
    style.configure("Accent.TButton", background=pal["accent"], foreground=pal["accent_fg"],
                    font=(fam, 10, "bold"))
    style.map("Accent.TButton", background=[("active", pal["sidebar_active"]), ("disabled", pal["border"])])
    style.configure("Danger.TButton", background=pal["neg"], foreground="#ffffff", font=(fam, 10, "bold"))
    style.map("Danger.TButton", background=[("active", "#7f1a14"), ("disabled", pal["border"])])
    for kind in ("sim", "paper", "live", "warn", "pos", "neg"):
        style.configure(f"Badge.{kind}.TLabel", background=pal[kind], foreground="#ffffff",
                        font=(fam, 9, "bold"), padding=(10, 3))
    style.configure("Treeview", background=pal["panel"], fieldbackground=pal["panel"], foreground=pal["fg"],
                    rowheight=24, bordercolor=pal["border"])
    style.configure("Treeview.Heading", background=pal["bg"], foreground=pal["fg"], font=(fam, 9, "bold"),
                    relief="flat")
    style.map("Treeview", background=[("selected", pal["select"])], foreground=[("selected", pal["fg"])])
    style.configure("TLabelframe", background=pal["panel"], bordercolor=pal["border"])
    style.configure("TLabelframe.Label", background=pal["panel"], foreground=pal["fg"], font=(fam, 10, "bold"))
    style.configure("TCheckbutton", background=pal["panel"], foreground=pal["fg"])
    style.map("TCheckbutton", background=[("active", pal["panel"])])
    style.configure("TRadiobutton", background=pal["panel"], foreground=pal["fg"])
    style.map("TRadiobutton", background=[("active", pal["panel"])])
    style.configure("TEntry", fieldbackground=pal["entry"], foreground=pal["fg"])
    style.configure("TCombobox", fieldbackground=pal["entry"], foreground=pal["fg"], arrowcolor=pal["fg"])
    style.map("TCombobox", fieldbackground=[("readonly", pal["entry"])], foreground=[("readonly", pal["fg"])])
    style.configure("TSpinbox", fieldbackground=pal["entry"], foreground=pal["fg"], arrowcolor=pal["fg"])
    style.configure("TNotebook", background=pal["bg"], borderwidth=0)
    style.configure("TNotebook.Tab", background=pal["bg"], foreground=pal["muted"], padding=(12, 5))
    style.map("TNotebook.Tab", background=[("selected", pal["panel"])], foreground=[("selected", pal["fg"])])
    style.configure("Horizontal.TProgressbar", background=pal["accent"], troughcolor=pal["border"])
    root.option_add("*TCombobox*Listbox.background", pal["entry"])
    root.option_add("*TCombobox*Listbox.foreground", pal["fg"])
    return pal
