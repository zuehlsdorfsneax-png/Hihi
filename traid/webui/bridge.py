"""Brücke zwischen der neuen Oberfläche (Webserver-Thread) und dem Programm.

Lesen geht direkt (der Engine-Zustand ist ein unveränderlicher Schnappschuss). Alles, was etwas verändert – Autopilot
starten/anhalten, Not-Aus, Einstellungen speichern, Abmelden – läuft über eine Warteschlange in den Takt des
Programms und nimmt dort dieselben Wege wie die Knöpfe der klassischen Ansicht."""
from __future__ import annotations

import copy
import logging
import queue
import threading
import time
from collections import deque
from datetime import date, datetime, timedelta
from pathlib import Path

from . import data
from ..config import effective_config

log = logging.getLogger("traid.webui")

SPEEDS = {"1": 5.0, "5": 1.0, "25": 0.2, "100": 0.05, "max": 0.0}


class _Reply:
    def __init__(self):
        self.done = threading.Event()
        self.code, self.data = 500, {"error": "keine Antwort"}

    def set(self, code: int, payload) -> None:
        self.code, self.data = code, payload
        self.done.set()


class Bridge:
    def __init__(self):
        self.app = None                                   # TraidApp des geöffneten Kontos (None = Kontenauswahl)
        self.cmds: "queue.Queue[tuple[str, dict, _Reply]]" = queue.Queue()
        self.open_requests: "queue.Queue[str]" = queue.Queue()
        self.notice = ""                                  # Hinweis für die Kontenauswahl (z. B. „schon geöffnet“)
        self.window = None                                # Fenster-Griff (window.py)
        self.visible = True                               # meldet die Seite selbst (verdeckt/minimiert = False)
        self.last_ping = time.monotonic()
        self._events: deque = deque(maxlen=600)
        self._event_id = 0
        self._toasts: deque = deque(maxlen=50)
        self._toast_id = 0
        self._lock = threading.Lock()
        self.tt = None                                    # Zeitreise der neuen Oberfläche
        self.tt_level = "mine"
        self.quit_requested = False
        self.classic_requested = False                    # aus der Kontenauswahl: klassische Ansicht starten
        self.url = ""

    # ------------------------------------------------------------------ vom Programm aufgerufen (Tk-Takt)
    def attach(self, app) -> None:
        self.app = app
        self.notice = ""

    def detach(self) -> None:
        self.app = None
        with self._lock:
            self._events.clear()

    def add_event(self, ev) -> None:
        from ..ui.views_main import event_text, important_event
        with self._lock:
            self._event_id += 1
            self._events.append({"id": self._event_id, "time": data.epoch(ev.ts),
                                 "when": f"{ev.ts.astimezone():%d.%m.%Y %H:%M}", "level": ev.level,
                                 "category": ev.category, "important": important_event(ev),
                                 "text": event_text(ev) if important_event(ev) else ev.message,
                                 "raw": ev.message})

    def toast(self, title: str, text: str, tone: str = "info") -> None:
        with self._lock:
            self._toast_id += 1
            self._toasts.append({"id": self._toast_id, "title": title, "text": text, "tone": tone})

    def page_hidden(self) -> bool:
        """Seite verdeckt oder seit 10 s ohne Lebenszeichen (Fenster zu/minimiert)."""
        return not self.visible or time.monotonic() - self.last_ping > 10

    def process(self, app, budget: float = 0.08) -> None:
        """Befehle der Oberfläche im Takt des Programms ausführen (höchstens ``budget`` Sekunden am Stück)."""
        end = time.monotonic() + budget
        while time.monotonic() < end:
            try:
                name, payload, reply = self.cmds.get_nowait()
            except queue.Empty:
                return
            try:
                code, result = app.web_command(name, payload)
            except Exception as exc:
                log.exception("Befehl %s der Oberfläche fehlgeschlagen", name)
                code, result = 500, {"error": f"Fehler: {exc}"}
            reply.set(code, result)

    # ------------------------------------------------------------------ Hilfen (Server-Thread)
    def _call(self, name: str, payload: dict | None = None, timeout: float = 20.0):
        if self.app is None:
            return 409, {"error": "Kein Konto geöffnet."}
        reply = _Reply()
        self.cmds.put((name, payload or {}, reply))
        if not reply.done.wait(timeout):
            return 504, {"error": "Das Programm antwortet gerade nicht – bitte gleich noch einmal versuchen."}
        return reply.code, reply.data

    def _ctl(self):
        return self.app.controller if self.app is not None else None

    # ------------------------------------------------------------------ GET
    def get(self, path: str, q: dict):
        from .. import __version__
        ctl = self._ctl()
        if path == "session":
            from .host import colors, preference
            out = {"version": __version__, "stage": "open" if ctl else "login", "notice": self.notice,
                   "theme": colors(), "start": preference()}
            if ctl:
                cfg = ctl.cfg
                acct = getattr(self.app, "account", None)
                out["expert"] = bool(cfg.ui_expert)          # Expertenansicht (Version 4.2)
                out.update(account={"id": getattr(acct, "id", None),
                                                     "name": getattr(acct, "name", "TRAID"),
                                                     "kind": data.KIND.get(cfg.mode, "Simulation"),
                                                     "live": cfg.mode == "live"},
                           tray=getattr(self.app, "tray", None) is not None)
            return 200, out
        if path == "accounts":
            return 200, {"accounts": data.account_list(), "notice": self.notice}
        if path == "levels":
            return 200, {"levels": data.levels(ctl.cfg if ctl else None)}
        if path == "tt":
            out = data.timetravel(self.tt)
            out["level"] = self.tt_level
            return 200, out
        if ctl is None:
            return 409, {"error": "Kein Konto geöffnet."}
        snap = ctl.snapshot()
        if path == "state":
            out = data.overview(ctl.cfg, snap, getattr(self.app, "account", None),
                                getattr(self.app, "visit_baseline", (None, None)), ctl.is_running,
                                ctl.display_quotes)
            with self._lock:
                out["toasts"] = [t for t in self._toasts if t["id"] > int(q.get("toast", 0) or 0)]
                out["eventId"] = self._event_id
            out["notaus"] = bool(getattr(self.app, "stop_file_exists", lambda: False)())
            return 200, out
        if path == "events":
            after = int(q.get("after", 0) or 0)
            only = q.get("all") != "1"
            with self._lock:
                rows = [e for e in self._events if e["id"] > after and (e["important"] or not only)]
            return 200, {"events": rows[-300:], "last": self._event_id}
        if path == "chart":
            symbol = q.get("symbol") or ""
            names = dict(snap.names) if snap is not None else {s: s for s in ctl.cfg.symbols}
            if symbol not in names:
                symbol = next(iter(names), "")
            bars = None
            engine = ctl.engine
            if engine is not None and symbol:
                for _ in range(3):
                    try:
                        bars = list(engine.history.get(symbol, []))
                        break
                    except RuntimeError:          # Engine hängt gerade einen Kurs an
                        time.sleep(0.01)
            fills = []
            if snap is not None and snap.run_id and ctl.store is not None:
                fills = [r for r in ctl.store.fill_rows(snap.run_id) if r.get("symbol") == symbol][-400:]
            out = data.chart(snap, bars, fills, symbol)
            out["symbols"] = [{"symbol": s, "name": data_name(snap, s)} for s in names]
            return 200, out
        if path == "analysis":
            if snap is None or not snap.run_id or ctl.store is None:
                return 200, data.analysis([], [], 0)
            curve = ctl.store.equity_curve(snap.run_id) or list(snap.equity_curve)
            fills = ctl.store.fills(snap.run_id)
            a = snap.account
            start = a.deposits if a.deposits else ctl.cfg.starting_cash
            return 200, data.analysis(curve, fills, start, a.fees_paid, a.financing_paid)
        if path == "settings":
            return 200, self._settings(ctl)
        if path == "expert":
            # Expertenansicht (Version 4.2): Positionen, Aufträge, Käufe/Verkäufe, Signale, Risiko
            rows = ctl.store.fill_rows(snap.run_id) if snap is not None and snap.run_id and ctl.store else []
            a = snap.account if snap is not None else None
            return 200, {"positions": data.positions_view(snap, ctl.cfg, ctl.display_quotes),
                         "orders": data.open_orders(snap), "transactions": data.transactions(snap, rows),
                         "signals": data.signals_view(snap, ctl.cfg), "risk": data.risk_view(snap, ctl.cfg),
                         "cashText": data.fmt_money(a.cash, a.currency) if a else "",
                         "buyingPowerText": data.fmt_money(a.buying_power, a.currency) if a else "",
                         "allowShort": bool(effective_config(ctl.cfg).trading.allow_short),
                         "live": ctl.cfg.mode == "live", "running": snap is not None}
        if path == "search":
            from ..data.base import DataError
            from ..data.search import search
            try:
                hits = search(str(q.get("q") or ""))
            except DataError as exc:
                return 502, {"error": f"Suche gerade nicht möglich: {exc}"}
            out = []
            for h in hits:
                ccy = guess_currency(h.symbol, h.exchange_code)
                problem = trade_problem(ctl.cfg, h.symbol, ccy)
                out.append({"symbol": h.symbol, "name": h.name, "exchange": h.exchange, "kind": h.kind,
                            "currency": ccy or "", "ok": problem is None, "problem": problem or ""})
            out.sort(key=lambda x: not x["ok"])            # handelbare zuerst
            return 200, {"hits": out}
        if path == "quote":
            from ..data.base import DataError
            symbol = str(q.get("symbol") or "").strip().upper()
            if not symbol or len(symbol) > 24:
                return 400, {"error": "Kein Wert gewählt."}
            problem = trade_problem(ctl.cfg, symbol, guess_currency(symbol, ""))
            if problem:
                return 409, {"error": problem}
            known = snap is not None and (symbol in snap.names or symbol in snap.account.positions)
            if not known and ctl.cfg.data_provider not in ("synthetic", "csv"):
                from ..data.search import check_symbol      # Währung bei der Kursquelle bestätigen (wie klassisch)
                try:
                    ccy = check_symbol(symbol).get("currency") or ""
                except DataError as exc:
                    return 404, {"error": f"Keine Kurse für {symbol}: {exc}"}
                problem = trade_problem(ctl.cfg, symbol, ccy)
                if problem:
                    return 409, {"error": problem}
            try:
                info = ctl.asset_info(symbol)
            except DataError as exc:
                return 404, {"error": f"Keine Kurse für {symbol}: {exc}"}
            if not info["bars"] and info["price"] is None:
                return 404, {"error": f"Keine Kurse für {symbol}."}
            return 200, data.quote_view(info, snap, ctl.cfg)
        if path == "trade/preview":
            eff = effective_config(ctl.cfg)
            return 200, data.trade_preview(str(q.get("action") or "buy"), str(q.get("unit") or "amount"),
                                           str(q.get("value") or "0"), q.get("price") or None, eff.fee_profile,
                                           str(q.get("symbol") or ""), ctl.cfg.currency)
        if path == "assets":
            return 200, data.asset_classes(ctl.cfg)
        if path == "assets/plan":
            new_cfg, err = selection_config(ctl.cfg, q)
            if err:
                return 400, {"error": err}
            out = ctl.selection_plan(new_cfg, lambda s: plain_name(snap, s)).as_dict()
            out["broker"] = ctl.cfg.mode != "paper"
            return 200, out
        if path == "level/plan":
            # Stufenwechsel ohne Ausverkauf (Version 4.1): was bleibt, was verkauft wird, was neu dazukommt
            from ..config import OFFERED_PRESETS
            key = str(q.get("key") or "")
            if key not in OFFERED_PRESETS:
                return 400, {"error": "Unbekannte Stufe."}
            plan = ctl.level_plan(key, lambda s: plain_name(snap, s))
            out = plan.as_dict()
            out["broker"] = ctl.cfg.mode != "paper"
            return 200, out
        if path == "reports":
            return 200, {"reports": self._reports()}
        return 404, {"error": "unbekannt"}

    def _settings(self, ctl) -> dict:
        from .host import colors
        cfg = ctl.cfg
        n = cfg.notify
        return {"levels": data.levels(cfg), "level": data.level_name(cfg), "live": cfg.mode == "live",
                "broker": cfg.mode != "paper", "canChangeLevel": True, "running": ctl.is_running,
                "notify": {"channel": n.channel, "trades": n.trades, "problems": n.problems,
                           "daily": n.daily_report, "paused": n.paused},
                "theme": colors(), "alerts": self._alert_status(cfg),
                "symbols": [{"symbol": s, "name": data_name(ctl.snapshot(), s)} for s in cfg.symbols]}

    @staticmethod
    def _alert_status(cfg) -> list[dict]:
        from ..alerts import AlertWatch, label_of
        from ..config import app_home
        out = AlertWatch(app_home() / "alarme.json").status(list(getattr(cfg, "alerts", []) or []))
        for a in out:
            a["label"] = label_of(a, cfg.currency) + (f" – ausgelöst am {a['fired'][8:10]}.{a['fired'][5:7]}."
                                                      if a.get("fired") else "")
        return out

    def _reports(self) -> list[dict]:
        from ..report import list_reports
        from ..report_period import list_period_reports
        paths = sorted(list_reports() + list_period_reports(), key=lambda p: p.stat().st_mtime, reverse=True)[:120]
        out = []
        for p in paths:
            out.append({"name": f"{p.parent.name}/{p.name}", "title": p.stem.replace("_", " "),
                        "kind": "Grafik" if p.suffix == ".html" else "Text",
                        "when": datetime.fromtimestamp(p.stat().st_mtime).strftime("%d.%m.%Y %H:%M")})
        return out

    def report_path(self, name: str) -> Path | None:
        from ..report import reports_dir
        base = reports_dir().resolve()
        try:
            path = (base / name).resolve()
        except (OSError, ValueError):
            return None
        if base not in path.parents or path.suffix not in (".md", ".html") or not path.is_file():
            return None
        return path

    def report_html(self, name: str) -> str | None:
        path = self.report_path(name)
        if path is None:
            return None
        text = path.read_text(encoding="utf-8", errors="replace")
        if path.suffix == ".html":
            return text
        return markdown_page(text)

    # ------------------------------------------------------------------ POST
    def post(self, path: str, body: dict):
        if path == "ping":
            self.visible = bool(body.get("visible", True))
            self.last_ping = time.monotonic()
            return 200, {"ok": True}
        if path == "accounts/open":
            return self._open_account(str(body.get("id", "")), str(body.get("pin", "")))
        if path == "accounts/new":
            return self._new_account(body)
        if path in ("quit", "classic") and self.app is None:
            self.quit_requested = True
            self.classic_requested = path == "classic"
            self.open_requests.put("")                    # Hauptschleife aufwecken
            return 200, {"ok": True}
        if path == "preference":
            from .host import set_colors, set_preference
            try:
                if "start" in body:
                    set_preference(str(body["start"]))
                if "farben" in body:
                    set_colors(str(body["farben"]))
            except ValueError:
                return 400, {"error": "unbekannt"}
            return 200, {"message": "Gespeichert." if "farben" in body else "Gespeichert – gilt ab dem nächsten Start."}
        if path.startswith("tt/"):
            return self._timetravel(path[3:], body)
        if path in ("autopilot", "notaus", "settings", "level", "alerts", "classic", "logout", "quit", "report",
                    "reports/open", "folder", "expert", "trade", "assets"):
            return self._call(path, body)
        return 404, {"error": "unbekannt"}

    def _open_account(self, account_id: str, pin: str):
        from .. import accounts as acc
        from .. import pin as pinlib
        if self.app is not None:
            return 409, {"error": "Es ist schon ein Konto geöffnet."}
        account = acc.get_account(account_id)
        if account is None:
            return 404, {"error": "Konto nicht gefunden."}
        if account.has_pin():
            try:
                if not pinlib.verify(pin, account.folder):
                    return 403, {"error": "PIN falsch.", "pin": True}
            except pinlib.PinError as exc:
                return 403, {"error": str(exc), "pin": True}
        self.notice = ""
        self.open_requests.put(account_id)
        return 200, {"ok": True}

    def _new_account(self, body: dict):
        from .. import accounts as acc
        from ..config import OFFERED_PRESETS
        name = str(body.get("name", "")).strip()
        level = str(body.get("level", "clever"))
        if level not in OFFERED_PRESETS:
            return 400, {"error": "Unbekannte Stufe."}
        try:
            cash = float(str(body.get("cash", "10000")).replace(".", "").replace(",", "."))
            account = acc.create_account(name, "paper", cash, preset=level)
        except (ValueError, acc.AccountError) as exc:
            return 400, {"error": str(exc)}
        return 200, {"id": account.id}

    def _timetravel(self, action: str, body: dict):
        from ..timetravel import TimeTravel, apply_preset
        tt = self.tt
        if action == "start":
            ctl = self._ctl()
            if ctl is None:
                return 409, {"error": "Kein Konto geöffnet."}
            try:
                start = date.fromisoformat(str(body.get("start")))
                end = date.fromisoformat(str(body.get("end")))
                cash = float(body.get("cash") or 10000)
            except (TypeError, ValueError):
                return 400, {"error": "Datum oder Startgeld ungültig (Beispiel Datum: 2022-01-03)."}
            if not 1 <= cash <= 100_000_000:
                return 400, {"error": "Startgeld zwischen 1 € und 100 Mio. €."}
            end = min(end, date.today() - timedelta(days=1))
            level = str(body.get("level", "mine"))
            cfg = copy.deepcopy(ctl.cfg)
            if level != "mine":
                from ..config import OFFERED_PRESETS
                if level not in OFFERED_PRESETS:
                    return 400, {"error": "Unbekannte Stufe."}
                cfg = apply_preset(cfg, level)
            if tt is not None and tt.running:
                tt.stop()
            try:
                self.tt = TimeTravel(cfg, start, end, cash=cash, seconds_per_day=SPEEDS.get(str(body.get("speed")),
                                                                                            1.0),
                                     realistic=bool(body.get("realistic", True)))
            except ValueError as exc:
                return 400, {"error": str(exc)}
            self.tt_level = level
            ctl.timetravel = self.tt
            self.tt.start()
            return 200, {"ok": True}
        if tt is None:
            return 409, {"error": "Keine Zeitreise aktiv."}
        if action == "pause":
            tt.resume() if tt.state == "pausiert" else tt.pause()
        elif action == "stop":
            tt.stop()
        elif action == "speed":
            tt.set_speed(SPEEDS.get(str(body.get("speed")), 1.0))
        else:
            return 404, {"error": "unbekannt"}
        return 200, {"ok": True, "state": tt.state}


#: Börsen-Kürzel der Yahoo-Suche mit Handel in Euro bzw. US-Dollar (Rest unbekannt)
EUR_EXCHANGES = {"GER", "FRA", "STU", "MUN", "DUS", "HAM", "BER", "AMS", "PAR", "MIL", "BRU", "LIS", "MCE", "VIE"}
USD_EXCHANGES = {"NMS", "NYQ", "NGM", "NCM", "PCX", "ASE", "BTS", "PNK"}


def guess_currency(symbol: str, exchange_code: str) -> str | None:
    """Handelswährung eines Suchtreffers schätzen (Endung bzw. Börse). None = unbekannt."""
    s = symbol.upper()
    for suffix, ccy in (("-EUR", "EUR"), ("-USD", "USD"), ("-USDT", "USD"), ("-GBP", "GBP")):
        if s.endswith(suffix):
            return ccy
    if exchange_code in EUR_EXCHANGES or s.endswith((".DE", ".F", ".SG", ".MU", ".DU", ".HM", ".BE", ".AS", ".PA",
                                                       ".MI", ".BR", ".LS", ".MC", ".VI")):
        return "EUR"
    if exchange_code in USD_EXCHANGES or ("." not in s and "-" not in s):
        return "USD"
    return None


def trade_problem(cfg, symbol: str, currency: str | None) -> str | None:
    """Warum dieser Wert in diesem Konto nicht von Hand handelbar ist – oder None."""
    crypto = "-" in symbol and symbol.upper().split("-")[-1] in ("EUR", "USD", "USDT", "GBP")
    if cfg.broker == "kraken" and not crypto:
        return "Über Kraken handelt TRAID nur Krypto (z. B. BTC-EUR)."
    if cfg.broker in ("ibkr", "alpaca") and crypto:
        return "Krypto gibt es bei diesem Broker nicht direkt – z. B. den Bitcoin-ETN VBTC.DE wählen."
    if currency and currency != cfg.currency:
        return (f"Wird in {currency} gehandelt – dein Konto rechnet in {cfg.currency}. Bitte einen Handelsplatz in "
                f"{cfg.currency} wählen (z. B. Xetra, Endung .DE" + (", bei Krypto -EUR" if crypto else "") + ").")
    return None


def selection_config(cfg, q: dict):
    """Neue Einstellungen aus den Häkchen der Expertenansicht („was der Autopilot kaufen darf“).
    Rückgabe (cfg, Fehler). Werte als Liste oder kommagetrennt (GET-Abfrage)."""
    import copy
    from ..config import ASSET_CLASSES, RISK_FLAGS
    raw = q.get("assets", [])
    keys = [k for k in (raw.split(",") if isinstance(raw, str) else list(raw or [])) if k]
    unknown = [k for k in keys if k not in ASSET_CLASSES]
    if unknown:
        return None, "Unbekannte Anlageklasse."
    if not keys:
        return None, "Bitte mindestens eine Anlageklasse wählen."
    new = copy.deepcopy(cfg)
    ap = new.autopilot
    ap.enabled = True
    ap.assets = [k for k in ASSET_CLASSES if k in keys]          # feste Reihenfolge: sicher → riskant
    for flag in RISK_FLAGS:
        value = q.get(flag)
        if value is not None:
            setattr(ap, flag, str(value).lower() in ("1", "true", "ja", "on"))
    return new, None


def data_name(snap, symbol: str) -> str:
    from ..ui import texts
    return texts.short_name(snap, symbol, 40) if snap is not None else texts.FRIENDLY.get(symbol, symbol)


def plain_name(snap, symbol: str) -> str:
    """Kurzer Alltagsname („Nasdaq-100“, „Bitcoin“) – wie in der Bestandsliste."""
    from ..ui.simple_overview import _plain_name
    name = data_name(snap, symbol)
    return _plain_name(name) if name != symbol else name


def markdown_page(text: str) -> str:
    """Tagesbericht (Markdown) als schlichte HTML-Seite für die Vorschau."""
    import html
    out = []
    in_list = False
    for line in text.splitlines():
        esc = html.escape(line).replace("**", "")
        if line.startswith("- "):
            if not in_list:
                out.append("<ul>")
                in_list = True
            item = esc[2:]
            cls = (' class="warn"' if item.startswith(("Achtung", "⚠")) else
                   ' class="bad"' if item.startswith(("Fehler", "❌")) else
                   ' class="ok"' if item.startswith(("OK", "✅")) else "")
            out.append(f"<li{cls}>{item}</li>")
            continue
        if in_list:
            out.append("</ul>")
            in_list = False
        if line.startswith("# "):
            out.append(f"<h1>{esc[2:]}</h1>")
        elif line.startswith("## "):
            out.append(f"<h2>{esc[3:]}</h2>")
        elif line.strip():
            out.append(f"<p>{esc}</p>")
    if in_list:
        out.append("</ul>")
    style = ("body{font:14px/1.55 'Segoe UI Variable Text','Segoe UI',system-ui,sans-serif;margin:24px;"
             "color:#1b1b1f;background:#fff}h1{font-size:20px;margin:0 0 12px}h2{font-size:15px;margin:22px 0 6px}"
             "ul{padding-left:18px}li{margin:3px 0}.warn{color:#9a5b00}.bad{color:#b3261e}.ok{color:#1d6b33}"
             "@media (prefers-color-scheme:dark){body{background:#1c1c1f;color:#e7e7ea}.warn{color:#f0b35a}"
             ".bad{color:#ff8a80}.ok{color:#7fd18c}}")
    return f"<!doctype html><html lang=de><meta charset=utf-8><style>{style}</style><body>{''.join(out)}</body></html>"
