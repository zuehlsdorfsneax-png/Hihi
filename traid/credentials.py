"""API-Schlüssel: Umgebungsvariablen oder Windows-Anmeldeinformationsverwaltung (keyring).

Schlüssel werden NIE in settings.json oder in der Datenbank gespeichert.

Umgebungsvariablen
------------------
* ``ALPACA_PAPER_KEY_ID`` / ``ALPACA_PAPER_SECRET``   – Paper-Konto
* ``ALPACA_LIVE_KEY_ID``  / ``ALPACA_LIVE_SECRET``    – Echtgeld-Konto
"""
from __future__ import annotations

import os

SERVICE = "TRAID"

try:  # optional
    import keyring  # type: ignore
    HAVE_KEYRING = True
except Exception:  # pragma: no cover
    keyring = None
    HAVE_KEYRING = False

_session: dict[str, str] = {}


def _env_name(name: str) -> str:
    return name.upper()


def get_secret(name: str) -> str | None:
    """Reihenfolge: Sitzung (nur im Speicher) -> Umgebungsvariable -> keyring."""
    if name in _session:
        return _session[name]
    value = os.environ.get(_env_name(name))
    if value:
        return value
    if HAVE_KEYRING:
        try:
            return keyring.get_password(SERVICE, name)
        except Exception:
            return None
    return None


def set_secret(name: str, value: str, persist: bool = True) -> str:
    """Speichert einen Schlüssel. Ergebnis beschreibt den Speicherort."""
    value = value.strip()
    if persist and HAVE_KEYRING:
        try:
            keyring.set_password(SERVICE, name, value)
            _session.pop(name, None)
            return "Windows-Anmeldeinformationsverwaltung / System-Schlüsselbund"
        except Exception:
            pass
    _session[name] = value
    return "nur für diese Sitzung (nicht gespeichert – 'pip install keyring' für dauerhafte Speicherung)"


def delete_secret(name: str) -> None:
    _session.pop(name, None)
    if HAVE_KEYRING:
        try:
            keyring.delete_password(SERVICE, name)
        except Exception:
            pass


def alpaca_keys(live: bool) -> tuple[str | None, str | None]:
    prefix = "ALPACA_LIVE" if live else "ALPACA_PAPER"
    return get_secret(f"{prefix}_KEY_ID"), get_secret(f"{prefix}_SECRET")


def mask(value: str | None) -> str:
    if not value:
        return "nicht gesetzt"
    return value[:4] + "…" + value[-2:] if len(value) > 8 else "gesetzt"
