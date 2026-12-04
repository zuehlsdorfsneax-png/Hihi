"""Server-Betrieb: TRAID rund um die Uhr ohne Oberfläche (z. B. auf einem kostenlosen Cloud-Server).

`python -m traid --konto konto-1 autopilot --web` startet:
* den Autopiloten des Kontos (Depot wird fortgesetzt – wie in der Oberfläche),
* die Handy-Seite (Mini-Übersicht, Autopilot anhalten/fortsetzen, Benachrichtigungen an/aus),
* die Benachrichtigungen (ntfy, Telegram, E-Mail) wie eingestellt,
* Handy-Befehle über ntfy (``traid/phone_ntfy.py``): status, pause, weiter, stumm, laut, NOTAUS – ohne VPN und
  ohne offenen Port.

Eine Pause (Handy-Seite oder ntfy) gilt auch nach einem Neustart (Datei ``angehalten`` im Kontoordner). Nach einem
NOTAUS bleibt TRAID aus (Datei ``STOP``) und beendet sich mit Code 4 – der Dienst startet dann nicht neu, bis
``traid-weiter <konto>`` am Server ihn freigibt.

Läuft als Dienst (systemd, siehe `scripts/server_setup.sh` und `docs/SERVER.md`) und beendet sich sauber bei
SIGTERM/SIGINT – beim nächsten Start wird das Depot fortgesetzt. Der PC muss dafür nicht an sein.
"""
from __future__ import annotations

import logging
import os
import queue
import signal
import socket
import threading
import time

from .config import active_account, app_home, load_config, save_config

log = logging.getLogger("traid.server")

PAUSE_FLAG = "angehalten"          # im Kontoordner: Autopilot bleibt auch nach einem Neustart angehalten
STOPPED_EXIT = 4                   # Not-Aus: systemd startet den Dienst nicht neu (RestartPreventExitStatus=4)


def pause_flag():
    return app_home() / PAUSE_FLAG


def set_paused(paused: bool, why: str = "") -> None:
    flag = pause_flag()
    try:
        if paused:
            flag.write_text(why or "angehalten", encoding="utf-8")
        elif flag.exists():
            flag.unlink()
    except OSError:
        log.warning("Pause-Merker nicht gespeichert", exc_info=True)


def kill_files(engine) -> list:
    return [f for f in (getattr(engine, "kill_file", None), getattr(engine, "global_kill_file", None)) if f]


def _account():
    account_id = active_account()
    if not account_id:
        return None
    from .accounts import get_account
    return get_account(account_id)


def _remember(engine) -> None:
    """Stand für die Kontenauswahl merken (Wert, Gewinn) – wie das Fenster beim Schließen."""
    account_id = active_account()
    snap = engine.snapshot()
    if not account_id or snap is None:
        return
    try:
        from .accounts import update_snapshot
        update_snapshot(account_id, value=snap.account.equity, pnl=snap.account.net_pnl, seen=False)
    except Exception:
        log.debug("Konto-Stand nicht gespeichert", exc_info=True)


def phone_address(port: int, token: str) -> list[str]:
    """Mögliche Adressen der Handy-Seite: Tailscale-Name/-IP (falls vorhanden) und Netzwerk-IP."""
    from .webapp import local_ip
    hosts = []
    tail = os.environ.get("TRAID_PUBLIC_HOST", "").strip()
    if tail:
        hosts.append(tail)
    try:
        import subprocess
        out = subprocess.run(["tailscale", "ip", "-4"], capture_output=True, text=True, timeout=5)
        hosts += [line.strip() for line in out.stdout.splitlines() if line.strip()]
    except (OSError, subprocess.SubprocessError):
        pass
    hosts.append(local_ip())
    seen = []
    for h in hosts:
        if h not in seen:
            seen.append(h)
    return [f"http://{h}:{port}/?k={token}" for h in seen]


def start_phone_page(engine, cfg, args, commands: "queue.Queue[str]"):
    """Handy-Seite starten (Zugangscode bei Bedarf erzeugen und in den Einstellungen speichern)."""
    from .webapp import MobileServer, default_port, new_token, status_dict
    want = bool(getattr(args, "web", False)) or bool(cfg.web.enabled)
    if not want:
        return None
    if len(cfg.web.token or "") < 8:
        fresh = load_config()                      # nur Zugangscode/Einschalten speichern – keine Befehlszeilen-Werte
        fresh.web.enabled, fresh.web.token = True, new_token()
        save_config(fresh)
        cfg.web.enabled, cfg.web.token = True, fresh.web.token
    port = getattr(args, "web_port", None) or cfg.web.port or default_port(active_account())
    host = getattr(args, "web_host", None) or "0.0.0.0"
    where = f"Server {socket.gethostname()}"

    def status():
        return status_dict(cfg, engine.snapshot(), _account(), where=where)

    def command(cmd: str) -> tuple[bool, str]:
        snap = engine.snapshot()
        running = snap is not None and snap.state.name == "RUNNING"
        if cmd == "resume":
            if cfg.mode != "paper":
                return False, "Echtgeld und Demokonto nur direkt am Server starten – zur Sicherheit."
            if running:
                return True, "Der Autopilot arbeitet bereits."
        if cmd == "pause" and not running:
            return True, "Der Autopilot ist schon aus."
        commands.put(cmd)
        return True, {"pause": "Autopilot wird angehalten …", "resume": "Autopilot wird fortgesetzt …",
                      "notify_on": "Benachrichtigungen sind wieder an.",
                      "notify_off": "Benachrichtigungen sind stumm."}[cmd]

    server = MobileServer(port, cfg.web.token, status, command, host=host)
    ok, message = server.start()
    if not ok:
        print(f"Handy-Seite: {message}", flush=True)
        return None
    addresses = phone_address(server.port, cfg.web.token)
    note = app_home() / "handy-adresse.txt"
    try:
        note.write_text("Handy-Seite von TRAID (Adresse enthält den Zugangscode – nicht weitergeben):\n"
                        + "\n".join(addresses) + "\n", encoding="utf-8")
        os.chmod(note, 0o600)
    except OSError:
        pass
    print(f"Handy-Seite läuft auf Port {server.port}. Adresse steht in {note} "
          f"(auch: python -m traid --konto {active_account() or '…'} handy-adresse).", flush=True)
    return server


def _resume_hint() -> str:
    account = active_account() or "konto-1"
    return (f"Echtes Geld startet aus Sicherheitsgründen nie vom Handy. Am Server freigeben: sudo traid-weiter "
            f"{account} (Google Cloud Shell: gcloud compute ssh traid --zone us-central1-a -- sudo traid-weiter "
            f"{account}).")


def _handle(cmd: str, engine, cfg, reply=None, where: str = "Handy-Seite") -> None:
    """Befehl von der Handy-Seite oder aus ntfy ausführen. ``reply(titel, text)`` antwortet (nur ntfy)."""
    say = reply or (lambda *_a, **_k: None)
    if cmd == "pause":
        engine.pause()
        set_paused(True, f"über {where}")
        engine.emit("info", "system", f"Autopilot über {where} angehalten – Bestand bleibt, Kurse werden "
                                      "weiter verfolgt (gilt auch nach einem Neustart).")
        say("TRAID: angehalten", "⏸ Autopilot angehalten. Der Bestand bleibt, keine neuen Käufe oder Verkäufe."
            + (" Fortsetzen mit „weiter“." if cfg.mode == "paper" else " " + _resume_hint()))
    elif cmd == "resume":
        if cfg.mode == "paper":
            set_paused(False)
            engine.resume()
            engine.emit("info", "system", f"Autopilot über {where} fortgesetzt.")
            say("TRAID: arbeitet wieder", "▶️ Autopilot arbeitet wieder.")
        else:
            say("TRAID: Echtgeld", _resume_hint())
    elif cmd in ("notify_on", "notify_off"):
        cfg.notify.paused = cmd == "notify_off"    # wirkt sofort (Benachrichtigung liest dieselben Einstellungen)
        try:
            fresh = load_config()
            fresh.notify.paused = cfg.notify.paused
            save_config(fresh)
        except Exception:
            log.warning("Stummschalten nicht gespeichert", exc_info=True)
        say("TRAID: Nachrichten", "🔕 Nachrichten sind stumm (Antworten auf Befehle kommen trotzdem). Wieder an "
                                  "mit „laut“." if cfg.notify.paused else "🔔 Nachrichten sind wieder an.")
    elif cmd == "kill":
        why = f"NOTAUS über {where}"
        for f in kill_files(engine)[:1]:              # Konto-Datei: bleibt aus, auch nach Neustarts
            try:
                f.write_text(why + "\n", encoding="utf-8")
            except OSError:
                log.warning("Not-Aus-Datei nicht geschrieben", exc_info=True)
        engine.kill()
        say("TRAID: NOTAUS", "🛑 NOTAUS ausgelöst: offene Aufträge werden storniert, TRAIDs eigene Bestände "
                             "verkauft. TRAID bleibt aus, auch nach einem Neustart. Wieder freigeben am Server: "
                             f"sudo traid-weiter {active_account() or 'konto-1'}", 5)
    elif cmd == "status":
        from .phone_ntfy import status_text
        from .webapp import status_dict
        info = status_dict(cfg, engine.snapshot(), _account(), where=f"Server {socket.gethostname()}")
        say(f"TRAID: Stand {info.get('account', '')}".strip(), status_text(info), 2)
    elif cmd == "help":
        from .phone_ntfy import HELP
        say("TRAID: Befehle", HELP, 2)


def _ntfy_listener(cfg, commands: "queue.Queue", stop: threading.Event):
    """Hintergrund: neue Nachrichten im ntfy-Thema lesen und als Befehle einreihen."""
    from .phone_ntfy import POLL_SECONDS, NtfyCommands
    if cfg.notify.channel != "ntfy" or not cfg.notify.ntfy_topic:
        return None
    listener = NtfyCommands(cfg)

    def loop():
        while not stop.wait(POLL_SECONDS):
            for cmd, text in listener.poll():
                commands.put(("ntfy", cmd or "help", text))
    thread = threading.Thread(target=loop, name="traid-ntfy-befehle", daemon=True)
    thread.start()
    marker = app_home() / "ntfy-hilfe-gesendet"
    if not marker.exists():                          # einmalig erklären, wie man vom Handy bedient
        from .phone_ntfy import HELP
        listener.reply("TRAID: vom Handy bedienen", "Schreib ein Wort in dieses Thema – " + HELP, 3)
        try:
            marker.write_text("ja", encoding="utf-8")
        except OSError:
            pass
    print("Handy-Befehle über ntfy: aktiv (status, pause, weiter, stumm, laut, NOTAUS).", flush=True)
    return listener


def serve(engine, cfg, args) -> int:
    """Rechenkern im Hintergrund, Handy-Befehle und Konto-Stand im Vordergrund – bis SIGTERM/SIGINT.
    Rückgabe 0, nach einem Not-Aus ``STOPPED_EXIT`` (Dienst nicht neu starten)."""
    commands: "queue.Queue" = queue.Queue()
    stop = threading.Event()

    def handle_signal(*_):
        stop.set()
        engine.stop(flatten=False, resumable=True)      # Programm beendet: beim nächsten Start fortsetzen
    signal.signal(signal.SIGINT, handle_signal)
    try:
        signal.signal(signal.SIGTERM, handle_signal)    # systemd stop / Neustart des Servers
    except (AttributeError, ValueError):
        pass
    if pause_flag().exists():
        engine.pause()                                  # wird vor dem ersten Handelsschritt ausgeführt
        print("Autopilot ist angehalten (Pause vom Handy) – Bestand bleibt, keine neuen Aufträge.", flush=True)
    phone = start_phone_page(engine, cfg, args, commands)
    listener = _ntfy_listener(cfg, commands, stop)
    worker = threading.Thread(target=engine.run_live, name="traid-engine", daemon=True)
    worker.start()
    last_meta = 0.0
    try:
        while worker.is_alive():
            worker.join(timeout=1.0)
            try:
                while True:
                    item = commands.get_nowait()
                    if isinstance(item, tuple):         # aus ntfy: mit Antwort
                        _, cmd, _text = item
                        _handle(cmd, engine, cfg, reply=listener.reply if listener else None, where="ntfy")
                    else:
                        _handle(item, engine, cfg)
            except queue.Empty:
                pass
            if time.monotonic() - last_meta > 60:
                last_meta = time.monotonic()
                _remember(engine)
    finally:
        stop.set()
        _remember(engine)
        if phone is not None:
            phone.stop()
    if any(f.exists() for f in kill_files(engine)):
        print("Not-Aus aktiv – TRAID bleibt aus, bis es freigegeben wird (Datei STOP löschen bzw. traid-weiter).",
              flush=True)
        return STOPPED_EXIT
    return 0
