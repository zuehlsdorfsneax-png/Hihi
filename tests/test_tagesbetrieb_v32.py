"""Version 3.2: Tagesbetrieb – TRAID wacht kurz auf, handelt einmal, schreibt den Stand und schläft wieder
(z. B. per GitHub Actions in einem privaten Projekt: kostenlos, ohne Kreditkarte, ohne VPN)."""
from __future__ import annotations

import json
import re
from argparse import Namespace
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from traid import accounts as acc
from traid import config as config_mod
from traid import tick
from traid.config import AppConfig, load_config, save_config, set_active_account
from traid.notify import Message

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "vorlagen" / "tagesbetrieb" / ".github" / "workflows" / "traid.yml"


@pytest.fixture
def depot(tmp_home, monkeypatch):
    """Clever-Konto mit künstlichen Kursen (kein Netz) und abgefangenen Handy-Nachrichten."""
    monkeypatch.setattr(config_mod, "_ACTIVE_ACCOUNT", [None])
    monkeypatch.delenv("TRAID_ACCOUNT", raising=False)
    monkeypatch.delenv("TRAID_AKTION", raising=False)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    from traid.data import sentiment
    monkeypatch.setattr(sentiment, "OFFLINE", True)
    a = acc.create_account("Mein Depot", "paper", 10000, preset="clever")
    set_active_account(a.id)
    cfg = load_config()
    cfg.data_provider = "synthetic"
    # künstliche Kurse sind je nach Uhrzeit und Wochentag „alt“ (z. B. Samstagvormittag) – die Altersprüfung wird
    # anderswo getestet; hier soll der Test zu jeder Zeit gleich laufen
    cfg.risk.max_data_age_seconds = 0
    cfg.notify.channel, cfg.notify.ntfy_topic = "ntfy", "traid-test123456"
    save_config(cfg)
    sent: list[Message] = []
    from traid import notify
    monkeypatch.setattr(notify.NtfyChannel, "send", lambda self, msg: sent.append(msg))
    return a, sent


def _tick(tmp_path, aktion=None, github=False) -> tuple[int, str, str]:
    status, antwort = tmp_path / "STATUS.md", tmp_path / "antwort.md"
    code = tick.run_tick(Namespace(aktion=aktion, status=str(status), antwort=str(antwort), github=github, db=None))
    return code, status.read_text(encoding="utf-8"), antwort.read_text(encoding="utf-8")


def test_words_from_the_phone_become_commands():
    assert tick.parse_action("") == "run" and tick.parse_action(None) == "run"
    assert tick.parse_action("Pause bitte!") == "pause" and tick.parse_action("  ANHALTEN") == "pause"
    assert tick.parse_action("weiter") == "resume" and tick.parse_action("Fortsetzen.") == "resume"
    assert tick.parse_action("stumm") == "notify_off" and tick.parse_action("laut") == "notify_on"
    assert tick.parse_action("jetzt") == "run" and tick.parse_action("Status?") == "run"
    assert tick.parse_action("kauf bitcoin") is None and tick.parse_action("rm -rf /") is None


def test_tick_trades_once_keeps_depot_and_writes_status(depot, tmp_path):
    a, sent = depot
    code, status, answer = _tick(tmp_path, github=True)
    assert code == 0
    run_id = acc.get_account(a.id).run_id
    assert run_id                                                          # Depot dem Konto zugeordnet
    assert status.startswith("# 📈 TRAID – Mein Depot") and "✅ **arbeitet**" in status
    assert "Thema `traid-test123456`" in status and "TRAID bedienen" in status and "| `pause` |" in status
    assert "Gewinn ist nicht garantiert" in status and "virtuelles Geld" in status
    assert answer.startswith("Lauf erledigt.") and "Depot:" in answer
    assert any(m.title in ("TRAID: Kauf", "TRAID: Verkauf") for m in sent)   # Startaufstellung gemeldet
    # zweiter Lauf: dasselbe Depot (kein neuer Lauf), keine doppelten Nachrichten
    before = len(sent)
    code, status2, _ = _tick(tmp_path)
    assert code == 0 and acc.get_account(a.id).run_id == run_id
    assert "TRAID bedienen" not in status2                                 # Bedien-Hilfe nur für GitHub
    keys = [f"{m.title}|{m.text}" for m in sent]
    assert len(keys) == len(set(keys)), "Nachricht doppelt gesendet"
    assert len(sent) >= before
    state = json.loads((config_mod.app_home() / tick.STATE_FILE).read_text(encoding="utf-8"))
    assert state["last_ok"] is True and not state.get("paused")


def test_pause_survives_runs_until_resumed(depot, tmp_path):
    code, status, answer = _tick(tmp_path, aktion="pause")
    assert code == 0 and "angehalten" in answer and "⏸ **angehalten**" in status
    code, status, _ = _tick(tmp_path)                                      # nächster Lauf nach Zeitplan
    assert "⏸ **angehalten**" in status
    code, status, answer = _tick(tmp_path, aktion="Weiter!")
    assert "arbeitet wieder" in answer and "✅ **arbeitet**" in status


def test_mute_is_saved_and_silences_messages(depot, tmp_path):
    a, sent = depot
    code, status, answer = _tick(tmp_path, aktion="stumm")
    assert code == 0 and "stumm" in answer and "🔕 stumm" in status
    assert load_config().notify.paused is True and sent == []
    _tick(tmp_path, aktion="laut")
    assert load_config().notify.paused is False


def test_unknown_word_still_updates_the_status(depot, tmp_path, monkeypatch):
    monkeypatch.setenv("TRAID_AKTION", "kaufe alles")
    code, status, answer = _tick(tmp_path)
    assert code == 0 and "Unbekannter Befehl" in answer and "pause, weiter" in answer
    assert "## " in status                                                  # Stand trotzdem geschrieben


def test_real_money_never_runs_in_the_daily_mode(depot, tmp_path):
    cfg = load_config()
    cfg.mode = "live"
    save_config(cfg)
    code = tick.run_tick(Namespace(aktion=None, status=str(tmp_path / "s.md"), antwort=None, github=False, db=None))
    assert code == 3 and not (tmp_path / "s.md").exists()


def test_repeated_messages_are_held_back_across_runs(depot):
    cfg = load_config()
    collector = tick.Collector(cfg, printer=lambda *_: None)
    _, sent = depot
    now = datetime.now().astimezone()
    collector.messages = [Message("TRAID: Achtung", "Risikosperre besteht weiter", 3)]
    state: dict = {}
    assert collector.send(state, False, now) == 1
    assert collector.send(state, False, now + timedelta(hours=3)) == 0     # gleiche Warnung: nicht schon wieder
    assert collector.send(state, False, now + timedelta(hours=tick.REPEAT_HOURS + 1)) == 1
    assert collector.send(state, True, now + timedelta(days=5)) == 0       # stumm
    assert len(sent) == 2


def test_daily_report_comes_on_the_first_run_of_a_new_day(depot, tmp_path):
    _tick(tmp_path)
    from traid.factory import open_store
    store = open_store(None)
    run_id = acc.get_account(depot[0].id).run_id
    assert store.get_checkpoint(run_id, "tick_report_day")
    store.set_checkpoint(run_id, "tick_report_day", "2020-01-02")          # letzter Lauf „gestern“
    store.close()
    _tick(tmp_path)
    reports = list((config_mod.app_home() / "reports").rglob("2020-01-02.*"))
    assert reports, "Tagesbericht fehlt"


def test_cli_has_tick_command():
    from traid.cli import build_parser
    args = build_parser().parse_args(["tick", "--aktion", "pause", "--status", "x.md", "--github"])
    assert args.cmd == "tick" and args.aktion == "pause" and args.github


def test_workflow_template_text_checks():
    text = TEMPLATE.read_text(encoding="utf-8")
    assert "cancel-in-progress: false" in text and "github.repository_owner" in text
    assert "TRAID_AKTION: ${{ github.event.inputs.befehl || github.event.comment.body" in text
    assert text.count("comment.body") == 1                                  # nur dort, als Umgebungsvariable
    assert "tick --github" in text and "ECHTGELD" not in text and "secrets." not in text
    assert "\t" not in text                                                 # YAML: nur Leerzeichen


def test_workflow_template_is_safe_and_complete():
    yaml = pytest.importorskip("yaml")
    text = TEMPLATE.read_text(encoding="utf-8")
    wf = yaml.safe_load(text)
    on = wf.get(True) or wf.get("on")
    crons = [c["cron"] for c in on["schedule"]]
    assert len(crons) == 3 and all(len(c.split()) == 5 for c in crons)
    assert set(on["workflow_dispatch"]["inputs"]["befehl"]["options"]) == {"jetzt", "pause", "weiter", "stumm", "laut"}
    assert wf["concurrency"]["cancel-in-progress"] is False                # nie zwei Läufe am selben Depot
    assert wf["permissions"] == {"contents": "write", "issues": "write"}
    job = wf["jobs"]["lauf"]
    assert "github.repository_owner" in job["if"] and "TRAID bedienen" in job["if"]
    steps = {s.get("name"): s for s in job["steps"]}
    run = steps["TRAID-Lauf"]
    # Kommentartext nur über Umgebungsvariable – nie direkt ins Skript (Schutz vor eingeschleusten Befehlen)
    assert "comment.body" in run["env"]["TRAID_AKTION"] and "comment.body" not in run["run"]
    for s in job["steps"]:
        assert "comment.body" not in (s.get("run") or "")
    assert "tick --github" in run["run"] and "konto-neu" in run["run"] and "konto-import" in run["run"]
    assert "push -q -f" in steps["Depot speichern"]["run"] and "depot" in steps["Depot speichern"]["run"]
    assert "ECHTGELD" not in text and "secrets." not in text                # keine Schlüssel, kein Echtgeld
    assert re.search(r"retention-days: \d+", text)


def test_tick_module_needs_no_window_library():
    import subprocess
    import sys
    code = ("import sys, traid.tick, traid.cli; sys.exit(1 if 'tkinter' in sys.modules else 0)")
    assert subprocess.run([sys.executable, "-c", code], cwd=ROOT).returncode == 0


def test_hashes_unchanged():
    from traid.config import effective_config
    assert AppConfig().legacy_hash() == "6d023d8e36e27018"
    assert effective_config(AppConfig()).legacy_hash() == "230b56ff1ed8ddf2"
