"""Ein einheitlicher Symbolsatz (Linien-Symbole, gleiche Strichstärke) – mit Pillow gezeichnet und geglättet.

Warum selbst gezeichnet: Gemischte Unicode-Zeichen und Emoji als Symbole wirken zusammengewürfelt („KI-Optik“);
Design-Leitfäden empfehlen EINEN Symbolsatz mit gleicher Strichstärke und Größe. Die Windows-Symbolschrift ist nicht
auf jedem System gleich vorhanden (Windows 10 ohne „Segoe Fluent Icons“), daher eigene Zeichnung auf einem
16er-Raster (wie die Fluent-Systemsymbole), 4-fach gezeichnet und verkleinert für saubere Kanten.

Ohne Pillow (sollte nie vorkommen – Pillow ist Pflicht-Abhängigkeit) liefert ``icon()`` None: die Oberfläche zeigt
dann nur Text.
"""
from __future__ import annotations

import math

_SS = 4                                    # Überabtastung für glatte Kanten
_CACHE: dict[tuple, object] = {}           # PhotoImage-Verweise festhalten (sonst räumt Python sie weg)
_CACHE_ROOT: list = [None]                 # das Tk-Hauptfenster, zu dem die zwischengespeicherten Bilder gehören

NAMES = ("home", "grid", "chart", "trade", "list", "receipt", "target", "clock", "shield", "swap", "news", "doc",
         "pulse", "gear", "panel", "info", "success", "warning", "error")


def _rgba(color: str, alpha: int = 255) -> tuple[int, int, int, int]:
    h = color.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), alpha


def draw(name: str, size: int, color: str, on: str = "#ffffff"):
    """Pillow-Bild (RGBA) eines Symbols. ``on`` = Farbe des Zeichens in gefüllten Symbolen (info/success/…)."""
    from PIL import Image, ImageDraw
    s = size * _SS
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    u = s / 16.0
    w = max(1, round(1.45 * u))
    col, fg = _rgba(color), _rgba(on)

    def p(*pts):
        return [(x * u, y * u) for x, y in pts]

    def line(*pts, fill=col, width=w):
        d.line(p(*pts), fill=fill, width=width, joint="curve")
        for x, y in (pts[0], pts[-1]):                     # runde Linienenden
            r = width / 2
            d.ellipse((x * u - r, y * u - r, x * u + r, y * u + r), fill=fill)

    def rrect(x0, y0, x1, y1, r=1.4, fill=None, outline=col):
        d.rounded_rectangle((x0 * u, y0 * u, x1 * u, y1 * u), radius=r * u, fill=fill, outline=outline,
                            width=w if outline else 0)

    def circle(cx, cy, r, fill=None, outline=col, width=w):
        d.ellipse(((cx - r) * u, (cy - r) * u, (cx + r) * u, (cy + r) * u), fill=fill, outline=outline,
                  width=width if outline else 0)

    if name == "home":
        line((2.3, 8.2), (8, 2.6), (13.7, 8.2))
        line((4, 6.8), (4, 13.5), (12, 13.5), (12, 6.8))
        line((6.8, 13.5), (6.8, 10), (9.2, 10), (9.2, 13.5))
    elif name == "grid":
        for x0, y0 in ((2.5, 2.5), (9, 2.5), (2.5, 9), (9, 9)):
            rrect(x0, y0, x0 + 4.5, y0 + 4.5, 1.2)
    elif name == "chart":
        line((2.5, 2.5), (2.5, 13.5), (13.5, 13.5))
        line((4.8, 10.6), (7.2, 7.6), (9.6, 9.4), (13.2, 4.8))
    elif name == "trade":
        line((5.3, 13.2), (5.3, 2.9)); line((2.8, 5.4), (5.3, 2.9), (7.8, 5.4))
        line((10.7, 2.8), (10.7, 13.1)); line((8.2, 10.6), (10.7, 13.1), (13.2, 10.6))
    elif name == "list":
        for y in (4.3, 8, 11.7):
            circle(3.4, y, 0.95, fill=col, outline=None)
            line((6.2, y), (13.5, y))
    elif name == "receipt":
        rrect(3.5, 2.5, 12.5, 13.5, 1.5)
        line((6, 5.8), (10, 5.8)); line((6, 8.2), (10, 8.2)); line((6, 10.6), (8.4, 10.6))
    elif name == "target":
        circle(8, 8, 5.6); circle(8, 8, 2.6); circle(8, 8, 0.9, fill=col, outline=None)
    elif name == "clock":
        circle(8, 8, 5.7)
        line((8, 4.9), (8, 8), (10.3, 9.6))
    elif name == "shield":
        line((8, 2.2), (13, 4.2), (13, 8), (12, 10.7), (8, 13.8), (4, 10.7), (3, 8), (3, 4.2), (8, 2.2))
    elif name == "swap":
        line((2.8, 5.3), (13.1, 5.3)); line((10.6, 2.8), (13.1, 5.3), (10.6, 7.8))
        line((13.2, 10.7), (2.9, 10.7)); line((5.4, 8.2), (2.9, 10.7), (5.4, 13.2))
    elif name == "news":
        rrect(2.3, 3, 13.7, 13, 1.3)
        rrect(4.5, 5.2, 7.6, 8.2, 0.6)
        line((9.4, 5.6), (11.6, 5.6)); line((9.4, 7.8), (11.6, 7.8)); line((4.5, 10.6), (11.6, 10.6))
    elif name == "doc":
        line((9.6, 2.5), (4.3, 2.5), (4.3, 13.5), (11.9, 13.5), (11.9, 4.8), (9.6, 2.5))
        line((9.6, 2.6), (9.6, 4.8), (11.8, 4.8))
        line((6.4, 8.2), (9.8, 8.2)); line((6.4, 10.6), (9.8, 10.6))
    elif name == "pulse":
        line((1.8, 8.6), (4.8, 8.6), (6.4, 4.4), (9.2, 12.4), (10.8, 8.6), (14.2, 8.6))
    elif name == "gear":
        pts = []
        for k in range(8):
            a = math.radians(k * 45)
            for da, r in ((-15, 4.25), (-9, 5.9), (9, 5.9), (15, 4.25)):
                pts.append((8 + r * math.cos(a + math.radians(da)), 8 + r * math.sin(a + math.radians(da))))
        line(*pts, pts[0])
        circle(8, 8, 2.1)
    elif name == "panel":
        rrect(2.3, 3, 13.7, 13, 1.3)
        line((6.4, 3.2), (6.4, 12.8))
    elif name in ("info", "success", "warning", "error"):
        circle(8, 8, 7.2, fill=col, outline=None)
        sw = max(1, round(1.6 * u))
        if name == "info":
            circle(8, 4.9, 1.0, fill=fg, outline=None)
            line((8, 7.3), (8, 11.6), fill=fg, width=sw)
        elif name == "warning":
            line((8, 4.2), (8, 9), fill=fg, width=sw)
            circle(8, 11.6, 1.0, fill=fg, outline=None)
        elif name == "success":
            line((4.9, 8.3), (7.1, 10.5), (11.2, 5.9), fill=fg, width=sw)
        else:
            line((5.6, 5.6), (10.4, 10.4), fill=fg, width=sw); line((10.4, 5.6), (5.6, 10.4), fill=fg, width=sw)
    else:
        raise KeyError(name)
    return img.resize((size, size), Image.LANCZOS)


def _cache() -> dict[tuple, object]:
    """Tk-Bilder gehören zu genau einem Tk-Hauptfenster. Wird es geschlossen und ein neues geöffnet (Selbsttest,
    Tests), gelten die alten Bilder nicht mehr („image "pyimage1" does not exist“) – dann frisch zeichnen."""
    import tkinter
    root = getattr(tkinter, "_default_root", None)
    if _CACHE_ROOT[0] is not root:
        _CACHE.clear()
        _CACHE_ROOT[0] = root
    return _CACHE


def icon(name: str, size: int, color: str, on: str = "#ffffff"):
    """Tk-Bild eines Symbols (zwischengespeichert) oder None, wenn Pillow fehlt."""
    key = ("icon", name, size, color, on)
    cache = _cache()
    if key in cache:
        return cache[key]
    try:
        from PIL import ImageTk
        img = ImageTk.PhotoImage(draw(name, size, color, on))
    except Exception:
        img = None
    cache[key] = img
    return img


def indicator(kind: str, size: int, pal: dict, checked: bool, disabled: bool = False):
    """Häkchen-Kästchen bzw. Auswahlpunkt im Windows-11-Stil (abgerundet, Akzentfarbe nur wenn gewählt)."""
    key = ("ind", kind, size, checked, disabled, pal["accent"], pal["entry"], pal["control_stroke"],
           pal["accent_fg"], pal["disabled"])
    cache = _cache()
    if key in cache:
        return cache[key]
    try:
        from PIL import Image, ImageDraw, ImageTk
        s = size * _SS
        img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        u = s / 20.0
        fill = _rgba(pal["disabled"] if disabled else pal["accent"]) if checked else _rgba(pal["entry"])
        outline = None if checked else _rgba(pal["disabled"] if disabled else pal["control_stroke"])
        mark = _rgba(pal["accent_fg"] if not disabled else pal["entry"])
        box = (1 * u, 1 * u, 19 * u, 19 * u)
        if kind == "check":
            d.rounded_rectangle(box, radius=4 * u, fill=fill, outline=outline, width=max(1, round(u)))
            if checked:
                pts = [(5.6 * u, 10.3 * u), (8.6 * u, 13.3 * u), (14.6 * u, 7.0 * u)]
                width = max(1, round(1.8 * u))
                d.line(pts, fill=mark, width=width, joint="curve")
                for x, y in (pts[0], pts[-1]):
                    d.ellipse((x - width / 2, y - width / 2, x + width / 2, y + width / 2), fill=mark)
        else:
            d.ellipse(box, fill=fill, outline=outline, width=max(1, round(u)))
            if checked:
                d.ellipse((6 * u, 6 * u, 14 * u, 14 * u), fill=mark)
        photo = ImageTk.PhotoImage(img.resize((size, size), Image.LANCZOS))
    except Exception:
        photo = None
    cache[key] = photo
    return photo
