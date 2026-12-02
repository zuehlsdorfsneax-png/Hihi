"""Symbol im Infobereich (neben der Uhr): TRAID läuft weiter, wenn das Fenster geschlossen wird.

Menü: Öffnen · Pause/Fortsetzen · NOT-AUS · Beenden. Das Menü läuft in einem eigenen Thread
(pystray); Befehle gehen über eine Queue an die Oberfläche, die sie im Tk-Thread ausführt.
Fehlt pystray (oder gibt es keinen Infobereich), arbeitet TRAID wie bisher ohne Symbol.
"""
from __future__ import annotations

import logging
import queue

log = logging.getLogger("traid.tray")


def _icon_image(color: str = "#257de0"):
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((2, 2, 62, 62), radius=14, fill=color)
    d.rectangle((16, 16, 48, 24), fill="white")          # stilisiertes "T"
    d.rectangle((28, 16, 36, 50), fill="white")
    return img


class Tray:
    def __init__(self, commands: "queue.Queue[str]"):
        self.commands = commands
        self.icon = None

    @staticmethod
    def available() -> bool:
        try:
            import pystray  # noqa: F401
            return True
        except Exception:     # z. B. Linux ohne Anzeige
            return False

    def start(self) -> bool:
        try:
            import pystray
        except Exception as exc:
            log.info("Infobereich nicht verfügbar: %s", exc)
            return False

        def cmd(name):
            return lambda icon, item: self.commands.put(name)

        menu = pystray.Menu(
            pystray.MenuItem("TRAID öffnen", cmd("show"), default=True),
            pystray.MenuItem("Pause / Fortsetzen", cmd("toggle_pause")),
            pystray.MenuItem("NOT-AUS …", cmd("kill")),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Beenden", cmd("quit")))
        try:
            self.icon = pystray.Icon("TRAID", _icon_image(), "TRAID", menu)
            self.icon.run_detached()
        except Exception as exc:
            log.warning("Symbol im Infobereich konnte nicht erstellt werden: %s", exc)
            self.icon = None
            return False
        return True

    def set_status(self, text: str) -> None:
        if self.icon is not None:
            try:
                self.icon.title = text[:120]
            except Exception:
                pass

    def notify(self, title: str, text: str) -> None:
        if self.icon is not None:
            try:
                self.icon.notify(text[:250], title[:60])
            except Exception:
                pass

    def stop(self) -> None:
        if self.icon is not None:
            try:
                self.icon.stop()
            except Exception:
                pass
            self.icon = None
