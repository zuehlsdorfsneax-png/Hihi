"""Tagesbetrieb: TRAID wacht kurz auf, handelt einmal und schläft wieder – ohne eigenen Server.

`python -m traid --konto konto-1 tick` macht genau einen Durchgang:

1. Befehl vom Handy anwenden (``--aktion`` bzw. Umgebungsvariable ``TRAID_AKTION``): pause, weiter, stumm, laut.
2. Depot des Kontos laden (Kassenbuch geprüft – wie beim Neustart der Oberfläche).
3. Kurse holen und einen Handelsschritt machen (Tagesstrategien entscheiden nur an neuen Tageskerzen).
4. Stand als Text schreiben (``--status STATUS.md``, z. B. als Startseite eines privaten GitHub-Projekts) und
   Handy-Nachrichten senden (ntfy, Telegram, E-Mail – ohne Wiederholungen über die Läufe hinweg).

Gedacht für zeitgesteuerte Läufe, z. B. GitHub Actions in einem privaten Projekt (Vorlage: ``vorlagen/
tagesbetrieb``, Anleitung ``docs/TAGESBETRIEB.md``): kostenlos, ohne Kreditkarte, ohne VPN. Nur Simulation –
echtes Geld bleibt beim PC oder eigenen Server (ECHTGELD-Bestätigung, PIN, Budget-Deckel).
"""
from __future__ import annotations

import json
import logging
import os
import re
from datetime import date, datetime
from pathlib import Path

from .config import active_account, app_home, effective_config, load_config, save_config

log = logging.getLogger("traid.tick")

STATE_FILE = "tagesbetrieb.json"
REPEAT_HOURS = 20          # gleiche Nachricht frühestens nach so vielen Stunden noch einmal
MAX_MESSAGES = 12          # Obergrenze je Lauf (z. B. nach langer Pause viele Käufe auf einmal)

#: Wörter, die vom Handy kommen dürfen (Issue-Kommentar oder „Run workflow“) → Befehl
ACTIONS = {
    "": "run", "jetzt": "run", "lauf": "run", "status": "run", "stand": "run", "run": "run",
    "pause": "pause", "anhalten": "pause", "stopp": "pause", "stop": "pause", "halt": "pause",
    "weiter": "resume", "fortsetzen": "resume", "start": "resume", "starten": "resume", "resume": "resume",
    "stumm": "notify_off", "leise": "notify_off", "ruhe": "notify_off",
    "laut": "notify_on", "nachrichten": "notify_on", "ton": "notify_on",
}
REPLIES = {
    "run": "Lauf erledigt.",
    "pause": "⏸ Autopilot angehalten. Der Bestand bleibt, Kurse werden weiter verfolgt. Fortsetzen mit „weiter“.",
    "resume": "▶️ Autopilot arbeitet wieder.",
    "notify_off": "🔕 Handy-Nachrichten sind stumm. Wieder an mit „laut“.",
    "notify_on": "🔔 Handy-Nachrichten sind wieder an.",
}


def parse_action(text: str | None) -> str | None:
    """Erstes Wort eines Kommentars → Befehl („Pause bitte!“ → pause). None = unbekannt."""
    word = re.sub(r"[^\wäöüß]", " ", (text or "").strip().lower()).split()
    return ACTIONS.get(word[0] if word else "")


def _state_path() -> Path:
    return app_home() / STATE_FILE


def load_state() -> dict:
    try:
        data = json.loads(_state_path().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_state(state: dict) -> None:
    path = _state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=1, ensure_ascii=False, sort_keys=True), encoding="utf-8")


class Collector:
    """Ereignisse eines Laufs sammeln: Konsole, Nachrichten fürs Handy, Hinweise für die Statusseite."""

    def __init__(self, cfg, printer=print):
        from .notify import Notifier
        self.notifier = Notifier(cfg, start_thread=False) if cfg.notify.channel else None
        if self.notifier is not None and self.notifier.error:
            printer(f"Benachrichtigung nicht aktiv: {self.notifier.error}")
        self.printer = printer
        self.messages = []
        self.notes: list[str] = []

    def __call__(self, ev) -> None:
        self.printer(f"{ev.ts.astimezone():%d.%m. %H:%M:%S} [{ev.level:5}] {ev.message}")
        if ev.level in ("warn", "error") and ev.message not in self.notes:
            self.notes.append(ev.message)
        if self.notifier is not None and self.notifier.channel is not None:
            try:
                msg = self.notifier.message_for(ev)
            except Exception:                              # Benachrichtigung darf den Lauf nie stören
                log.exception("Benachrichtigung konnte nicht erstellt werden")
                msg = None
            if msg is not None:
                self.messages.append(msg)

    def send(self, state: dict, muted: bool, now: datetime) -> int:
        """Nachrichten synchron senden (der Lauf endet gleich), Wiederholungen aus früheren Läufen auslassen."""
        if self.notifier is None or self.notifier.channel is None or muted:
            return 0
        sent_before = {k: v for k, v in (state.get("sent") or {}).items()
                       if _age_hours(v, now) is not None and _age_hours(v, now) < REPEAT_HOURS}
        count = 0
        for msg in self.messages:
            key = f"{msg.title}|{msg.text}"[:300]
            if key in sent_before or count >= MAX_MESSAGES:
                continue
            try:
                self.notifier.channel.send(msg)
            except Exception as exc:                       # Netz o. ä.: beim nächsten Lauf nicht nachholen
                self.printer(f"Nachricht nicht gesendet: {exc}")
                continue
            sent_before[key] = now.isoformat()
            count += 1
        state["sent"] = sent_before
        return count


def _age_hours(stamp: str, now: datetime) -> float | None:
    try:
        return (now - datetime.fromisoformat(stamp)).total_seconds() / 3600
    except (TypeError, ValueError):
        return None


def apply_action(action: str, state: dict, cfg) -> str:
    """Befehl dauerhaft merken (Pause im Zustand, Stummschalten in den Einstellungen des Kontos)."""
    if action == "pause":
        state["paused"] = True
    elif action == "resume":
        state["paused"] = False
    elif action in ("notify_on", "notify_off"):
        cfg.notify.paused = action == "notify_off"
        fresh = load_config()                     # nur das Stummschalten speichern, sonst nichts verändern
        fresh.notify.paused = cfg.notify.paused
        save_config(fresh)
    return REPLIES[action]


def status_markdown(cfg, snap, account, *, paused: bool, notes: list[str], now: datetime,
                    github: bool = False, ok: bool = True) -> str:
    """Statusseite für das Handy (Markdown – z. B. Startseite eines privaten GitHub-Projekts)."""
    from .webapp import status_dict
    info = status_dict(cfg, snap, account, where="Tagesbetrieb")
    name = info["account"]
    lines = [f"# 📈 TRAID – {name}", ""]
    if snap is None:
        lines += ["**Noch kein Stand** – der erste Lauf konnte keine Kurse laden.", ""]
    else:
        from .summary import money_lines
        lines += [f"## {info['value']}", "", info["change"], ""]
        day = money_lines(snap, account).get("recent")
        if day:
            lines += [day.replace("Heute:", "Heute bisher:"), ""]
    state = "⏸ **angehalten** (Befehl „pause“) – Bestand bleibt, Kurse werden verfolgt" if paused else \
        "✅ **arbeitet**"
    lines.append(f"**Autopilot:** {state}  ")
    lines.append("**Handy-Nachrichten:** " + _notify_text(cfg) + "  ")
    stage = _stage_name(cfg)
    lines.append(f"**Stand:** {now.astimezone():%d.%m.%Y %H:%M} Uhr · {info['kind']} (virtuelles Geld)"
                 + (f" · {stage}" if stage else ""))
    if not ok:
        lines += ["", "⚠️ **Kurse konnten diesmal nicht geladen werden** – der nächste Lauf versucht es erneut."]
    if info.get("sleeves"):
        lines += ["", info["sleeves"]]
    if info["holdings"]:
        lines += ["", "### Bestand", "", "| Wert | Betrag | Ergebnis |", "|---|---:|---:|"]
        for h in info["holdings"]:
            lines.append(f"| {_cell(h['name'])}<br><sub>{_cell(h['where'])}</sub> | {_cell(h['value'])} | "
                         f"{_cell(h['pnl']) or '–'} |")
    if snap is not None and snap.recent_fills:
        from .summary import event_sentences
        lines += ["", "### Letzte Käufe und Verkäufe", ""]
        lines += [f"- {when}: {_cell(text)}" for when, text in event_sentences(snap, 6, absolute=True)]
    if notes:
        lines += ["", "### Hinweise aus diesem Lauf", ""]
        lines += [f"- {_cell(n)}" for n in notes[:8]]
    if github:
        lines += ["", "### Vom Handy bedienen", "",
                  "Im Thema **„TRAID bedienen“** (Reiter *Issues*) einen Kommentar mit einem Wort schreiben – "
                  "die Antwort kommt nach etwa 1–2 Minuten:", "",
                  "| Wort | Wirkung |", "|---|---|",
                  "| `pause` | Autopilot anhalten (Bestand bleibt) |",
                  "| `weiter` | Autopilot fortsetzen |",
                  "| `stumm` / `laut` | Handy-Nachrichten aus / an |",
                  "| `jetzt` | sofort einen Lauf machen und den Stand aktualisieren |", "",
                  "TRAID wacht von selbst mehrmals am Tag auf: nachts nach dem Krypto-Tagesschluss, vormittags "
                  "nach Börsenstart und abends nach Börsenschluss (Xetra)."]
    lines += ["", "<sub>Simulation mit virtuellem Geld. Gewinn ist nicht garantiert – Ergebnisse der "
                  "Vergangenheit sind keine Vorhersage.</sub>", ""]
    return "\n".join(lines)


def _notify_text(cfg) -> str:
    n = cfg.notify
    if not n.channel:
        return "aus (in den Einstellungen nicht eingerichtet)"
    where = {"ntfy": f"App „ntfy“, Thema `{n.ntfy_topic}`" if getattr(n, "ntfy_topic", "") else "App „ntfy“",
             "telegram": "Telegram", "email": "E-Mail"}.get(n.channel, n.channel)
    return ("🔕 stumm" if n.paused else "🔔 an") + f" ({where})"


def _cell(text) -> str:
    return str(text or "").replace("|", "/").replace("\n", " ").strip()


def _stage_name(cfg) -> str:
    try:
        from .config import RISK_PRESETS, matching_preset
        key = matching_preset(cfg.autopilot) if cfg.autopilot.assets else None
        return RISK_PRESETS[key]["name"] if key else ""
    except Exception:
        return ""


def run_tick(args) -> int:
    """Ein Durchgang – Rückgabe 0 auch bei Kursproblemen (Stand und Zustand werden trotzdem gespeichert)."""
    from .brokers.base import BrokerError
    from .cli import _account_run
    from .data.base import DataError
    from .engine import EngineState, TradingEngine
    from .factory import make_broker, make_calendar, make_data, open_store
    from .server import _account, _remember
    from .strategies import create_strategy

    raw = args.aktion if getattr(args, "aktion", None) is not None else os.environ.get("TRAID_AKTION", "")
    action = parse_action(raw)
    unknown = action is None
    cfg = load_config()
    if cfg.mode != "paper":
        print("Der Tagesbetrieb ist nur für Simulations-Konten (virtuelles Geld). Echtes Geld bleibt am PC oder "
              "auf dem eigenen Server – mit ECHTGELD-Bestätigung, PIN und Budget-Deckel.")
        return 3
    state = load_state()
    if unknown:
        reply = (f"🤔 Unbekannter Befehl „{raw.strip()[:40]}“ – möglich sind: pause, weiter, stumm, laut, jetzt. "
                 "Der Stand wurde trotzdem aktualisiert.")
        print(reply)
    else:
        reply = apply_action(action, state, cfg) if action != "run" else REPLIES["run"]
    cfg.autopilot.enabled = True
    cfg.broker = "simulator"
    eff = effective_config(cfg)
    errors = eff.validate()
    if errors:
        print("Konfigurationsfehler:\n  - " + "\n  - ".join(errors))
        return 2
    cal = make_calendar(eff)
    store = open_store(args.db)
    account_run = _account_run(store)
    if account_run is not None:
        eff.starting_cash = float(store.get_run(account_run)["starting_cash"])
    broker = make_broker(eff, cal)
    broker.connect()
    engine = TradingEngine(eff, broker, make_data(eff, cal), create_strategy(eff.strategy.name, eff.strategy.params),
                           store=store, calendar=cal, kill_file=app_home() / "STOP")
    collector = Collector(cfg, lambda line: print(line, flush=True))
    engine.listener = collector
    if account_run is not None:
        engine.resume_run(account_run, announce=False)
    else:
        engine.start_run()
        print(f"Neues Depot angelegt (Lauf {engine.run_id}).")
    account_id = active_account()
    if account_id:
        from .accounts import update_snapshot
        update_snapshot(account_id, seen=False, run_id=engine.run_id)
    paused = bool(state.get("paused"))
    engine.state = EngineState.PAUSED if paused else EngineState.RUNNING
    store.set_run_status(engine.run_id, "paused" if paused else "running")
    marker = store.get_checkpoint(engine.run_id, "tick_report_day")
    if marker:
        try:
            engine._report_day = date.fromisoformat(marker)   # Tages-/Wochenbericht über die Läufe hinweg
        except ValueError:
            pass
    ok = True
    try:
        engine.warmup()
    except Exception as exc:
        engine.emit("error", "data", f"Aufwärmphase fehlgeschlagen: {exc}")
    stop_file = next((f for f in (engine.kill_file, engine.global_kill_file) if f and f.exists()), None)
    if stop_file is not None:
        engine._do_kill(f"Not-Aus-Datei gefunden: {stop_file}")
    else:
        try:
            with engine._lock:
                engine.live_tick()
        except (DataError, BrokerError) as exc:
            ok = False
            engine.emit("warn", "data" if isinstance(exc, DataError) else "order", f"Abruf fehlgeschlagen: {exc}")
        except Exception as exc:
            ok = False
            log.exception("Unerwarteter Fehler im Tagesbetrieb")
            engine.emit("error", "system", f"Unerwarteter Fehler: {exc}")
    engine._flush_equity()
    engine._publish()
    if engine._report_day is not None:
        store.set_checkpoint(engine.run_id, "tick_report_day", engine._report_day.isoformat())
    _remember(engine)
    now = datetime.now().astimezone()
    snap = engine.snapshot()
    muted = bool(cfg.notify.paused)
    sent = collector.send(state, muted, now)
    state["last_run"] = now.isoformat(timespec="seconds")
    state["last_ok"] = ok
    save_state(state)
    github = os.environ.get("GITHUB_ACTIONS") == "true" or bool(getattr(args, "github", False))
    text = status_markdown(cfg, snap, _account(), paused=paused, notes=collector.notes, now=now, github=github,
                           ok=ok)
    if getattr(args, "status", None):
        Path(args.status).write_text(text, encoding="utf-8")
    if getattr(args, "antwort", None):
        from .money import fmt_money
        value = f" Depot: {fmt_money(snap.account.equity, snap.account.currency)}." if snap is not None else ""
        Path(args.antwort).write_text(reply + value + "\n", encoding="utf-8")
    print(f"Tagesbetrieb fertig – {'angehalten' if paused else 'Autopilot arbeitet'}, "
          f"{sent} Nachricht(en) gesendet.", flush=True)
    broker.close()
    store.close()
    return 0
