"""API-Schlüssel: Umgebungsvariablen oder Windows-Anmeldeinformationsverwaltung (keyring).

Schlüssel werden NIE in settings.json oder in der Datenbank gespeichert.

Konten (ab Version 2.3): Im Schlüsselbund steht jeder Schlüssel unter „<Konto>:<Name>“, damit ein Konto nie die
Schlüssel eines anderen benutzt. Nur das aus Version 2.2 übernommene Depot („Mein Depot“) liest zusätzlich die alten
Namen ohne Konto. Umgebungsvariablen gelten für alle Konten.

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


def _scoped(name: str) -> str:
    """Name im Schlüsselbund: mit Konto „konto-2:KRAKEN_KEY“, ohne Konto wie bisher."""
    from .config import active_account
    account = active_account()
    return f"{account}:{name}" if account else name


def _legacy_allowed() -> bool:
    """Darf das aktive Konto die alten Schlüsselnamen (ohne Konto) lesen? Nur das übernommene Depot."""
    from .config import active_account
    account = active_account()
    if not account:
        return False
    try:
        from .accounts import get_account
        acct = get_account(account)
        return bool(acct and acct.legacy_secrets)
    except Exception:
        return False


def _keyring_get(key: str) -> str | None:
    if not HAVE_KEYRING:
        return None
    try:
        return keyring.get_password(SERVICE, key)
    except Exception:
        return None


def get_secret(name: str) -> str | None:
    """Reihenfolge: Sitzung (nur im Speicher) -> Umgebungsvariable -> keyring (Konto, beim übernommenen Depot auch
    der alte Name)."""
    key = _scoped(name)
    if key in _session:
        return _session[key]
    value = os.environ.get(_env_name(name))
    if value:
        return value
    value = _keyring_get(key)
    if value is None and key != name and _legacy_allowed():
        value = _keyring_get(name)
    return value


def set_secret(name: str, value: str, persist: bool = True) -> str:
    """Speichert einen Schlüssel (für das aktive Konto). Ergebnis beschreibt den Speicherort."""
    value = value.strip()
    key = _scoped(name)
    if persist and HAVE_KEYRING:
        try:
            keyring.set_password(SERVICE, key, value)
            _session.pop(key, None)
            return "Windows-Anmeldeinformationsverwaltung / System-Schlüsselbund"
        except Exception:
            pass
    _session[key] = value
    return "nur für diese Sitzung (nicht gespeichert – 'pip install keyring' für dauerhafte Speicherung)"


def delete_secret(name: str) -> None:
    key = _scoped(name)
    _session.pop(key, None)
    if HAVE_KEYRING:
        for k in {key, name} if (key != name and _legacy_allowed()) else {key}:
            try:
                keyring.delete_password(SERVICE, k)
            except Exception:
                pass


def alpaca_keys(live: bool) -> tuple[str | None, str | None]:
    prefix = "ALPACA_LIVE" if live else "ALPACA_PAPER"
    return get_secret(f"{prefix}_KEY_ID"), get_secret(f"{prefix}_SECRET")


def mask(value: str | None) -> str:
    if not value:
        return "nicht gesetzt"
    return value[:4] + "…" + value[-2:] if len(value) > 8 else "gesetzt"
