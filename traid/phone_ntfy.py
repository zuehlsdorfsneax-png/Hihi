"""Handy-Befehle über ntfy – ohne VPN, ohne offenen Port am Server.

TRAID liest auf dem Server das ntfy-Thema mit, auf das es auch seine Nachrichten schickt. In der ntfy-App (oder im
Browser unter ``https://ntfy.sh/<thema>``) schreibst du einfach ein Wort in dasselbe Thema:

============  ==========================================================================================
``status``    aktuellen Stand schicken (Wert, plus/minus, Bestand)
``pause``     Autopilot anhalten – Bestand bleibt; gilt auch nach einem Neustart des Servers
``weiter``    fortsetzen – nur Simulation. Echtes Geld startet nie vom Handy aus (nur direkt am Server)
``stumm``     Nachrichten aus (Antworten auf Befehle kommen trotzdem)
``laut``      Nachrichten wieder an
``NOTAUS``    in GROSSBUCHSTABEN: offene Aufträge stornieren und TRAIDs eigene Bestände verkaufen; TRAID bleibt
              danach aus, bis es am Server wieder freigegeben wird
``hilfe``     diese Liste
============  ==========================================================================================

Nachrichten von TRAID selbst haben immer einen Titel und werden nicht als Befehl gelesen. Der Themenname ist wie ein
Passwort: Wer ihn kennt, kann mitlesen und diese Befehle schicken – Geld abheben oder echtes Geld starten geht so nie.
"""
from __future__ import annotations

import json
import logging
import re
import time
from collections import deque

from .net import HttpClient, HttpError

log = logging.getLogger("traid.phone")

POLL_SECONDS = 20

WORDS = {
    "status": "status", "stand": "status", "wie": "status", "depot": "status",
    "pause": "pause", "anhalten": "pause", "stopp": "pause", "stop": "pause", "halt": "pause",
    "weiter": "resume", "fortsetzen": "resume", "start": "resume", "starten": "resume",
    "stumm": "notify_off", "leise": "notify_off", "ruhe": "notify_off",
    "laut": "notify_on", "ton": "notify_on",
    "hilfe": "help", "help": "help", "befehle": "help",
}

HELP = ("Befehle (einfach ins Thema schreiben): status · pause · weiter (nur Simulation) · stumm · laut · NOTAUS "
        "(in Großbuchstaben: alles von TRAID verkaufen und aus).")


def parse_command(text: str | None) -> str | None:
    """Erstes Wort → Befehl. NOTAUS nur in Großbuchstaben (kein Versehen). None = kein Befehl."""
    raw = (text or "").strip()
    if not raw:
        return None
    if raw.split()[0].strip(".!") == "NOTAUS":
        return "kill"
    words = re.sub(r"[^\wäöüß]", " ", raw.lower()).split()
    return WORDS.get(words[0]) if words else None


class NtfyCommands:
    """Liest neue Nachrichten im ntfy-Thema (alle ``POLL_SECONDS``) und liefert Befehle; antwortet im selben Thema."""

    def __init__(self, cfg, http: HttpClient | None = None, clock=time.time):
        n = cfg.notify
        self.server = (n.ntfy_server or "https://ntfy.sh").rstrip("/")
        self.topic = n.ntfy_topic or ""
        self.http = http or HttpClient(timeout=20, retries=0)
        self.since = int(clock())                # nur Nachrichten ab jetzt – alte Befehle nie nachholen
        self.seen: deque[str] = deque(maxlen=500)   # schon gelesene Nachrichten (nie doppelt ausführen)
        self.error: str | None = None

    @property
    def active(self) -> bool:
        return bool(self.topic) and len(self.topic) >= 6

    def poll(self) -> list[tuple[str | None, str]]:
        """[(Befehl oder None, Text)] aller neuen Nachrichten ohne Titel (= von dir, nicht von TRAID)."""
        if not self.active:
            return []
        try:
            resp = self.http.request("GET", f"{self.server}/{self.topic}/json",
                                     params={"poll": "1", "since": self.since}, retry=False)
        except HttpError as exc:
            self.error = str(exc)
            return []
        self.error = None
        out = []
        for line in resp.body.decode("utf-8", "replace").splitlines():
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            if ev.get("event") != "message":
                continue
            msg_id = str(ev.get("id") or "")
            if msg_id in self.seen:
                continue
            if msg_id:
                self.seen.append(msg_id)
            try:
                self.since = max(self.since, int(ev.get("time") or 0))   # Zeitstempel statt ID: robust, falls
            except (TypeError, ValueError):                                # der Server alte IDs vergessen hat
                pass
            if ev.get("title"):                 # TRAIDs eigene Nachrichten haben immer einen Titel
                continue
            text = str(ev.get("message") or "")
            out.append((parse_command(text), text))
        return out

    def reply(self, title: str, text: str, priority: int = 3) -> None:
        """Antwort im selben Thema – auch wenn Nachrichten stumm sind (du hast ja gefragt)."""
        if not self.active:
            return
        try:
            self.http.request("POST", self.server + "/", json_body={
                "topic": self.topic, "title": title[:120], "message": text[:3500], "priority": int(priority)},
                retry=False)
        except HttpError as exc:
            log.warning("Antwort über ntfy nicht gesendet: %s", exc)


def status_text(info: dict) -> str:
    """Kurzer Stand für eine Handy-Nachricht (aus ``webapp.status_dict``)."""
    lines = [f"{info.get('value', '–')} · {info.get('change', '')}".strip(" ·"), info.get("state", "")]
    for h in (info.get("holdings") or [])[:8]:
        pnl = f" ({h['pnl']})" if h.get("pnl") else ""
        lines.append(f"• {h['name']}: {h['value']}{pnl}")
    if info.get("sleeves"):
        lines.append(info["sleeves"])
    events = info.get("events") or []
    if events:
        when, text = events[0]
        lines.append(f"Zuletzt: {when} {text}")
    return "\n".join(line for line in lines if line)
