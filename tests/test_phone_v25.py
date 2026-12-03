"""Version 2.5: Handy-Webseite (Zugangscode, Status, Befehle), E-Mail-Benachrichtigung, Stummschalten."""
import json
import os
import urllib.error
import urllib.request

import pytest

from traid import notify
from traid.config import AppConfig, config_from_dict
from traid.webapp import MobileServer, default_port, new_token


def _get(url, data=None):
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"} if data else {})
    with urllib.request.urlopen(req, timeout=5) as resp:
        return resp.status, resp.read().decode("utf-8")


@pytest.fixture
def server():
    calls = []

    def command(cmd):
        calls.append(cmd)
        return True, f"ok {cmd}"
    srv = MobileServer(0, "geheim-12345", lambda: {"account": "Depot", "value": "1.000,00 €"}, command,
                       host="127.0.0.1")
    ok, url = srv.start()
    assert ok and srv.running and srv.port > 0
    yield srv, calls
    srv.stop()
    assert not srv.running


def test_web_server_needs_access_code(server):
    srv, _ = server
    base = f"http://127.0.0.1:{srv.port}"
    for path in ("/", "/api/status", "/api/status?k=falsch"):
        with pytest.raises(urllib.error.HTTPError) as err:
            _get(base + path)
        assert err.value.code == 403
    status, body = _get(base + "/?k=geheim-12345")
    assert status == 200 and "<title>TRAID</title>" in body and "textContent" in body
    status, body = _get(base + "/api/status?k=geheim-12345")
    assert json.loads(body) == {"account": "Depot", "value": "1.000,00 €"}


def test_web_commands_only_known_ones(server):
    srv, calls = server
    url = f"http://127.0.0.1:{srv.port}/api/cmd?k=geheim-12345"
    status, body = _get(url, json.dumps({"cmd": "notify_off"}).encode())
    assert status == 200 and json.loads(body)["message"] == "ok notify_off"
    with pytest.raises(urllib.error.HTTPError) as err:
        _get(url, json.dumps({"cmd": "live_start"}).encode())       # gibt es nicht – nie Echtgeld per Handy
    assert err.value.code == 400
    with pytest.raises(urllib.error.HTTPError) as err:
        _get(url.replace("geheim-12345", "x"), json.dumps({"cmd": "pause"}).encode())
    assert err.value.code == 403
    assert calls == ["notify_off"]


def test_second_server_on_same_port_is_refused(server):
    srv, _ = server
    other = MobileServer(srv.port, "anderer-code-1", dict, lambda c: (True, ""), host="127.0.0.1")
    ok, message = other.start()
    assert not ok and "belegt" in message and not other.running


def test_token_and_port_rules():
    assert len(new_token()) >= 12 and new_token() != new_token()
    assert default_port("konto-1") == 8765 and default_port("konto-3") == 8767 and default_port(None) == 8765
    with pytest.raises(ValueError):
        MobileServer(8765, "kurz", dict, lambda c: (True, ""))


def test_web_settings_do_not_change_trading_hash():
    cfg = AppConfig()
    before = cfg.config_hash()
    cfg.web.enabled, cfg.web.token, cfg.notify.paused = True, "abcdefghijkl", True
    assert cfg.config_hash() == before and cfg.legacy_hash() == "6d023d8e36e27018"
    assert config_from_dict(cfg.to_dict()).web.token == "abcdefghijkl"


class FakeSMTP:
    sent = []

    def __init__(self, server, port):
        self.server, self.port = server, port

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def login(self, user, password):
        self.user = user

    def send_message(self, mail):
        FakeSMTP.sent.append((self.server, self.port, self.user, mail["To"], mail["Subject"]))


def test_email_goes_to_self_when_no_recipient(monkeypatch):
    cfg = AppConfig()
    cfg.notify.channel, cfg.notify.email_server, cfg.notify.email_user = "email", "smtp.example.org", "ich@example.org"
    monkeypatch.setattr(notify, "get_secret", lambda name: "pw" if name == notify.EMAIL_PASSWORD else None)
    channel = notify.make_channel(cfg)
    assert channel.recipient == "ich@example.org" and channel.port == 587
    channel.smtp_factory = FakeSMTP
    FakeSMTP.sent.clear()
    channel.send(notify.Message("TRAID: Test", "Hallo", 3, ()))
    assert FakeSMTP.sent == [("smtp.example.org", 587, "ich@example.org", "ich@example.org", "TRAID: Test")]


def test_muted_notifications_send_nothing():
    sent = []

    class Channel:
        name = "test"

        def send(self, msg):
            sent.append(msg)
    cfg = AppConfig()
    cfg.notify.channel, cfg.notify.paused = "ntfy", True
    n = notify.Notifier(cfg, channel=Channel())
    from datetime import datetime, timezone
    from traid.models import Event
    n.on_event(Event(datetime.now(timezone.utc), "error", "system", "Fehler"))
    assert sent == []


tk = pytest.importorskip("tkinter")
needs_display = pytest.mark.skipif(not os.environ.get("DISPLAY") and os.name != "nt", reason="kein Bildschirm")


@needs_display
def test_app_web_commands_run_in_ui_thread(tmp_home, monkeypatch):
    from traid import accounts as acc
    from traid import config as config_mod
    from traid.config import set_active_account
    from traid.controller import Controller
    from traid.storage import Store
    from traid.ui.app import TraidApp
    from traid.webapp import build_status
    monkeypatch.setattr(config_mod, "_ACTIVE_ACCOUNT", [None])
    sim = acc.create_account("Sim", "paper", 1000)
    acc.update_snapshot(sim.id, seen=False, needs_setup=False)
    live = acc.create_account("Echt", "live")
    set_active_account(sim.id)
    try:
        app = TraidApp(Controller(store=Store()), account=acc.get_account(sim.id))
    except tk.TclError as exc:
        pytest.skip(f"Tk nicht nutzbar: {exc}")
    try:
        status = build_status(app)
        assert status["account"] == "Sim" and status["kind"] == "Simulation" and status["can_resume"]
        assert app._web_command("notify_off") == (True, "Benachrichtigungen sind stumm.")
        app._handle_web()
        assert app.controller.cfg.notify.paused is True
        view = app.views["settings"]
        assert view.v["nt_paused"].get() is True

        def shown(channel):
            return {w.winfo_manager() for w in view._nt_fields[channel]}
        for label, channel in (("E-Mail", "email"), ("Telegram-Bot", "telegram"), ("E-Mail", "email")):
            view.v["nt_channel"].set(label)
            view._show_channel_fields()                               # nur Felder des gewählten Kanals
            assert all(shown(c) == ({"grid"} if c == channel else {""}) for c in ("ntfy", "telegram", "email"))
        app.controller.cfg.mode = "live"
        ok, message = app._web_command("resume")
        assert not ok and "nur am PC" in message                     # Echtgeld nie übers Handy starten
        app.controller.cfg.mode = "paper"
        app.controller.cfg.web.enabled, app.controller.cfg.web.token = True, "abcdefghijkl"
        app.controller.cfg.web.port = 0
        monkeypatch.setattr("traid.webapp.default_port", lambda _: 0)
        ok, url = app.restart_web()
        assert ok and app.web.running and "k=abcdefghijkl" in url
    finally:
        app._close_account()
    assert app.web is None
    assert live.mode == "live"
