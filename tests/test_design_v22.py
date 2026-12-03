"""Version 2.2: Design-System (Windows 11 / Fluent 2) – Symbole, Kontraste, Zahlenformate, Bausteine der Oberfläche."""
import os
from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest

from traid.money import fmt_factor, fmt_price
from traid.ui.theme import PALETTES


def _lum(color: str) -> float:
    h = color.lstrip("#")
    rgb = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    rgb = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]


def contrast(a: str, b: str) -> float:
    hi, lo = sorted((_lum(a), _lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


@pytest.mark.parametrize("theme", sorted(PALETTES))
def test_text_contrast_meets_wcag_aa(theme):
    """Jede Text-/Flächen-Kombination der Palette mindestens 4,5 : 1 (WCAG 2.x AA für normalen Text)."""
    pal = PALETTES[theme]
    pairs = [(fg, bg) for fg in ("fg", "muted", "pos", "neg", "warn", "accent") for bg in ("panel", "bg")]
    pairs += [("accent_fg", "accent")] + [(k, f"{k}_soft") for k in ("pos", "neg", "warn", "accent")]
    for fg, bg in pairs:
        assert contrast(pal[fg], pal[bg]) >= 4.5, (theme, fg, bg, round(contrast(pal[fg], pal[bg]), 2))


def test_icons_draw_on_one_grid():
    pytest.importorskip("PIL")
    from traid.ui.icons import NAMES, draw
    for name in NAMES:
        img = draw(name, 20, "#1a1a1a")
        assert img.size == (20, 20)
        alpha = img.getchannel("A")
        assert alpha.getbbox() is not None, name            # Symbol ist nicht leer
        ink = sum(i * n for i, n in enumerate(alpha.histogram()))
        assert ink < 20 * 20 * 255 * 0.85, name           # und keine volle Fläche (Linien-Symbol)
    with pytest.raises(KeyError):
        draw("gibt-es-nicht", 16, "#000000")


def test_german_number_formats():
    assert fmt_price(Decimal("1058.8")) == "1.058,80"
    assert fmt_price(0.471234) == "0,4712"            # Kleinstkurse mit mehr Stellen
    assert fmt_price(None) == "–"
    assert fmt_factor(Decimal("1.1666")) == "1,17×"
    assert fmt_factor(2, 1) == "2,0×"
    assert fmt_factor(Decimal("Infinity")) == "∞"


def test_display_qty_crypto_vs_etf():
    from traid.ui.texts import display_qty
    assert display_qty(Decimal("32.97827752"), "EUNH.DE") == "32,9783"      # Fonds: höchstens 4 Stellen
    assert display_qty(Decimal("0.05832071234"), "BTC-EUR") == "0,05832071"  # Krypto: bis 8 Stellen
    assert display_qty(Decimal("3"), "SAP.DE") == "3"


def test_trade_rows_keep_amount_separate():
    from traid.models import Side
    from traid.ui.texts import trade_rows
    fill = SimpleNamespace(ts=datetime(2024, 6, 24, 7, 5, tzinfo=timezone.utc), side=Side.SELL,
                           qty=Decimal("1.08752686"), price=Decimal("3197.14"), symbol="ETH-EUR")
    snap = SimpleNamespace(recent_fills=[fill], account=SimpleNamespace(currency="EUR"),
                           names={"ETH-EUR": "Ethereum EUR"})
    when, text, amount, tone, detail = trade_rows(snap, with_year=True)[0]
    assert when.endswith(".24") and text == "Verkauf Ethereum EUR" and tone == "neg"
    assert amount == "3.476,98 €"                     # 1,08752686 × 3.197,14 = 3.476,976
    assert "1,08752686 × Ethereum EUR" in detail


def test_german_month_names_on_date_axis():
    pytest.importorskip("matplotlib")
    from matplotlib.figure import Figure
    from traid.ui.widgets import date_axis
    fig = Figure()
    ax = fig.add_subplot(111)
    xs = [datetime(2024, m, 1) for m in range(1, 13)]
    ax.plot(xs, list(range(12)))
    date_axis(ax)
    fig.canvas.draw()
    labels = " ".join(t.get_text() for t in ax.get_xticklabels())
    assert "Mär" in labels and "Mai" in labels
    assert "Mar" not in labels and "May" not in labels


def test_reports_use_words_not_emoji():
    from traid.report import Finding
    assert [Finding(level, "x").icon for level in ("ok", "info", "warn", "error")] == ["OK", "Info", "Achtung",
                                                                                    "Fehler"]


tk = pytest.importorskip("tkinter")
needs_display = pytest.mark.skipif(not os.environ.get("DISPLAY") and os.name != "nt", reason="kein Bildschirm")


@needs_display
def test_trade_list_shows_only_whole_rows():
    from traid.ui.components import TradeList
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"Tk nicht nutzbar: {exc}")
    try:
        from traid.ui.theme import apply_theme
        pal = apply_theme(root, "light")
        root.geometry("600x120")
        lst = TradeList(root, pal, "leer", height=90)
        lst.pack(fill="both", expand=True)
        rows = [(f"0{i}.06.24", f"Kauf Wert {i}", "100,00 €", "pos", "Details") for i in range(10)]
        lst.set_rows(rows)
        root.update()
        shown = [r for r in lst._rows if r.winfo_manager()]
        assert 0 < len(shown) < 10                       # nicht alles passt hinein …
        assert all(r.winfo_y() + r.winfo_height() <= lst.winfo_height() for r in shown)  # … aber nichts halb
        assert shown == lst._rows[:len(shown)]           # Reihenfolge bleibt: die neuesten oben
        lst.set_rows([])
        root.update()
        assert not lst._rows
    finally:
        root.destroy()


@needs_display
def test_scroll_page_stretches_or_scrolls_never_squeezes():
    from traid.ui.widgets import ScrollFrame
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"Tk nicht nutzbar: {exc}")
    try:
        from traid.ui.theme import apply_theme
        pal = apply_theme(root, "light")
        root.geometry("400x300")
        page = ScrollFrame(root, pal, stretch=True, autohide=True)
        page.pack(fill="both", expand=True)
        block = tk.Frame(page.inner, height=800, width=100)
        block.pack()

        def settle():
            for _ in range(4):
                root.update()
        settle()
        assert page.inner.winfo_height() >= 800          # zu viel Inhalt: volle Höhe, Seite rollt …
        assert page.vsb.winfo_manager()                   # … und die Bildlaufleiste erscheint
        block.configure(height=100)
        settle()
        assert page.inner.winfo_height() >= page.canvas.winfo_height() - 1  # wenig Inhalt: füllt die Fläche
        assert not page.vsb.winfo_manager()               # und keine überflüssige Bildlaufleiste
        block.configure(height=900)                       # wächst wieder: nicht quetschen, wieder rollen
        settle()
        assert block.winfo_height() == 900 and page.vsb.winfo_manager()
    finally:
        root.destroy()


@needs_display
def test_theme_switch_and_titles(tmp_home):
    from traid.config import AppConfig, save_config
    from traid.controller import Controller
    from traid.storage import Store
    from traid.ui.app import TraidApp
    save_config(AppConfig())
    try:
        app = TraidApp(Controller(store=Store()))
    except tk.TclError as exc:
        pytest.skip(f"Tk nicht nutzbar: {exc}")
    try:
        app.show("overview")
        app.update()
        view = app.views["overview"]
        for mode in ("einfach", "genau"):                # beide Übersichten: nie gequetscht
            view._set_mode(mode)
            app.update()
            page = view.simple.page if mode == "einfach" else view.page
            assert page.inner.winfo_height() >= page.inner.winfo_reqheight()
        assert app.controller.cfg.ui_overview == "genau"
        for name in ("dark", "light", "dark"):           # Thema mehrfach wechseln: keine doppelten Elemente
            app.apply_theme(name)
            app.update()
        assert app.title_label.cget("text") == "Übersicht"
        app.show("activity")
        assert app.title_label.cget("text") == "Verlauf"  # Seitentitel = Name in der Navigation
    finally:
        app.destroy()


@needs_display
def test_trade_list_elides_long_names_but_keeps_amount():
    from traid.ui.components import TradeList
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"Tk nicht nutzbar: {exc}")
    try:
        from traid.ui.theme import apply_theme
        pal = apply_theme(root, "light")
        root.geometry("260x120")
        lst = TradeList(root, pal, "leer", height=100)
        lst.pack(fill="both", expand=True)
        full = "Verkauf iShares Core MSCI Emerging Markets IMI"
        lst.set_rows([("24.06.24", full, "3.476,98 €", "neg", "Details")])
        for _ in range(4):
            root.update()
        labels = [w for w in lst._rows[0].winfo_children() if isinstance(w, tk.Label)]
        name = next(w for w in labels if getattr(w, "full_text", None) == full)
        amount = next(w for w in labels if w.cget("text") == "3.476,98 €")
        assert name.cget("text").endswith("…") and full.startswith(name.cget("text")[:-1].rstrip())
        assert amount.winfo_x() + amount.winfo_width() <= lst.winfo_width()    # Betrag bleibt ganz sichtbar
        root.geometry("900x120")                          # breiter: wieder der volle Name
        for _ in range(4):
            root.update()
        assert name.cget("text") == full
    finally:
        root.destroy()
