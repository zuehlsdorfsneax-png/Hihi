"""Benachrichtigungen aufs Handy: ntfy.sh (ohne Konto), Telegram-Bot oder E-Mail.

* **ntfy**: App „ntfy“ installieren, ein Thema abonnieren (z. B. ``traid-k7x2m9q4``) und denselben Namen in
  TRAID eintragen. Der Themenname ist wie ein Passwort – wer ihn kennt, kann mitlesen. TRAID schlägt einen
  zufälligen Namen vor.
* **Telegram**: Bot bei @BotFather anlegen, Token in TRAID speichern (Windows-Anmeldeinformationsverwaltung,
  nie in einer Datei), dem Bot „/start“ schreiben, dann „Chat suchen“.
* **E-Mail**: SMTP-Server deines Postfachs (z. B. smtp.gmail.com, Port 587). Das Passwort liegt im Schlüsselbund;
  bei Gmail/Outlook mit Zwei-Faktor-Anmeldung ein App-Passwort verwenden.

Gesendet wird in einem eigenen Hintergrund-Thread: Netzprobleme verzögern oder stören den Handel nie.
Höchstens 30 Nachrichten pro Stunde; gleiche Meldungen innerhalb von 10 Minuten nur einmal.
"""
from __future__ import annotations

import logging
import queue
import secrets
import threading
import time
from collections import deque
from dataclasses import dataclass

from .credentials import get_secret
from .net import HttpClient, HttpError

log = logging.getLogger("traid.notify")

TELEGRAM_TOKEN = "TELEGRAM_BOT_TOKEN"
EMAIL_PASSWORD = "EMAIL_PASSWORD"
MAX_PER_HOUR = 30
DEDUP_SECONDS = 600


def random_topic() -> str:
    return "traid-" + secrets.token_hex(6)


@dataclass
class Message:
    title: str
    text: str
    priority: int = 3          # 1 (leise) … 5 (dringend)
    tags: tuple = ()


class Channel:
    name = "aus"

    def send(self, msg: Message) -> None:
        raise NotImplementedError


class NtfyChannel(Channel):
    name = "ntfy"

    def __init__(self, server: str, topic: str, http: HttpClient | None = None):
        if not topic or len(topic) < 6:
            raise ValueError("ntfy: Thema fehlt oder ist zu kurz (mind. 6 Zeichen, besser zufällig)")
        self.server = (server or "https://ntfy.sh").rstrip("/")
        self.topic = topic.strip()
        self.http = http or HttpClient(timeout=10, retries=1)

    def send(self, msg: Message) -> None:
        # JSON-Veröffentlichung: Umlaute in Titel und Text funktionieren zuverlässig
        self.http.request("POST", self.server + "/", json_body={
            "topic": self.topic, "title": msg.title[:120], "message": msg.text[:3500],
            "priority": int(msg.priority), "tags": list(msg.tags)}, retry=False)


class TelegramChannel(Channel):
    name = "telegram"
    API = "https://api.telegram.org"

    def __init__(self, token: str | None, chat_id: str, http: HttpClient | None = None):
        if not token:
            raise ValueError("Telegram: Bot-Token fehlt (Einstellungen → Benachrichtigungen)")
        if not str(chat_id).strip():
            raise ValueError("Telegram: Chat-ID fehlt – dem Bot „/start“ schreiben und „Chat suchen“ drücken")
        self.token = token
        self.chat_id = str(chat_id).strip()
        self.http = http or HttpClient(timeout=10, retries=1)

    def send(self, msg: Message) -> None:
        text = f"{msg.title}\n{msg.text}" if msg.title else msg.text
        self.http.request("POST", f"{self.API}/bot{self.token}/sendMessage", json_body={
            "chat_id": self.chat_id, "text": text[:4000], "disable_web_page_preview": True,
            "disable_notification": msg.priority <= 2}, retry=False)

    def find_chats(self) -> list[tuple[str, str]]:
        """Chats, die dem Bot zuletzt geschrieben haben: [(chat_id, Name)]."""
        data = self.http.get_json(f"{self.API}/bot{self.token}/getUpdates") or {}
        out: dict[str, str] = {}
        for upd in data.get("result", []):
            chat = (upd.get("message") or upd.get("channel_post") or {}).get("chat") or {}
            if "id" in chat:
                name = chat.get("title") or " ".join(filter(None, [chat.get("first_name"), chat.get("last_name")]))
                out[str(chat["id"])] = name or chat.get("username") or "?"
        return list(out.items())


class EmailChannel(Channel):
    """E-Mail über den SMTP-Server des eigenen Postfachs (verschlüsselt: STARTTLS auf 587 oder SSL auf 465)."""
    name = "email"

    def __init__(self, server: str, port: int, user: str, password: str | None, recipient: str,
                 smtp_factory=None):
        if not (server or "").strip():
            raise ValueError("E-Mail: SMTP-Server fehlt (z. B. smtp.gmail.com)")
        if "@" not in (recipient or ""):
            raise ValueError("E-Mail: Empfänger-Adresse fehlt")
        if not password:
            raise ValueError("E-Mail: Passwort fehlt – bei Gmail/Outlook ein App-Passwort anlegen und speichern")
        self.server, self.port = server.strip(), int(port or 587)
        self.user, self.password, self.recipient = (user or recipient).strip(), password, recipient.strip()
        self.smtp_factory = smtp_factory

    def send(self, msg: Message) -> None:
        import smtplib
        import ssl
        from email.message import EmailMessage
        mail = EmailMessage()
        mail["Subject"] = msg.title[:150] or "TRAID"
        mail["From"] = self.user
        mail["To"] = self.recipient
        mail.set_content(msg.text[:20000])
        context = ssl.create_default_context()
        if self.smtp_factory is not None:
            smtp = self.smtp_factory(self.server, self.port)
        elif self.port == 465:
            smtp = smtplib.SMTP_SSL(self.server, self.port, context=context, timeout=15)
        else:
            smtp = smtplib.SMTP(self.server, self.port, timeout=15)
        with smtp:
            if self.port != 465 and self.smtp_factory is None:
                smtp.starttls(context=context)
            smtp.login(self.user, self.password)
            smtp.send_message(mail)


def make_channel(cfg, http: HttpClient | None = None) -> Channel | None:
    n = cfg.notify
    if n.channel == "ntfy":
        return NtfyChannel(n.ntfy_server, n.ntfy_topic, http)
    if n.channel == "telegram":
        return TelegramChannel(get_secret(TELEGRAM_TOKEN), n.telegram_chat_id, http)
    if n.channel == "email":
        return EmailChannel(n.email_server, n.email_port, n.email_user, get_secret(EMAIL_PASSWORD),
                            n.email_to or n.email_user)              # leer = an dich selbst
    return None


class Notifier:
    """Filtert Ereignisse und verschickt sie im Hintergrund."""

    def __init__(self, cfg, channel: Channel | None = None, start_thread: bool = True,
                 clock=time.monotonic):
        self.cfg = cfg
        self.clock = clock
        self.error: str | None = None
        try:
            self.channel = channel if channel is not None else make_channel(cfg)
        except ValueError as exc:
            self.channel, self.error = None, str(exc)
        self._queue: "queue.Queue[Message | None]" = queue.Queue(maxsize=200)
        self._sent: deque[float] = deque()
        self._recent: dict[str, float] = {}
        self._thread = None
        if self.channel is not None and start_thread:
            self._thread = threading.Thread(target=self._worker, name="traid-notify", daemon=True)
            self._thread.start()

    @property
    def active(self) -> bool:
        return self.channel is not None

    # ------------------------------------------------------------------ Filter
    def message_for(self, ev) -> Message | None:
        n = self.cfg.notify
        data = getattr(ev, "data", None) or {}
        if data.get("kind") == "daily_report":
            if not n.daily_report:
                return None
            ccy = data.get("currency", "")
            from .money import D, fmt_money
            problems = data.get("problems") or []
            text = (f"Depot {fmt_money(D(data['equity']), ccy)} · heute {fmt_money(D(data['day_pnl']), ccy, True)}"
                    f" · seit Start {fmt_money(D(data['total_pnl']), ccy, True)}\n"
                    + (("Auffälligkeiten: " + "; ".join(problems)) if problems else "Keine Probleme."))
            return Message(f"TRAID Tagesbericht {data.get('day', '')}", text, 2 if not problems else 3,
                           ("bar_chart",))
        if data.get("kind") == "period_report":
            if not n.daily_report:
                return None
            from .money import D, fmt_money, fmt_pct
            ccy = data.get("currency", "")
            ret = f" ({fmt_pct(D(data['return']), True)})" if data.get("return") else ""
            return Message(f"TRAID {data.get('title', 'Bericht')}",
                           f"Ergebnis {fmt_money(D(data['result']), ccy, True)}{ret} · Depot "
                           f"{fmt_money(D(data['equity']), ccy)} · {data.get('trades', 0)} Käufe/Verkäufe", 2,
                           ("calendar",))
        if data.get("kind") == "alert":               # selbst gesetzter Alarm (Version 4.0): immer melden
            return Message("TRAID: Alarm", ev.message.replace("Alarm: ", ""), 4, ("bell",))
        if ev.category == "fill" and not ev.message.startswith("Ausgeführt:"):
            # Dividende oder Split (gleiche Kategorie, aber kein Kauf/Verkauf)
            if not n.trades:
                return None
            title = "TRAID: Dividende" if "Dividende" in ev.message else "TRAID: Kapitalmaßnahme"
            return Message(title, ev.message, 2, ("moneybag",))
        if ev.category == "fill":
            if not n.trades:
                return None
            buy = "Kauf" in ev.message.split("–")[0]
            return Message("TRAID: " + ("Kauf" if buy else "Verkauf"), ev.message.replace("Ausgeführt: ", ""), 3,
                           ("chart_with_upwards_trend" if buy else "chart_with_downwards_trend",))
        if n.problems and (ev.level == "error" or (ev.level == "warn" and ev.category in ("risk", "system"))):
            return Message("TRAID: Achtung" if ev.level == "warn" else "TRAID: Fehler", ev.message,
                           4 if ev.level == "error" else 3, ("warning",))
        return None

    def on_event(self, ev) -> None:
        if self.channel is None or getattr(self.cfg.notify, "paused", False):
            return                                   # aus oder vorübergehend stumm (Handy-Webseite)
        try:
            msg = self.message_for(ev)
        except Exception:      # Benachrichtigung darf nie den Handel stören
            log.exception("Benachrichtigung konnte nicht erstellt werden")
            return
        if msg is not None:
            self.push(msg)

    def push(self, msg: Message) -> bool:
        now = self.clock()
        key = msg.title + "|" + msg.text
        if now - self._recent.get(key, -1e9) < DEDUP_SECONDS:
            return False
        while self._sent and now - self._sent[0] > 3600:
            self._sent.popleft()
        if len(self._sent) >= MAX_PER_HOUR:
            return False
        self._recent[key] = now
        if len(self._recent) > 500:
            self._recent = {k: t for k, t in self._recent.items() if now - t < DEDUP_SECONDS}
        self._sent.append(now)
        try:
            self._queue.put_nowait(msg)
        except queue.Full:
            return False
        return True

    def _worker(self) -> None:
        while True:
            msg = self._queue.get()
            if msg is None:
                return
            try:
                self.channel.send(msg)
                self.error = None
            except (HttpError, OSError, ValueError) as exc:
                self.error = str(exc)
                log.warning("Benachrichtigung nicht gesendet: %s", exc)

    def close(self) -> None:
        if self._thread is not None:
            self._queue.put(None)


def send_test(cfg, http: HttpClient | None = None) -> tuple[bool, str]:
    """Sofort eine Testnachricht senden (blockiert kurz, für den Knopf in den Einstellungen)."""
    try:
        channel = make_channel(cfg, http)
        if channel is None:
            return False, "Keine Benachrichtigung ausgewählt."
        channel.send(Message("TRAID: Test", "Benachrichtigungen funktionieren.", 3, ("white_check_mark",)))
        return True, "Testnachricht gesendet – kommt sie auf dem Handy bzw. im Postfach an?"
    except Exception as exc:                         # Netz, SMTP-Anmeldung, fehlende Angaben – alles klar melden
        return False, f"Senden fehlgeschlagen: {exc}"
