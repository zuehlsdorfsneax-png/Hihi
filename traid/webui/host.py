"""Start mit der neuen Oberfläche: Kontenauswahl und Konto im eigenen Fenster, Programm im Hintergrund.

Ablauf: Webserver starten → Fenster öffnen (window.py) → auf die Kontenauswahl warten → Konto wie bisher öffnen
(TraidApp, aber unsichtbar) → bis Abmelden/Beenden. Klappt das Fenster nicht, startet TRAID die klassische Ansicht."""
from __future__ import annotations

import gc
import json
import logging
import queue

from .bridge import Bridge
from .server import UiServer
from .window import open_window

log = logging.getLogger("traid.webui")


def _prefs() -> dict:
    from ..config import base_home
    try:
        data = json.loads((base_home() / "oberflaeche.json").read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_prefs(**changes) -> None:
    from ..config import base_home
    data = {**_prefs(), **changes}
    path = base_home() / "oberflaeche.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def preference() -> str:
    """„neu“ (Standard) oder „klassisch“ – gespeichert für alle Konten dieses PCs."""
    value = _prefs().get("start", "neu")
    return value if value in ("neu", "klassisch") else "neu"


def set_preference(value: str) -> None:
    if value not in ("neu", "klassisch"):
        raise ValueError(value)
    _save_prefs(start=value)


def colors() -> str:
    """Farben der neuen Oberfläche: „system“ (wie Windows, Standard), „light“ oder „dark“ – für alle Konten."""
    value = _prefs().get("farben", "system")
    return value if value in ("system", "light", "dark") else "system"


def set_colors(value: str) -> None:
    if value not in ("system", "light", "dark"):
        raise ValueError(value)
    _save_prefs(farben=value)


def _wait_for_account(bridge: Bridge, window) -> str | None:
    while True:
        try:
            account_id = bridge.open_requests.get(timeout=0.3)
        except queue.Empty:
            account_id = None
        if bridge.quit_requested:
            return None
        if account_id:
            return account_id
        if window is not None and not window.alive():
            return None


def run(account_id: str | None = None, server: UiServer | None = None, bridge: Bridge | None = None) -> bool:
    """True = lief mit der neuen Oberfläche (und ist jetzt beendet); False = Fenster ging nicht auf."""
    from .. import accounts as acc
    from ..config import set_active_account
    from ..logsetup import setup_logging
    from ..ui.app import TraidApp
    bridge = bridge or Bridge()
    own_server = server is None
    server = server or UiServer(bridge)
    if own_server:
        server.start()
    bridge.url = server.url()
    window = open_window(bridge.url, bridge)
    if window is None:
        if own_server:
            server.stop()
        return False
    bridge.window = window
    try:
        while True:
            if account_id is None:
                account_id = _wait_for_account(bridge, bridge.window)
                if not account_id:
                    break
            lock = acc.AccountLock(account_id)
            if not lock.acquire():
                bridge.notice = "Dieses Konto ist schon in einem anderen TRAID-Fenster geöffnet."
                account_id = None
                continue
            try:
                set_active_account(account_id)
                setup_logging()
                app = TraidApp(account=acc.get_account(account_id), web=bridge)
                bridge.attach(app)
                app.mainloop()
                logout = getattr(app, "logout_requested", False)
                bridge.detach()
                del app
                gc.collect()                 # Tk im Hauptthread aufräumen (nie aus einem Engine-Thread)
            except Exception as exc:
                log.exception("Konto konnte nicht geöffnet werden")
                bridge.detach()
                bridge.notice = f"Konto konnte nicht geöffnet werden: {exc}"
                logout = True
            finally:
                lock.release()
            if not logout or not bridge.window.alive():
                break
            account_id = None
            set_active_account(None)
            setup_logging()
    finally:
        if own_server:
            server.stop()
        bridge.window.close()
    return not bridge.classic_requested              # „Klassische Ansicht“ aus der Kontenauswahl
