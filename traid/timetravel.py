"""Zeitreise: TRAID ab einem frei gewählten Tag der Vergangenheit im Zeitraffer laufen lassen – zum Zuschauen.

Es läuft der echte Programmablauf (dieselbe Engine, dieselbe Strategie, dieselben Risikoregeln wie im
Testbetrieb) mit einer künstlichen Uhr. Die Kursquelle gibt nur heraus, was zu diesem Zeitpunkt schon bekannt war
(``traid/data/replay.py``) – TRAID weiß also nichts über die Zukunft. Die Zeitreise ist vom echten Depot getrennt:
eigenes Konto im Speicher, keine Berichte, keine Handy-Nachrichten, keine Nachrichten-Abrufe.
"""
from __future__ import annotations

import contextlib
import copy
import logging
import random
import threading
import time
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from .config import AppConfig, apply_risk_preset, effective_config
from .data.base import DataProvider
from .data.replay import ReplayProvider
from .engine import EngineSnapshot, TradingEngine
from .factory import make_calendar, make_sim_broker
from .fees import ExecutionModel
from .models import Bar, Event
from .storage import Store
from .strategies import create_strategy

log = logging.getLogger(__name__)
UTC = timezone.utc
#: Abfragen je Tag (UTC) – wie im Live-Betrieb: nach Mitternacht, vor/nach Xetra-Eröffnung, mittags, US-Schluss
TICKS = [(0, 5), (8, 20), (12, 0), (16, 45), (21, 30)]
#: Tempo: Sekunden echter Zeit je simuliertem Tag
SPEEDS = {"1×  (1 Tag in 5 Sekunden)": 5.0, "5×  (1 Tag pro Sekunde)": 1.0, "25×  (5 Tage pro Sekunde)": 0.2,
          "100×  (20 Tage pro Sekunde)": 0.05, "Maximum": 0.0}
DEFAULT_SPEED = "5×  (1 Tag pro Sekunde)"


class Realism:
    """„Wie im echten Leben“: kleine Zufallsabweichungen, damit jeder Durchlauf etwas anders endet.

    * Kurs im Tagesverlauf: zufälliger Weg von der Eröffnung zum Schluss, nie über Tageshoch oder unter Tagestief
      (statt nur des Eröffnungskurses) – Käufe zur Eröffnung landen so mal etwas günstiger, mal teurer.
    * Ausführung: Spanne zwischen Kauf- und Verkaufskurs und Kursrutsch schwanken je Auftrag (½× bis 2× bzw. 0× bis 4×
      der Annahme).
    * Uhrzeit: die fünf Abfragen am Tag kommen bis zu ±15 Minuten früher oder später – wie ein PC, der mal später
      aufwacht.
    Gleiche Startzahl (``seed``) = gleicher Durchlauf; die Kurse selbst und die Regeln bleiben exakt die echten."""

    STEPS = 48

    def __init__(self, seed: int):
        self.seed = int(seed)
        self._paths: dict[tuple, list[float]] = {}

    def _rng(self, *parts) -> random.Random:
        return random.Random("|".join(str(x) for x in (self.seed, *parts)))

    def _path(self, symbol: str, bar: Bar) -> list[float]:
        key = (symbol, bar.ts)
        path = self._paths.get(key)
        if path is None:
            rng = self._rng(symbol, bar.ts.isoformat())
            o, c, hi, lo = float(bar.open), float(bar.close), float(bar.high), float(bar.low)
            hi, lo = max(hi, o, c), min(lo, o, c)
            walk = [0.0]
            for _ in range(self.STEPS):
                walk.append(walk[-1] + rng.gauss(0.0, 1.0))
            n = self.STEPS
            bridge = [walk[k] - k / n * walk[-1] for k in range(n + 1)]       # beginnt und endet bei 0
            base = [o + (c - o) * k / n for k in range(n + 1)]
            up = max(b for b in bridge)
            down = -min(b for b in bridge)
            room_up = min(hi - x for x in base)
            room_down = min(x - lo for x in base)
            scale = min(room_up / up if up > 0 else float("inf"), room_down / down if down > 0 else float("inf"))
            scale = 0.0 if scale == float("inf") else scale
            path = [min(max(x + scale * b, lo), hi) for x, b in zip(base, bridge)]
            if len(self._paths) > 20000:
                self._paths.clear()
            self._paths[key] = path
        return path

    def at(self, symbol: str, bar: Bar, frac: float):
        """(Kurs, bisheriges Hoch, bisheriges Tief) zum Anteil ``frac`` der Handelszeit."""
        path = self._path(symbol, bar)
        i = int(min(max(frac, 0.0), 1.0) * self.STEPS)
        seen = path[:i + 1]
        return (Decimal(str(round(path[i], 6))), Decimal(str(round(max(seen), 6))),
                Decimal(str(round(min(seen), 6))))

    def tick_times(self, day: date) -> list[datetime]:
        rng = self._rng("uhr", day.isoformat())
        out = []
        for i, (h, m) in enumerate(TICKS):
            shift = rng.randint(0, 20) if i == 0 else rng.randint(-15, 15)
            out.append(datetime(day.year, day.month, day.day, h, m, tzinfo=UTC) + timedelta(minutes=shift))
        return out


class RandomExecution:
    """Ausführungspreis mit schwankender Spanne und schwankendem Kursrutsch (gleiche Schnittstelle wie
    ``ExecutionModel``)."""

    def __init__(self, base: ExecutionModel, seed: int):
        self.base = base
        self.half_spread_bps, self.slippage_bps = base.half_spread_bps, base.slippage_bps
        self.rng = random.Random(f"{seed}|ausfuehrung")

    def exec_price(self, is_buy: bool, ref_price, bid=None, ask=None) -> Decimal:
        spread = self.base.half_spread_bps * Decimal(str(round(self.rng.uniform(0.5, 2.0), 3)))
        slip = self.base.slippage_bps * Decimal(str(round(min(self.rng.expovariate(1.0), 4.0), 3)))
        return ExecutionModel(spread, slip).exec_price(is_buy, ref_price, bid, ask)


def apply_preset(cfg: AppConfig, key: str) -> AppConfig:
    """Risikostufe (Schnellwahl) auf eine Kopie der Einstellungen anwenden."""
    cfg = copy.deepcopy(cfg)
    apply_risk_preset(cfg.autopilot, key)
    return cfg


class TimeTravel:
    """Ein Zeitreise-Lauf in einem eigenen Thread. Die Oberfläche liest ``snapshot()`` und ``status()``."""

    def __init__(self, cfg: AppConfig, start: date, end: date | None = None, cash: float = 10000.0,
                 seconds_per_day: float = 1.0, data: DataProvider | None = None, now=None,
                 realistic: bool = False, seed: int | None = None):
        if end is None:
            end = (now or datetime.now(UTC)).date() - timedelta(days=1)
        if start >= end:
            raise ValueError("Das Startdatum muss vor dem Enddatum liegen")
        self.cfg = cfg
        self.start_day, self.end_day = start, end
        self.cash = float(cash)
        self.seconds_per_day = float(seconds_per_day)
        self.data = data
        #: „wie im echten Leben“: Zufallsabweichungen mit dieser Startzahl (None = exakt wiederholbar)
        self.realistic = bool(realistic)
        self.seed = (seed if seed is not None else random.SystemRandom().randint(1, 999_999)) if realistic else None
        self.realism = Realism(self.seed) if realistic else None
        self.state = "neu"                    # neu | lädt | läuft | pausiert | fertig | gestoppt | fehler
        self.message = ""
        self.engine: TradingEngine | None = None
        self.provider: ReplayProvider | None = None
        self.sim_now: datetime = datetime(start.year, start.month, start.day, 7, tzinfo=UTC)
        self.benchmark: list[tuple[datetime, Decimal]] = []
        self.events: list[Event] = []
        self.summary: dict = {}
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._paused = threading.Event()
        self._tick_wall = time.monotonic()
        self._tick_span = 0.0
        self._next_sim: datetime = self.sim_now
        self._bench_start: dict[str, float] = {}
        self._lock = threading.Lock()               # nur für die Ereignisliste (Listener läuft im Tick)
        #: Oberfläche zeichnet gerade: Rechen-Thread wartet kurz (sonst bremst er die Anzeige über das GIL aus –
        #: unter Windows blieb das Fenster bei Tempo „Maximum“ stehen, bis man es neu anstieß)
        self._hold = threading.Event()
        self._yield_at = time.monotonic()
        #: größter Rückgang über die ganze Reise (nicht nur über die angezeigten Punkte)
        self.max_dd = 0.0
        self._peak = 0.0
        self.fill_count = 0                          # Käufe und Verkäufe (die Ereignisliste ist gekürzt)

    # ------------------------------------------------------------------ Steuerung
    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="zeitreise", daemon=True)
        self._thread.start()

    def pause(self) -> None:
        if self.state == "läuft":
            self._paused.set()
            self.state = "pausiert"

    def resume(self) -> None:
        if self.state == "pausiert":
            self._paused.clear()
            self.state = "läuft"

    def stop(self) -> None:
        self._stop.set()
        self._paused.clear()

    def set_speed(self, seconds_per_day: float) -> None:
        self.seconds_per_day = max(float(seconds_per_day), 0.0)

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def wait(self, timeout: float | None = None) -> None:
        if self._thread is not None:
            self._thread.join(timeout)

    @contextlib.contextmanager
    def hold(self):
        """Für die Anzeige: solange der Block läuft, rechnet die Zeitreise nicht weiter (höchstens ~1 Sekunde)."""
        self._hold.set()
        try:
            yield
        finally:
            self._hold.clear()

    def _make_room(self, span: float) -> None:
        """Zwischen zwei Abfragen: der Oberfläche Luft lassen. Bei Tempo „Maximum“ alle ~40 ms eine kurze Pause,
        und wenn die Anzeige gerade zeichnet, warten, bis sie fertig ist (höchstens 1 Sekunde)."""
        if self._hold.is_set():
            until = time.monotonic() + 1.0
            while self._hold.is_set() and not self._stop.is_set() and time.monotonic() < until:
                time.sleep(0.002)
            self._yield_at = time.monotonic()
        elif span <= 0 and time.monotonic() - self._yield_at > 0.04:
            time.sleep(0.004)
            self._yield_at = time.monotonic()

    # ------------------------------------------------------------------ Anzeige
    def snapshot(self) -> EngineSnapshot | None:
        return self.engine.snapshot() if self.engine else None

    def display_time(self) -> datetime:
        """Simulierte Uhrzeit – zwischen zwei Abfragen gleichmäßig weiterlaufend (für eine ruhig tickende Uhr)."""
        if self.state != "läuft" or self._tick_span <= 0:
            return self.sim_now
        frac = min(max((time.monotonic() - self._tick_wall) / self._tick_span, 0.0), 1.0)
        return self.sim_now + (self._next_sim - self.sim_now) * frac

    def progress(self) -> float:
        total = (self.end_day - self.start_day).days + 1
        done = (self.sim_now.date() - self.start_day).days
        return min(max(done / total, 0.0), 1.0)

    # ------------------------------------------------------------------ Ablauf
    def _prepare(self) -> tuple[AppConfig, dict[str, list[Bar]]]:
        eff = effective_config(self.cfg)
        eff.mode = "paper"
        eff.broker = "simulator"
        eff.starting_cash = self.cash
        eff.trading.capital_limit = 0.0
        eff.savings.amount = 0.0
        eff.news.enabled = False
        strategy = create_strategy(eff.strategy.name, eff.strategy.params)
        warm_days = int(strategy.warmup_bars * 1.6) + 30
        t0 = datetime(self.start_day.year, self.start_day.month, self.start_day.day, tzinfo=UTC) - timedelta(days=warm_days)
        t1 = datetime(self.end_day.year, self.end_day.month, self.end_day.day, 23, 59, tzinfo=UTC)
        data = self.data
        if data is None:
            from .data.yahoo import YahooProvider
            data = YahooProvider()
        bars: dict[str, list[Bar]] = {}
        for i, symbol in enumerate(eff.symbols):
            if self._stop.is_set():
                break
            self.message = f"Lade Kurse {symbol} ({i + 1}/{len(eff.symbols)}) …"
            try:
                series = [b for b in data.history(symbol, "1d", t0, t1) if b.final]
            except Exception as exc:
                raise RuntimeError(f"Kurse für {symbol} nicht ladbar: {exc}") from exc
            if series:
                bars[symbol] = series
        missing = [s for s in eff.symbols if s not in bars]
        if missing:
            raise RuntimeError(f"Keine Kurse für {', '.join(missing)} im gewählten Zeitraum")
        self._data_used = data
        if getattr(strategy, "needs_sentiment", False):
            self.message = "Lade Internet-Stimmung (Angst-und-Gier-Index) …"
            from .config import base_home
            from .data.sentiment import refresh
            try:
                refresh(base_home() / "cache" / "sentiment", eff.symbols,
                        wiki=bool(getattr(strategy, "needs_wiki", False)))
            except Exception as exc:              # ohne Stimmung: Trendregel ohne Hebel-Verstärkung
                log.warning("Stimmungsdaten für die Zeitreise fehlen: %s", exc)
        return eff, bars

    def tick_times(self, day: date) -> list[datetime]:
        """Die fünf Abfragen des Tages – mit „wie im echten Leben“ leicht verschoben."""
        if self.realism is not None:
            return self.realism.tick_times(day)
        return [datetime(day.year, day.month, day.day, h, m, tzinfo=UTC) for h, m in TICKS]

    def _sleep(self, seconds: float) -> None:
        end = time.monotonic() + seconds
        while not self._stop.is_set():
            left = end - time.monotonic()
            if left <= 0:
                break
            time.sleep(min(left, 0.05))

    def _run(self) -> None:
        try:
            self.state = "lädt"
            eff, bars = self._prepare()
            if self._stop.is_set():
                self.state, self.message = "gestoppt", "Abgebrochen"
                return
            cal = make_calendar(eff)
            cals = {"de": make_calendar(AppConfig(market="XETRA")), "us": make_calendar(AppConfig(market="NYSE"))}
            clock = {"now": self.sim_now}
            used = getattr(self, "_data_used", None)
            names = {s: (used.display_name(s) if used is not None else None) or s for s in bars}
            self.provider = ReplayProvider(bars, cals, lambda: clock["now"], names, intraday=self.realism)
            store = Store()                                   # eigenes Konto im Speicher – nie das echte Depot
            broker = make_sim_broker(eff, cal)
            if self.realism is not None:
                broker.execution = RandomExecution(broker.execution, self.seed)
            engine = TradingEngine(eff, broker, self.provider,
                                   create_strategy(eff.strategy.name, eff.strategy.params), store=store,
                                   calendar=cal, clock=lambda: clock["now"])
            engine.reports_enabled = False
            engine.listener = self._on_event
            self.engine = engine
            self.message = "Aufwärmphase: Kursgeschichte vor dem Start wird eingelesen …"
            engine.start_run(ts=clock["now"])
            engine.warmup()
            engine._publish()
            self.state = "läuft"
            self.message = ""
            crypto = any("-" in s for s in bars)
            day = self.start_day
            while day <= self.end_day and not self._stop.is_set():
                # Tage ohne Handel (Wochenende/Feiertag ohne Krypto) laufen schneller durch
                trading = crypto or cal.is_trading_day(day)
                span = self.seconds_per_day / len(TICKS) * (1.0 if trading else 0.15)
                times = self.tick_times(day)
                for i, now in enumerate(times):
                    while self._paused.is_set() and not self._stop.is_set():
                        time.sleep(0.05)
                    if self._stop.is_set():
                        break
                    clock["now"] = now
                    engine._process_commands()
                    engine.live_tick()
                    nxt = times[i + 1] if i + 1 < len(times) else self.tick_times(day + timedelta(days=1))[0]
                    self.sim_now, self._next_sim = now, nxt
                    self._tick_wall, self._tick_span = time.monotonic(), span
                    self._track_drawdown(engine)
                    if span > 0:
                        self._sleep(span)
                    self._make_room(span)
                self._update_benchmark(clock["now"])
                if time.monotonic() - getattr(self, "_published", 0.0) > 0.25 or self.seconds_per_day >= 0.2:
                    engine._publish()                     # Anzeige: höchstens ~4× pro Sekunde neu
                    self._published = time.monotonic()
                day += timedelta(days=1)
            engine._publish()
            self._finish(stopped=self._stop.is_set())
        except Exception as exc:
            log.exception("Zeitreise fehlgeschlagen")
            self.state, self.message = "fehler", str(exc)

    def _track_drawdown(self, engine: TradingEngine) -> None:
        if not engine.equity_curve:
            return
        value = float(engine.equity_curve[-1][1])
        self._peak = max(self._peak, value)
        if self._peak > 0:
            self.max_dd = max(self.max_dd, 1 - value / self._peak)

    def result_text(self) -> str:
        """Ergebnis in einem Satz (für Hinweis und Ergebniszeile)."""
        s = self.summary
        if not s:
            return ""
        from .money import fmt_money, fmt_pct
        text = (f"Aus {fmt_money(self.cash, 'EUR')} wurden {fmt_money(s['end_value'], 'EUR')} "
                f"({fmt_pct(s['return'], True, 1)}")
        text += f", {fmt_pct(s['cagr'], True, 1)} pro Jahr)" if s.get("cagr") is not None else ")"
        if s.get("benchmark") is not None:
            text += f". Einfach halten: {fmt_money(s['benchmark'], 'EUR')}"
        text += f". Größter Rückgang {fmt_pct(-s['max_drawdown'], digits=1)}, {s['trades']} Käufe und Verkäufe."
        return text

    def _on_event(self, ev: Event) -> None:
        with self._lock:
            if ev.category == "fill" and ev.message.startswith("Ausgeführt:"):
                self.fill_count += 1
            self.events.append(ev)
            if len(self.events) > 2000:
                del self.events[:1000]

    def _update_benchmark(self, now: datetime) -> None:
        """Vergleich „einfach halten“: Startgeld am ersten Tag gleich verteilt auf alle Werte, dann liegen lassen."""
        prov = self.provider
        if prov is None:
            return
        prices = {s: prov.last_close(s) for s in prov.bars}
        if not self._bench_start:
            if all(p is not None for p in prices.values()):
                self._bench_start = dict(prices)
            else:
                return
        n = len(self._bench_start)
        value = sum(self.cash / n * (prices[s] or p0) / p0 for s, p0 in self._bench_start.items())
        self.benchmark.append((now, Decimal(str(round(value, 2)))))

    def _finish(self, stopped: bool) -> None:
        snap = self.snapshot()
        if snap is None:
            self.state = "gestoppt" if stopped else "fertig"
            return
        dd = self.max_dd                              # über die ganze Reise gemessen (nicht nur angezeigte Punkte)
        end_value = float(snap.account.equity)
        days = max((self.sim_now.date() - self.start_day).days, 1)
        years = days / 365.25
        bench = float(self.benchmark[-1][1]) if self.benchmark else None
        fills = self.engine.store.fill_rows(self.engine.run_id) if self.engine and self.engine.run_id else []
        self.summary = {
            "end_value": end_value, "return": end_value / self.cash - 1,
            "cagr": (end_value / self.cash) ** (1 / years) - 1 if end_value > 0 and years >= 0.5 else None,
            "max_drawdown": dd, "benchmark": bench, "trades": len(fills),
            "costs": float(snap.account.fees_paid + snap.account.financing_paid), "days": days,
        }
        self.state = "gestoppt" if stopped else "fertig"
