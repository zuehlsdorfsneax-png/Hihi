"""Server-Betrieb: TRAID rund um die Uhr ohne Oberfläche (z. B. auf einem kostenlosen Cloud-Server).

`python -m traid --konto konto-1 autopilot --web` startet:
* den Autopiloten des Kontos (Depot wird fortgesetzt – wie in der Oberfläche),
* die Handy-Seite (Mini-Übersicht, Autopilot anhalten/fortsetzen, Benachrichtigungen an/aus),
* die Benachrichtigungen (ntfy, Telegram, E-Mail) wie eingestellt.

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


def _handle(cmd: str, engine, cfg) -> None:
    if cmd == "pause":
        engine.pause()
        engine.emit("info", "system", "Autopilot über die Handy-Seite angehalten – Bestand bleibt, Kurse werden "
                                      "weiter verfolgt.")
    elif cmd == "resume" and cfg.mode == "paper":
        engine.resume()
        engine.emit("info", "system", "Autopilot über die Handy-Seite fortgesetzt.")
    elif cmd in ("notify_on", "notify_off"):
        cfg.notify.paused = cmd == "notify_off"    # wirkt sofort (Benachrichtigung liest dieselben Einstellungen)
        try:
            fresh = load_config()
            fresh.notify.paused = cfg.notify.paused
            save_config(fresh)
        except Exception:
            log.warning("Stummschalten nicht gespeichert", exc_info=True)


def serve(engine, cfg, args) -> None:
    """Rechenkern im Hintergrund, Handy-Befehle und Konto-Stand im Vordergrund – bis SIGTERM/SIGINT."""
    commands: "queue.Queue[str]" = queue.Queue()
    stop = threading.Event()

    def handle_signal(*_):
        stop.set()
        engine.stop(flatten=False, resumable=True)      # Programm beendet: beim nächsten Start fortsetzen
    signal.signal(signal.SIGINT, handle_signal)
    try:
        signal.signal(signal.SIGTERM, handle_signal)    # systemd stop / Neustart des Servers
    except (AttributeError, ValueError):
        pass
    phone = start_phone_page(engine, cfg, args, commands)
    worker = threading.Thread(target=engine.run_live, name="traid-engine", daemon=True)
    worker.start()
    last_meta = 0.0
    try:
        while worker.is_alive():
            worker.join(timeout=1.0)
            try:
                while True:
                    _handle(commands.get_nowait(), engine, cfg)
            except queue.Empty:
                pass
            if time.monotonic() - last_meta > 60:
                last_meta = time.monotonic()
                _remember(engine)
    finally:
        _remember(engine)
        if phone is not None:
            phone.stop()
