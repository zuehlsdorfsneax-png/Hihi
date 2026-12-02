"""Farben und ttk-Stile (hell/dunkel) nach dem Entwurf im Fahrplan (S. 14)."""
from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

PALETTES = {
    "light": {
        "bg": "#f4f6f9", "panel": "#ffffff", "sidebar": "#0d1b2a", "sidebar_fg": "#c3d0de",
        "sidebar_active": "#1b3047", "fg": "#0f1b2d", "muted": "#5f6f82", "border": "#e1e6ed",
        "accent": "#0e9384", "accent_fg": "#ffffff", "pos": "#16a34a", "neg": "#dc2626",
        "warn": "#d97706", "live": "#dc2626", "paper": "#2563eb", "sim": "#0e9384",
        "chart_bg": "#ffffff", "chart_grid": "#eef1f5", "line1": "#0e9384", "line2": "#94a3b8",
        "select": "#d9f2ee", "entry": "#ffffff",
        # weiche Hintergründe für Marken, Blitze und Flächen
        "chip": "#eef1f5", "stripe": "#f8fafc", "pos_soft": "#dcfce7", "neg_soft": "#fee2e2",
        "warn_soft": "#fef3c7", "accent_soft": "#d5f5f0", "paper_soft": "#dbeafe", "live_soft": "#fee2e2",
        # Vergleichsdepots: feste Reihenfolge, geprüft auf Farbfehlsichtigkeit (Legende + Tabelle als Entlastung)
        "cmp1": "#257de0", "cmp2": "#f47230", "cmp3": "#00b894", "cmp4": "#f2a600", "cmp5": "#ee7fac",
    },
    "dark": {
        "bg": "#0b1220", "panel": "#111a2b", "sidebar": "#070d18", "sidebar_fg": "#b8c4d6",
        "sidebar_active": "#17263d", "fg": "#e5ecf5", "muted": "#8a9bb3", "border": "#1e2b40",
        "accent": "#2dd4bf", "accent_fg": "#05201c", "pos": "#4ade80", "neg": "#f87171",
        "warn": "#fbbf24", "live": "#f87171", "paper": "#60a5fa", "sim": "#2dd4bf",
        "chart_bg": "#111a2b", "chart_grid": "#1c2738", "line1": "#2dd4bf", "line2": "#64748b",
        "select": "#163a3a", "entry": "#0f1829",
        "chip": "#1a2538", "stripe": "#0f1828", "pos_soft": "#12351f", "neg_soft": "#3b1517",
        "warn_soft": "#3a2a08", "accent_soft": "#0f3a36", "paper_soft": "#132a4a", "live_soft": "#3b1517",
        "cmp1": "#338ced", "cmp2": "#e76624", "cmp3": "#00a888", "cmp4": "#d28e05", "cmp5": "#e24d8b",
    },
}

_FAMILY = "Segoe UI"


def contrast_fg(bg: str) -> str:
    """Gut lesbare Schriftfarbe (fast schwarz oder weiß) für einen farbigen Hintergrund."""
    h = bg.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
    return "#0b1220" if lum > 0.55 else "#ffffff"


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
    style.configure("Title.TLabel", background=pal["bg"], foreground=pal["fg"], font=(fam, 18, "bold"))
    style.configure("H2.TLabel", background=pal["panel"], foreground=pal["fg"], font=(fam, 11, "bold"))
    style.configure("KPI.TLabel", background=pal["panel"], foreground=pal["fg"], font=(fam, 16, "bold"))
    style.configure("KPIPos.TLabel", background=pal["panel"], foreground=pal["pos"], font=(fam, 16, "bold"))
    style.configure("KPINeg.TLabel", background=pal["panel"], foreground=pal["neg"], font=(fam, 16, "bold"))
    style.configure("Brand.TLabel", background=pal["sidebar"], foreground="#ffffff", font=(fam, 20, "bold"))
    style.configure("BrandSub.TLabel", background=pal["sidebar"], foreground=pal["accent"], font=(fam, 8, "bold"))
    style.configure("SidebarMuted.TLabel", background=pal["sidebar"], foreground=pal["sidebar_fg"], font=(fam, 8))
    style.configure("Nav.TButton", background=pal["sidebar"], foreground=pal["sidebar_fg"], borderwidth=0,
                    anchor="w", padding=(16, 9), focuscolor=pal["sidebar_active"], font=(fam, 10))
    style.map("Nav.TButton", background=[("active", pal["sidebar_active"]), ("focus", pal["sidebar_active"])],
              foreground=[("active", "#ffffff")])
    style.configure("NavActive.TButton", background=pal["sidebar_active"], foreground="#ffffff", borderwidth=0,
                    anchor="w", padding=(16, 9), font=(fam, 10, "bold"))
    style.configure("TButton", padding=(14, 7), background=pal["panel"], foreground=pal["fg"])
    style.map("TButton", background=[("active", pal["select"]), ("disabled", pal["bg"])],
              foreground=[("disabled", pal["muted"])])
    style.configure("Accent.TButton", background=pal["accent"], foreground=pal["accent_fg"],
                    font=(fam, 10, "bold"))
    style.map("Accent.TButton", background=[("active", pal["sidebar_active"]), ("disabled", pal["border"])])
    style.configure("Danger.TButton", background=pal["neg"], foreground="#ffffff", font=(fam, 10, "bold"))
    style.map("Danger.TButton", background=[("active", "#7f1a14"), ("disabled", pal["border"])])
    for kind in ("sim", "paper", "live", "warn", "pos", "neg"):
        # Text auf der Akzentfarbe: im dunklen Design ist die Akzentfarbe hell -> dunkle Schrift (Kontrast)
        fg = contrast_fg(pal[kind])
        style.configure(f"Badge.{kind}.TLabel", background=pal[kind], foreground=fg,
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
