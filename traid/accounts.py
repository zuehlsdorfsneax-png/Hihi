"""Konten – wie Depots bei einer Bank.

Jedes Konto ist ein eigener Ordner ``<Datenordner>/konten/<kennung>/`` mit eigenen Einstellungen, eigenem
Kassenbuch (Datenbank), eigenen Berichten, Sicherungen, Protokollen und eigener PIN. Gemeinsam genutzt werden nur der
Kurs-Zwischenspeicher und die Update-Prüfung. Ein Konto ist entweder eine **Simulation** (virtuelles Geld, echte
Kurse), ein **Demokonto beim Broker** oder **Echtgeld**.

Ein Konto kann nur in einem Fenster gleichzeitig offen sein (Sperrdatei). Verschiedene Konten laufen gleichzeitig
in eigenen Fenstern – jedes in einem eigenen Programmlauf, damit sich Autopiloten nicht gegenseitig stören.

Beim ersten Start mit Version 2.3 wird das bisherige Depot (Einstellungen, Datenbank, Berichte, PIN) automatisch
zum Konto „Mein Depot“. Dabei geht nichts verloren; seine API-Schlüssel gelten weiter.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass, fields
from datetime import datetime, timezone
from pathlib import Path

from .config import ACCOUNTS_DIR, base_home

META = "konto.json"
KIND_LABEL = {"paper": "Simulation", "broker_paper": "Demokonto beim Broker", "live": "Echtgeld",
              "backtest": "Simulation"}
#: Was beim Umzug des bisherigen Depots (bis Version 2.2) in das erste Konto wandert
LEGACY_ITEMS = ("settings.json", "data", "backups", "reports", "pin.json", "STOP", "selftest.json")


class AccountError(ValueError):
    pass


@dataclass
class Account:
    id: str
    name: str
    created: str                       # Zeitpunkt der Kontoeröffnung (ISO, UTC)
    mode: str = "paper"                # paper | broker_paper | live – aus den Einstellungen des Kontos
    starting_cash: float = 0.0         # Startkapital (Simulation) bzw. Budget-Deckel (Broker)
    currency: str = "EUR"
    risk: str = ""                     # Name der Risikostufe, nur zur Anzeige
    last_value: float | None = None    # letzter bekannter Depotwert (für die Kontenauswahl)
    last_pnl: float | None = None      # Gewinn/Verlust seit Kontoeröffnung zum selben Zeitpunkt
    last_seen: str | None = None       # wann das Konto zuletzt geöffnet war
    legacy_secrets: bool = False       # übernommenes Depot: API-Schlüssel unter den alten Namen weiter gültig
    run_id: str | None = None          # der dauerhafte Lauf dieses Kontos (Kassenbuch), siehe A3
    needs_setup: bool = False          # neu angelegt: Assistent fragt beim ersten Öffnen noch Risiko & Co. ab

    @property
    def folder(self) -> Path:
        return accounts_dir() / self.id

    @property
    def kind_label(self) -> str:
        return KIND_LABEL.get(self.mode, "Simulation")

    @property
    def is_live(self) -> bool:
        return self.mode == "live"

    @property
    def created_date(self) -> str:
        try:
            return datetime.fromisoformat(self.created).astimezone().strftime("%d.%m.%Y")
        except ValueError:
            return self.created[:10]

    def has_pin(self) -> bool:
        from . import pin
        return pin.has_pin(self.folder)


# --------------------------------------------------------------------- Ordner und Liste
def accounts_dir() -> Path:
    path = base_home() / ACCOUNTS_DIR
    path.mkdir(parents=True, exist_ok=True)
    return path


def _read(folder: Path) -> Account | None:
    try:
        data = json.loads((folder / META).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    known = {f.name for f in fields(Account)}
    data = {k: v for k, v in data.items() if k in known}
    data["id"] = folder.name
    try:
        return Account(**data)
    except TypeError:
        return None


def save_meta(account: Account) -> None:
    account.folder.mkdir(parents=True, exist_ok=True)
    path = account.folder / META
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(asdict(account), indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def list_accounts() -> list[Account]:
    """Alle Konten – zuletzt geöffnete zuerst."""
    out = []
    for folder in accounts_dir().iterdir():
        if folder.is_dir() and (folder / META).exists():
            acct = _read(folder)
            if acct is not None:
                out.append(acct)
    def order(a: Account):
        number = int(a.id.rsplit("-", 1)[1]) if re.fullmatch(r"konto-\d+", a.id) else 0
        return (a.last_seen or a.created, a.created, number)    # Gleichstand: neueres Konto zuerst
    return sorted(out, key=order, reverse=True)


def get_account(account_id: str) -> Account | None:
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,40}", account_id or ""):
        return None
    folder = accounts_dir() / account_id
    return _read(folder) if (folder / META).exists() else None


def _next_id() -> str:
    numbers = [int(m.group(1)) for f in accounts_dir().iterdir() if (m := re.fullmatch(r"konto-(\d+)", f.name))]
    return f"konto-{max(numbers, default=0) + 1}"


def _check_name(name: str, ignore_id: str | None = None) -> str:
    name = " ".join((name or "").split())
    if not name:
        raise AccountError("Bitte einen Namen eingeben.")
    if len(name) > 40:
        raise AccountError("Der Name ist zu lang (höchstens 40 Zeichen).")
    for other in list_accounts():
        if other.id != ignore_id and other.name.casefold() == name.casefold():
            raise AccountError(f"Es gibt schon ein Konto „{name}“.")
    return name


def now_iso() -> str:
    # auf die Mikrosekunde: zwei Konten, die in derselben Sekunde benutzt werden, bleiben eindeutig sortiert
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def create_account(name: str, mode: str = "paper", starting_cash: float = 0.0, theme: str | None = None,
                   preset: str | None = None) -> Account:
    """Neues Konto mit eigenen Einstellungen: Art (Simulation/Demokonto/Echtgeld) und Startkapital stehen sofort
    fest, Risikostufe & Co. fragt der Assistent beim ersten Öffnen ab."""
    if mode not in ("paper", "broker_paper", "live"):
        raise AccountError(f"Unbekannte Konto-Art: {mode}")
    name = _check_name(name)
    if mode == "paper" and not (0 < float(starting_cash) <= 100_000_000):
        raise AccountError("Bitte ein Startkapital größer als 0 eingeben.")
    account = Account(id=_next_id(), name=name, created=now_iso(), mode=mode,
                      starting_cash=float(starting_cash) if mode == "paper" else 0.0, needs_setup=True)
    for sub in ("data", "logs", "backups"):
        (account.folder / sub).mkdir(parents=True, exist_ok=True)
    from .config import AppConfig, save_config
    cfg = AppConfig()
    cfg.mode = mode
    if mode == "paper":
        cfg.broker = "simulator"
        cfg.starting_cash = float(starting_cash)
    if theme:
        cfg.theme = theme
    if preset:                                 # Vergleichskonto: Risikostufe gleich fest, kein Assistent nötig
        from .config import RISK_PRESETS
        from .timetravel import apply_preset
        cfg = apply_preset(cfg, preset)
        account.needs_setup = False
        account.risk = RISK_PRESETS[preset]["name"]
    save_config(cfg, account.folder / "settings.json")
    save_meta(account)
    return account


def rename_account(account_id: str, name: str) -> Account:
    account = _require(account_id)
    account.name = _check_name(name, ignore_id=account_id)
    save_meta(account)
    return account


def _require(account_id: str) -> Account:
    account = get_account(account_id)
    if account is None:
        raise AccountError(f"Konto {account_id} nicht gefunden.")
    return account


def delete_account(account_id: str) -> Path:
    """Verschiebt das Konto in den Papierkorb-Ordner (nichts wird endgültig gelöscht). Rückgabe: neuer Ort."""
    account = _require(account_id)
    if is_open(account_id):
        raise AccountError("Das Konto ist gerade in einem Fenster geöffnet – bitte erst dort abmelden.")
    trash = base_home() / "papierkorb"
    trash.mkdir(parents=True, exist_ok=True)
    target = trash / f"{account.id}-{datetime.now():%Y%m%d-%H%M%S}"
    shutil.move(str(account.folder), str(target))
    return target


def reset_account(account_id: str) -> Path | None:
    """Neu beginnen: Kassenbuch und Berichte wandern in eine Sicherung, Einstellungen und PIN bleiben."""
    account = _require(account_id)
    if is_open(account_id):
        raise AccountError("Das Konto ist gerade in einem Fenster geöffnet – bitte erst dort abmelden.")
    if account.is_live:
        raise AccountError("Ein Echtgeld-Konto lässt sich nicht zurücksetzen – der Bestand liegt beim Broker.")
    folder = account.folder
    archive = folder / "backups" / f"vor-zuruecksetzen-{datetime.now():%Y%m%d-%H%M%S}"
    moved = False
    for item in ("data", "reports"):
        if (folder / item).exists():
            archive.mkdir(parents=True, exist_ok=True)
            shutil.move(str(folder / item), str(archive / item))
            moved = True
    (folder / "data").mkdir(parents=True, exist_ok=True)
    account.run_id = None
    account.last_value = account.last_pnl = None
    account.created = now_iso()
    save_meta(account)
    return archive if moved else None


def update_snapshot(account_id: str, value=None, pnl=None, seen: bool = True, **extra) -> None:
    """Letzten Stand für die Kontenauswahl merken (ohne die Datenbank eines offenen Kontos anzufassen)."""
    account = get_account(account_id)
    if account is None:
        return
    if value is not None:
        account.last_value = round(float(value), 2)
    if pnl is not None:
        account.last_pnl = round(float(pnl), 2)
    if seen:
        account.last_seen = now_iso()
    for key, val in extra.items():
        if hasattr(account, key):
            setattr(account, key, val)
    save_meta(account)


def sync_from_config(account_id: str, cfg) -> None:
    """Art, Startkapital, Währung und Risikostufe aus den Einstellungen des Kontos übernehmen."""
    account = get_account(account_id)
    if account is None:
        return
    account.mode = cfg.mode if cfg.mode in KIND_LABEL else "paper"
    if cfg.mode == "paper":
        account.starting_cash = float(cfg.starting_cash)
    else:
        account.starting_cash = float(cfg.trading.capital_limit or 0)
    account.currency = cfg.currency
    try:
        from .config import RISK_PRESETS, matching_preset
        ap = cfg.autopilot
        key = matching_preset(ap)
        account.risk = RISK_PRESETS[key]["name"] if key else ("eigene Auswahl" if ap.enabled else "")
    except Exception:
        pass
    save_meta(account)


# --------------------------------------------------------------------- Umzug des bisherigen Depots
def migrate_legacy() -> Account | None:
    """Bis Version 2.2 lag das Depot direkt im Datenordner. Ist noch kein Konto da, wird daraus „Mein Depot“."""
    base = base_home()
    if any(f.is_dir() and (f / META).exists() for f in accounts_dir().iterdir()):
        return None
    present = [item for item in LEGACY_ITEMS if (base / item).exists()]
    has_db = (base / "data" / "traid.db").exists()
    if not ((base / "settings.json").exists() or has_db):
        return None
    account = Account(id="konto-1", name="Mein Depot", created=now_iso(), legacy_secrets=True)
    account.folder.mkdir(parents=True, exist_ok=True)
    for item in present:
        target = account.folder / item
        if target.exists():
            if target.is_dir() and not any(target.iterdir()):
                target.rmdir()
            else:
                continue
        shutil.move(str(base / item), str(target))
    for sub in ("data", "logs", "backups"):
        (account.folder / sub).mkdir(parents=True, exist_ok=True)
    # Eröffnungsdatum = ältester Lauf im Kassenbuch (sonst heute)
    try:
        from .storage import Store
        store = Store(account.folder / "data" / "traid.db")
        runs = store.list_runs(10_000)
        if runs:
            account.created = min(r["created_at"] for r in runs)
        store.close()
    except Exception:
        pass
    try:
        from .config import load_config
        cfg = load_config(account.folder / "settings.json")
        save_meta(account)
        sync_from_config(account.id, cfg)
        return get_account(account.id)
    except Exception:
        save_meta(account)
        return account


# --------------------------------------------------------------------- Sperre: ein Konto nur in einem Fenster
class AccountLock:
    """Hält eine Sperre auf ``<Konto>/.lock``, solange das Fenster offen ist. Stürzt das Programm ab, gibt das
    Betriebssystem die Sperre selbst frei – es bleibt keine „hängende“ Sperre zurück."""

    def __init__(self, account_id: str):
        self.path = accounts_dir() / account_id / ".lock"
        self._fh = None

    def acquire(self) -> bool:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fh = open(self.path, "a+")
        try:
            fh.seek(0)
            if sys.platform.startswith("win"):
                import msvcrt
                msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            fh.close()
            return False
        fh.seek(0)
        fh.truncate()
        fh.write(str(os.getpid()))
        fh.flush()
        self._fh = fh
        return True

    def release(self) -> None:
        if self._fh is None:
            return
        try:
            self._fh.seek(0)
            if sys.platform.startswith("win"):
                import msvcrt
                msvcrt.locking(self._fh.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(self._fh.fileno(), fcntl.LOCK_UN)
        except OSError:
            pass
        finally:
            self._fh.close()
            self._fh = None

    @property
    def held(self) -> bool:
        return self._fh is not None


def is_open(account_id: str) -> bool:
    """True, wenn das Konto gerade in einem (anderen) Fenster geöffnet ist."""
    lock = AccountLock(account_id)
    if lock.acquire():
        lock.release()
        return False
    return True


# --------------------------------------------------------------------- weitere Fenster
def window_command(account_id: str | None = None) -> list[str]:
    """Befehl für ein weiteres TRAID-Fenster (eigener Programmlauf) – mit Konto oder mit der Kontenauswahl."""
    if getattr(sys, "frozen", False):              # TRAID.exe (PyInstaller)
        cmd = [sys.executable]
    else:
        cmd = [sys.executable, "-m", "traid"]
    if account_id:
        cmd += ["--konto", account_id]
    return cmd


def launch_window(account_id: str | None = None) -> subprocess.Popen:
    env = dict(os.environ)
    env.pop("TRAID_ACCOUNT", None)                  # das neue Fenster wählt sein Konto selbst
    if not getattr(sys, "frozen", False):
        root = str(Path(__file__).resolve().parent.parent)
        env["PYTHONPATH"] = root + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    kwargs = {}
    if sys.platform.startswith("win"):
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    return subprocess.Popen(window_command(account_id), env=env, close_fds=True, **kwargs)


# ---------------------------------------------------------------------------------------------- Umzug (Server)
#: Was ein Konto zum Weiterlaufen braucht – keine Protokolle, Sicherungen, Berichte; nie Schlüssel (die liegen im
#: Windows-Tresor bzw. auf dem Server in /etc/traid.env)
EXPORT_FILES = (META, "settings.json", "pin.json", "data/traid.db")


def export_account(account_id: str, target: Path) -> Path:
    """Konto als ZIP-Datei für den Umzug (z. B. auf einen Server). Das Kassenbuch wird als stimmige Kopie gesichert,
    auch wenn das Konto gerade offen ist."""
    import sqlite3
    import tempfile
    import zipfile
    from contextlib import closing
    account = get_account(account_id)
    if account is None:
        raise AccountError(f"Konto {account_id} nicht gefunden")
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
        for name in EXPORT_FILES:
            src = account.folder / name
            if not src.exists():
                continue
            if name.endswith(".db"):
                copy = Path(tmp) / "traid.db"
                # stimmige Kopie, auch während TRAID schreibt; Verbindungen ausdrücklich schließen („with“ schließt
                # sie bei sqlite3 nicht – Windows könnte die Zwischenkopie sonst nicht löschen)
                with closing(sqlite3.connect(src)) as a, closing(sqlite3.connect(copy)) as b:
                    a.backup(b)
                zf.write(copy, name)
            else:
                zf.write(src, name)
    return target


def import_account(zip_path: Path, replace: bool = False) -> Account:
    """Konto aus einer Export-Datei übernehmen (gleiche Kennung, z. B. konto-1). Nur bekannte Dateien werden
    entpackt – nichts außerhalb des Konto-Ordners."""
    import zipfile
    with zipfile.ZipFile(zip_path) as zf:
        names = set(zf.namelist())
        if META not in names or "settings.json" not in names:
            raise AccountError("Keine TRAID-Kontodatei (konto.json/settings.json fehlen)")
        meta = json.loads(zf.read(META).decode("utf-8"))
        account_id = str(meta.get("id", ""))
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,40}", account_id):
            raise AccountError(f"Ungültige Konto-Kennung in der Datei: {account_id!r}")
        folder = accounts_dir() / account_id
        if (folder / META).exists() and not replace:
            raise AccountError(f"Konto {account_id} gibt es hier schon – zum Überschreiben --ersetzen angeben")
        if is_open(account_id):
            raise AccountError(f"Konto {account_id} ist gerade geöffnet – erst schließen bzw. den Dienst anhalten")
        for name in EXPORT_FILES:
            if name not in names:
                continue
            dest = folder / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            tmp = dest.with_suffix(dest.suffix + ".neu")
            tmp.write_bytes(zf.read(name))
            os.replace(tmp, dest)
    account = get_account(account_id)
    if account is None:
        raise AccountError("Konto konnte nicht gelesen werden")
    return account
