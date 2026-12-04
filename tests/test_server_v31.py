"""Version 3.1: Server-Betrieb ohne PC – Konto umziehen, Handy-Seite und Befehle ohne Oberfläche, Kommandozeile."""
from __future__ import annotations

import json
import os
import socket
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile
from argparse import Namespace
from contextlib import closing
from pathlib import Path

import pytest

from traid import accounts as acc
from traid import config as config_mod
from traid.config import AppConfig, load_config, set_active_account

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def home(tmp_home, monkeypatch):
    monkeypatch.setattr(config_mod, "_ACTIVE_ACCOUNT", [None])
    monkeypatch.delenv("TRAID_ACCOUNT", raising=False)
    return tmp_home


def test_export_and_import_account_with_ledger(home, tmp_path, monkeypatch):
    a = acc.create_account("Mein Depot", "paper", 10000, preset="clever")
    db = a.folder / "data" / "traid.db"
    db.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(db)) as con, con:
        con.execute("create table t (x)")
        con.execute("insert into t values (42)")
    (a.folder / "logs").mkdir(exist_ok=True)
    (a.folder / "logs" / "traid.log").write_text("geheim nicht mitnehmen")
    target = acc.export_account(a.id, tmp_path / "k.zip")
    names = set(zipfile.ZipFile(target).namelist())
    assert names == {"konto.json", "settings.json", "data/traid.db"}               # keine Protokolle, keine Schlüssel
    monkeypatch.setenv("TRAID_HOME", str(tmp_path / "server"))
    imported = acc.import_account(target)
    assert imported.id == a.id and imported.name == "Mein Depot" and imported.risk.startswith("Clever")
    with closing(sqlite3.connect(imported.folder / "data" / "traid.db")) as con:
        assert con.execute("select x from t").fetchone() == (42,)
    with pytest.raises(acc.AccountError):
        acc.import_account(target)                                                 # gibt es schon
    acc.import_account(target, replace=True)


def test_import_rejects_foreign_or_dangerous_files(home, tmp_path):
    bad = tmp_path / "bad.zip"
    with zipfile.ZipFile(bad, "w") as zf:
        zf.writestr("konto.json", json.dumps({"id": "../../etc", "name": "x", "created": "2026-01-01"}))
        zf.writestr("settings.json", "{}")
    with pytest.raises(acc.AccountError):
        acc.import_account(bad)
    sneaky = tmp_path / "sneaky.zip"
    with zipfile.ZipFile(sneaky, "w") as zf:
        zf.writestr("konto.json", json.dumps({"id": "konto-7", "name": "x", "created": "2026-01-01"}))
        zf.writestr("settings.json", "{}")
        zf.writestr("../../ausserhalb.txt", "nein")
    acc.import_account(sneaky)
    assert not (home.parent / "ausserhalb.txt").exists() and not (home / "ausserhalb.txt").exists()
    with pytest.raises(acc.AccountError):
        acc.import_account(_empty_zip(tmp_path))                                    # keine TRAID-Kontodatei


def _empty_zip(tmp_path):
    p = tmp_path / "leer.zip"
    with zipfile.ZipFile(p, "w") as zf:
        zf.writestr("irgendwas.txt", "")
    return p


def test_server_modules_need_no_window_library():
    code = ("import sys, traid.server, traid.webapp, traid.summary, traid.cli; "
            "print('tkinter' in sys.modules)")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=ROOT, timeout=120)
    assert out.stdout.strip() == "False", out.stderr


class FakeEngine:
    def __init__(self):
        self.calls, self.events = [], []
        self.stopped = threading.Event()

    def snapshot(self):
        return None

    def pause(self):
        self.calls.append("pause")

    def resume(self):
        self.calls.append("resume")

    def emit(self, *a, **k):
        self.events.append(a)

    def stop(self, flatten=False, resumable=False):
        self.stopped.set()

    def run_live(self):
        self.stopped.wait(6)


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_serve_runs_phone_page_and_handles_commands(home):
    from traid.server import serve
    a = acc.create_account("Server", "paper", 1000)
    set_active_account(a.id)
    cfg = load_config()
    engine = FakeEngine()
    port = _free_port()
    args = Namespace(web=True, web_port=port, web_host="127.0.0.1")
    import signal
    orig = signal.getsignal(signal.SIGINT), signal.getsignal(signal.SIGTERM)
    results = {}
    try:
        # serve() setzt Signal-Handler – das geht nur im Haupt-Thread; deshalb hier direkt, mit kurzer Laufzeit
        threading.Timer(3.0, engine.stop).start()
        poster = threading.Thread(target=_post_commands, args=(port, cfg, results), daemon=True)
        poster.start()
        serve(engine, cfg, args)
        poster.join(5)
    finally:
        signal.signal(signal.SIGINT, orig[0])
        signal.signal(signal.SIGTERM, orig[1])
    assert results["status"]["account"] == "Server" and results["status"]["where"].startswith("Server")
    assert results["pause"] == "Der Autopilot ist schon aus." and "pause" not in engine.calls   # ohne Lauf
    assert cfg.notify.paused is True and load_config().notify.paused is True      # stumm – gespeichert
    note = config_mod.app_home() / "handy-adresse.txt"
    assert note.exists() and f":{port}/?k={cfg.web.token}" in note.read_text(encoding="utf-8")
    if os.name != "nt":
        assert oct(note.stat().st_mode & 0o777) == "0o600"


def _post_commands(port, cfg, results):
    for _ in range(40):
        if len(cfg.web.token or "") >= 8:
            break
        time.sleep(0.05)
    time.sleep(0.5)
    url = f"http://127.0.0.1:{port}/api/cmd?k={cfg.web.token}"

    def post(cmd):
        req = urllib.request.Request(url, data=json.dumps({"cmd": cmd}).encode(),
                                     headers={"Content-Type": "application/json"})
        return json.loads(urllib.request.urlopen(req, timeout=5).read())["message"]
    post("notify_off")
    results["pause"] = post("pause")
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/status?k={cfg.web.token}", timeout=5) as r:
        results["status"] = json.loads(r.read())


def test_cli_new_account_list_and_phone_address(home):
    env = {**os.environ, "TRAID_HOME": str(home)}
    env.pop("DISPLAY", None)
    run = lambda *a: subprocess.run([sys.executable, "-m", "traid", *a], capture_output=True, text=True, cwd=ROOT,
                                    env=env, timeout=120)
    out = run("konto-neu", "Auf dem Server", "--stufe", "clever", "--geld", "5000", "--ntfy")
    assert out.returncode == 0 and "konto-1" in out.stdout, out.stdout + out.stderr
    topic = json.loads((home / "konten" / "konto-1" / "settings.json").read_text(encoding="utf-8"))["notify"]
    assert topic["channel"] == "ntfy" and topic["ntfy_topic"].startswith("traid-") and topic["ntfy_topic"] in out.stdout
    listing = run("konten")
    assert "Auf dem Server" in listing.stdout and "Clever" in listing.stdout
    addr = run("--konto", "konto-1", "handy-adresse")
    assert addr.returncode == 2 and "Zugangscode" in addr.stdout                     # erst mit --web starten
    (home / "konten" / "konto-1" / "handy-adresse.txt").write_text("x\nhttp://10.0.0.5:8766/?k=abcDEF123_-x\n")
    addr = run("--konto", "konto-1", "handy-adresse")
    assert addr.returncode == 0 and ":8766/?k=abcDEF123_-x" in addr.stdout           # Adressen frisch berechnet
    assert AppConfig().legacy_hash() == "6d023d8e36e27018"
