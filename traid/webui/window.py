"""Fenster für die neue Oberfläche öffnen.

Reihenfolge (die erste, die klappt):
1. eigenes Programmfenster über Microsoft Edge WebView2 (pywebview) – in einem eigenen Prozess, damit es sich nicht
   mit dem Takt des Hauptprogramms in die Quere kommt;
2. Microsoft Edge (oder Chrome) im App-Modus: Fenster ohne Adressleiste mit eigenem, getrenntem Profil;
3. sonst: keine neue Oberfläche – TRAID startet die klassische Ansicht.

Erfolg erkennt TRAID daran, dass sich die Seite meldet (/api/ping) – nicht an einer Ausgabe des Fensterprozesses.
"""
from __future__ import annotations

import logging
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

log = logging.getLogger("traid.webui")

READY_TIMEOUT = 40.0          # erster Start von WebView2 kann auf langsamen PCs etwas dauern


class WindowHandle:
    def __init__(self, kind: str, proc: subprocess.Popen | None):
        self.kind, self.proc = kind, proc

    def alive(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def focus(self) -> None:
        """Fenster nach vorn holen geht von außen nicht zuverlässig – der Fensterprozess fragt selbst nach."""
        return None

    def close(self) -> None:
        if self.alive():
            try:
                self.proc.terminate()
                self.proc.wait(5)
            except Exception:
                try:
                    self.proc.kill()
                except Exception:
                    pass


def _self_command() -> list[str]:
    """Wie dieses Programm erneut aufgerufen wird (EXE oder python -m traid)."""
    if getattr(sys, "frozen", False):
        return [sys.executable]
    return [sys.executable, "-m", "traid"]


def _wait_ready(proc: subprocess.Popen | None, bridge, since: float) -> bool:
    """Wartet, bis sich die Seite meldet. False, wenn der Prozess vorher endet oder die Zeit abläuft."""
    end = time.monotonic() + READY_TIMEOUT
    while time.monotonic() < end:
        if bridge.last_ping > since:
            return True
        if proc is not None and proc.poll() is not None:
            return False
        time.sleep(0.1)
    return False


def _popen(cmd: list[str]) -> subprocess.Popen:
    flags = 0
    if sys.platform.startswith("win"):
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            creationflags=flags, close_fds=True)


def webview_available() -> bool:
    try:
        import importlib.util
        return importlib.util.find_spec("webview") is not None
    except Exception:
        return False


def find_app_browser() -> str | None:
    """Edge (bei Windows dabei) oder Chrome – für den App-Modus."""
    names = []
    if sys.platform.startswith("win"):
        for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"),
                     os.environ.get("LOCALAPPDATA")):
            if base:
                names += [Path(base) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
                          Path(base) / "Google" / "Chrome" / "Application" / "chrome.exe"]
        for path in names:
            if path.is_file():
                return str(path)
        return None
    for exe in ("microsoft-edge", "google-chrome", "chromium", "chromium-browser"):
        found = shutil.which(exe)
        if found:
            return found
    return None


def open_window(url: str, bridge, prefer: str | None = None) -> WindowHandle | None:
    """Öffnet das Fenster und wartet, bis die Seite da ist. None = ging nicht (klassische Ansicht nehmen)."""
    prefer = prefer or os.environ.get("TRAID_FENSTER", "")
    order = ["webview", "app"] if prefer != "app" else ["app", "webview"]
    from ..config import base_home
    for kind in order:
        since = bridge.last_ping
        try:
            if kind == "webview":
                if not webview_available():
                    continue
                proc = _popen(_self_command() + ["fenster", "--url", url])
            else:
                browser = find_app_browser()
                if browser is None:
                    continue
                profile = base_home() / "cache" / "fenster-profil"
                profile.mkdir(parents=True, exist_ok=True)
                proc = _popen([browser, f"--app={url}", f"--user-data-dir={profile}", "--no-first-run",
                               "--no-default-browser-check", "--disable-sync", "--window-size=1440,920",
                               "--disable-features=Translate,msEdgeSidebarV2"])
        except OSError as exc:
            log.warning("Fenster (%s) nicht startbar: %s", kind, exc)
            continue
        if _wait_ready(proc, bridge, since):
            log.info("Neue Oberfläche geöffnet (%s)", kind)
            return WindowHandle(kind, proc)
        log.warning("Fenster (%s) meldet sich nicht – nächster Weg", kind)
        WindowHandle(kind, proc).close()
    return None


def run_child(url: str) -> int:
    """Im Fensterprozess: pywebview mit Edge WebView2 (Windows). Rückgabe 0 = Fenster geschlossen."""
    try:
        import webview
    except Exception as exc:                          # pragma: no cover - nur ohne pywebview
        print(f"pywebview fehlt: {exc}", file=sys.stderr)
        return 3
    from .. import __version__
    from ..config import base_home
    icon = Path(__file__).resolve().parent / "static" / "icon.png"
    window = webview.create_window(f"TRAID {__version__}", url, width=1440, height=920, min_size=(980, 640),
                                   background_color="#f4f5f7", text_select=True)
    kwargs = {"private_mode": False, "storage_path": str(base_home() / "cache" / "webview")}
    if sys.platform.startswith("win"):
        kwargs["gui"] = "edgechromium"
    if icon.is_file():
        kwargs["icon"] = str(icon)
    try:
        webview.start(**kwargs)
    except TypeError:                                 # ältere pywebview-Versionen kennen nicht alle Angaben
        kwargs.pop("icon", None)
        webview.start(**kwargs)
    except Exception as exc:
        print(f"Fenster nicht startbar: {exc}", file=sys.stderr)
        return 4
    return 0 if window is not None else 0
