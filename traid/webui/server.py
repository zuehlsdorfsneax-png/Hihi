"""Webserver der neuen Oberfläche – nur auf diesem PC erreichbar.

Sicherheit:
* lauscht nur auf 127.0.0.1 (nicht im Heimnetz) und auf einem zufälligen Port;
* jede Datenabfrage und jeder Befehl braucht den Zugangscode dieses Starts (32 Zeichen, Vergleich in konstanter
  Zeit). Er steht nur in der Adresse des eigenen Fensters (nach „#“, wird also nie an den Server gesendet oder
  protokolliert) und wird von der Seite als Kopfzeile mitgeschickt;
* andere Webseiten im Browser können den Code nicht lesen und wegen der Kopfzeile keine Befehle unterschieben;
* der „Host“-Kopf muss 127.0.0.1/localhost sein (Schutz vor DNS-Rebinding);
* ausgeliefert werden nur Dateien aus ``static/`` (feste Liste beim Start), mit strenger Content-Security-Policy.
"""
from __future__ import annotations

import hmac
import json
import logging
import mimetypes
import secrets
import socket
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

log = logging.getLogger("traid.webui")

STATIC = Path(__file__).resolve().parent / "static"
MAX_BODY = 64 * 1024
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
       "connect-src 'self'; frame-src 'self'; frame-ancestors 'self'; base-uri 'none'; form-action 'none'; "
       "object-src 'none'")
TYPES = {".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".html": "text/html; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png", ".ico": "image/x-icon",
         ".txt": "text/plain; charset=utf-8", ".json": "application/json; charset=utf-8",
         ".woff2": "font/woff2"}


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = not sys.platform.startswith("win")

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def static_files(root: Path = STATIC) -> dict[str, Path]:
    """Feste Liste der auslieferbaren Dateien: URL-Pfad → Datei (keine Pfad-Tricks möglich)."""
    files = {}
    if root.is_dir():
        for path in root.rglob("*"):
            if path.is_file() and not path.name.startswith("."):
                files["/" + path.relative_to(root).as_posix()] = path
    if "/index.html" in files:
        files["/"] = files["/index.html"]
    return files


class UiServer:
    """``bridge.get(path, query) -> (status, data)`` und ``bridge.post(path, body) -> (status, data)`` werden aus dem
    Server-Thread aufgerufen. ``bridge.report_html(name)`` liefert Berichte als HTML (oder None)."""

    def __init__(self, bridge, root: Path = STATIC, port: int = 0):
        self.bridge = bridge
        self.token = secrets.token_urlsafe(24)
        self.files = static_files(root)
        self.port = int(port)
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    @property
    def running(self) -> bool:
        return self._server is not None

    def url(self, page: str = "") -> str:
        return f"http://127.0.0.1:{self.port}/#t={self.token}" + (f"&p={page}" if page else "")

    def start(self) -> None:
        srv = self

        class Handler(BaseHTTPRequestHandler):
            server_version = "TRAID"
            sys_version = ""
            timeout = 15
            protocol_version = "HTTP/1.1"

            def log_message(self, fmt, *args):
                pass

            # ---------------------------------------------------------------- Prüfungen
            def _host_ok(self) -> bool:
                host = (self.headers.get("Host") or "").lower()
                return host in (f"127.0.0.1:{srv.port}", f"localhost:{srv.port}")

            def _token_ok(self, allow_query: bool = False) -> bool:
                given = self.headers.get("X-Traid-Token") or ""
                if not given and allow_query:
                    given = (parse_qs(urlparse(self.path).query).get("t") or [""])[0]
                return bool(given) and hmac.compare_digest(given.encode(), srv.token.encode())

            # ---------------------------------------------------------------- Antworten
            def _send(self, code: int, body: bytes, ctype: str, cache: bool = False) -> None:
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "max-age=3600" if cache else "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Referrer-Policy", "no-referrer")
                self.send_header("Content-Security-Policy", CSP)
                self.send_header("X-Frame-Options", "SAMEORIGIN")
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(body)

            def _json(self, code: int, data) -> None:
                self._send(code, json.dumps(data, ensure_ascii=False, default=str).encode("utf-8"),
                           "application/json; charset=utf-8")

            def _call(self, fn, *args):
                try:
                    code, data = fn(*args)
                except Exception:                     # nie den Server abstürzen lassen, keine Interna zeigen
                    log.exception("Anfrage der Oberfläche fehlgeschlagen: %s", self.path)
                    code, data = 500, {"error": "Das hat gerade nicht geklappt. Bitte noch einmal versuchen."}
                self._json(code, data)

            # ---------------------------------------------------------------- GET / POST
            def do_HEAD(self):
                self.do_GET()

            def do_GET(self):
                if not self._host_ok():
                    self._send(421, b"", "text/plain")
                    return
                url = urlparse(self.path)
                path = url.path
                if path == "/report":                 # Bericht im Rahmen der Seite (Zugangscode in der Adresse)
                    if not self._token_ok(allow_query=True):
                        self._send(403, b"", "text/plain")
                        return
                    name = (parse_qs(url.query).get("name") or [""])[0]
                    html = srv.bridge.report_html(name)
                    if html is None:
                        self._send(404, "Bericht nicht gefunden".encode(), "text/plain; charset=utf-8")
                    else:
                        self._send(200, html.encode("utf-8"), "text/html; charset=utf-8")
                    return
                if path.startswith("/api/"):
                    if not self._token_ok():
                        self._json(403, {"error": "Zugangscode fehlt"})
                        return
                    query = {k: v[-1] for k, v in parse_qs(url.query).items()}
                    self._call(srv.bridge.get, path[5:], query)
                    return
                file = srv.files.get(path)
                if file is None:
                    self._send(404, b"", "text/plain")
                    return
                ctype = TYPES.get(file.suffix.lower()) or mimetypes.guess_type(file.name)[0] or \
                    "application/octet-stream"
                self._send(200, file.read_bytes(), ctype, cache=file.suffix in (".js", ".css", ".svg", ".png")
                           and "/vendor/" in path)

            def do_POST(self):
                if not self._host_ok():
                    self._send(421, b"", "text/plain")
                    return
                path = urlparse(self.path).path
                if not path.startswith("/api/") or not self._token_ok():
                    self._json(403, {"error": "nicht erlaubt"})
                    return
                try:
                    length = int(self.headers.get("Content-Length") or 0)
                except ValueError:
                    length = 0
                if length < 0 or length > MAX_BODY:
                    self._json(413, {"error": "zu groß"})
                    return
                try:
                    body = json.loads(self.rfile.read(length) or b"{}")
                    if not isinstance(body, dict):
                        raise ValueError
                except ValueError:
                    self._json(400, {"error": "ungültige Daten"})
                    return
                self._call(srv.bridge.post, path[5:], body)

        self._server = _Server(("127.0.0.1", self.port), Handler)
        self.port = self._server.server_address[1]
        self._thread = threading.Thread(target=self._server.serve_forever, name="traid-ui", daemon=True)
        self._thread.start()
        log.info("Oberfläche bereit auf Port %s", self.port)

    def stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
