"""PIN-Schutz für alles, was echtes Geld betrifft.

Gespeichert wird nur ein gesalzener PBKDF2-Hash in ``<Datenordner>/pin.json`` –
nie die PIN selbst. Nach 5 Fehlversuchen ist die Eingabe 5 Minuten gesperrt
(auch über einen Neustart hinweg).

Geschützt sind: Echtgeld-Start, Broker verbinden / Broker-Einstellungen
speichern, Risikosperre und Not-Aus aufheben bei Broker-Konten.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import time
from pathlib import Path

ITERATIONS = 200_000
MAX_TRIES = 5
LOCK_SECONDS = 300
MIN_LEN = 4


class PinError(ValueError):
    pass


def _path(home: Path | None = None) -> Path:
    if home is None:
        from .config import app_home
        home = app_home()
    return Path(home) / "pin.json"


def _load(home: Path | None = None) -> dict:
    try:
        return json.loads(_path(home).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save(data: dict, home: Path | None = None) -> None:
    path = _path(home)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    os.replace(tmp, path)


def _hash(pin: str, salt: bytes, iterations: int) -> str:
    return hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"), salt, iterations).hex()


def check_format(pin: str) -> None:
    if len(pin) < MIN_LEN or not pin.isdigit():
        raise PinError(f"Die PIN muss aus mindestens {MIN_LEN} Ziffern bestehen.")
    if len(set(pin)) == 1 or pin in "0123456789" or pin in "9876543210":
        raise PinError("Bitte keine leicht zu erratende PIN (z. B. 1111 oder 1234).")


def has_pin(home: Path | None = None) -> bool:
    return bool(_load(home).get("hash"))


def locked_for(home: Path | None = None) -> int:
    """Restliche Sperrzeit in Sekunden (0 = nicht gesperrt)."""
    until = float(_load(home).get("locked_until", 0))
    return max(0, int(until - time.time() + 0.999))


def verify(pin: str, home: Path | None = None) -> bool:
    """Prüft die PIN. Ohne gesetzte PIN ist alles erlaubt."""
    data = _load(home)
    if not data.get("hash"):
        return True
    if locked_for(home):
        raise PinError(f"Zu viele Fehlversuche – bitte {locked_for(home)} Sekunden warten.")
    salt = bytes.fromhex(data["salt"])
    ok = hmac.compare_digest(_hash(pin or "", salt, int(data.get("iterations", ITERATIONS))), data["hash"])
    if ok:
        data["tries"] = 0
    else:
        data["tries"] = int(data.get("tries", 0)) + 1
        if data["tries"] >= MAX_TRIES:
            data["tries"] = 0
            data["locked_until"] = time.time() + LOCK_SECONDS
    _save(data, home)
    return ok


def set_pin(new_pin: str, old_pin: str | None = None, home: Path | None = None) -> None:
    if has_pin(home) and not verify(old_pin or "", home):
        raise PinError("Die bisherige PIN stimmt nicht.")
    check_format(new_pin)
    salt = secrets.token_bytes(16)
    _save({"salt": salt.hex(), "iterations": ITERATIONS, "hash": _hash(new_pin, salt, ITERATIONS), "tries": 0},
          home)


def clear_pin(old_pin: str, home: Path | None = None) -> None:
    if has_pin(home) and not verify(old_pin, home):
        raise PinError("Die PIN stimmt nicht.")
    try:
        _path(home).unlink()
    except FileNotFoundError:
        pass
