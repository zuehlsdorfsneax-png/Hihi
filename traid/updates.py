"""Update-Prüfung über die öffentlichen GitHub-Releases (ohne Konto, ohne persönliche Daten).

Gefragt wird höchstens einmal am Tag. Installiert wird nichts automatisch: TRAID öffnet die
Download-Seite, das neue Setup ersetzt nur das Programm – Datenbank, Einstellungen, Berichte und
Protokolle im Datenordner bleiben erhalten.
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from pathlib import Path

from . import __version__
from .net import HttpClient, HttpError

REPO = "zuehlsdorfsneax-png/Hihi"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES_PAGE = f"https://github.com/{REPO}/releases"
CHECK_EVERY = 24 * 3600


@dataclass
class UpdateInfo:
    version: str
    url: str
    notes: str
    setup_url: str | None = None


def parse_version(text: str) -> tuple[int, ...]:
    nums = re.findall(r"\d+", text or "")
    return tuple(int(n) for n in nums[:4]) or (0,)


def is_newer(remote: str, local: str = __version__) -> bool:
    return parse_version(remote) > parse_version(local)


def fetch_latest(http: HttpClient | None = None) -> UpdateInfo | None:
    """Neueste veröffentlichte Version oder None (noch kein Release)."""
    http = http or HttpClient(timeout=10, retries=1)
    try:
        data = http.get_json(API, headers={"Accept": "application/vnd.github+json"}) or {}
    except HttpError as exc:
        if exc.status == 404:
            return None
        raise
    tag = data.get("tag_name") or ""
    if not tag or data.get("draft") or data.get("prerelease"):
        return None
    setup = next((a.get("browser_download_url") for a in data.get("assets", [])
                  if str(a.get("name", "")).lower().endswith(".exe")), None)
    return UpdateInfo(tag.lstrip("vV"), data.get("html_url") or RELEASES_PAGE, (data.get("body") or "")[:2000], setup)


def check(home: Path, http: HttpClient | None = None, force: bool = False, now: float | None = None
          ) -> tuple[UpdateInfo | None, str]:
    """(neuere Version oder None, Meldung). Ohne ``force`` höchstens einmal pro Tag."""
    now = now or time.time()
    state_file = Path(home) / "update.json"
    try:
        state = json.loads(state_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        state = {}
    if not force and now - float(state.get("checked", 0)) < CHECK_EVERY:
        return None, "heute schon geprüft"
    try:
        info = fetch_latest(http)
    except (HttpError, OSError, ValueError) as exc:
        return None, f"Update-Prüfung nicht möglich: {exc}"
    state["checked"] = now
    try:
        state_file.write_text(json.dumps(state), encoding="utf-8")
    except OSError:
        pass
    if info is None:
        return None, "Noch keine veröffentlichte Version gefunden."
    if is_newer(info.version):
        return info, f"Neue Version {info.version} verfügbar (installiert: {__version__})."
    return None, f"Du hast die neueste Version ({__version__})."
