"""Diagnosepaket: alles, was man zum Nachvollziehen eines Problems braucht – ohne Schlüssel und Passwörter."""
from __future__ import annotations

import json
import platform
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from . import __version__
from .config import AppConfig, app_home
from .storage import Store


def _versions() -> dict:
    out = {"traid": __version__, "python": sys.version.split()[0], "platform": platform.platform(),
           "frozen": bool(getattr(sys, "frozen", False))}
    for mod in ("numpy", "pandas", "matplotlib", "sklearn", "ib_async", "keyring"):
        try:
            out[mod] = __import__(mod).__version__
        except Exception:
            out[mod] = None
    return out


#: Felder, die wie Passwörter wirken (ntfy-Thema: mitlesen und – im Server-Betrieb – Befehle schicken;
#: Zugangscode der Handy-Seite) oder persönliche Daten sind. Im Paket zum Weitergeben nie im Klartext.
SECRET_FIELDS = (("notify", "ntfy_topic"), ("notify", "telegram_chat_id"), ("notify", "email_user"),
                 ("notify", "email_to"), ("web", "token"))
MASK = "***entfernt***"


def redacted_config(cfg: AppConfig) -> tuple[dict, list[str]]:
    """Einstellungen ohne Zugangsdaten und die entfernten Werte (um sie auch in Protokollen zu ersetzen)."""
    data = cfg.to_dict()
    removed = []
    for section, key in SECRET_FIELDS:
        value = (data.get(section) or {}).get(key)
        if value:
            removed.append(str(value))
            data[section][key] = MASK
    return data, [v for v in removed if len(v) >= 4]


def _scrub(text: str, secrets: list[str]) -> str:
    for value in sorted(secrets, key=len, reverse=True):
        text = text.replace(value, MASK)
    return text


def create_bundle(store: Store, cfg: AppConfig, out_dir: Path | None = None) -> Path:
    home = app_home()
    out_dir = Path(out_dir or home)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"TRAID-Diagnose-{datetime.now():%Y%m%d-%H%M%S}.zip"
    runs = store.list_runs(20)
    summary = {
        "created": datetime.now(timezone.utc).isoformat(),
        "versions": _versions(),
        "db": store.stats(),
        "integrity_ok": store.integrity_ok(),
        "runs": runs,
        "recent_events": store.events(limit=500),
        "recent_orders": [
            {"id": o.id, "symbol": o.symbol, "side": o.side.value, "qty": str(o.qty), "status": o.status.value,
             "reason": o.reason, "created": o.created_at.isoformat(), "ref_price": str(o.ref_price or "")}
            for r in runs[:3] for o in store.orders(r["id"], limit=200)],
    }
    settings, secrets = redacted_config(cfg)

    def add_file(src: Path, name: str) -> None:
        try:
            text = src.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return
        z.writestr(name, _scrub(text, secrets))

    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("zusammenfassung.json",
                   _scrub(json.dumps(summary, indent=2, ensure_ascii=False, default=str), secrets))
        z.writestr("einstellungen.json", json.dumps(settings, indent=2, ensure_ascii=False))  # ohne Zugangsdaten
        for log in sorted((home / "logs").glob("traid.log*")):
            add_file(log, f"logs/{log.name}")
        reports = sorted((home / "reports").glob("*/*"), key=lambda p: p.stat().st_mtime)[-60:]
        for rep in reports:
            if rep.suffix.lower() in (".png", ".jpg", ".zip"):
                z.write(rep, f"berichte/{rep.parent.name}/{rep.name}")
            else:
                add_file(rep, f"berichte/{rep.parent.name}/{rep.name}")
        z.writestr("LIESMICH.txt", "TRAID-Diagnosepaket. Enthält Protokolle, Berichte und Einstellungen, aber keine "
                                    "API-Schlüssel, Passwörter, ntfy-Themen oder Zugangscodes. Zum Weitergeben bei "
                                    "Problemen.\n")
    return path
