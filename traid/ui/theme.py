"""Design-System von TRAID: Farben, Schrift, Abstände und ttk-Stile (hell/dunkel).

Grundlage (Version 2.2) – angelehnt an Windows 11 / Fluent 2 von Microsoft und an Regeln für Finanz-Oberflächen:

* Neutrale Flächen tragen das Layout: Fenstergrund #F3F3F3 (dunkel #202020), Karten #FBFBFB (dunkel #2B2B2B)
  mit feiner Linie. Keine Farbverläufe, keine bunten Kartenstreifen, keine Schatten-Effekte.
* EINE Akzentfarbe (Windows-Blau) – sparsam, nur für Bedienelemente, Auswahl und die Hauptlinie im Chart.
* Signalfarben nur mit Bedeutung: Grün = Gewinn, Rot = Verlust/Echtgeld, Gelb-Braun = Warnung. Gewinn/Verlust
  nie nur über Farbe – immer mit Vorzeichen (+/−) oder Pfeil (Farbfehlsichtigkeit).
* Schrift-Rampe wie Windows 11 (Segoe UI): Beschriftung 12 px, Text 14 px, Kartentitel 16 px halbfett,
  Seitentitel 28 px halbfett, große Zahl 40 px. Halbfett statt fett, Satzschreibung statt GROSSBUCHSTABEN.
* Abstände im 4-px-Raster (4, 8, 12, 16, 24). Zahlen rechtsbündig mit gleich breiten Ziffern (Segoe UI).
* Ein Symbolsatz (icons.py) statt gemischter Unicode-Zeichen und Emoji.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

# Abstände (Pixel, 4-px-Raster)
XS, S, M, L, XL = 4, 8, 12, 16, 24

_COMPARE_LIGHT = {"cmp1": "#257de0", "cmp2": "#f47230", "cmp3": "#00b894", "cmp4": "#f2a600", "cmp5": "#ee7fac"}
_COMPARE_DARK = {"cmp1": "#338ced", "cmp2": "#e76624", "cmp3": "#00a888", "cmp4": "#d28e05", "cmp5": "#e24d8b"}

PALETTES = {
    "light": {
        # Flächen (Windows 11 hell): Fenster, Karten, Eingabefelder, Linien
        "bg": "#f3f3f3", "panel": "#fbfbfb", "entry": "#ffffff", "border": "#e5e5e5", "control_stroke": "#8a8a8a",
        "stroke": "#d6d6d6", "hover": "#ededed", "chip": "#ededed", "stripe": "#f6f6f6", "disabled": "#c6c6c6",
        # Navigation (wie der Navigationsbereich von Windows 11: gleiche Fläche wie das Fenster)
        "sidebar": "#f3f3f3", "sidebar_fg": "#1a1a1a", "sidebar_active": "#e6e6e6",
        # Text
        "fg": "#1a1a1a", "muted": "#5d5d5d",
        # Akzent (Windows-Standardblau) – nur für Bedienelemente und Auswahl
        "accent": "#005fb8", "accent_fg": "#ffffff", "accent_hover": "#196ebf", "accent_soft": "#e1ecf7",
        "select": "#dce9f6",
        # Signalfarben (Windows „Success/Critical/Caution“) und ihre hellen Hintergründe (InfoBar)
        "pos": "#0f7b0f", "neg": "#c42b1c", "warn": "#9d5d00",
        "pos_soft": "#dff6dd", "neg_soft": "#fde7e9", "warn_soft": "#fff4ce",
        # Betriebsart: Simulation neutral, Broker-Testkonto Akzent, Echtgeld rot
        "sim": "#5d5d5d", "paper": "#005fb8", "live": "#c42b1c",
        "sim_soft": "#ededed", "paper_soft": "#e1ecf7", "live_soft": "#fde7e9", "muted_soft": "#ededed",
        # Diagramme
        "chart_bg": "#fbfbfb", "chart_grid": "#ebebeb", "line1": "#005fb8", "line2": "#8a8a8a",
        **_COMPARE_LIGHT,
    },
    "dark": {
        "bg": "#202020", "panel": "#2b2b2b", "entry": "#313131", "border": "#1c1c1c", "control_stroke": "#9e9e9e",
        "stroke": "#3d3d3d", "hover": "#2d2d2d", "chip": "#383838", "stripe": "#2f2f2f", "disabled": "#5a5a5a",
        "sidebar": "#202020", "sidebar_fg": "#ffffff", "sidebar_active": "#2d2d2d",
        "fg": "#ffffff", "muted": "#cfcfcf",
        "accent": "#60cdff", "accent_fg": "#000000", "accent_hover": "#5ab9e5", "accent_soft": "#1e3a4c",
        "select": "#203a4c",
        "pos": "#6ccb5f", "neg": "#ff99a4", "warn": "#fce100",
        "pos_soft": "#393d1b", "neg_soft": "#442726", "warn_soft": "#433519",
        "sim": "#cfcfcf", "paper": "#60cdff", "live": "#ff99a4",
        "sim_soft": "#383838", "paper_soft": "#1e3a4c", "live_soft": "#442726", "muted_soft": "#383838",
        "chart_bg": "#2b2b2b", "chart_grid": "#363636", "line1": "#60cdff", "line2": "#8a8a8a",
        **_COMPARE_DARK,
    },
}

# Schriftfamilien: wird beim Anwenden des Themas anhand der installierten Schriften festgelegt
_FAMILY = "Segoe UI"
_SEMIBOLD: str | None = None          # z. B. „Segoe UI Semibold“ (Windows) – halbfett statt fett
_DISPLAY: str | None = None           # große Zahlen/Titel: „Segoe UI Variable Display Semibold“ (Windows 11)
_SCALE = 1.0                          # Bildschirm-Skalierung (96 dpi = 1.0)

# Windows: Segoe UI (Variable); sonst Inter (für Bildschirme gezeichnet, ähnliche Maße), dann Systemschriften
_TEXT_FAMILIES = ("Segoe UI Variable Text", "Segoe UI", "Inter", "Noto Sans", "DejaVu Sans", "Liberation Sans")
_SEMIBOLD_FAMILIES = ("Segoe UI Variable Text Semibold", "Segoe UI Semibold", "Inter SemiBold")
_DISPLAY_FAMILIES = ("Segoe UI Variable Display Semibold", "Segoe UI Semibold", "Inter Display SemiBold",
                     "Inter SemiBold")

#: Schrift-Rampe (Punkt bei 96 dpi; 1 pt = 4/3 px): Rolle -> (Größe, halbfett)
TYPE = {
    "caption": (9, False),          # 12 px – Beschriftungen, Unterzeilen
    "body": (10, False),            # ≈14 px – Fließtext, Tabellen
    "body_strong": (10, True),      # ≈14 px halbfett – Hervorhebung, Tabellenwerte
    "subtitle": (12, True),         # 16 px – Kartentitel
    "kpi": (18, True),              # 24 px – Kennzahlen
    "title": (21, True),            # 28 px – Seitentitel
    "display": (30, True),          # 40 px – Depotwert
}


def contrast_fg(bg: str) -> str:
    """Gut lesbare Schriftfarbe (fast schwarz oder weiß) für einen farbigen Hintergrund."""
    h = bg.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
    return "#1a1a1a" if lum > 0.55 else "#ffffff"


def ui_font(size: int = 10, bold: bool = False) -> tuple:
    """Schrift der Rampe: mindestens 9 pt (12 px); „bold“ wird halbfett, wenn die Schrift das anbietet."""
    size = max(int(size), 9)
    if bold:
        if size >= 18 and _DISPLAY:
            return (_DISPLAY, size)
        if _SEMIBOLD:
            return (_SEMIBOLD, size)
        return (_FAMILY, size, "bold")
    return (_FAMILY, size)


def type_font(role: str) -> tuple:
    """Schrift für eine Rolle der Rampe, z. B. type_font("caption")."""
    size, strong = TYPE[role]
    return ui_font(size, strong)


def px(value: float) -> int:
    """Pixelmaß an die Bildschirm-Skalierung anpassen (für Bilder und Symbole)."""
    return max(1, round(value * _SCALE))


def _pick(available: set[str], options: tuple[str, ...]) -> str | None:
    return next((f for f in options if f in available), None)


def _setup_fonts(root: tk.Misc) -> None:
    global _FAMILY, _SEMIBOLD, _DISPLAY, _SCALE
    try:
        available = set(tkfont.families(root))
    except tk.TclError:
        available = set()
    base = tkfont.nametofont("TkDefaultFont")
    _FAMILY = _pick(available, _TEXT_FAMILIES) or base.actual("family")
    _SEMIBOLD = _pick(available, _SEMIBOLD_FAMILIES)
    _DISPLAY = _pick(available, _DISPLAY_FAMILIES)
    try:
        _SCALE = max(float(root.winfo_fpixels("1i")) / 96.0, 1.0)
    except tk.TclError:
        _SCALE = 1.0
    for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont", "TkTooltipFont"):
        try:
            tkfont.nametofont(name).configure(family=_FAMILY, size=10)
        except tk.TclError:
            pass


_INDICATOR_SERIAL = [0]


def _install_indicators(style: ttk.Style, pal: dict) -> None:
    """Häkchen und Auswahlpunkte als Bilder im Windows-11-Stil statt der eckigen „X“-Kästchen von clam."""
    from .icons import indicator
    size = px(18)
    imgs = {(c, d): indicator("check", size, pal, c, d) for c in (False, True) for d in (False, True)}
    rimgs = {(c, d): indicator("radio", size, pal, c, d) for c in (False, True) for d in (False, True)}
    if any(v is None for v in (*imgs.values(), *rimgs.values())):
        return                                            # ohne Pillow: Standard-Kästchen
    _INDICATOR_SERIAL[0] += 1
    n = _INDICATOR_SERIAL[0]
    for kind, table, cls in (("Checkbutton", imgs, "TCheckbutton"), ("Radiobutton", rimgs, "TRadiobutton")):
        element = f"Traid{n}.{kind}.indicator"
        style.element_create(element, "image", table[(False, False)],
                             ("selected", "disabled", table[(True, True)]), ("disabled", table[(False, True)]),
                             ("selected", table[(True, False)]), sticky="w", width=size + px(8))
        style.layout(cls, [(f"{kind}.padding", {"sticky": "nswe", "children": [
            (element, {"side": "left", "sticky": ""}),
            (f"{kind}.focus", {"side": "left", "sticky": "w", "children": [
                (f"{kind}.label", {"sticky": "nswe"})]})]})])


def apply_theme(root: tk.Misc, name: str) -> dict:
    pal = PALETTES.get(name, PALETTES["light"])
    style = ttk.Style(root)
    style.theme_use("clam")
    _setup_fonts(root)
    fam = _FAMILY
    body, caption = type_font("body"), type_font("caption")
    strong, subtitle = type_font("body_strong"), type_font("subtitle")
    root.configure(bg=pal["bg"])
    style.configure(".", background=pal["bg"], foreground=pal["fg"], fieldbackground=pal["entry"], font=body,
                    bordercolor=pal["stroke"], lightcolor=pal["bg"], darkcolor=pal["bg"], troughcolor=pal["bg"],
                    focuscolor=pal["accent"], insertcolor=pal["fg"], selectbackground=pal["select"],
                    selectforeground=pal["fg"])
    # Flächen
    style.configure("TFrame", background=pal["bg"])
    style.configure("Panel.TFrame", background=pal["panel"], relief="solid", borderwidth=1,
                    bordercolor=pal["border"], lightcolor=pal["panel"], darkcolor=pal["panel"])
    style.configure("Inner.TFrame", background=pal["panel"], borderwidth=0)
    style.configure("Sidebar.TFrame", background=pal["sidebar"])
    # Text
    style.configure("TLabel", background=pal["bg"], foreground=pal["fg"], font=body)
    style.configure("Panel.TLabel", background=pal["panel"], foreground=pal["fg"], font=body)
    style.configure("Muted.TLabel", background=pal["panel"], foreground=pal["muted"], font=caption)
    style.configure("Key.TLabel", background=pal["panel"], foreground=pal["muted"], font=body)
    style.configure("MutedBg.TLabel", background=pal["bg"], foreground=pal["muted"], font=caption)
    style.configure("Title.TLabel", background=pal["bg"], foreground=pal["fg"], font=type_font("title"))
    style.configure("H2.TLabel", background=pal["panel"], foreground=pal["fg"], font=subtitle)
    style.configure("H2Bg.TLabel", background=pal["bg"], foreground=pal["fg"], font=subtitle)
    style.configure("KPI.TLabel", background=pal["panel"], foreground=pal["fg"], font=type_font("kpi"))
    style.configure("KPIPos.TLabel", background=pal["panel"], foreground=pal["pos"], font=type_font("kpi"))
    style.configure("KPINeg.TLabel", background=pal["panel"], foreground=pal["neg"], font=type_font("kpi"))
    style.configure("Brand.TLabel", background=pal["sidebar"], foreground=pal["fg"], font=ui_font(15, True))
    style.configure("BrandSub.TLabel", background=pal["sidebar"], foreground=pal["muted"], font=caption)
    style.configure("SidebarStrong.TLabel", background=pal["sidebar"], foreground=pal["fg"], font=strong)
    style.configure("SidebarMuted.TLabel", background=pal["sidebar"], foreground=pal["muted"], font=caption)
    # Navigation (für ältere Aufrufer; die Leiste selbst zeichnet app.NavItem)
    style.configure("Nav.TButton", background=pal["sidebar"], foreground=pal["sidebar_fg"], borderwidth=0,
                    anchor="w", padding=(L, S), focuscolor=pal["sidebar_active"], font=body,
                    lightcolor=pal["sidebar"], darkcolor=pal["sidebar"])
    style.map("Nav.TButton", background=[("active", pal["hover"]), ("focus", pal["hover"])])
    style.configure("NavActive.TButton", background=pal["sidebar_active"], foreground=pal["sidebar_fg"],
                    borderwidth=0, anchor="w", padding=(L, S), font=strong,
                    lightcolor=pal["sidebar_active"], darkcolor=pal["sidebar_active"])
    # Knöpfe: Standard (Kartenfläche + feine Linie), Akzent (Hauptaktion), Gefahr (nur Echtgeld/Not-Aus)
    btn = dict(padding=(M + 2, 5), borderwidth=1, relief="solid", font=body, focusthickness=1)
    style.configure("TButton", background=pal["entry"], foreground=pal["fg"], bordercolor=pal["stroke"],
                    lightcolor=pal["entry"], darkcolor=pal["entry"], focuscolor=pal["accent"], **btn)
    style.map("TButton", background=[("disabled", pal["panel"]), ("pressed", pal["chip"]), ("active", pal["hover"])],
              foreground=[("disabled", pal["disabled"])],
              bordercolor=[("disabled", pal["border"]), ("focus", pal["accent"])],
              lightcolor=[("disabled", pal["panel"]), ("pressed", pal["chip"]), ("active", pal["hover"])],
              darkcolor=[("disabled", pal["panel"]), ("pressed", pal["chip"]), ("active", pal["hover"])])
    style.configure("Accent.TButton", background=pal["accent"], foreground=pal["accent_fg"],
                    bordercolor=pal["accent"], lightcolor=pal["accent"], darkcolor=pal["accent"],
                    focuscolor=pal["accent_fg"], **{**btn, "font": strong})
    style.map("Accent.TButton",
              background=[("disabled", pal["chip"]), ("pressed", pal["accent_hover"]), ("active", pal["accent_hover"])],
              foreground=[("disabled", pal["muted"])],
              bordercolor=[("disabled", pal["chip"])],
              lightcolor=[("disabled", pal["chip"]), ("active", pal["accent_hover"])],
              darkcolor=[("disabled", pal["chip"]), ("active", pal["accent_hover"])])
    style.configure("Small.TButton", padding=(S + 2, 3), font=caption, width=0)   # Schnellwahl, Nebenaktionen
    danger_fg = contrast_fg(pal["neg"])
    style.configure("Danger.TButton", background=pal["neg"], foreground=danger_fg, bordercolor=pal["neg"],
                    lightcolor=pal["neg"], darkcolor=pal["neg"], focuscolor=danger_fg, **{**btn, "font": strong})
    style.map("Danger.TButton", background=[("disabled", pal["chip"]), ("active", pal["neg_soft"])],
              foreground=[("disabled", pal["muted"]), ("active", pal["neg"])],
              bordercolor=[("disabled", pal["chip"])],
              lightcolor=[("disabled", pal["chip"]), ("active", pal["neg_soft"])],
              darkcolor=[("disabled", pal["chip"]), ("active", pal["neg_soft"])])
    # Betriebsart (Version 3.6): als Text in der Kopfzeile – nur Echtgeld bleibt ein kräftiges rotes Feld, damit es
    # niemand übersieht
    for kind in ("sim", "paper", "live", "warn", "pos", "neg"):
        if kind == "live":
            style.configure(f"Badge.{kind}.TLabel", background=pal["live"], foreground=contrast_fg(pal["live"]),
                            font=strong, padding=(M, XS))
        else:
            style.configure(f"Badge.{kind}.TLabel", background=pal["bg"],
                            foreground=pal["muted"] if kind == "sim" else pal[kind], font=strong, padding=(0, XS))
    # Tabellen
    style.configure("Treeview", background=pal["panel"], fieldbackground=pal["panel"], foreground=pal["fg"],
                    rowheight=px(28), bordercolor=pal["border"], lightcolor=pal["panel"], darkcolor=pal["panel"],
                    font=body)
    style.configure("Treeview.Heading", background=pal["panel"], foreground=pal["muted"], font=caption,
                    relief="flat", borderwidth=0, padding=(S, XS), lightcolor=pal["panel"], darkcolor=pal["panel"],
                    bordercolor=pal["border"])
    style.map("Treeview.Heading", background=[("active", pal["hover"])])
    style.map("Treeview", background=[("selected", pal["select"])], foreground=[("selected", pal["fg"])])
    # Gruppen, Auswahl, Eingabe
    style.configure("TLabelframe", background=pal["panel"], bordercolor=pal["border"], lightcolor=pal["panel"],
                    darkcolor=pal["panel"], relief="solid", borderwidth=1, padding=(M, S))
    style.configure("TLabelframe.Label", background=pal["bg"], foreground=pal["fg"], font=subtitle)
    style.configure("TCheckbutton", background=pal["panel"], foreground=pal["fg"], font=body, padding=(0, 2))
    style.map("TCheckbutton", background=[("active", pal["panel"])], foreground=[("disabled", pal["muted"])])
    style.configure("Bg.TCheckbutton", background=pal["bg"])                  # auf der Fensterfläche statt Karte
    style.map("Bg.TCheckbutton", background=[("active", pal["bg"])])
    style.configure("TRadiobutton", background=pal["panel"], foreground=pal["fg"], font=body, padding=(0, 2))
    style.map("TRadiobutton", background=[("active", pal["panel"])], foreground=[("disabled", pal["muted"])])
    field = dict(fieldbackground=pal["entry"], foreground=pal["fg"], bordercolor=pal["stroke"],
                 lightcolor=pal["entry"], darkcolor=pal["entry"], padding=(S, 4), insertcolor=pal["fg"])
    style.configure("TEntry", **field)
    style.map("TEntry", bordercolor=[("focus", pal["accent"])], lightcolor=[("focus", pal["entry"])])
    style.configure("TCombobox", arrowcolor=pal["muted"], background=pal["entry"], arrowsize=px(12), **field)
    style.map("TCombobox", fieldbackground=[("readonly", pal["entry"]), ("disabled", pal["panel"])],
              foreground=[("readonly", pal["fg"]), ("disabled", pal["muted"])],
              background=[("active", pal["hover"]), ("readonly", pal["entry"])],
              bordercolor=[("focus", pal["accent"])])
    style.configure("TSpinbox", arrowcolor=pal["muted"], background=pal["entry"], arrowsize=px(10), **field)
    style.map("TSpinbox", bordercolor=[("focus", pal["accent"])])
    style.configure("TNotebook", background=pal["bg"], borderwidth=0, tabmargins=(0, 0, 0, 0))
    style.configure("TNotebook.Tab", background=pal["bg"], foreground=pal["muted"], padding=(M, 6), font=body,
                    bordercolor=pal["bg"], lightcolor=pal["bg"], darkcolor=pal["bg"])
    style.map("TNotebook.Tab", background=[("selected", pal["panel"]), ("active", pal["hover"])],
              foreground=[("selected", pal["fg"])], font=[("selected", strong)],
              bordercolor=[("selected", pal["border"])])
    style.configure("Horizontal.TProgressbar", background=pal["accent"], troughcolor=pal["chip"],
                    bordercolor=pal["chip"], lightcolor=pal["accent"], darkcolor=pal["accent"], thickness=px(6))
    for orient in ("Vertical", "Horizontal"):
        style.configure(f"{orient}.TScrollbar", background=pal["chip"], troughcolor=pal["panel"],
                        bordercolor=pal["panel"], lightcolor=pal["chip"], darkcolor=pal["chip"],
                        arrowcolor=pal["muted"], gripcount=0, arrowsize=px(12))
        style.map(f"{orient}.TScrollbar", background=[("active", pal["stroke"])])
    style.configure("TSeparator", background=pal["border"])
    root.option_add("*TCombobox*Listbox.background", pal["entry"])
    root.option_add("*TCombobox*Listbox.foreground", pal["fg"])
    root.option_add("*TCombobox*Listbox.selectBackground", pal["select"])
    root.option_add("*TCombobox*Listbox.selectForeground", pal["fg"])
    root.option_add("*TCombobox*Listbox.font", body)
    _install_indicators(style, pal)
    _style_charts(pal)
    return pal


def _style_charts(pal: dict) -> None:
    """Matplotlib: gleiche Schrift wie die Oberfläche (falls installiert)."""
    try:
        import matplotlib
        from matplotlib import font_manager
        names = {f.name for f in font_manager.fontManager.ttflist}
        family = next((f for f in ("Segoe UI", "Inter", "Noto Sans", "DejaVu Sans") if f in names), None)
        if family:
            matplotlib.rcParams["font.family"] = family
        matplotlib.rcParams["axes.titleweight"] = "semibold"
    except Exception:
        pass
