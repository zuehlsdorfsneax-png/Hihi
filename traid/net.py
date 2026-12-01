"""Kleiner HTTP-Client (urllib) mit Zeitlimit, begrenzten Wiederholungen und Retry-After."""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Callable

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) TRAID/1.0"


class HttpError(RuntimeError):
    def __init__(self, status: int, message: str, body: str = ""):
        super().__init__(f"HTTP {status}: {message}")
        self.status = status
        self.body = body


@dataclass
class HttpResponse:
    status: int
    body: bytes
    headers: dict

    def json(self):
        if not self.body:
            return None
        return json.loads(self.body.decode("utf-8"))


Transport = Callable[[str, str, dict, bytes | None, float], HttpResponse]


def urllib_transport(method: str, url: str, headers: dict, body: bytes | None, timeout: float) -> HttpResponse:
    req = urllib.request.Request(url, data=body, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return HttpResponse(resp.status, resp.read(), dict(resp.headers))
    except urllib.error.HTTPError as exc:
        return HttpResponse(exc.code, exc.read() or b"", dict(exc.headers or {}))


class HttpClient:
    def __init__(self, transport: Transport | None = None, timeout: float = 15.0, retries: int = 3,
                 backoff: float = 1.5, sleep: Callable[[float], None] = time.sleep):
        self.transport = transport or urllib_transport
        self.timeout = timeout
        self.retries = retries
        self.backoff = backoff
        self.sleep = sleep

    def request(self, method: str, url: str, *, params: dict | None = None, headers: dict | None = None,
                json_body=None, retry: bool | None = None) -> HttpResponse:
        if params:
            clean = {k: v for k, v in params.items() if v is not None}
            url = f"{url}{'&' if '?' in url else '?'}{urllib.parse.urlencode(clean)}"
        hdrs = {"User-Agent": USER_AGENT, "Accept": "application/json"}
        hdrs.update(headers or {})
        body = None
        if json_body is not None:
            body = json.dumps(json_body).encode("utf-8")
            hdrs["Content-Type"] = "application/json"
        # Aufträge (POST) nicht blind wiederholen – Doppelorder-Gefahr.
        if retry is None:
            retry = method.upper() in ("GET", "DELETE")
        attempts = self.retries + 1 if retry else 1
        last_exc: Exception | None = None
        for attempt in range(attempts):
            try:
                resp = self.transport(method.upper(), url, hdrs, body, self.timeout)
            except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as exc:
                last_exc = exc
                if attempt + 1 < attempts:
                    self.sleep(self.backoff * (2 ** attempt))
                    continue
                raise HttpError(0, f"Netzwerkfehler: {exc}") from exc
            if resp.status == 429 or 500 <= resp.status < 600:
                if attempt + 1 < attempts:
                    wait = self.backoff * (2 ** attempt)
                    retry_after = resp.headers.get("Retry-After") or resp.headers.get("retry-after")
                    if retry_after:
                        try:
                            wait = min(float(retry_after), 60.0)
                        except ValueError:
                            pass
                    self.sleep(wait)
                    continue
            if resp.status >= 400:
                text = resp.body.decode("utf-8", "replace")[:500]
                raise HttpError(resp.status, text or "Fehler", text)
            return resp
        raise HttpError(0, f"Keine Antwort: {last_exc}")

    def get_json(self, url: str, **kw):
        return self.request("GET", url, **kw).json()
