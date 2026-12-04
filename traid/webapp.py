"""Handy-Webseite im Heimnetz: Mini-Übersicht, Benachrichtigungen an/aus, Autopilot anhalten/fortsetzen.

TRAID startet (nur wenn eingeschaltet) einen kleinen Webserver im eigenen Netz. Auf dem Handy im selben WLAN die
angezeigte Adresse öffnen, z. B. ``http://192.168.1.20:8765/?k=Zugangscode``. Mit „Zum Home-Bildschirm“ wirkt die Seite
auf dem iPhone wie eine App. Von unterwegs geht es z. B. mit Tailscale (kostenlos für private Nutzung).

Sicherheit:
* Jede Anfrage braucht den zufälligen Zugangscode (Vergleich in konstanter Zeit); ohne Code nur eine Fehlerseite.
* Die Seite zeigt nur Zahlen des Kontos – keine Schlüssel, keine PIN, keine Einstellungen.
* Erlaubt sind nur: Benachrichtigungen an/aus, Autopilot anhalten, bei Simulationen auch fortsetzen. Echtes Geld kann
  über die Seite NIE gestartet werden.
* Alle Befehle laufen über eine Warteschlange in die Oberfläche (dieselben Wege wie die Knöpfe im Fenster).
"""
from __future__ import annotations

import hmac
import json
import logging
import secrets
import socket
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

log = logging.getLogger("traid.web")

BASE_PORT = 8765
COMMANDS = ("pause", "resume", "notify_on", "notify_off")


def new_token() -> str:
    return secrets.token_urlsafe(9)          # 12 Zeichen, nicht zu erraten


def local_ip() -> str:
    """Adresse des PCs im Heimnetz (es wird nichts gesendet – nur die passende Netzwerkkarte bestimmt)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"


def default_port(account_id: str | None) -> int:
    try:
        return BASE_PORT + int((account_id or "konto-1").rsplit("-", 1)[1]) - 1
    except (ValueError, IndexError):
        return BASE_PORT


PAGE = """<!doctype html>
<html lang="de"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-title" content="TRAID">
<meta name="theme-color" content="#005fb8">
<link rel="manifest" href="manifest.json">
<title>TRAID</title>
<style>
:root{--bg:#f3f3f3;--panel:#fbfbfb;--fg:#1a1a1a;--muted:#5d5d5d;--pos:#0f7b0f;--neg:#c42b1c;--accent:#005fb8;
--line:#e5e5e5;--on-accent:#fff;color-scheme:light}
@media (prefers-color-scheme:dark){:root{--bg:#202020;--panel:#2b2b2b;--fg:#fff;--muted:#cfcfcf;--pos:#6ccb5f;
--neg:#ff99a4;--accent:#60cdff;--line:#3d3d3d;--on-accent:#000;color-scheme:dark}}
body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.4 -apple-system,"Segoe UI",Roboto,sans-serif}
main{max-width:560px;margin:0 auto;padding:16px}
.card{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:16px;margin-bottom:12px}
h1{font-size:15px;color:var(--muted);margin:0 0 4px;font-weight:600}
.big{font-size:36px;font-weight:600;margin:0}
.muted{color:var(--muted);font-size:14px}.pos{color:var(--pos)}.neg{color:var(--neg)}
.row{display:flex;justify-content:space-between;gap:12px;padding:8px 0;border-top:1px solid var(--line)}
.row:first-of-type{border-top:0}.num{text-align:right;white-space:nowrap}
button{width:100%;padding:14px;font-size:16px;border-radius:6px;border:1px solid var(--line);margin-top:8px;
background:var(--panel);color:var(--fg);font:inherit;font-weight:600;cursor:pointer}
button.main{background:var(--accent);color:var(--on-accent);border:0}button:disabled{opacity:.5}
</style></head><body><main>
<div class="card"><h1 id="name">TRAID</h1><p class="big" id="value">…</p><div id="change"></div>
<div class="muted" id="state"></div></div>
<div class="card"><h1>Was du hast</h1><div class="muted" id="sleeves"></div><div id="have">lädt …</div></div>
<div class="card"><h1>Was zuletzt passiert ist</h1><div id="events">lädt …</div></div>
<div class="card"><button class="main" id="ap"></button><button id="nt"></button>
<div class="muted" id="msg"></div></div>
<p class="muted">Aktualisiert sich alle 20 Sekunden. Gewinn ist nie garantiert.</p>
</main><script>
const k=new URLSearchParams(location.search).get("k")||"";
function el(t,c,x){const e=document.createElement(t);if(c)e.className=c;if(x!==undefined)e.textContent=x;return e}
function tone(v){return v>0?"pos":(v<0?"neg":"muted")}
let last=null;
async function load(){try{const r=await fetch("api/status?k="+encodeURIComponent(k));if(!r.ok)throw 0;
const d=await r.json();last=d;
document.getElementById("name").textContent=d.account+" · "+d.kind;
document.getElementById("value").textContent=d.value;
const ch=document.getElementById("change");ch.textContent=d.change;ch.className=tone(d.change_sign);
document.getElementById("state").textContent=d.state+" · "+d.markets+(d.where?" · läuft auf: "+d.where:"");
document.getElementById("sleeves").textContent=d.sleeves||"";
const have=document.getElementById("have");have.replaceChildren();
d.holdings.forEach(h=>{const row=el("div","row");const l=el("div");l.append(el("div","",h.name),el("div","muted",h.where));
const r=el("div","num");r.append(el("div","",h.value),el("div",tone(h.sign),h.pnl));row.append(l,r);have.append(row)});
if(!d.holdings.length)have.textContent="Noch nichts gekauft.";
const ev=document.getElementById("events");ev.replaceChildren();
d.events.forEach(e=>{const row=el("div","row");row.append(el("div","muted",e[0]),el("div","num",e[1]));ev.append(row)});
if(!d.events.length)ev.textContent="Noch keine Käufe oder Verkäufe.";
const ap=document.getElementById("ap");ap.textContent=d.trading?"Autopilot anhalten":"Autopilot fortsetzen";
ap.disabled=!d.trading&&!d.can_resume;
document.getElementById("nt").textContent=d.notify_paused?"Benachrichtigungen einschalten":"Benachrichtigungen stummschalten";
}catch(e){document.getElementById("state").textContent="Keine Verbindung zu TRAID (läuft der PC?)"}}
async function cmd(c){const r=await fetch("api/cmd?k="+encodeURIComponent(k),{method:"POST",
headers:{"Content-Type":"application/json"},body:JSON.stringify({cmd:c})});const d=await r.json().catch(()=>({}));
document.getElementById("msg").textContent=d.message||"";setTimeout(load,1500)}
document.getElementById("ap").onclick=()=>cmd(last&&last.trading?"pause":"resume");
document.getElementById("nt").onclick=()=>cmd(last&&last.notify_paused?"notify_on":"notify_off");
load();setInterval(load,20000);
</script></body></html>"""


class _Server(ThreadingHTTPServer):
    """Unter Windows exklusiv binden: sonst dürfte ein zweites Programm (oder Konto) denselben Port belegen und
    Anfragen abfangen (SO_REUSEADDR verhält sich dort anders als unter Linux)."""
    daemon_threads = True
    allow_reuse_address = not sys.platform.startswith("win")

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


class MobileServer:
    """Kleiner Webserver für die Handy-Seite. ``status_fn()`` liefert ein JSON-fähiges dict, ``command_fn(cmd)``
    (ok, Meldung) – beide werden aus dem Server-Thread aufgerufen."""

    def __init__(self, port: int, token: str, status_fn, command_fn, host: str = "0.0.0.0"):
        if not token or len(token) < 8:
            raise ValueError("Zugangscode fehlt oder ist zu kurz")
        self.port, self.token, self.host = int(port), token, host
        self.status_fn, self.command_fn = status_fn, command_fn
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    @property
    def running(self) -> bool:
        return self._server is not None

    def url(self) -> str:
        return f"http://{local_ip()}:{self.port}/?k={self.token}"

    def start(self) -> tuple[bool, str]:
        server_ref = self

        class Handler(BaseHTTPRequestHandler):
            server_version = "TRAID"
            sys_version = ""
            timeout = 10                               # langsame/offene Verbindungen nicht ewig festhalten

            def log_message(self, fmt, *args):      # kein Protokoll je Anfrage
                pass

            def _authorized(self) -> bool:
                query = parse_qs(urlparse(self.path).query)
                given = (query.get("k") or [""])[0]
                return hmac.compare_digest(given.encode(), server_ref.token.encode())

            def _send(self, code: int, body: bytes, ctype: str) -> None:
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Referrer-Policy", "no-referrer")
                self.end_headers()
                self.wfile.write(body)

            def _json(self, code: int, data) -> None:
                self._send(code, json.dumps(data, ensure_ascii=False).encode("utf-8"),
                           "application/json; charset=utf-8")

            def do_GET(self):
                path = urlparse(self.path).path
                if not self._authorized():
                    self._send(403, "Zugangscode fehlt oder ist falsch – die vollständige Adresse aus TRAID "
                                    "(Einstellungen → Benachrichtigungen) verwenden.".encode("utf-8"),
                               "text/plain; charset=utf-8")
                    return
                if path in ("/", "/index.html"):
                    page = PAGE.replace('href="manifest.json"', f'href="manifest.json?k={server_ref.token}"')
                    self._send(200, page.encode("utf-8"), "text/html; charset=utf-8")
                elif path == "/manifest.json":           # „Zum Home-Bildschirm“: öffnet wie eine App
                    manifest = {"name": "TRAID", "short_name": "TRAID", "display": "standalone",
                                "start_url": f"./?k={server_ref.token}", "background_color": "#f3f3f3",
                                "theme_color": "#005fb8"}
                    self._json(200, manifest)
                elif path == "/api/status":
                    try:
                        self._json(200, server_ref.status_fn())
                    except Exception:                 # nie den Server abstürzen lassen, keine Interna zeigen
                        log.exception("Status für die Handy-Seite fehlgeschlagen")
                        self._json(500, {"error": "Status gerade nicht verfügbar"})
                else:
                    self._send(404, b"", "text/plain")

            def do_POST(self):
                if not self._authorized() or urlparse(self.path).path != "/api/cmd":
                    self._json(403, {"message": "nicht erlaubt"})
                    return
                try:
                    length = max(0, min(int(self.headers.get("Content-Length") or 0), 1000))
                    cmd = json.loads(self.rfile.read(length) or b"{}").get("cmd", "")
                except (ValueError, AttributeError):
                    cmd = ""
                if cmd not in COMMANDS:
                    self._json(400, {"message": "unbekannter Befehl"})
                    return
                ok, message = server_ref.command_fn(cmd)
                self._json(200 if ok else 409, {"ok": ok, "message": message})

        try:
            self._server = _Server((self.host, self.port), Handler)
        except OSError as exc:
            self._server = None
            return False, f"Port {self.port} ist belegt oder gesperrt ({exc}). Anderen Port wählen."
        self.port = self._server.server_address[1]          # bei Port 0 (Tests) den vergebenen Port merken
        self._thread = threading.Thread(target=self._server.serve_forever, name="traid-web", daemon=True)
        self._thread.start()
        return True, self.url()

    def stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None


def status_dict(cfg, snap, account=None, baseline=(None, None), quotes=None, where: str = "") -> dict:
    """Daten für die Handy-Seite – aus dem Fenster wie vom Server (ohne Oberfläche, nur lesen)."""
    from . import exchanges
    from .engine import EngineState
    from .money import fmt_money
    from .summary import event_sentences, holding_lines, holding_rows, money_lines, sleeve_line
    kind = {"live": "Echtgeld", "broker_paper": "Demokonto"}.get(cfg.mode, "Simulation")
    out = {"account": account.name if account else "TRAID", "kind": kind, "value": "–", "change": "",
           "change_sign": 0, "state": "Autopilot aus", "markets": "", "holdings": [], "events": [],
           "trading": False, "can_resume": cfg.mode == "paper", "notify_paused": bool(cfg.notify.paused),
           "where": where, "sleeves": ""}
    symbols = list(snap.names) if snap is not None else list(cfg.symbols)
    out["markets"] = " · ".join(f"{n} {s}" for n, _, s in exchanges.summary(symbols))
    if snap is None:
        return out
    lines = money_lines(snap, account, baseline)
    out.update(value=lines["value"], change=lines["change"],
               change_sign=1 if lines["change_value"] > 0 else (-1 if lines["change_value"] < 0 else 0))
    out["trading"] = snap.state is EngineState.RUNNING
    out["state"] = "Autopilot arbeitet" if out["trading"] else "Autopilot aus – Kurse werden verfolgt"
    out["sleeves"] = sleeve_line(snap, cfg)
    ccy = snap.account.currency
    for h in holding_lines(snap, holding_rows(snap, quotes or {})):
        pnl = h["pnl"]
        out["holdings"].append({"name": h["name"], "where": h["where"], "value": fmt_money(h["value"], ccy),
                                "pnl": fmt_money(pnl, ccy, True) if pnl is not None else "",
                                "sign": (1 if pnl > 0 else -1 if pnl < 0 else 0) if pnl is not None else 0})
    out["events"] = event_sentences(snap, 6)
    return out


def build_status(app) -> dict:
    """Daten für die Handy-Seite aus dem Hauptfenster (nur lesen – thread-sicher über den Snapshot)."""
    ctl = app.controller
    return status_dict(ctl.cfg, ctl.snapshot(), getattr(app, "account", None),
                       getattr(app, "visit_baseline", (None, None)), ctl.display_quotes, where="PC")
