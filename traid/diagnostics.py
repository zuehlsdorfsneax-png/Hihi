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
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("zusammenfassung.json", json.dumps(summary, indent=2, ensure_ascii=False, default=str))
        z.writestr("einstellungen.json", json.dumps(cfg.to_dict(), indent=2, ensure_ascii=False))  # ohne Schlüssel
        for log in sorted((home / "logs").glob("traid.log*")):
            z.write(log, f"logs/{log.name}")
        reports = sorted((home / "reports").glob("*/*"), key=lambda p: p.stat().st_mtime)[-60:]
        for rep in reports:
            z.write(rep, f"berichte/{rep.parent.name}/{rep.name}")
        z.writestr("LIESMICH.txt", "TRAID-Diagnosepaket. Enthält Protokolle, Berichte und Einstellungen, aber keine "
                                    "API-Schlüssel oder Passwörter. Zum Weitergeben bei Problemen.\n")
    return path
