"""Verhindert den Windows-Ruhezustand, solange TRAID handelt.

Krypto handelt rund um die Uhr: Schläft der PC, verpasst TRAID Signale und Ausstiege. Solange ein Lauf aktiv
ist, meldet TRAID Windows bei jeder Abfrage „System wird gebraucht“ (SetThreadExecutionState). Der Bildschirm
darf trotzdem ausgehen. Zugeklappter Laptop oder leerer Akku haben Vorrang – dafür ist ein Server gedacht
(docs/SERVER.md). Auf anderen Systemen tut die Funktion nichts.
"""
from __future__ import annotations

import sys

ES_SYSTEM_REQUIRED = 0x00000001


def keep_awake() -> bool:
    """Setzt den Leerlauf-Zeitgeber für den Ruhezustand zurück. True = Windows hat die Anfrage angenommen."""
    if not sys.platform.startswith("win"):
        return False
    try:
        import ctypes
        return bool(ctypes.windll.kernel32.SetThreadExecutionState(ES_SYSTEM_REQUIRED))  # type: ignore[attr-defined]
    except Exception:
        return False
