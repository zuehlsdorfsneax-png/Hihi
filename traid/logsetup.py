"""Protokollierung: rotierende Logdatei im Datenordner (begrenzte Größe)."""
from __future__ import annotations

import logging
import logging.handlers

from .config import app_home

_configured = False


def setup_logging(level: int = logging.INFO) -> None:
    global _configured
    if _configured:
        return
    _configured = True
    path = app_home() / "logs" / "traid.log"
    handler = logging.handlers.RotatingFileHandler(path, maxBytes=2_000_000, backupCount=5, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s"))
    root = logging.getLogger("traid")
    root.setLevel(level)
    root.addHandler(handler)
    root.propagate = False
