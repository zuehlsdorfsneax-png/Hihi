"""Protokollierung: rotierende Logdatei im Datenordner (begrenzte Größe).

Mit Konten schreibt jedes Konto in ``<Konto>/logs/traid.log`` – mehrere gleichzeitig offene Fenster teilen sich nie
eine Datei (das Umbenennen beim Rotieren scheitert unter Windows sonst an der Sperre des anderen Programmlaufs).
Die Kontenauswahl selbst schreibt in den gemeinsamen Ordner.
"""
from __future__ import annotations

import logging
import logging.handlers
from pathlib import Path

from .config import app_home

_handler: list[logging.Handler | None] = [None]
_path: list[Path | None] = [None]


def setup_logging(level: int = logging.INFO) -> None:
    """Richtet die Logdatei für den aktuellen Datenordner ein – erneuter Aufruf nach einem Kontowechsel schreibt ab
    dann in die Datei des neuen Kontos."""
    path = app_home() / "logs" / "traid.log"
    if _path[0] == path:
        return
    root = logging.getLogger("traid")
    if _handler[0] is not None:
        root.removeHandler(_handler[0])
        _handler[0].close()
    handler = logging.handlers.RotatingFileHandler(path, maxBytes=2_000_000, backupCount=5, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s"))
    root.setLevel(level)
    root.addHandler(handler)
    root.propagate = False
    _handler[0], _path[0] = handler, path
