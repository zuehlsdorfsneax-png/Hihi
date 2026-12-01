"""Startet die Oberfläche einmal unsichtbar (nur wenn Tk und ein Bildschirm vorhanden sind)."""
import os

import pytest

tk = pytest.importorskip("tkinter")


@pytest.mark.skipif(not os.environ.get("DISPLAY") and os.name != "nt", reason="kein Bildschirm")
def test_all_views_render(tmp_home):
    from traid.config import AppConfig, save_config
    from traid.controller import Controller
    from traid.storage import Store
    from traid.ui.app import TraidApp
    cfg = AppConfig()
    cfg.ui_expert = True
    save_config(cfg)
    try:
        app = TraidApp(Controller(store=Store()))
    except tk.TclError as exc:
        pytest.skip(f"Tk nicht nutzbar: {exc}")
    try:
        app.withdraw()
        for key in app.views:
            app.show(key)
            app.update()
        app.toggle_expert()
        app.update()
        assert "overview" in app.nav_buttons and "trade" not in app.nav_buttons
    finally:
        app.destroy()
