"""Version 3.3: Echtes Geld mit Kraken auf dem Server und Handy-Befehle über ntfy – ohne VPN, ohne offenen Port."""
from __future__ import annotations

import json
import signal
import threading
from argparse import Namespace
from pathlib import Path

import pytest

from traid import accounts as acc
from traid import config as config_mod
from traid import phone_ntfy, server
from traid.config import load_config, set_active_account
from traid.net import HttpClient, HttpResponse

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"


@pytest.fixture
def home(tmp_home, monkeypatch):
    monkeypatch.setattr(config_mod, "_ACTIVE_ACCOUNT", [None])
    monkeypatch.delenv("TRAID_ACCOUNT", raising=False)
    return tmp_home


class FakeEngine:
    def __init__(self, kill_file=None):
        self.calls = []
        self.kill_file, self.global_kill_file = kill_file, None
        self.stopped = threading.Event()

    def snapshot(self):
        return None

    def pause(self):
        self.calls.append("pause")

    def resume(self):
        self.calls.append("resume")

    def kill(self):
        self.calls.append("kill")
        self.stopped.set()

    def emit(self, *a, **k):
        self.calls.append(("emit", a[2] if len(a) > 2 else ""))

    def stop(self, flatten=False, resumable=False):
        self.stopped.set()

    def run_live(self):
        self.stopped.wait(5)


# ------------------------------------------------------------------ ntfy-Befehle
def test_words_become_commands_and_notaus_needs_capitals():
    p = phone_ntfy.parse_command
    assert p("status") == "status" and p("Stand?") == "status" and p("Pause bitte") == "pause"
    assert p("weiter") == "resume" and p("stumm") == "notify_off" and p("laut") == "notify_on"
    assert p("NOTAUS") == "kill" and p("NOTAUS!") == "kill"
    assert p("notaus") is None and p("Notaus") is None                        # kein Versehen
    assert p("") is None and p("kauf 5 bitcoin") is None and p("hilfe") == "help"


def _transport(lines, posts):
    def transport(method, url, headers, body, timeout):
        if method == "POST":
            posts.append(json.loads(body))
            return HttpResponse(200, b"{}", {})
        transport.urls.append(url)
        return HttpResponse(200, "\n".join(json.dumps(x) for x in lines).encode(), {})
    transport.urls = []
    return transport


def test_listener_reads_only_your_messages_and_answers_in_the_same_topic(home):
    cfg = load_config()
    cfg.notify.channel, cfg.notify.ntfy_topic = "ntfy", "traid-abcdef123456"
    posts = []
    lines = [{"event": "open", "id": "x0"},
             {"event": "message", "id": "m1", "time": 1700000001, "title": "TRAID: Kauf",
              "message": "Bitcoin gekauft"},                                                       # von TRAID
             {"event": "message", "id": "m2", "time": 1700000002, "message": "pause"},
             {"event": "message", "id": "m3", "time": 1700000003, "message": "Wie steht's?"},
             {"event": "message", "id": "m4", "time": 1700000004, "message": "Hallo"}]
    t = _transport(lines, posts)
    listener = phone_ntfy.NtfyCommands(cfg, http=HttpClient(transport=t, retries=0), clock=lambda: 1700000000)
    got = listener.poll()
    assert got == [("pause", "pause"), ("status", "Wie steht's?"), (None, "Hallo")]
    assert "/traid-abcdef123456/json?" in t.urls[0] and "since=1700000000" in t.urls[0] and "poll=1" in t.urls[0]
    assert listener.poll() == []                                                 # dieselben Nachrichten nie doppelt
    assert "since=1700000004" in t.urls[1]
    listener.reply("TRAID: Stand", "10.000 €")
    assert posts == [{"topic": "traid-abcdef123456", "title": "TRAID: Stand", "message": "10.000 €", "priority": 3}]


def test_pause_from_phone_survives_restart_and_live_never_resumes(home):
    a = acc.create_account("Echt", "live")
    set_active_account(a.id)
    cfg = load_config()
    eng, said = FakeEngine(), []
    reply = lambda title, text, *rest: said.append((title, text))
    server._handle("pause", eng, cfg, reply=reply, where="ntfy")
    assert "pause" in eng.calls and server.pause_flag().exists() and "angehalten" in said[-1][1]
    assert "traid-weiter" in said[-1][1]                                          # Echtgeld: Hinweis, wie es weitergeht
    server._handle("resume", eng, cfg, reply=reply, where="ntfy")
    assert "resume" not in eng.calls and server.pause_flag().exists()            # echtes Geld startet nie vom Handy
    assert "nie vom Handy" in said[-1][1]


def test_resume_works_for_simulation(home):
    a = acc.create_account("Sim", "paper", 1000)
    set_active_account(a.id)
    cfg, eng, said = load_config(), FakeEngine(), []
    server._handle("pause", eng, cfg)
    server._handle("resume", eng, cfg, reply=lambda t, x, *r: said.append(x))
    assert eng.calls.count("resume") == 1 and not server.pause_flag().exists() and "wieder" in said[-1]


def test_status_and_mute_answer_even_when_muted(home):
    a = acc.create_account("Sim", "paper", 1000)
    set_active_account(a.id)
    cfg, eng, said = load_config(), FakeEngine(), []
    reply = lambda t, x, *r: said.append((t, x))
    server._handle("notify_off", eng, cfg, reply=reply)
    assert load_config().notify.paused is True and "stumm" in said[-1][1]
    server._handle("status", eng, cfg, reply=reply)
    assert said[-1][0].startswith("TRAID: Stand")
    server._handle("help", eng, cfg, reply=reply)
    assert "NOTAUS" in said[-1][1]


def test_notaus_stops_and_service_stays_off(home):
    a = acc.create_account("Echt", "live")
    set_active_account(a.id)
    cfg = load_config()
    stop_file = config_mod.app_home() / "STOP"
    eng, said = FakeEngine(kill_file=stop_file), []
    server._handle("kill", eng, cfg, reply=lambda t, x, *r: said.append(x), where="ntfy")
    assert "kill" in eng.calls and stop_file.exists() and "traid-weiter" in said[-1]
    # serve() meldet danach Code 4 → systemd startet nicht neu (RestartPreventExitStatus)
    orig = signal.getsignal(signal.SIGINT), signal.getsignal(signal.SIGTERM)
    try:
        code = server.serve(FakeEngine(kill_file=stop_file), cfg, Namespace(web=False, web_port=None, web_host=None))
    finally:
        signal.signal(signal.SIGINT, orig[0])
        signal.signal(signal.SIGTERM, orig[1])
    # FakeEngine.run_live wartet bis zu 5 s; dann Code 4 wegen STOP-Datei
    assert code == server.STOPPED_EXIT == 4


def test_serve_starts_paused_when_flag_exists(home):
    a = acc.create_account("Sim", "paper", 1000)
    set_active_account(a.id)
    server.set_paused(True, "Test")
    eng = FakeEngine()
    threading.Timer(0.5, eng.stop).start()
    orig = signal.getsignal(signal.SIGINT), signal.getsignal(signal.SIGTERM)
    try:
        code = server.serve(eng, load_config(), Namespace(web=False, web_port=None, web_host=None))
    finally:
        signal.signal(signal.SIGINT, orig[0])
        signal.signal(signal.SIGTERM, orig[1])
    assert code == 0 and eng.calls[0] == "pause"


# ------------------------------------------------------------------ Echtgeld-Konto auf dem Server
def _new(name, **kw):
    from traid.cli import cmd_account_new
    args = Namespace(name=name, stufe="clever", geld=10000.0, ntfy=kw.get("ntfy", False), echtgeld="kraken",
                     budget=kw.get("budget"), max_auftrag=kw.get("max_auftrag"), short=kw.get("short", False))
    return cmd_account_new(args)


def test_live_kraken_account_has_budget_cap_and_no_keys(home, capsys):
    assert _new("Zu klein", budget=5) == 2
    assert _new("Zu groß je Auftrag", budget=50, max_auftrag=80) == 2
    assert acc.list_accounts() == []
    assert _new("Kraken echt", budget=100, ntfy=True) == 0
    out = capsys.readouterr().out
    assert "Noch NICHT gestartet" in out and "traid-" in out
    a = acc.list_accounts()[0]
    assert a.mode == "live" and not a.needs_setup and "Kraken" in a.risk
    raw = (a.folder / "settings.json").read_text(encoding="utf-8")
    assert "KRAKEN_KEY" not in raw and "KRAKEN_SECRET" not in raw                    # Schlüssel nie in Einstellungen
    set_active_account(a.id)
    from traid.config import effective_config
    eff = effective_config(load_config())
    assert eff.mode == "live" and eff.broker == "kraken" and eff.symbols == ["BTC-EUR", "ETH-EUR"]
    assert eff.trading.capital_limit == 100 and eff.risk.max_order_value == 50       # halbes Budget je Auftrag
    assert eff.trading.leverage == 1.0 and eff.trading.allow_short is False and eff.validate() == []


def test_live_check_refuses_keys_that_can_withdraw(home, monkeypatch, capsys):
    from traid.cli import cmd_live_check
    from traid.controller import Controller
    assert _new("Kraken echt", budget=100) == 0
    set_active_account(acc.list_accounts()[0].id)
    base = {"ok": True, "equity": 250, "cash": 80, "positions": 0, "currency": "EUR", "minimums": {},
            "too_small": []}
    monkeypatch.setattr(Controller, "test_connection", lambda self, cfg: {**base, "can_withdraw": True})
    monkeypatch.setattr(Controller, "test_order", lambda self, cfg: (True, "geprüft"))
    assert cmd_live_check(Namespace(probehandel=False)) == 5
    assert "GEFAHR" in capsys.readouterr().out
    monkeypatch.setattr(Controller, "test_connection", lambda self, cfg: {**base, "can_withdraw": False})
    assert cmd_live_check(Namespace(probehandel=False)) == 0
    out = capsys.readouterr().out
    assert "kein Geld abheben" in out and "nur 80,00 €" in out and "nichts gekauft" in out
    monkeypatch.setattr(Controller, "test_order", lambda self, cfg: (False, "Rechte fehlen"))
    assert cmd_live_check(Namespace(probehandel=False)) == 1


def test_live_check_only_for_kraken_live_accounts(home):
    from traid.cli import cmd_live_check
    a = acc.create_account("Sim", "paper", 1000)
    set_active_account(a.id)
    assert cmd_live_check(Namespace(probehandel=False)) == 2


# ------------------------------------------------------------------ Server-Skripte
def test_server_scripts_are_safe():
    setup = (SCRIPTS / "server_setup.sh").read_text(encoding="utf-8")
    assert "traid-app.pth" in setup                                 # TRAID aus jedem Ordner startbar
    assert "RestartPreventExitStatus=2 3 4" in setup and "/usr/local/bin/traid-weiter" in setup
    startup = (SCRIPTS / "gcloud_startup.sh").read_text(encoding="utf-8")
    assert '"mode": "live"' in startup and "echtgeld.conf" in startup    # Echtgeld nie ohne Bestätigung starten
    assert "traid-tailscale" in startup and "pipefail" in startup
    live = (SCRIPTS / "echtgeld_einrichten.sh").read_text(encoding="utf-8")
    assert 'read -r -s -p "Kraken API-Schlüssel' in live and 'read -r -s -p "Kraken Private Key' in live
    assert '[ "$WORD" != "ECHTGELD" ]' in live and "echtgeld-pruefen" in live
    assert 'chmod 600 "$ENVF"' in live and "umask 077" in live
    assert "Withdraw" in live and '"$RC" -eq 5' in live
    # Schlüssel nie als Programm-Argument (in der Prozessliste sichtbar) und nie im Datenordner
    assert "--key" not in live and "KRAKEN_KEY=%s" in live and "$DATA/konten/$ID/settings" not in live
    create = (SCRIPTS / "gcloud_create.sh").read_text(encoding="utf-8")
    assert "TRAID_TAILSCALE" in create and "echtgeld_einrichten.sh" in create
    assert (SCRIPTS / "gcloud_echtgeld.sh").exists()


def test_new_modules_need_no_window_library():
    import subprocess
    import sys
    code = "import sys, traid.phone_ntfy, traid.server, traid.cli; sys.exit(1 if 'tkinter' in sys.modules else 0)"
    assert subprocess.run([sys.executable, "-c", code], cwd=ROOT).returncode == 0
