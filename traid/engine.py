"""Handels-Engine: EIN Rechenkern für Backtest, Live-Simulation, Broker-Paper und Echtgeld.

Nur Uhr, Datenquelle und Broker wechseln. Ablauf je abgeschlossenem Balken:

1. offene Aufträge ausführen (Simulator) / neue Ausführungen abholen (Broker)
2. Zinsen/Leihgebühren, Margin-Prüfung, Risikostatus (Tagesverlust, Drawdown)
3. Stop-Loss / Take-Profit
4. Strategie -> Zielposition -> Risikoprüfung -> Auftrag
5. Daytrading: vor Handelsschluss glattstellen
6. Depotwert protokollieren
"""
from __future__ import annotations

import logging
import math
import queue
import threading
import time
import uuid
from collections import defaultdict, deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from enum import Enum
from pathlib import Path
from typing import Callable
from zoneinfo import ZoneInfo

from .brokers.base import Broker, BrokerError
from .brokers.simulator import SimBroker
from .config import AppConfig
from .data.base import DataError, DataProvider, interval_delta
from .fees import affordable_notional, get_fee_profile
from .market_calendar import MarketCalendar, get_calendar
from .metrics import compute_metrics, thin_curve
from .keepawake import keep_awake
from .models import (AccountSnapshot, Bar, Event, Fill, Mode, Order, OrderStatus, OrderType, Position, Quote, Side,
                     TimeInForce, utcnow)
from .money import ZERO, D, cents, fmt_money, fmt_qty, round_qty, sign
from .risk import RiskManager, is_risk_reducing
from .storage import Store
from .strategies.base import Signal, Strategy, StrategyContext

BERLIN = ZoneInfo("Europe/Berlin")
log = logging.getLogger("traid.engine")

LIVE_CONFIRM_WORD = "ECHTGELD"


class EngineState(str, Enum):
    IDLE = "idle"
    RUNNING = "running"
    PAUSED = "paused"
    STOPPED = "stopped"
    ERROR = "error"

    @property
    def label(self) -> str:
        return {"idle": "Bereit", "running": "Läuft", "paused": "Pausiert",
                "stopped": "Gestoppt", "error": "Fehler"}[self.value]


@dataclass
class EngineSnapshot:
    ts: datetime
    state: EngineState
    mode: Mode
    run_id: str | None
    account: AccountSnapshot
    open_orders: list[Order]
    recent_fills: list[Fill]
    equity_curve: list[tuple[datetime, Decimal]]
    last_prices: dict[str, tuple[Decimal, datetime]]
    signals: dict[str, tuple[float | None, str]]
    risk: dict
    market_open: bool
    message: str = ""
    max_leverage: Decimal = D("1")
    strategy_info: str = ""
    history: dict = field(default_factory=dict)        # Symbol -> [(Zeit, Schlusskurs)]
    names: dict = field(default_factory=dict)          # Symbol -> Klarname
    pending: dict = field(default_factory=dict)        # Symbol -> Ziel, das zur nächsten Eröffnung ausgeführt wird
    interval: str = ""
    strategy_key: str = ""
    strategy_label: str = ""                           # Autopilot: aktuell gewählte Strategie
    choices: list = field(default_factory=list)        # Autopilot: Wechsel (Zeit, von, nach)
    shadow: list = field(default_factory=list)         # Autopilot: (Name, Rendite p. a., Einbruch, aktiv)
    protection: float | None = None                    # Gewinnsicherung: riskant investierbarer Anteil (0–1)
    protection_limit: float = 0.0                      # eingestellter max. Verlust
    ticks: int = 0                                     # erfolgreiche Kursabrufe seit dem Start (0 = Kurse laden)
    #: Stufenwechsel (Version 4.1): Werte der alten Stufe, die TRAID gerade verkauft – Symbol -> Hinweis
    leftover: dict = field(default_factory=dict)


@dataclass
class BacktestResult:
    run_id: str | None
    metrics: dict
    equity_curve: list[tuple[datetime, Decimal]]
    fills: list[Fill]
    orders: list[Order]
    events: list[Event]
    rejected: int = 0
    data_hash: str = ""
    strategy: str = ""


@dataclass
class ManualOrderRequest:
    symbol: str
    action: str                 # buy | sell | short | cover
    qty: Decimal | None = None
    amount: Decimal | None = None
    order_type: OrderType = OrderType.MARKET
    limit_price: Decimal | None = None
    stop_price: Decimal | None = None
    tif: TimeInForce = TimeInForce.DAY


@dataclass
class _Command:
    name: str
    payload: object = None
    reply: "queue.Queue | None" = field(default=None)


class TradingEngine:
    def __init__(self, cfg: AppConfig, broker: Broker, data: DataProvider | None, strategy: Strategy,
                 store: Store | None = None, clock: Callable[[], datetime] | None = None,
                 calendar: MarketCalendar | None = None, live_confirmed: bool = False,
                 listener: Callable[[Event], None] | None = None, kill_file: Path | None = None,
                 record_equity_every: int = 1):
        self.cfg = cfg
        self.mode = cfg.mode_enum
        self.broker = broker
        self.data = data
        self.strategy = strategy
        self.store = store
        self.clock = clock or utcnow
        self.calendar = calendar or get_calendar(cfg.market, cfg.extra_holidays)
        self.listener = listener
        self.kill_file = kill_file
        # Not-Aus für ALLE Konten: <gemeinsamer Datenordner>/STOP (zusätzlich zur Datei im Konto-Ordner)
        self.global_kill_file: Path | None = None
        if kill_file is not None:
            from .config import active_account, base_home
            if active_account():
                self.global_kill_file = base_home() / "STOP"
        self.symbols = list(dict.fromkeys(s.strip() for s in cfg.symbols if s.strip()))
        safe = cfg.trading.safe_symbol.strip()
        if safe and cfg.trading.protection > 0 and safe not in self.symbols:
            self.symbols.append(safe)
            cfg.trading.safe_extra = True
        #: Sicherer Baustein, der nur den geschützten Teil aufnimmt (nicht von der Strategie verteilt)
        self.safe_only = safe if (safe and cfg.trading.safe_extra and cfg.trading.protection > 0) else None
        self.strategy_symbols = [s for s in self.symbols if s != self.safe_only]
        self.interval = cfg.interval
        self.delta = interval_delta(cfg.interval)
        self.fee_profile = get_fee_profile(cfg.fee_profile)
        self.leverage = D(str(cfg.trading.leverage))
        self.allow_short = cfg.trading.allow_short
        self.allow_fractional = cfg.trading.allow_fractional
        from dataclasses import replace as _replace
        from .config import drawdown_limit
        risk_cfg = cfg.risk
        if drawdown_limit(cfg) > cfg.risk.max_drawdown_pct:
            risk_cfg = _replace(cfg.risk, max_drawdown_pct=drawdown_limit(cfg))
        from .market_calendar import trades_around_the_clock
        #: Krypto in einem Börsen-Korb: rund um die Uhr handeln (Wochenend-Absturz nicht erst Montag 9 Uhr)
        self._always_open = set() if self.calendar.always_open else \
            {s for s in self.symbols if trades_around_the_clock(s)}
        self.risk = RiskManager(risk_cfg, self.fee_profile, self.calendar, cfg.trading.allow_short,
                                cfg.trading.allow_fractional,
                                max(D(str(cfg.trading.min_order_value)), broker.min_notional),
                                cfg.trading.sell_fee_reserve, enforce_hours=self.mode is not Mode.BACKTEST,
                                capital_limit=self._capital_limit(cfg), managed_symbols=list(cfg.symbols),
                                always_open_symbols=self._always_open)
        self._savings_month: str | None = None
        self._resumed = False
        self._saved_state: dict[str, str] = {}
        #: noch nicht investierte Sparplan-Raten: nur dafür darf die Umschicht-Schwelle übersprungen werden
        self._savings_budget = ZERO
        #: Vergleichsdepots schreiben keine eigenen Tages-/Wochenberichte
        self.reports_enabled = True
        self._alert_watch = None              # Alarme (traid/alerts.py), beim ersten Tick geladen
        if self.risk.capital_limit is not None and self.store is not None \
                and self.mode in (Mode.BROKER_PAPER, Mode.LIVE):
            extra = self.store.get_checkpoint("__global__", self._savings_key())
            if extra:
                self.risk.capital_limit += D(extra)      # bisherige Sparplan-Raten erhöhen das Budget
        if self.mode is Mode.LIVE:
            if not live_confirmed:
                raise PermissionError("Echtgeld-Modus nicht bestätigt. Start nur mit ausdrücklicher Bestätigung "
                                      f"('{LIVE_CONFIRM_WORD}').")
            if not broker.is_live_money:
                raise PermissionError("Echtgeld-Modus verlangt einen Echtgeld-Broker-Zugang")
            try:
                can_withdraw = broker.can_withdraw()
            except Exception:                         # Prüfung nicht möglich: Hinweis steht im Verbindungstest
                can_withdraw = None
            if can_withdraw is True:
                raise PermissionError("Der API-Schlüssel darf Geld abheben (Auszahlungsrecht). TRAID handelt damit "
                                      "nicht – beim Broker einen Schlüssel OHNE Auszahlungsrecht anlegen.")
        if self.mode is not Mode.LIVE and broker.is_live_money:
            raise PermissionError("Broker ist auf ECHTGELD konfiguriert, Modus ist aber nicht 'live'")

        self.state = EngineState.IDLE
        self.run_id: str | None = None
        self.history: dict[str, deque[Bar]] = defaultdict(lambda: deque(maxlen=max(strategy.warmup_bars * 2, 600)))
        self.last_bar_ts: dict[str, datetime] = {}
        self.last_prices: dict[str, tuple[Decimal, datetime]] = {}
        self.quotes: dict[str, Quote] = {}
        self.signals: dict[str, tuple[float | None, str]] = {}
        self.events: deque[Event] = deque(maxlen=2000)
        self.equity_curve: list[tuple[datetime, Decimal]] = []
        self._equity_rows: list[tuple] = []
        self._orders: dict[str, Order] = {}
        self._fills: list[Fill] = []
        self._seen_pos: dict[str, Decimal] = {}
        self._blocked: dict[str, int] = {}        # nach Stop-Loss: Richtung gesperrt bis Signalwechsel
        self._last_reject: dict[str, str] = {}
        self._pending_signals: dict[str, Signal] = {}
        self._protect_peaks: deque = deque()
        self._ca_since: dict[str, datetime] = {}
        self._run_started: datetime | None = None
        self._sub_account = None
        self._budget_base = ZERO
        self._report_day = None
        self._thread_alive_hint = False
        self._last_signal: dict[str, Signal] = {}
        #: Stufenwechsel ohne Ausverkauf (Version 4.1): gehaltene Werte außerhalb der Stufe bekommen weiter Kurse
        #: (_extra); was TRAID selbst gekauft hat, wird zum nächsten Handelszeitpunkt verkauft (_leftover: Menge)
        self._extra: set[str] = set()
        self._extra_closes: dict[str, list[float]] = {}       # geprüfte Schlusskurse (Plausibilität)
        self._extra_bar_ts: dict[str, datetime] = {}
        self._leftover: dict[str, Decimal] = {}
        self._leftover_started = False
        self._data_warned: set[str] = set()
        from .priceguard import PriceGuard
        #: Kursprüfung (Schutz vor Datenfehlern der Kursquelle), traid/priceguard.py
        self.price_guard = PriceGuard() if getattr(cfg.risk, "price_check", True) else None
        self._stale_warned: set[str] = set()
        self._seq = 0
        self._last_day = None
        self._lock = threading.RLock()
        self._commands: queue.Queue[_Command] = queue.Queue()
        self._wake = threading.Event()
        self._stop_event = threading.Event()
        self._snapshot: EngineSnapshot | None = None
        self._market_open = False
        self._market_msg_shown: bool | None = None
        self._consecutive_errors = 0
        self._ticks = 0                                # erfolgreiche Kursabrufe (Anzeige: „Kurse werden geladen“)
        self._last_equity_write = 0.0
        self._rejected = 0
        self._record_every = max(1, record_equity_every)
        self._bar_counter = 0

    # ================================================================== Hilfen
    def emit(self, level: str, category: str, message: str, data: dict | None = None,
             ts: datetime | None = None) -> Event:
        event = Event(ts or self._now(), level, category, message, data or {})
        self.events.append(event)
        if self.store:
            try:
                self.store.add_event(self.run_id, event)
            except Exception:  # pragma: no cover - Protokoll darf Handel nicht stoppen
                log.exception("Ereignis konnte nicht gespeichert werden")
        getattr(log, "warning" if level == "warn" else ("error" if level == "error" else "info"))(
            "[%s] %s", category, message)
        if self.listener:
            try:
                self.listener(event)
            except Exception:  # pragma: no cover
                log.exception("Listener-Fehler")
        return event

    def _now(self) -> datetime:
        return getattr(self, "_sim_now", None) or self.clock()

    @property
    def is_sim(self) -> bool:
        return isinstance(self.broker, SimBroker)

    def _account(self) -> AccountSnapshot:
        return self.broker.account()

    def _open_orders(self) -> list[Order]:
        return [o for o in self._orders.values() if not o.status.is_final]

    def _next_order_id(self) -> str:
        self._seq += 1
        return f"{self.run_id or 'run'}-{self._seq:05d}"

    def _pos(self, symbol: str) -> Decimal:
        return self._seen_pos.get(symbol, ZERO)

    # ================================================================== Lauf
    def start_run(self, data_hash: str | None = None, ts: datetime | None = None) -> str:
        ts = ts or self.clock()
        snap = self._account()
        starting = snap.equity if not self.is_sim else D(str(self.cfg.starting_cash))
        if self.store:
            self.run_id = self.store.create_run(
                mode=self.mode.value, broker=self.broker.name, data_provider=self.data.name if self.data else "-",
                strategy=self.strategy.describe(), config=self.cfg.to_dict(), config_hash=self.cfg.config_hash(),
                starting_cash=starting, currency=snap.currency, ts=ts, data_hash=data_hash)
        else:
            self.run_id = f"mem{int(time.time() * 1000) % 10**8}"
        self._seen_pos = {s: p.qty for s, p in snap.positions.items()}
        foreign: dict[str, Decimal] = {}
        if self._own_only:
            # Mit Budget-Deckel verwaltet TRAID nur, was es selbst gekauft hat – eigene Bestände bleiben unberührt
            own = self._own_positions()
            shorts = self.broker.short_positions()     # Margin-Shorts getrennt von Spot-Beständen (Kraken)
            self._seen_pos = {}
            for symbol in set(own) | {s for s in snap.positions if s in self.symbols}:
                at_broker = snap.positions[symbol].qty if symbol in snap.positions else ZERO
                mine = own[symbol].qty if symbol in own else ZERO
                short_at_broker = (shorts or {}).get(symbol, ZERO)
                if mine > 0:
                    mine = min(mine, max(at_broker + short_at_broker, ZERO))
                elif mine < 0:
                    mine = max(mine, -short_at_broker if shorts is not None else min(at_broker, ZERO))
                if mine != 0:
                    self._seen_pos[symbol] = mine
                if at_broker - mine != 0:
                    foreign[symbol] = at_broker - mine
        self._run_started = ts
        self.state = EngineState.RUNNING
        self._load_risk_state(ts)
        self.emit("info", "system",
                  f"Lauf {self.run_id} gestartet – Modus {self.mode.label}, Broker {self.broker.name}, "
                  f"Strategie {self.strategy.describe()}, Startwert {fmt_money(starting, snap.currency)}", ts=ts)
        if not self.is_sim and self._own_only:
            if foreign:
                text = ", ".join(f"{s} {fmt_qty(q)}" for s, q in foreign.items())
                self.emit("info", "system", f"Eigene Bestände im Konto bleiben unberührt: {text}. TRAID verwaltet nur, "
                                            "was es selbst gekauft hat (Budget-Deckel).", ts=ts)
        elif not self.is_sim and snap.positions:
            pos_text = ", ".join(f"{s}: {fmt_qty(p.qty)}" for s, p in snap.positions.items())
            self.emit("warn", "system", f"Bestehende Positionen beim Broker: {pos_text}. Positionen in den "
                                        f"konfigurierten Symbolen werden von der Strategie verwaltet.", ts=ts)
        if not self.is_sim:
            self._find_leftovers(ts)
        return self.run_id

    def _own_view(self, snap: AccountSnapshot) -> AccountSnapshot:
        """Mit Budget-Deckel beim Broker: TRAIDs eigener Anteil (Budget + eigenes Ergebnis) statt des ganzen Kontos –
        für Anzeige, Berichte und die Tagesverlust-/Drawdown-Grenzen. Eigene Bestände bleiben außen vor."""
        if not self._own_only:
            return snap
        sub = self._budget_account()
        for symbol, (price, _) in self.last_prices.items():
            sub.mark(symbol, price)
        own = sub.snapshot(self.cfg.risk.max_leverage, snap.ts, source=f"{snap.source} · TRAID-Anteil")
        from dataclasses import replace as _replace
        return _replace(own, buying_power=min(own.buying_power, snap.buying_power))

    def _risk_view(self) -> AccountSnapshot:
        """Konto, wie es die Risikoprüfung sehen soll: bei eigenen Beständen nur TRAIDs Positionen."""
        snap = self._account()
        if not self._own_only:
            return snap
        from dataclasses import replace as _replace
        positions = {}
        for symbol, qty in self._seen_pos.items():
            if qty == 0:
                continue
            base = snap.positions.get(symbol)
            positions[symbol] = Position(symbol, qty, base.avg_price if base else ZERO,
                                         base.last_price if base else None)
        return _replace(snap, positions=positions)

    @property
    def _own_only(self) -> bool:
        """Broker-Konto mit Budget-Deckel: nur eigene Bestände und eigene Aufträge anfassen."""
        return not self.is_sim and self._budget_persistent

    def _own_positions(self) -> dict:
        """Bestände aus TRAIDs eigenen Ausführungen (alle Läufe mit diesem Broker und dieser Konto-Art)."""
        from .portfolio import Account
        acct = Account(0, self.cfg.currency)
        for fill in self.store.fills_for_account(self.mode.value, self.broker.name) if self.store else []:
            acct.apply_fill(fill)
        return {s: p for s, p in acct.positions.items() if p.qty != 0}

    # ================================================================== Stufenwechsel ohne Ausverkauf (Version 4.1)
    def level_name(self) -> str | None:
        """Name der eingestellten Stufe („Clever“) – None bei eigener Auswahl."""
        from .config import RISK_PRESETS, matching_preset
        ap = getattr(self.cfg, "autopilot", None)
        key = matching_preset(ap) if ap is not None and ap.enabled else None
        return RISK_PRESETS[key]["name"].split(" (")[0] if key else None

    def _not_in_level(self) -> str:
        name = self.level_name()
        return f"nicht zur Stufe „{name}“" if name else "nicht zu den eingestellten Werten"

    def _find_leftovers(self, ts: datetime | None = None) -> None:
        """Gehaltene Werte, die nicht (mehr) zu den eingestellten Werten gehören – z. B. nach einem Stufenwechsel.

        Alle bekommen weiter aktuelle Kurse (sonst stünden sie mit dem Kurs ihres Kaufs im Depot). Was TRAID selbst
        gekauft hat (nicht „Handel von Hand“), verkauft es zum nächsten Handelszeitpunkt – nur diese Werte. Gemeinsame
        Werte bleiben im Depot; die neue Stufe passt nur ihre Größe an. Eigene Bestände im Broker-Konto bleiben
        unberührt (gezählt wird nur, was TRAID selbst gekauft hat)."""
        current = set(self.symbols)
        held: dict[str, Decimal] = {}
        if self.is_sim or self._own_only:
            held = {s: q for s, q in self._seen_pos.items() if q != 0 and s not in current}
        elif self.store is not None:
            try:
                snap = self._account()
                mine = self._own_positions()
            except Exception as exc:               # Broker gerade nicht erreichbar: beim nächsten Start wieder
                log.warning("Altbestand nicht bestimmbar: %s", exc)
                mine, snap = {}, None
            for symbol, pos in mine.items():
                at_broker = snap.positions[symbol].qty if snap and symbol in snap.positions else ZERO
                if symbol in current or at_broker == 0 or sign(at_broker) != sign(pos.qty):
                    continue
                held[symbol] = min(abs(pos.qty), abs(at_broker)) * sign(pos.qty)
        auto: set[str] = set()
        if held and self.store is not None:
            auto = (self.store.auto_traded_symbols(run_id=self.run_id) if self.is_sim else
                    self.store.auto_traded_symbols(mode=self.mode.value, broker=self.broker.name))
        self._leftover = {s: q for s, q in held.items() if s in auto}
        # Bewertung: im Simulator und beim eigenen TRAID-Anteil alle gehaltenen Werte; sonst bewertet der Broker
        self._extra = set(held) if (self.is_sim or self._own_only) else set(self._leftover)
        from .market_calendar import trades_around_the_clock
        crypto = {s for s in self._extra if trades_around_the_clock(s)}
        if crypto and not self.calendar.always_open:
            self._always_open |= crypto                      # Krypto rund um die Uhr verkaufen, nicht erst Montag
            self.risk.always_open_symbols |= crypto
        if self._leftover:
            self.risk.managed_symbols |= set(self._leftover)   # zählt beim Budget-Deckel mit, bis verkauft
            self._leftover_started = True
            names = ", ".join(self.display_name(s) for s in sorted(self._leftover))
            one = len(self._leftover) == 1
            self.emit("info", "system",
                      f"Stufenwechsel: {names} {'gehört' if one else 'gehören'} {self._not_in_level()} – "
                      f"TRAID verkauft nur {'diesen Wert' if one else 'diese Werte'} zum nächsten Handelszeitpunkt "
                      "(solange der Autopilot arbeitet). Alles andere bleibt im Depot und wird an die neue Stufe "
                      "angepasst – gehandelt werden nur die Unterschiede.",
                      {"kind": "umstellung", "symbols": sorted(self._leftover)}, ts=ts)
        manual = sorted(self._extra - set(self._leftover))
        if manual:
            self.emit("info", "system", "Von Hand gekaufte Werte außerhalb der Stufe bleiben unberührt: "
                      + ", ".join(self.display_name(s) for s in manual) + " (TRAID verfolgt nur ihre Kurse).", ts=ts)

    def leftover_status(self) -> dict[str, str]:
        """Für die Oberfläche: Symbol -> kurzer Hinweis, was mit dem Wert der alten Stufe passiert."""
        out = {}
        busy = {o.symbol for o in self._open_orders() if o.tag == "umstellung"}
        for symbol in self._leftover:
            if symbol in busy:
                out[symbol] = "wird gerade verkauft (Stufenwechsel)"
            elif self.state is not EngineState.RUNNING:
                out[symbol] = "gehört nicht zur Stufe – wird verkauft, sobald der Autopilot arbeitet"
            elif not self._open_for(symbol):
                out[symbol] = "gehört nicht zur Stufe – wird zur nächsten Börsenöffnung verkauft"
            else:
                out[symbol] = "gehört nicht zur Stufe – wird verkauft"
        return out

    def _update_extra_prices(self, now: datetime, count: int = 3) -> None:
        """Kurse für gehaltene Werte außerhalb der Stufe – nur für Bewertung und Umschichtung, nie für die Strategie
        (sie kommen deshalb nicht in die Kurshistorie, die Portfolio-Regeln wie die Rotation sehen)."""
        if self.data is None or not self._extra:
            return
        from .priceguard import plausible
        for symbol in sorted(self._extra):
            try:
                bars = self.data.recent(symbol, self.interval, count, now)
                quote = self.data.latest_quote(symbol)
            except DataError as exc:
                if symbol not in self._data_warned:
                    self._data_warned.add(symbol)
                    self.emit("warn", "data", f"{symbol}: keine Kurse ({exc})", ts=now)
                continue
            if symbol in self._data_warned:
                self._data_warned.discard(symbol)
                self.emit("info", "data", f"{symbol}: Kurse wieder verfügbar", ts=now)
            if quote is not None:
                self.quotes[symbol] = quote
            if not bars:
                continue
            last = bars[-1]
            price, pts = last.close, min(now, last.ts + self.delta)
            if quote is not None and quote.ts >= last.ts:
                price, pts = quote.last, quote.ts
            closes = self._extra_closes.setdefault(symbol, [])
            if self.price_guard is not None and not plausible(float(price), closes[-80:]):
                key = f"guard-now:{symbol}"
                if key not in self._data_warned:
                    self._data_warned.add(key)
                    self.emit("warn", "data", f"{symbol}: aktueller Kurs {fmt_money(price, self.cfg.currency)} ist "
                                              "unplausibel – wird für Bewertung und Aufträge nicht verwendet (Schutz "
                                              "vor Datenfehlern).", ts=now)
                continue
            for bar in bars:
                last_ts = self._extra_bar_ts.get(symbol)
                if bar.final and (last_ts is None or bar.ts > last_ts):
                    closes.append(float(bar.close))
                    self._extra_bar_ts[symbol] = bar.ts
            del closes[:-120]
            self.last_prices[symbol] = (price, pts)

    def _unwind_leftovers(self, now: datetime) -> bool:
        """Werte der alten Stufe verkaufen (Short: eindecken) – nur bei laufendem Autopiloten und offener Börse.

        Rückgabe: True, solange Verkaufsaufträge dafür offen sind – Käufe der neuen Stufe warten dann, damit sie nicht
        am noch gebundenen Geld scheitern (im Simulator sind die Verkäufe sofort ausgeführt)."""
        busy = {o.symbol for o in self._open_orders()}
        submitted = False
        for symbol in sorted(self._leftover):
            want = self._leftover[symbol]
            current = self._pos(symbol)
            if current == 0 or sign(current) != sign(want):
                self._leftover_done(symbol)
                continue
            if self.state is not EngineState.RUNNING or symbol in busy or not self._open_for(symbol):
                continue
            price, pts = self.last_prices.get(symbol, (None, None))
            if price is None:
                continue
            reason = f"gehört {self._not_in_level()}"
            if self._tax_hold(symbol, Signal(0.0, reason), 0.0, now, price):
                continue
            qty = min(abs(want), abs(current)) * sign(current)
            min_qty = self._min_qty(symbol)
            if min_qty and abs(qty) < min_qty:
                self._note_once(symbol, now, f"{symbol}: Restbestand {fmt_qty(qty)} liegt unter der Mindestmenge "
                                             f"{min_qty} und kann beim Broker nicht verkauft werden")
                self._leftover_done(symbol)
                continue
            order = self._new_order(symbol, -qty, "umstellung", now)
            order.reason = f"Stufenwechsel: {self.display_name(symbol)} {reason}"
            self.emit("info", "strategy", f"Stufenwechsel: {self.display_name(symbol)} {reason} -> "
                                          f"{order.describe()}", ts=now)
            submitted |= self._submit(order, price, pts, now)
        if submitted and self.is_sim:
            self._sim_fill_at_prices(now)                 # Simulator: sofort zum aktuellen Kurs ausführen
            self._collect_fills()
            for symbol in list(self._leftover):
                if self._pos(symbol) == 0:
                    self._leftover_done(symbol)
        if self._leftover_started and not self._leftover:
            self._leftover_started = False
            name = self.level_name()
            self.emit("info", "system", "Stufenwechsel abgeschlossen – das Depot folgt jetzt ganz "
                      + (f"der Stufe „{name}“." if name else "den eingestellten Werten."), {"kind": "umstellung"},
                      ts=now)
        return any(o.tag == "umstellung" for o in self._open_orders())

    def _leftover_done(self, symbol: str) -> None:
        self._leftover.pop(symbol, None)
        if self._pos(symbol) == 0:
            self._extra.discard(symbol)

    def resume_run(self, run_id: str, announce: bool = True) -> None:
        """Setzt einen gespeicherten Simulationslauf fort (nach Absturz/Neustart).

        Kassenbuch und Positionen werden aus der Datenbank neu aufgebaut und
        gegen den Kassenbuch-Saldo geprüft. Der Lauf startet PAUSIERT.
        announce=False (Tagesbetrieb, mehrmals täglich): nur eine stille Info statt der Warnung.
        """
        if not self.store or not isinstance(self.broker, SimBroker):
            raise ValueError("Fortsetzen ist nur für Simulationsläufe mit Datenbank möglich")
        run = self.store.get_run(run_id)
        if run is None:
            raise ValueError(f"Lauf {run_id} nicht gefunden")
        acct = self.broker.acct
        if acct.positions or acct.fees_paid:
            raise ValueError("Simulator ist nicht frisch")
        fills = self.store.fills(run_id)
        timeline: list[tuple] = [(f.ts, 0, "fill", f) for f in fills]
        for row in self.store.ledger(run_id):
            if row["kind"] in ("interest", "borrow", "dividend", "split") or \
                    (row["kind"] == "deposit" and row["ref"] != "start"):
                timeline.append((datetime.fromisoformat(row["ts"]), 1, row["kind"], row))
        for _, _, kind, item in sorted(timeline, key=lambda x: (x[0], x[1])):
            if kind == "fill":
                self.broker.realized_by_fill[item.fill_id] = acct.apply_fill(item)
            elif kind in ("interest", "borrow"):
                acct.charge(-D(item["amount"]), kind)
            elif kind == "deposit":
                acct.deposit(D(item["amount"]))
            elif kind == "dividend":
                acct.credit_dividend(D(item["amount"]))
            elif kind == "split":
                symbol, _, ratio = item["ref"].split("|")
                acct.apply_split(symbol, D(ratio))
        expected = self.store.ledger_balance(run_id)
        if cents(acct.cash) != cents(expected):
            raise RuntimeError(f"Kassenbuch passt nicht: Konto {acct.cash} ≠ Buchungen {expected} – "
                               "Lauf wird nicht fortgesetzt")
        for fill in fills:
            self.broker.mark(fill.symbol, fill.price, fill.ts)
        self.run_id = run_id
        self._run_started = datetime.fromisoformat(run["created_at"])
        self._fills = fills[-200:]
        self._seen_pos = {s: p.qty for s, p in acct.positions.items()}
        self._seq = len(self.store.orders(run_id, limit=10**6))
        self.equity_curve = self.store.equity_curve(run_id)[-5000:]
        self.state = EngineState.PAUSED
        self.store.set_run_status(run_id, "paused")
        self._resumed = True
        positions = ", ".join(f"{s} {fmt_qty(p.qty)}" for s, p in acct.positions.items() if p.qty) or "keine"
        if not announce:
            self.emit("info", "system", f"Depot geladen – Kassenbuch geprüft (Cash {fmt_money(acct.cash, acct.currency)}"
                                        f", Positionen: {positions})")
        else:
            self.emit("warn", "system", f"Lauf {run_id} wiederhergestellt – Kassenbuch geprüft "
                                        f"(Cash {fmt_money(acct.cash, acct.currency)}, Positionen: {positions}). "
                                        "Lauf ist PAUSIERT – zum Weiterhandeln 'Fortsetzen' drücken.")
        self._find_leftovers()                 # nach einem Stufenwechsel: Werte der alten Stufe

    def finish_run(self, status: str = "finished", result: dict | None = None) -> None:
        self._flush_equity()
        if self.store and self.run_id:
            self.store.finish_run(self.run_id, status, self._now(), result)

    # ================================================================== Befehle (thread-sicher)
    def _send(self, name: str, payload=None, wait: bool = False, timeout: float = 30.0):
        reply: queue.Queue | None = queue.Queue() if wait else None
        self._commands.put(_Command(name, payload, reply))
        self._wake.set()
        if reply is not None:
            try:
                return reply.get(timeout=timeout)
            except queue.Empty:
                return (False, "Zeitüberschreitung – Engine reagiert nicht")
        return None

    def pause(self):
        return self._send("pause")

    def resume(self):
        return self._send("resume")

    def stop(self, flatten: bool = False, resumable: bool = False):
        """resumable=True (Programm wird geschlossen): Lauf gilt als unterbrochen und wird beim nächsten Start
        fortgesetzt statt neu begonnen."""
        self._send("stop", {"flatten": flatten, "resumable": resumable})

    def kill(self):
        """NOT-AUS: alle Aufträge stornieren, alle Positionen schließen, stoppen."""
        self._send("kill")

    def reset_risk_lock(self):
        self._send("reset_risk")

    def submit_manual(self, req: ManualOrderRequest, wait: bool = True):
        return self._send("manual", req, wait=wait)

    def request_report(self, day=None):
        """Tagesbericht schreiben (thread-sicher über den Worker). Rückgabe: (ok, Pfad/Fehler)."""
        if self._stop_event.is_set() or not (self._thread_alive_hint):
            return self._do_report(day)
        return self._send("report", day, wait=True)

    def cash_transfer(self, amount, wait: bool = True):
        """Virtuelles Geld ein- (positiv) oder auszahlen (negativ) – nur im Testbetrieb."""
        return self._send("cash", amount, wait=wait)

    def _process_commands(self) -> None:
        while True:
            try:
                cmd = self._commands.get_nowait()
            except queue.Empty:
                return
            result = (True, "")
            try:
                if cmd.name == "pause":
                    self._do_pause()
                    self._error_paused = False     # Pause von Hand: nicht automatisch weitermachen
                elif cmd.name == "resume":
                    self._do_resume()
                elif cmd.name == "stop":
                    payload = cmd.payload if isinstance(cmd.payload, dict) else {"flatten": bool(cmd.payload)}
                    self._do_stop(bool(payload.get("flatten")), bool(payload.get("resumable")))
                elif cmd.name == "kill":
                    self._do_kill("Not-Aus ausgelöst")
                elif cmd.name == "reset_risk":
                    self.risk.reset_lock()
                    self._save_risk_state()
                    self.emit("info", "risk", "Risikosperre manuell aufgehoben")
                elif cmd.name == "manual":
                    result = self._do_manual(cmd.payload)
                elif cmd.name == "cash":
                    result = self._do_cash(cmd.payload)
                elif cmd.name == "report":
                    result = self._do_report(cmd.payload)
            except Exception as exc:  # pragma: no cover - defensive
                log.exception("Befehl %s fehlgeschlagen", cmd.name)
                result = (False, str(exc))
                self.emit("error", "system", f"Befehl {cmd.name} fehlgeschlagen: {exc}")
            if cmd.reply is not None:
                cmd.reply.put(result)

    def _do_pause(self) -> None:
        if self.state is EngineState.RUNNING:
            for order in self._open_orders():
                self._cancel(order, "Pause")
            self.state = EngineState.PAUSED
            if self.store and self.run_id:
                self.store.set_run_status(self.run_id, "paused")
            self.emit("info", "system", "Pausiert – keine neuen Aufträge, offene Aufträge storniert")

    def _auto_resume_after_errors(self) -> None:
        """Nach einer Pause wegen Netz-/Broker-Fehlern (z. B. nachts Internet weg) von selbst weitermachen, sobald
        zwei Abfragen hintereinander klappen. Eine Pause von Hand bleibt bestehen."""
        if not getattr(self, "_error_paused", False) or self.state is not EngineState.PAUSED:
            return
        self._ok_since_error_pause = getattr(self, "_ok_since_error_pause", 0) + 1
        if self._ok_since_error_pause >= 2:
            self._do_resume()
            self.emit("info", "system", "Verbindung wieder stabil – Lauf läuft automatisch weiter")

    def _do_resume(self) -> None:
        self._error_paused = False
        self._ok_since_error_pause = 0
        if self.state is EngineState.PAUSED:
            self.state = EngineState.RUNNING
            if self.store and self.run_id:
                self.store.set_run_status(self.run_id, "running")
            self.emit("info", "system", "Fortgesetzt – nächste neue Gelegenheit wird abgewartet")

    def _do_stop(self, flatten: bool, resumable: bool = False) -> None:
        for order in self._open_orders():
            self._cancel(order, "Stopp")
        if flatten:
            self._flatten_all("Stopp mit Glattstellung")
            resumable = False
        self.state = EngineState.STOPPED
        self._stop_event.set()
        if resumable:
            self.emit("info", "system", "Unterbrochen (Programm geschlossen) – wird beim nächsten Start fortgesetzt")
        else:
            self.emit("info", "system", "Gestoppt" + (" – alle Positionen geschlossen" if flatten else
                                                     " – Positionen bleiben bestehen"))
        if self.mode is not Mode.BACKTEST:
            self._do_report()
        self.finish_run("interrupted" if resumable else "stopped", self._result_summary())

    def _do_kill(self, reason: str) -> None:
        self.emit("error", "risk", f"NOT-AUS: {reason} – storniere alle Aufträge und schließe alle Positionen"
                  + (" (nur TRAIDs eigene)" if self._own_only else ""))
        try:
            if self._own_only:
                for order in self._open_orders():
                    self._cancel(order, "Not-Aus")
            else:
                self.broker.cancel_all()
        except Exception as exc:
            self.emit("error", "order", f"Stornieren fehlgeschlagen: {exc}")
        for order in self._open_orders():
            order.status = OrderStatus.CANCELED
            order.reason = "Not-Aus"
            self._store_order(order)
        self._flatten_all(reason)
        self.risk.lock("kill", reason)
        self.state = EngineState.STOPPED
        self._stop_event.set()
        self.finish_run("killed", self._result_summary())

    def _flatten_all(self, reason: str) -> None:
        if self.is_sim:
            self.broker.close_all_positions(self._now(), reason)  # type: ignore[call-arg]
        elif self._own_only:
            # nur TRAIDs eigene Bestände verkaufen, nie den Rest des Kontos
            now = self._now()
            for symbol, qty in list(self._seen_pos.items()):
                if qty == 0 or symbol not in self.symbols:
                    continue
                order = self._new_order(symbol, -qty, "flatten", now)
                price, pts = self.last_prices.get(symbol, (None, None))
                try:
                    if price is not None:
                        self._submit(order, price, pts, now)
                    else:
                        self._store_order(self.broker.submit_order(order))
                except Exception as exc:
                    self.emit("error", "order", f"Verkauf {symbol} fehlgeschlagen: {exc} – BITTE MANUELL PRÜFEN")
        else:
            try:
                self.broker.close_all_positions()
            except Exception as exc:
                self.emit("error", "order", f"Glattstellen beim Broker fehlgeschlagen: {exc} – BITTE MANUELL PRÜFEN")
        self._collect_fills()

    # ================================================================== Aufträge
    def _store_order(self, order: Order) -> None:
        self._orders[order.id] = order
        if len(self._orders) > 3000:
            final = [oid for oid, o in self._orders.items() if o.status.is_final]
            for oid in final[:-1000]:
                del self._orders[oid]
            if isinstance(self.broker, SimBroker):
                self.broker.prune()
        if self.store and self.run_id:
            self.store.upsert_order(self.run_id, order)

    def _cancel(self, order: Order, reason: str) -> None:
        try:
            self.broker.cancel_order(order.id)
        except Exception as exc:
            self.emit("warn", "order", f"Stornierung {order.id} fehlgeschlagen: {exc}")
            return
        if not order.status.is_final:
            order.status = OrderStatus.CANCELED
            order.reason = reason
        order.updated_at = self._now()
        self._store_order(order)

    def _submit(self, order: Order, ref_price: Decimal, price_ts: datetime | None, now: datetime) -> bool:
        by_hand = order.tag == "manuell" and self.state is EngineState.PAUSED     # Handel von Hand bei Pause (4.2)
        if self.state not in (EngineState.RUNNING,) and order.tag not in ("liquidation", "flatten", "stop_loss") \
                and not by_hand:
            order.status = OrderStatus.REJECTED
            order.reason = f"Engine ist {self.state.label}"
            self._store_order(order)
            return False
        if self.risk.locked and order.tag.startswith("strategie"):
            pending = sum((o.signed_remaining for o in self._open_orders() if o.symbol == order.symbol), ZERO)
            if not is_risk_reducing(self._pos(order.symbol) + pending, order.qty * order.side.sign):
                # Sperre aktiv: Strategie-Signale, die Risiko erhöhen, gar nicht erst als Auftrag anlegen
                if self._last_reject.get(order.symbol) != "lock":
                    self._last_reject[order.symbol] = "lock"
                    self.emit("warn", "risk", f"{order.symbol}: Signal nicht ausgeführt – {self.risk.lock_reason}",
                              ts=now)
                return False
        if order.ref_price is None:
            order.ref_price = ref_price
        prices = {s: p for s, (p, _) in self.last_prices.items()}
        decision = self.risk.check(order, ref_price, self._risk_view(), self._open_orders(), now, price_ts,
                                   prices=prices)
        if not decision:
            order.status = OrderStatus.REJECTED
            order.reason = decision.reason
            order.updated_at = now
            self._rejected += 1
            self._store_order(order)
            # gleiche Ablehnung nicht bei jedem Balken erneut melden
            key = decision.reason.split(" – ")[0] if self.risk.locked else decision.reason[:40]
            if self._last_reject.get(order.symbol) != key:
                self._last_reject[order.symbol] = key
                self.emit("warn", "risk", f"Abgelehnt: {order.describe()} – {decision.reason}",
                          {"order_id": order.id})
            return False
        self._last_reject.pop(order.symbol, None)
        try:
            order = self.broker.submit_order(order)
        except Exception as exc:
            order.status = OrderStatus.REJECTED
            order.reason = f"Broker: {exc}"
            self._rejected += 1
            self._store_order(order)
            self.emit("error", "order", f"Broker lehnt ab: {order.describe()} – {exc}", {"order_id": order.id})
            return False
        self._store_order(order)
        if order.status is OrderStatus.REJECTED:
            self._rejected += 1
            self.emit("warn", "order", f"Abgelehnt: {order.describe()} – {order.reason}", {"order_id": order.id})
            return False
        money = " (ECHTGELD)" if self.broker.is_live_money else ""
        self.emit("trade", "order", f"Auftrag{money}: {order.describe()} [{order.tag or 'manuell'}]",
                  {"order_id": order.id})
        return True

    def _new_order(self, symbol: str, delta: Decimal, tag: str, now: datetime,
                   order_type: OrderType = OrderType.MARKET, limit_price=None, stop_price=None,
                   tif: TimeInForce = TimeInForce.DAY) -> Order:
        # Short-Seite kennzeichnen: Broker wie Kraken brauchen dafür einen Margin-Auftrag (nie Spot-Bestände verkaufen)
        held = self._pos(symbol) + sum((o.signed_remaining for o in self._open_orders() if o.symbol == symbol), ZERO)
        margin = held < 0 or (held <= 0 and delta < 0)
        return Order(id=self._next_order_id(), symbol=symbol, side=Side.BUY if delta > 0 else Side.SELL,
                     qty=abs(delta), type=order_type, limit_price=limit_price, stop_price=stop_price,
                     tif=tif, created_at=now, tag=tag, margin=margin)

    # ================================================================== Ausführungen
    def _collect_fills(self) -> list[Fill]:
        for order in self.broker.poll_order_updates():
            known = self._orders.get(order.id)
            if known is not None and known is not order:
                known.status, known.filled_qty = order.status, order.filled_qty
                known.avg_fill_price, known.reason = order.avg_fill_price, order.reason or known.reason
                known.broker_order_id = order.broker_order_id or known.broker_order_id
                order = known
            self._store_order(order)
            if order.status in (OrderStatus.REJECTED, OrderStatus.EXPIRED) and order.reason:
                self.emit("warn", "order", f"{order.describe()}: {order.reason}", {"order_id": order.id})
        fills = self.broker.poll_fills()
        own_fills = []
        for fill in fills:
            if self._own_only and fill.order_id not in self._orders and \
                    not (self.run_id and str(fill.order_id).startswith(self.run_id)):
                self._note_once(fill.symbol, fill.ts, f"{fill.symbol}: fremde Ausführung (nicht von TRAID) – "
                                                      "wird nicht mitgezählt")
                continue
            own_fills.append(fill)
        fills = own_fills
        for fill in fills:
            if self.store and self.run_id and self.store.has_fill(self.run_id, fill.fill_id):
                continue  # schon gebucht (z. B. nach Neustart)
            before = self._pos(fill.symbol)
            after = before + fill.signed_qty
            self._seen_pos[fill.symbol] = after
            want = self._leftover.get(fill.symbol)
            if want is not None and sign(fill.signed_qty) != sign(want):
                rest = want + fill.signed_qty            # Altbestand (Stufenwechsel) ist um diese Menge kleiner
                if rest == 0 or sign(rest) != sign(want):
                    self._leftover_done(fill.symbol)
                else:
                    self._leftover[fill.symbol] = rest
            realized = None
            if isinstance(self.broker, SimBroker):
                realized = self.broker.realized_by_fill.get(fill.fill_id)
            if self.store and self.run_id:
                self.store.record_fill(self.run_id, fill, realized)
            self.risk.on_fill(fill.symbol, before, after, fill.ts)
            if self.risk.capital_limit is not None:
                self._budget_account().apply_fill(fill)
                self._persist_budget()
            self._fills.append(fill)
            if len(self._fills) > 4000:
                self._fills = self._fills[-2000:]
            side = "Kauf" if fill.side is Side.BUY else "Verkauf"
            kind = ""
            if before >= 0 > after or (before < 0 and after < before):
                kind = " (Short)"
            elif before < 0 <= after:
                kind = " (Eindecken)"
            ccy = self.cfg.currency
            self.emit("trade", "fill",
                      f"Ausgeführt: {side}{kind} {fmt_qty(fill.qty)} {fill.symbol} @ {fill.price} "
                      f"– Gebühr {fmt_money(fill.fee, ccy)}" +
                      (f", realisiert {fmt_money(realized, ccy, signed=True)}" if realized else ""),
                      {"fill_id": fill.fill_id, "order_id": fill.order_id, "symbol": fill.symbol,
                       "side": side, "kind": kind.strip(" ()"), "qty": str(fill.qty), "price": str(fill.price),
                       "fee": str(fill.fee), "realized": str(realized or 0), "ccy": ccy}, ts=fill.ts)
        if isinstance(self.broker, SimBroker):
            for ev in self.broker.pop_events():
                self.emit(ev.level, ev.category, ev.message, ev.data, ts=ev.ts)
        return fills

    # ================================================================== Strategie -> Aufträge
    @staticmethod
    def _capital_limit(cfg: AppConfig) -> Decimal | None:
        limit = D(str(cfg.trading.capital_limit or 0))
        return limit if limit > 0 else None

    def _sizing_equity(self, snap: AccountSnapshot) -> Decimal:
        """Basis für Positionsgrößen: Depotwert – mit Budget-Deckel höchstens der Deckel zuzüglich der
        offenen Gewinne/Verluste der TRAID-Positionen (Verluste verkleinern den Einsatz)."""
        limit = self.risk.capital_limit
        if limit is None:
            return snap.equity
        sub = self._budget_account()
        for symbol, (price, _) in self.last_prices.items():
            sub.mark(symbol, price)
        return min(snap.equity, max(sub.equity, ZERO))

    def _budget_account(self):
        """TRAIDs eigenes Unterkonto im Brokerkonto: Budget-Deckel + Ergebnis aller eigenen Ausführungen
        (realisiert UND offen, inkl. Gebühren). Verluste verkleinern den Einsatz, Gewinne arbeiten mit.

        Bei Broker-Konten wird das bisherige Ergebnis dauerhaft gespeichert (je Broker und Konto-Art) und
        beim nächsten Start samt den beim Broker gehaltenen Positionen wiederhergestellt – ein Neustart
        "vergisst" also keine Verluste."""
        if self._sub_account is None:
            from .portfolio import Account
            from .models import Position
            saved = self._budget_saved() if self._budget_persistent else ZERO
            self._budget_base = saved
            acct = Account(max((self.risk.capital_limit or ZERO) + saved, ZERO), self.cfg.currency)
            if self._budget_persistent:
                try:
                    snap = self._account()
                except Exception:
                    snap = None
                own = self._own_positions() if self._own_only else {}
                for symbol, pos in (snap.positions.items() if snap else []):
                    if symbol not in self.symbols or pos.qty == 0:
                        continue
                    qty = self._seen_pos.get(symbol, ZERO) if self._own_only else pos.qty
                    if qty == 0:
                        continue
                    avg = own[symbol].avg_price if symbol in own else pos.avg_price
                    acct.positions[symbol] = Position(symbol, qty, avg, pos.last_price)
                    acct.cash -= qty * avg
            self._sub_account = acct
        return self._sub_account

    @property
    def _budget_persistent(self) -> bool:
        return self.store is not None and self.mode in (Mode.BROKER_PAPER, Mode.LIVE) \
            and self.risk.capital_limit is not None

    def _budget_key(self) -> str:
        return f"budget:{self.mode.value}:{self.broker.name}"

    # ------------------------------------------------------------------ Risiko-Zustand über Neustarts (Broker)
    @property
    def _risk_persistent(self) -> bool:
        """Broker-Konten (Demo/Echtgeld) beginnen bei jedem Start einen neuen Lauf – Höchststand, Tagesbeginn und
        Sperren müssen deshalb über den Lauf hinaus gespeichert werden (sonst hebt ein Neustart jede Sperre auf)."""
        return self.store is not None and self.mode in (Mode.BROKER_PAPER, Mode.LIVE)

    def _risk_key(self) -> str:
        return f"riskstate:{self.mode.value}:{self.broker.name}"

    def _risk_state(self) -> dict:
        r = self.risk
        keep_lock = r.lock_kind in ("drawdown", "manual", "daily")
        return {"peak": str(r.peak_equity) if r.peak_equity is not None else "",
                "day": r.day.isoformat() if r.day else "",
                "day_start": str(r.day_start_equity) if r.day_start_equity is not None else "",
                "lock_kind": r.lock_kind if keep_lock else "", "lock_reason": r.lock_reason if keep_lock else "",
                "cap": str(r.capital_limit or "")}

    def _save_risk_state(self) -> None:
        if not self._risk_persistent:
            return
        import json
        value = json.dumps(self._risk_state(), sort_keys=True)
        if self._saved_state.get("__risk__") != value:
            self.store.set_checkpoint("__global__", self._risk_key(), value)
            self._saved_state["__risk__"] = value

    def _load_risk_state(self, now: datetime) -> None:
        """Nach einem Neustart: Drawdown-Sperre (bis zur Freigabe von Hand), Tagesverlust-Sperre und Tagesbeginn
        (nur am selben Tag) sowie den Höchststand wiederherstellen."""
        if not self._risk_persistent:
            return
        import json
        from datetime import date as _date
        raw = self.store.get_checkpoint("__global__", self._risk_key())
        if not raw:
            return
        try:
            data = json.loads(raw)
        except ValueError:
            return
        r = self.risk
        same_basis = data.get("cap", "") == str(r.capital_limit or "")
        today = self.calendar.session_date(now)
        try:
            day = _date.fromisoformat(data["day"]) if data.get("day") else None
        except ValueError:
            day = None
        if same_basis and data.get("peak"):
            r.peak_equity = D(data["peak"])
        if same_basis and day == today and data.get("day_start"):
            r.day, r.day_start_equity = day, D(data["day_start"])
        kind = data.get("lock_kind") or ""
        if kind in ("drawdown", "manual") or (kind == "daily" and day == today):
            r.lock(kind, data.get("lock_reason") or "Risikosperre")
            self.emit("warn", "risk", f"Risikosperre besteht nach dem Neustart weiter: {r.lock_reason} – "
                                      "keine neuen Käufe bis zur Freigabe („Sperre aufheben“)." if kind != "daily"
                      else f"Tagesverlust-Sperre besteht nach dem Neustart weiter: {r.lock_reason}", ts=now)

    def _budget_saved(self) -> Decimal:
        value = self.store.get_checkpoint("__global__", self._budget_key()) if self.store else None
        return D(value) if value else ZERO

    def _persist_budget(self) -> None:
        if not self._budget_persistent or self._sub_account is None:
            return
        a = self._sub_account
        result = self._budget_base + a.realized_pnl - a.fees_paid + a.dividends - a.financing_paid
        self.store.set_checkpoint("__global__", self._budget_key(), str(cents(result)))

    def _target_qty(self, symbol: str, target: float, ref_price: Decimal, snap: AccountSnapshot,
                    weight: float | None = None) -> Decimal:
        if target == 0 or weight == 0:
            return ZERO
        weight = D(1) / D(len(self.strategy_symbols)) if weight is None else D(str(weight))
        equity = self._sizing_equity(snap)
        if equity <= 0:
            return ZERO
        # Anteil im Risiko (Stufe „Clever“): nur dieser Teil des Depots folgt der Strategie, der Rest bleibt Bargeld
        share = D(str(min(max(float(self.cfg.trading.risk_share or 1.0), 0.0), 1.0)))
        budget = equity * weight * share
        value = budget * self.leverage * D(str(abs(target)))
        shorts_open = any(p.qty < 0 for s, p in snap.positions.items() if s != symbol)
        if self.leverage > 1 or target < 0 or shorts_open:
            # Hebel, Short oder Kauf neben offenen Shorts: Gesamtrisiko (brutto) darf den erlaubten Hebel nicht übersteigen
            value *= D("0.98")  # Puffer für Kursbewegung, Spread und Gebühren bei Margin
            # nur so viel, wie neben den anderen Positionen (inkl. offener Aufträge) noch in den Hebel passt
            others = ZERO
            pending: dict[str, Decimal] = {}
            for o in self._open_orders():
                pending[o.symbol] = pending.get(o.symbol, ZERO) + o.signed_remaining
            for sym in set(snap.positions) | set(pending):
                if sym == symbol:
                    continue
                qty = (snap.positions[sym].qty if sym in snap.positions else ZERO) + pending.get(sym, ZERO)
                px = self.last_prices.get(sym, (None, None))[0] or (
                    snap.positions[sym].last_price if sym in snap.positions else None) or ref_price
                others += abs(qty) * px
            headroom = equity * D(str(self.cfg.risk.max_leverage)) * D("0.99") - others
            value = min(value, max(headroom, ZERO))
        if self.leverage <= 1 and target > 0:
            # Cash-Konto: Kauf- und Verkaufsgebühr aus dem Budget einplanen (Fahrplan S. 9/10)
            value = min(value, affordable_notional(budget, self.fee_profile, self.cfg.trading.sell_fee_reserve))
            # Zukauf höchstens mit dem tatsächlich freien Cash (abzgl. offener Kaufaufträge)
            current = self._pos(symbol)
            current_value = current * ref_price if current > 0 else ZERO
            add = value - current_value
            if add > 0:
                prices = {s: p for s, (p, _) in self.last_prices.items()}
                reserved = self.risk.reserved_cash(self._open_orders(), prices, ref_price)
                free = affordable_notional(snap.cash - reserved, self.fee_profile, self.cfg.trading.sell_fee_reserve)
                value = current_value + min(add, free)
        if self.risk.capital_limit is not None:
            # Budget-Deckel: so viel darf TRAID höchstens einsetzen (auch nach Gewinnen). Neue Käufe auf den freien
            # Rest kürzen statt sie ganz abzulehnen; bestehende Positionen werden deshalb nicht verkauft.
            cap = self.risk.capital_limit * D(str(self.cfg.risk.max_leverage)) * D("0.99")
            pending: dict[str, Decimal] = {}
            for o in self._open_orders():
                pending[o.symbol] = pending.get(o.symbol, ZERO) + o.signed_remaining
            used = ZERO
            for sym in (set(snap.positions) | set(pending)) & self.risk.managed_symbols:
                if sym == symbol:
                    continue
                qty_other = (snap.positions[sym].qty if sym in snap.positions else ZERO) + pending.get(sym, ZERO)
                px = self.last_prices.get(sym, (None, None))[0] or (
                    snap.positions[sym].last_price if sym in snap.positions else None) or ref_price
                used += abs(qty_other) * px
            current_value = abs(self._pos(symbol)) * ref_price
            if value > current_value:
                value = max(current_value, min(value, max(cap - used, ZERO)))
        qty = value / ref_price
        # Leerverkäufe von Aktien/ETFs bei Brokern meist nur in ganzen Stücken; Krypto (Margin) auch in Bruchteilen
        from .market_calendar import trades_around_the_clock
        fractional = self.allow_fractional and (target > 0 or trades_around_the_clock(symbol))
        return round_qty(qty, fractional, self.broker.qty_step) * (1 if target > 0 else -1)

    def _apply_signal(self, symbol: str, signal: Signal, now: datetime, ref_price: Decimal,
                      price_ts: datetime | None, live: bool) -> None:
        target = signal.target
        if target is None:
            return
        target = max(-1.0, min(1.0, float(target)))
        if target < 0 and not self.allow_short:
            target = 0.0
        if self.cfg.trading.protection > 0:
            signal, target = self._protect(symbol, signal, target)
        if self._tax_hold(symbol, signal, target, now, ref_price):
            return
        blocked = self._blocked.get(symbol)
        if blocked:
            if sign(D(str(target))) == blocked:
                return  # nach Stop-Loss nicht sofort wieder einsteigen
            del self._blocked[symbol]
        if self.cfg.trading.style == "daytrade" and target != 0:
            minutes = self._minutes_left(now, live)
            if minutes is not None and minutes <= self.cfg.trading.no_new_entries_minutes:
                if self._pos(symbol) == 0 or sign(D(str(target))) != sign(self._pos(symbol)):
                    target = 0.0
        self._rebalance(symbol, target, signal.reason, now, ref_price, price_ts, tag=f"strategie:{self.strategy.key}",
                        weight=signal.weight)

    # ------------------------------------------------------------------ Gewinnsicherung (TIPP)
    def protection_factor(self) -> float:
        """Anteil, der riskant investiert sein darf: min(1, m × Polster / Depotwert).

        Polster = Depotwert − Untergrenze; Untergrenze = (1 − max. Verlust) × Höchststand der letzten 12 Monate.
        Steigt das Depot, steigt die Untergrenze mit (Gewinne werden gesichert); fällt es, wird schrittweise in
        den sicheren Baustein umgeschichtet. Kurslücken können die Grenze trotzdem unterschreiten.
        """
        p = float(self.cfg.trading.protection)
        if p <= 0:
            return 1.0
        equity = float(self._sizing_equity(self._account()))
        if equity <= 0:
            return 0.0
        peak = max([v for _, v in self._protect_peaks] + [equity])
        floor = (1 - p) * peak
        cushion = max(equity - floor, 0.0)
        return max(0.0, min(1.0, float(self.cfg.trading.protection_multiplier) * cushion / equity))

    def _update_protection_peak(self, now: datetime, equity: Decimal) -> None:
        if self.cfg.trading.protection <= 0:
            return
        day = self.calendar.session_date(now)
        if self._protect_peaks and self._protect_peaks[-1][0] == day:
            if float(equity) > self._protect_peaks[-1][1]:
                self._protect_peaks[-1] = (day, float(equity))
        else:
            self._protect_peaks.append((day, float(equity)))
        horizon = day.toordinal() - int(self.cfg.trading.protection_window_days)
        while self._protect_peaks and self._protect_peaks[0][0].toordinal() < horizon:
            self._protect_peaks.popleft()

    def _protect(self, symbol: str, signal: Signal, target: float) -> tuple[Signal, float]:
        if symbol == self.safe_only:
            return signal, target                   # Anteil wurde schon im Strategie-Schritt berechnet
        f = self.protection_factor()
        base = signal.weight if signal.weight is not None else 1.0 / len(self.strategy_symbols)
        safe = self.cfg.trading.safe_symbol
        if symbol == safe and not self.safe_only:
            weight = base * abs(target) * f + (1 - f)
            reason = f"{signal.reason} · Gewinnsicherung: {(1 - f) * 100:.0f} % geschützt"
            return Signal(1.0 if weight > 0 else 0.0, reason, weight=weight), (1.0 if weight > 0 else 0.0)
        if f >= 0.999:
            return signal, target
        reason = f"{signal.reason} · Gewinnsicherung: nur {f * 100:.0f} % riskant investiert"
        return Signal(signal.target, reason, weight=base * f), target

    def _rebalance(self, symbol: str, target: float, reason: str, now: datetime, ref_price: Decimal,
                   price_ts: datetime | None, tag: str, weight: float | None = None) -> None:
        if any(o.symbol == symbol for o in self._open_orders() if o.tag.startswith("strategie")):
            for o in self._open_orders():
                if o.symbol == symbol and o.tag.startswith("strategie"):
                    self._cancel(o, "durch neues Signal ersetzt")
        snap = self._risk_view()             # mit Budget-Deckel: nur TRAIDs Positionen zählen für das Gesamtrisiko
        current = self._pos(symbol)
        target_qty = self._target_qty(symbol, target, ref_price, snap, weight)
        diff = target_qty - current
        if diff == 0:
            return
        blocked = self._news_blocked(symbol, now)
        if blocked is not None and target_qty > 0 and target_qty > current:
            self._note_once(symbol, now, f"{symbol}: Nachrichten-Alarm – bis {blocked.astimezone():%d.%m. %H:%M} "
                                         "keine Neukäufe")
            return
        if target_qty < 0 and current < 0 and target_qty < current:
            # Short nie aufstocken: nach einem Kursrutsch nachzuverkaufen hieß „tief verkaufen“
            # (gemessen: BTC 2018–2026 deutlich schlechter); verkleinert wird weiter, wenn er zu groß wird
            return
        if target_qty != 0 and current != 0 and sign(target_qty) == sign(current):
            # nur umschichten, wenn die Abweichung groß genug ist (vermeidet Gebühren-Churn)
            if abs(diff) < abs(target_qty) * D(str(self.cfg.trading.rebalance_threshold)):
                growing = sign(diff) == sign(target_qty)
                topup = abs(diff) * ref_price
                if not (growing and self._topup_ok(topup)):
                    return
                self._savings_budget = max(self._savings_budget - topup, ZERO)
        if abs(diff) * ref_price < self.risk.min_order_value and target_qty != 0:
            return
        min_qty = self._min_qty(symbol)
        if min_qty:
            if target_qty != 0 and abs(target_qty) < min_qty and current == 0:
                self._note_once(symbol, now, f"{symbol}: Budget zu klein – Mindestmenge beim Broker ist {min_qty} "
                                             f"(≈ {fmt_money(min_qty * ref_price, self.cfg.currency)}), kein Kauf")
                return
            if target_qty != 0 and sign(target_qty) == sign(current) and abs(target_qty) < min_qty:
                target_qty, diff = ZERO, -current          # Rest wäre unverkäuflicher „Staub“: ganz verkaufen
            if abs(diff) < min_qty:
                if target_qty == 0:
                    self._note_once(symbol, now, f"{symbol}: Restbestand {current} liegt unter der Mindestmenge "
                                                 f"{min_qty} und kann beim Broker nicht verkauft werden")
                return                                     # Umschichtung kleiner als die Mindestmenge
        if current != 0 and target_qty != 0 and sign(current) != sign(target_qty):
            # Drehung Long <-> Short in zwei Schritten: erst schließen, dann eröffnen
            self._submit(self._new_order(symbol, -current, tag, now), ref_price, price_ts, now)
            # neu bemessen: der Schließauftrag reserviert jetzt Cash
            target_qty = self._target_qty(symbol, target, ref_price, self._risk_view(), weight)
            diff = target_qty
            if diff == 0:
                return
        for part in self._split_by_order_limit(symbol, diff, current, ref_price, now):
            order = self._new_order(symbol, part, tag, now)
            order.reason = (reason or "")[:300]   # warum gekauft/verkauft – für Transaktionen und Testbericht
            self.emit("info", "strategy",
                      f"Signal {symbol}: Ziel {target:+.2f} ({reason}) -> {order.describe()}", ts=now)
            if not self._submit(order, ref_price, price_ts, now):
                break

    #: höchstens so viele Teilaufträge je Signal (der Rest folgt beim nächsten Signal; der Budget-Deckel gilt immer)
    MAX_PARTS = 4

    def _split_by_order_limit(self, symbol: str, diff: Decimal, current: Decimal, ref_price: Decimal,
                              now: datetime) -> list[Decimal]:
        """Höchstbetrag je Auftrag: Risiko erhöhende Aufträge, die größer wären, in Teile zerlegen – statt sie ganz
        abzulehnen (sonst kaufte TRAID z. B. mit nur einem Wert und Höchstbetrag = halbes Budget nie)."""
        limit = D(str(self.cfg.risk.max_order_value or 0))
        pending = sum((o.signed_remaining for o in self._open_orders() if o.symbol == symbol), ZERO)
        if limit <= 0 or ref_price <= 0 or abs(diff) * ref_price <= limit or is_risk_reducing(current + pending, diff):
            return [diff]
        from .market_calendar import trades_around_the_clock
        fractional = self.allow_fractional and (diff > 0 or trades_around_the_clock(symbol))
        step = round_qty(limit * D("0.995") / ref_price, fractional, self.broker.qty_step)
        if step <= 0:
            self._note_once(symbol, now, f"{symbol}: Ein Stück kostet mehr als der Höchstbetrag je Auftrag "
                                         f"({fmt_money(limit, self.cfg.currency)}) – kein Kauf")
            return []
        parts, rest = [], abs(diff)
        while rest > 0 and len(parts) < self.MAX_PARTS:
            q = min(step, rest)
            if q * ref_price < self.risk.min_order_value:
                break
            parts.append(q * (1 if diff > 0 else -1))
            rest -= q
        self._note_once(symbol, now, f"{symbol}: Auftrag in {len(parts)} Teilen – höchstens "
                                     f"{fmt_money(limit, self.cfg.currency)} je Auftrag")
        return parts

    def _min_qty(self, symbol: str) -> Decimal | None:
        cache = self.__dict__.setdefault("_min_qty_cache", {})
        if symbol not in cache:
            try:
                cache[symbol] = self.broker.min_qty(symbol)
            except Exception as exc:          # Abfrage fehlgeschlagen: ohne Grenze weiter, Broker prüft selbst
                log.warning("Mindestmenge %s unbekannt: %s", symbol, exc)
                cache[symbol] = None
        return cache[symbol]

    def _note_once(self, symbol: str, now: datetime, message: str) -> None:
        """Hinweis höchstens einmal pro Tag und Wert (sonst bei jedem Signal)."""
        notes = self.__dict__.setdefault("_notes", {})
        key = (symbol, message.split(" – ")[0][:40], now.date())
        if key not in notes:
            notes[key] = True
            self.emit("warn", "order", message, ts=now)

    def _minutes_left(self, now: datetime, live: bool) -> float | None:
        if self.calendar.always_open:
            return None
        left = self.calendar.minutes_to_close(now)
        if left is None:
            return 0.0 if self.calendar.is_trading_day(self.calendar.session_date(now)) else None
        if not live:
            left -= self.delta.total_seconds() / 60  # Ausführung erst zum nächsten Balken
        return left

    def _intraday_guard(self, now: datetime, live: bool) -> None:
        """Daytrading: Positionen vor Handelsschluss schließen."""
        if self.cfg.trading.style != "daytrade" or self.state is not EngineState.RUNNING:
            return
        minutes = self._minutes_left(now, live)
        if minutes is None or minutes > self.cfg.trading.intraday_flatten_minutes:
            return
        for symbol in self.symbols:
            qty = self._pos(symbol)
            pending = sum((o.signed_remaining for o in self._open_orders() if o.symbol == symbol), ZERO)
            if qty != 0 and qty + pending != 0:
                price, pts = self.last_prices.get(symbol, (None, None))
                if price is None:
                    continue
                for o in self._open_orders():
                    if o.symbol == symbol:
                        self._cancel(o, "Glattstellung vor Handelsschluss")
                self.emit("info", "strategy", f"Daytrading: {symbol} wird vor Handelsschluss glattgestellt", ts=now)
                self._submit(self._new_order(symbol, -qty, "flatten", now), price, pts, now)

    def _check_stops(self, now: datetime) -> None:
        tcfg = self.cfg.trading
        if not (tcfg.use_stop_loss or tcfg.take_profit_pct > 0) or self.state is not EngineState.RUNNING:
            return
        snap = self._account()
        for symbol, pos in snap.positions.items():
            if pos.qty == 0 or not pos.last_price or not pos.avg_price:
                continue
            if any(o.symbol == symbol for o in self._open_orders()):
                continue
            pnl_pct = (pos.last_price - pos.avg_price) / pos.avg_price * sign(pos.qty)
            why = None
            if tcfg.use_stop_loss and pnl_pct <= -D(str(tcfg.stop_loss_pct)):
                why = f"Stop-Loss {pnl_pct * 100:.2f} %"
            elif tcfg.take_profit_pct > 0 and pnl_pct >= D(str(tcfg.take_profit_pct)):
                why = f"Take-Profit {pnl_pct * 100:.2f} %"
            if why:
                self._blocked[symbol] = sign(pos.qty)
                self.emit("warn", "risk", f"{symbol}: {why} – Position wird geschlossen", ts=now)
                price, pts = self.last_prices.get(symbol, (pos.last_price, now))
                self._submit(self._new_order(symbol, -pos.qty, "stop_loss", now), price, pts, now)

    # ================================================================== Kernschritt
    def _after_prices(self, now: datetime, live: bool) -> None:
        """Gemeinsamer Teil nach jeder Kursaktualisierung."""
        self._collect_fills()
        if isinstance(self.broker, SimBroker):
            day = self.calendar.session_date(now)
            if day != self._last_day:
                interest, borrow = self.broker.accrue_financing(day, now)
                if self.store and self.run_id:
                    if interest > 0:
                        self.store.add_ledger(self.run_id, now, "interest", -interest, day.isoformat(), "Sollzinsen (Hebel)")
                    elif interest < 0:
                        self.store.add_ledger(self.run_id, now, "interest", -interest, day.isoformat(),
                                              "Guthabenzinsen")
                    if borrow:
                        self.store.add_ledger(self.run_id, now, "borrow", -borrow, day.isoformat(), "Leihgebühr (Short)")
                self._last_day = day
            if self.broker.check_margin(now):
                self.risk.lock("margin", "Margin Call – Zwangsliquidation")
                self._collect_fills()
        elif self._budget_persistent:
            day = now.date()
            if day != self._last_day:
                if self._last_day is not None:
                    if self.allow_short:
                        self._charge_own_borrow((day - self._last_day).days, now)
                    if self._own_only:
                        self._reconcile_own(now)
                self._last_day = day
        snap = self._own_view(self._account())
        for ev in self.risk.update(snap, now):
            self.emit(ev.level, ev.category, ev.message, ts=ev.ts)
        self._save_risk_state()
        self._check_stops(now)

    def _charge_own_borrow(self, days: int, now: datetime | None = None) -> None:
        """Echtes Konto mit Budget-Deckel: Leihgebühr für TRAIDs Shorts im eigenen Unterkonto verbuchen – die
        tatsächlichen Gebühren aus dem Kontobuch des Brokers (Kraken: Rollover), sonst geschätzt. Der Broker bucht
        sie direkt vom Konto ab; so bleiben Budget und Ergebnis ehrlich."""
        sub = self._budget_account()
        for symbol, (price, _) in self.last_prices.items():
            sub.mark(symbol, price)
        holds_short = sub.short_value > 0
        key = f"margincost:{self.mode.value}:{self.broker.name}"
        actual = None
        if self.store is not None:
            since_raw = self.store.get_checkpoint("__global__", key + ":since")
            since = datetime.fromisoformat(since_raw) if since_raw else (now or self._now()) - timedelta(days=days)
            try:
                actual = self.broker.financing_costs(since)
            except Exception as exc:          # Kontobuch nicht lesbar: schätzen
                log.warning("Margin-Kosten nicht abrufbar: %s", exc)
            if actual is not None:
                if not since_raw:
                    self.store.set_checkpoint("__global__", key + ":since", since.isoformat())
                booked = D(self.store.get_checkpoint("__global__", key) or "0")
                delta = actual - booked
                if delta > 0 and holds_short:
                    sub.charge(delta, "borrow")
                    self._persist_budget()
                if delta != 0:
                    # ohne eigenen Short gehört die Gebühr nicht zu TRAID (eigene Margin-Positionen im Konto)
                    self.store.set_checkpoint("__global__", key, str(actual))
                return
        if not holds_short:
            return
        cost = cents(sub.short_value * D(str(self.cfg.financing.borrow_rate_pa)) * days / D(360))
        if cost > 0:
            sub.charge(cost, "borrow")
            self._persist_budget()
            self._note_once("__borrow__", now or self._now(),
                            f"Leihgebühr für Shorts geschätzt ({fmt_money(cost, self.cfg.currency)} für {days} Tag(e)) – "
                            "für die echten Kraken-Gebühren dem API-Schlüssel „Ledger-Einträge abfragen“ erlauben")

    def _reconcile_own(self, now: datetime) -> None:
        """Täglicher Abgleich: Stimmen TRAIDs eigene Positionen noch mit dem Konto? Wurde etwas außerhalb von TRAID
        geschlossen (von Hand, Zwangsschließung/Liquidation beim Broker), übernimmt TRAID den Kontostand und bucht
        die Differenz zum letzten Kurs – statt einen Short „einzudecken“, den es nicht mehr gibt."""
        try:
            snap = self._account()
            shorts = self.broker.short_positions()
        except Exception as exc:
            log.warning("Abgleich nicht möglich: %s", exc)
            return
        tol = D(str(self.broker.qty_step or "0.00000001"))
        busy = {o.symbol for o in self._open_orders()}
        for symbol, mine in list(self._seen_pos.items()):
            if mine == 0 or symbol in busy:
                continue
            at_broker = snap.positions[symbol].qty if symbol in snap.positions else ZERO
            short_at_broker = (shorts or {}).get(symbol, ZERO)
            if mine < 0:
                available = -short_at_broker if shorts is not None else min(at_broker, ZERO)
                new = available if mine < available - tol else mine
            else:
                spot = at_broker + short_at_broker
                new = max(spot, ZERO) if mine > spot + tol else mine
            if new == mine:
                continue
            price = self.last_prices.get(symbol, (None, None))[0] or (
                snap.positions[symbol].last_price if symbol in snap.positions else None)
            self.emit("warn", "risk",
                      f"Abgleich mit {self.broker.name}: TRAID führte {symbol} {fmt_qty(mine)}, im Konto sind nur "
                      f"{fmt_qty(new)} vorhanden – außerhalb von TRAID geschlossen (von Hand oder Zwangsschließung "
                      "beim Broker). TRAID übernimmt den Kontostand.", ts=now)
            self._seen_pos[symbol] = new
            diff = new - mine
            if price and self.risk.capital_limit is not None:
                fill = Fill(f"abgleich-{symbol}-{int(now.timestamp())}", "abgleich", symbol,
                            Side.BUY if diff > 0 else Side.SELL, abs(diff), price, ZERO, now)
                self._budget_account().apply_fill(fill)
                self._persist_budget()

    def _check_alerts(self, now: datetime) -> None:
        """Alarme des Kontos (Version 4.0) – nur im echten Betrieb, nie in Backtest, Zeitreise oder Vergleich."""
        alerts = getattr(self.cfg, "alerts", None)
        if not alerts or self.mode is Mode.BACKTEST or not self.reports_enabled:
            return
        try:
            if self._alert_watch is None:
                from .alerts import AlertWatch
                from .config import app_home
                self._alert_watch = AlertWatch(app_home() / "alarme.json" if self.store and
                                               self.store.path != ":memory:" else None)
            snap = self._own_view(self._account())
            local_day = now.astimezone().date()
            day_start = None
            for t, v in reversed(self.equity_curve):
                if t.astimezone().date() < local_day:
                    day_start = v
                    break
            prices = {s: p for s, (p, _) in self.last_prices.items()}
            names = {s: self.display_name(s) for s in self.symbols}
            for alert, text in self._alert_watch.check(alerts, snap.equity, day_start, prices, now,
                                                       self.cfg.currency, names):
                self.emit("warn", "alert", f"Alarm: {text}", {"kind": "alert", "alert": alert.get("label", "")},
                          ts=now)
        except Exception:                      # Alarme dürfen nie den Handel stören
            log.exception("Alarme konnten nicht geprüft werden")

    def _record_equity(self, now: datetime, force: bool = False) -> None:
        full = self._account()
        snap = self._own_view(full)
        self._update_protection_peak(now, self._sizing_equity(full))
        self.equity_curve.append((now, snap.equity))
        if len(self.equity_curve) > 20000:
            self.equity_curve = self.equity_curve[::2]
        self._equity_rows.append((now, snap.equity, snap.cash, snap.gross_exposure,
                                  snap.realized_pnl, snap.unrealized_pnl))
        if force or len(self._equity_rows) >= 500 or (self.mode is not Mode.BACKTEST and
                                                       time.monotonic() - self._last_equity_write > 60):
            self._flush_equity()

    def _flush_equity(self) -> None:
        if self.store and self.run_id and self._equity_rows:
            self.store.add_equity_many(self.run_id, self._equity_rows)
            self._last_equity_write = time.monotonic()
        self._equity_rows = []

    def _strategy_group(self, group: list[Bar], now: datetime) -> None:
        """Backtest: alle Balken eines Zeitpunkts anhängen, dann Signale berechnen (Portfolio-Strategien
        sehen so alle Werte zum selben Stichtag) und risikoreduzierende Signale zuerst ausführen."""
        for bar in group:
            self._append_bar(bar)
        universe = self._universe()
        decided = []
        for bar in group:
            signal = self._strategy_step(bar, now, live=False, warmup=False, apply=False, append=False,
                                         universe=universe)
            if signal is not None and signal.target is not None:
                decided.append((bar, signal))
        self._apply_decided(decided, now, live=False)

    def _apply_decided(self, decided: list[tuple[Bar, Signal]], now: datetime, live: bool) -> None:
        def reduces_first(item):
            bar, signal = item
            current = self._pos(bar.symbol)
            target = signal.target or 0.0
            closing = target == 0 or (current != 0 and sign(D(str(target))) != sign(current))
            if not closing and signal.weight is not None and current != 0:
                price = self.last_prices.get(bar.symbol, (bar.close, None))[0]
                snap = self._account()
                closing = abs(current) * price > D(str(signal.weight)) * snap.equity
            return 0 if closing else 1
        for bar, signal in sorted(decided, key=reduces_first):
            if live:
                price, pts = self.last_prices.get(bar.symbol, (bar.close, now))
            else:
                price, pts = bar.close, now
            self._apply_signal(bar.symbol, signal, now, price, pts, live=live)

    def _universe(self) -> dict[str, list[Bar]]:
        return {s: list(h) for s, h in self.history.items() if s != self.safe_only}

    # ------------------------------------------------------------------ Selbstkontrolle
    def self_check_active(self, ts: datetime) -> bool:
        """Liegt der Depotwert unter seinem Durchschnitt der letzten N Tage? (einmal je Zeitpunkt berechnet)"""
        days = int(getattr(self.cfg.trading, "self_check_days", 0) or 0)
        if days <= 0 or len(self.equity_curve) < 20:
            return False
        cached = getattr(self, "_sc_cache", None)
        if cached is not None and cached[0] == ts and cached[1] == len(self.equity_curve):
            return cached[2]
        start = ts - timedelta(days=days)
        if self.equity_curve[0][0] > start - timedelta(days=1):
            active = False                          # noch keine N Tage Geschichte
        else:
            total, n = 0.0, 0
            for t, v in reversed(self.equity_curve):
                if t < start:
                    break
                total, n = total + float(v), n + 1
            margin = float(getattr(self.cfg.trading, "self_check_margin", 0.0) or 0.0)
            active = n >= 20 and float(self.equity_curve[-1][1]) < total / n * (1 - margin)
        self._sc_cache = (ts, len(self.equity_curve), active)
        if active != getattr(self, "_sc_state", False):
            self._sc_state = active
            if active:
                self.emit("warn", "risk", f"Selbstkontrolle aktiv: Der Depotwert liegt mehr als "
                                          f"{float(getattr(self.cfg.trading, 'self_check_margin', 0.0)) * 100:.0f} % "
                                          f"unter seinem Durchschnitt der letzten {days} Tage – die Regel passt "
                                          "gerade nicht zum Markt. TRAID handelt mit kleineren Positionen, bis es "
                                          "wieder aufwärts geht.", ts=ts)
            else:
                self.emit("info", "risk", "Selbstkontrolle beendet: Das Depot hat sich erholt – wieder normale "
                                          "Positionsgrößen.", ts=ts)
        return active

    def _self_check(self, signal: Signal, ts: datetime) -> Signal:
        if not signal.target or getattr(signal, "safe", False) or not self.self_check_active(ts):
            return signal
        from dataclasses import replace
        f = float(getattr(self.cfg.trading, "self_check_factor", 0.5))
        return replace(signal, target=signal.target * f,
                       reason=f"{signal.reason} · Selbstkontrolle: Depot unter seinem Durchschnitt – "
                              f"nur {f:.0%} der Größe".replace("%", " %"))

    # ------------------------------------------------------------------ Kursprüfung (Datenfehler)
    def _closes(self, symbol: str) -> list[float]:
        return [float(b.close) for b in list(self.history[symbol])[-80:]]

    def _guard_ok(self, bar: Bar, now: datetime) -> bool:
        """Neue Tageskerze prüfen: unplausible Sprünge zurückhalten, bis der nächste Kurs sie bestätigt."""
        if self.price_guard is None:
            return True
        hist = self.history[bar.symbol]
        if hist and bar.symbol not in self.price_guard.held:     # Normalfall schnell: weniger als verdoppelt/halbiert
            prev, price = float(hist[-1].close), float(bar.close)
            if prev > 0 and price > 0 and abs(math.log(price / prev)) <= math.log(2.0):
                return True
        verdict = self.price_guard.check(bar.symbol, float(bar.close), self._closes(bar.symbol))
        if verdict == "hold":
            key = f"guard:{bar.symbol}:{bar.ts.isoformat()}"
            if key not in self._data_warned:
                self._data_warned.add(key)
                prev = self._closes(bar.symbol)[-1]
                self.emit("warn", "data", f"{bar.symbol}: Kurs {fmt_money(bar.close, self.cfg.currency)} am "
                                          f"{bar.ts:%d.%m.%Y} ist unplausibel ({float(bar.close) / prev - 1:+.0%} an "
                                          "einem Tag) – Schutz vor Datenfehlern: TRAID handelt den Wert erst, wenn "
                                          "der nächste Kurs das bestätigt.", ts=now)
            return False
        if verdict == "confirm":
            self.emit("info", "data", f"{bar.symbol}: neues Kursniveau bestätigt – TRAID handelt wieder normal",
                      ts=now)
        return True

    def _price_plausible(self, symbol: str, price, now: datetime) -> bool:
        """Aktueller Kurs (laufender Tag): offensichtlich falsche Werte nicht für Bewertung und Aufträge nutzen."""
        if self.price_guard is None:
            return True
        from .priceguard import plausible
        hist = self.history[symbol]
        if hist and float(hist[-1].close) > 0 and float(price) > 0 \
                and abs(math.log(float(price) / float(hist[-1].close))) <= math.log(2.0):
            return True
        if plausible(float(price), self._closes(symbol)):
            return True
        key = f"guard-now:{symbol}"
        if key not in self._data_warned:
            self._data_warned.add(key)
            self.emit("warn", "data", f"{symbol}: aktueller Kurs {fmt_money(price, self.cfg.currency)} ist "
                                      "unplausibel – wird für Bewertung und Aufträge nicht verwendet (Schutz vor "
                                      "Datenfehlern).", ts=now)
        return False

    def _append_bar(self, bar: Bar) -> None:
        self.history[bar.symbol].append(bar)
        self.last_bar_ts[bar.symbol] = bar.ts

    @property
    def bars_per_year(self) -> float:
        if self.interval == "1d":
            return 252.0
        minutes = self.delta.total_seconds() / 60
        if self.calendar.always_open:
            return 365 * 1440 / minutes
        start, end = self.calendar.open_time, self.calendar.close_time
        session = (end.hour * 60 + end.minute) - (start.hour * 60 + start.minute)
        return 252 * session / minutes

    def _strategy_step(self, bar: Bar, now: datetime, live: bool, warmup: bool,
                       ref_price: Decimal | None = None, price_ts: datetime | None = None,
                       apply: bool = True, append: bool = True,
                       universe: dict[str, list[Bar]] | None = None) -> Signal | None:
        if append:
            self._append_bar(bar)
        if bar.symbol == self.safe_only:
            if warmup or self.state is not EngineState.RUNNING:
                return None
            protected = 1.0 - self.protection_factor()
            signal = Signal(1.0 if protected > 0.001 else 0.0,
                            f"Gewinnsicherung: {protected * 100:.0f} % im sicheren Baustein", weight=protected)
            self.signals[bar.symbol] = (signal.target, signal.reason)
            if apply:
                self._rebalance(bar.symbol, signal.target, signal.reason, now, ref_price or bar.close,
                                price_ts or now, tag="schutz", weight=signal.weight)
                return None
            return signal
        if universe is None:
            universe = self._universe()
        hist = universe.get(bar.symbol) or list(self.history[bar.symbol])
        ctx = StrategyContext(bar.symbol, now, self._pos(bar.symbol), self.allow_short, warmup,
                              self.strategy.symbol_state(bar.symbol),
                              universe=universe if len(self.strategy_symbols) > 1 else {},
                              bars_per_year=self.bars_per_year)
        try:
            signal = self.strategy.on_bar(ctx, hist)
        except Exception as exc:
            self.emit("error", "strategy", f"Strategiefehler {bar.symbol}: {exc}", ts=now)
            return None
        signal = self._self_check(signal, bar.ts)
        self.signals[bar.symbol] = (signal.target, signal.reason)
        self._last_signal[bar.symbol] = signal
        if warmup or self.state is not EngineState.RUNNING:
            return None
        if apply:
            self._apply_signal(bar.symbol, signal, now, ref_price or bar.close, price_ts or now, live)
        return signal

    # ================================================================== Backtest
    def run_backtest(self, bars_by_symbol: dict[str, list[Bar]], data_hash: str = "",
                     progress: Callable[[float], None] | None = None,
                     cancel: threading.Event | None = None) -> BacktestResult:
        if not isinstance(self.broker, SimBroker):
            raise ValueError("Backtest nur mit dem Simulator")
        self._refresh_sentiment(force=True, background=False)
        timeline: dict[datetime, list[Bar]] = defaultdict(list)
        for symbol in self.symbols:
            for bar in bars_by_symbol.get(symbol, []):
                timeline[bar.ts].append(bar)
        if not timeline:
            raise DataError("Keine Kursdaten für den Backtest")
        stamps = sorted(timeline)
        self._sim_now = stamps[0]
        self.start_run(data_hash, ts=stamps[0])
        total = len(stamps)
        step = max(1, total // 100)
        for i, ts in enumerate(stamps):
            if cancel is not None and cancel.is_set():
                self.emit("warn", "system", "Backtest abgebrochen")
                break
            group = [b for b in sorted(timeline[ts], key=lambda b: b.symbol) if self._guard_ok(b, ts + self.delta)]
            decision_time = ts + self.delta
            self._sim_now = ts
            for bar in group:
                self.broker.process_bar(bar)
                self.last_prices[bar.symbol] = (bar.close, decision_time)
            self._sim_now = decision_time
            self._after_prices(decision_time, live=False)
            self._strategy_group(group, decision_time)
            self._intraday_guard(decision_time, live=False)
            self._bar_counter += 1
            if self._bar_counter % self._record_every == 0 or i == total - 1:
                self._record_equity(decision_time)
            if progress and i % step == 0:
                progress(i / total)
        end_ts = self._sim_now
        if self.cfg.backtest.liquidate_at_end:
            self.broker.close_all_positions(end_ts, "Studien-Endverkauf (Bewertung)")
            self._collect_fills()
            self._record_equity(end_ts, force=True)
        snap = self._account()
        result = self._result_summary()
        self.finish_run("finished", result)
        self.state = EngineState.STOPPED
        if progress:
            progress(1.0)
        return BacktestResult(self.run_id, result, list(self.equity_curve), list(self._fills),
                              list(self._orders.values()), list(self.events), self._rejected, data_hash,
                              self.strategy.describe())

    def _result_summary(self) -> dict:
        snap = self._account()
        start = snap.deposits if snap.deposits > 0 else D(str(self.cfg.starting_cash))
        metrics = compute_metrics(self.equity_curve or [(self._now(), snap.equity)], self._fills, start,
                                  snap.fees_paid, snap.financing_paid)
        metrics["rejected"] = self._rejected
        metrics["realized_pnl"] = float(snap.realized_pnl)
        return metrics

    # ================================================================== Live
    # ================================================================== Nachrichten-Radar
    def _news_tick(self, now: datetime) -> None:
        """Schlagzeilen im Hintergrund abrufen (alle paar Minuten) und neue Treffer hier im Handels-Thread
        auswerten: Alarm -> Warnung (Handy) und auf Wunsch Kaufsperre, Hype -> Hinweis."""
        ncfg = getattr(self.cfg, "news", None)
        if ncfg is None or not ncfg.enabled or self.mode is Mode.BACKTEST or not self.reports_enabled:
            return                                   # Vergleichsdepots lesen keine eigenen Nachrichten (keine Doppel-Alarme)
        if getattr(self, "news", None) is None:
            from .news import NewsRadar, news_asset
            assets = {a for a in (news_asset(s) for s in self.symbols) if a}
            self.news = NewsRadar(ncfg.feeds, ncfg.alarm_words, ncfg.hype_words, clock=self.clock)
            self._news_assets = assets
            self._news_queue: "queue.Queue[list]" = queue.Queue()
            self._news_next = now
            self._news_block: dict[str, datetime] = {}
            self._news_said: dict[tuple[str, str], datetime] = {}
        if now >= self._news_next:
            self._news_next = now + timedelta(minutes=max(int(ncfg.poll_minutes), 5))
            self.news.poll_async(self._news_queue.put)
        while True:
            try:
                found = self._news_queue.get_nowait()
            except queue.Empty:
                break
            self._news_evaluate(now, found)

    def _news_evaluate(self, now: datetime, found: list) -> None:
        ncfg = self.cfg.news
        touched = {a for h in found for a in h.assets if (h.alarm or h.hype)} & self._news_assets
        for asset in sorted(touched):
            s = self.news.summary(asset, hours=6)
            if s["alarm"] >= max(int(ncfg.alarm_threshold), 1):
                words = ", ".join(s["alarm_words"][:4])
                titles = [h.title for h in self.news.recent(6, asset) if h.alarm][:3]
                if ncfg.block_buys:
                    until = now + timedelta(hours=max(int(ncfg.block_hours), 1))
                    fresh = self._news_block.get(asset) is None or self._news_block[asset] < now
                    self._news_block[asset] = until
                    if fresh:
                        self.emit("warn", "risk", f"Nachrichten-Alarm {asset}: {s['alarm']} Meldungen mit „{words}“ in "
                                                  f"6 Std. – bis {until.astimezone():%d.%m. %H:%M} keine Neukäufe "
                                                  f"(Verkaufen bleibt erlaubt). Z. B.: {titles[0][:120] if titles else ''}",
                                  {"kind": "news_alarm", "asset": asset, "titles": titles}, ts=now)
                elif self._news_once(asset, "alarm", now):
                    self.emit("warn", "risk", f"Nachrichten-Alarm {asset}: {s['alarm']} Meldungen mit „{words}“ in 6 Std.",
                              {"kind": "news_alarm", "asset": asset, "titles": titles}, ts=now)
            elif s["hype"] >= 2 and self._news_once(asset, "hype", now):
                titles = [h.title for h in self.news.recent(6, asset) if h.hype][:3]
                self.emit("info", "news", f"Nachrichten-Hype {asset}: {s['hype']} Meldungen mit „"
                                          f"{', '.join(s['hype_words'][:4])}“ in 6 Std. – nur Hinweis, gekauft wird nach "
                                          f"der Trendregel. Z. B.: {titles[0][:120] if titles else ''}",
                          {"kind": "news_hype", "asset": asset, "titles": titles}, ts=now)

    def _news_once(self, asset: str, kind: str, now: datetime, hours: int = 12) -> bool:
        last = self._news_said.get((asset, kind))
        if last is not None and now - last < timedelta(hours=hours):
            return False
        self._news_said[(asset, kind)] = now
        return True

    def _news_blocked(self, symbol: str, now: datetime) -> datetime | None:
        block = getattr(self, "_news_block", None)
        if not block:
            return None
        from .news import news_asset
        until = block.get(news_asset(symbol) or "")
        return until if until is not None and until > now else None

    def _refresh_sentiment(self, now: datetime | None = None, force: bool = False, background: bool = True) -> None:
        """Internet-Stimmung (Angst-und-Gier-Index, ggf. Wikipedia-Aufrufe) laden, wenn die Strategie sie nutzt –
        höchstens alle 6 Stunden, im Hintergrund (blockiert den Handel nie). Ohne Netz bleibt das Trend-Signal."""
        if not getattr(self.strategy, "needs_sentiment", False):
            return
        now = now or self._now()
        last = getattr(self, "_sentiment_at", None)
        if not force and last is not None and now - last < timedelta(hours=6):
            return
        self._sentiment_at = now
        from .config import base_home
        from .data.sentiment import refresh

        def work():
            try:
                _, errors = refresh(base_home() / "cache" / "sentiment", self.symbols,
                                    wiki=bool(getattr(self.strategy, "needs_wiki", False)))
            except Exception as exc:              # nie den Handel stören
                errors = [str(exc)]
            if errors and not getattr(self, "_sentiment_warned", False):
                self._sentiment_warned = True
                self.emit("warn", "data", "Stimmungsdaten aus dem Internet nicht abrufbar (" + "; ".join(errors)[:200]
                          + ") – TRAID handelt bis dahin ohne Hebel-Verstärkung nach Stimmung")
            elif not errors:
                self._sentiment_warned = False
        if background:
            threading.Thread(target=work, name="sentiment", daemon=True).start()
        else:
            work()

    def warmup(self) -> None:
        """Lädt Historie für alle Symbole und spielt sie chronologisch ab (ohne zu handeln)."""
        self._refresh_sentiment(force=True, background=False)
        if self.data is None:
            return
        now = self.clock()
        count = self.strategy.warmup_bars + 5
        timeline: dict[datetime, list[Bar]] = defaultdict(list)
        for symbol in self.symbols:
            try:
                bars = self.data.recent(symbol, self.interval, count, now)
            except DataError as exc:
                self.emit("warn", "data", f"Aufwärmdaten {symbol} nicht verfügbar: {exc}")
                continue
            final = [b for b in bars if b.final]
            for b in final:
                timeline[b.ts].append(b)
            if bars:
                last = bars[-1]
                quote = self.data.latest_quote(symbol)
                if quote is not None and quote.ts >= last.ts:
                    self.last_prices[symbol] = (quote.last, quote.ts)
                else:
                    self.last_prices[symbol] = (last.close, min(now, last.ts + self.delta))
            self.emit("info", "data", f"{symbol}: {len(final)} Balken ({self.interval}) für Aufwärmphase geladen"
                      + (f", letzter Kurs {bars[-1].close}" if bars else ""))
            if len(final) < self.strategy.warmup_bars:
                self.emit("warn", "data", f"{symbol}: nur {len(final)} von {self.strategy.warmup_bars} benötigten "
                                          "Balken – Strategie wartet auf weitere Daten")
        for ts in sorted(timeline):
            group = timeline[ts]
            for bar in group:
                self._append_bar(bar)
            universe = self._universe()
            for bar in group:
                self._strategy_step(bar, ts + self.delta, live=True, warmup=True, append=False, universe=universe)
        self._update_extra_prices(now, count=60)      # Werte außerhalb der Stufe: aktuelle Kurse statt Kaufkurs
        if self._resumed:
            self._restore_after_resume()
        if isinstance(self.broker, SimBroker):
            # Positionen sofort mit aktuellen Kursen bewerten (nicht mit dem Kurs der letzten Ausführung)
            for symbol, (price, ts) in self.last_prices.items():
                self.broker.mark(symbol, price, ts)
        self._record_start_prices()
        # Startaufstellung: bei Halte-/Swing-Strategien sofort (bzw. zur nächsten Eröffnung) nach der
        # aktuellen Einschätzung investieren, statt bis zum nächsten Tagesschluss zu warten.
        if self.cfg.trading.style != "daytrade":
            initial = {s: sig for s, sig in self._last_signal.items() if sig.target is not None}
            if initial:
                self._pending_signals.update(initial)
                self.emit("info", "strategy", "Startaufstellung nach aktueller Einschätzung: " + ", ".join(
                    f"{self.display_name(s)} {sig.target:+.2f}" for s, sig in initial.items())
                    + " – wird zum nächsten handelbaren Kurs ausgeführt")

    def _position_info(self, symbol: str) -> Position | None:
        if isinstance(self.broker, SimBroker):
            return self.broker.acct.positions.get(symbol)
        if self._own_only:
            return self._own_positions().get(symbol)
        return None

    def _tax_hold(self, symbol: str, signal: Signal, target: float, now: datetime, price: Decimal) -> bool:
        """Steuer-bewusst (optional): Krypto/Gold mit Gewinn, 300–365 Tage gehalten -> Verkauf bis zum Ablauf der
        1-Jahres-Frist aufschieben (danach steuerfrei). Nicht bei mehr als 10 % unter Einstand."""
        tax = getattr(self.cfg, "tax", None)
        if tax is None or not getattr(tax, "hold_for_tax_free", False):
            return False
        from .tax import classify
        if classify(symbol) != "privat" or self._pos(symbol) <= 0:
            return False
        if not self._reduces(symbol, Signal(target, signal.reason, signal.weight), price):
            return False
        pos = self._position_info(symbol)
        if pos is None or pos.opened_at is None or not pos.avg_price:
            return False
        held = (now - pos.opened_at).days
        if not 300 <= held < 366 or price <= pos.avg_price:
            return False
        self._note_once(symbol, now, f"{symbol}: Verkauf wartet noch {366 - held} Tage – danach ist der Gewinn "
                                     "steuerfrei (Haltefrist 1 Jahr)")
        return True

    def _reduces(self, symbol: str, signal: Signal, price: Decimal) -> bool:
        """True, wenn das Signal eine Position schließt, dreht oder verkleinert (Risiko senkt)."""
        current = self._pos(symbol)
        target = signal.target
        if target is None or current == 0:
            return False
        if target == 0 or sign(D(str(target))) != sign(current):
            return True
        try:
            wanted = self._target_qty(symbol, float(target), price, self._risk_view(), signal.weight)
        except Exception:
            return False
        return abs(wanted) < abs(current)

    def _market_status(self, now: datetime) -> bool:
        broker_says = None
        try:
            broker_says = self.broker.market_is_open(now)
        except Exception:
            broker_says = None
        is_open = broker_says if broker_says is not None else self.calendar.is_open(now)
        if self._market_msg_shown is not is_open:
            if is_open:
                self.emit("info", "data", f"Markt {self.calendar.name} geöffnet")
            else:
                nxt = self.calendar.next_open(now)
                self.emit("info", "data", f"Markt {self.calendar.name} geschlossen – nächste Sitzung "
                                          f"{self.calendar.local(nxt):%d.%m.%Y %H:%M}")
            self._market_msg_shown = is_open
        return is_open

    def live_tick(self) -> None:
        """Ein Abfragezyklus im Live-/Paper-Betrieb."""
        now = self.clock()
        self._maybe_daily_report(now)
        self._maybe_savings(now)
        self._refresh_sentiment(now)
        self._news_tick(now)
        self._market_open = self._market_status(now)
        new_by_symbol: dict[str, list[Bar]] = {}
        feed_times: dict[str, datetime] = {}
        failures: list[str] = []
        for symbol in self.symbols:
            try:
                # nur Kerzen seit der letzten bekannten abrufen (kleine Antworten, schont die Kursquelle)
                known = self.last_bar_ts.get(symbol)
                if self.data is None:
                    bars = []
                elif known is not None and now - known < timedelta(days=3):
                    bars = self.data.history(symbol, self.interval, known - self.delta * 2, now)
                else:
                    bars = self.data.recent(symbol, self.interval, 5, now)
                quote = self.data.latest_quote(symbol) if self.data else None
            except DataError as exc:
                failures.append(symbol)
                if symbol not in self._data_warned:
                    self._data_warned.add(symbol)
                    self.emit("warn", "data", f"{symbol}: keine Kurse ({exc})", ts=now)
                continue
            if symbol in self._data_warned:
                self._data_warned.discard(symbol)
                self.emit("info", "data", f"{symbol}: Kurse wieder verfügbar", ts=now)
            if quote is not None:
                self.quotes[symbol] = quote
            if bars:
                last = bars[-1]
                p, pts = last.close, min(now, last.ts + self.delta)
                if quote is not None and quote.ts >= last.ts:
                    p, pts = quote.last, quote.ts
                if self._price_plausible(symbol, p, now):
                    self.last_prices[symbol] = (p, pts)
            feed = (self.data.feed_time(symbol) if self.data else None) or (quote.ts if quote else None) or now
            feed_times[symbol] = feed
            last_ts = self.last_bar_ts.get(symbol)
            new_by_symbol[symbol] = [b for b in bars if b.final and (last_ts is None or b.ts > last_ts)
                                     and self._guard_ok(b, now)]
        if failures and len(failures) == len(self.symbols):
            raise DataError(f"Keine Kurse für {', '.join(failures)}")
        self._ticks += 1                       # aktuelle Kurse sind da (Anzeige „Kurse werden geladen“ endet)
        self._update_extra_prices(now)         # Werte außerhalb der Stufe (Stufenwechsel, von Hand gekauft)

        # Dividenden und Splits (Ex-Tag erreicht) buchen; nach einem Split Kurshistorie neu laden
        split = False
        for symbol in self.symbols:
            if symbol not in failures:
                split |= self._process_corporate_actions(symbol, now)
        if split:
            self._rewarm()
            self._record_equity(now)
            return

        # 1) offene Aufträge gegen aktuelle Kurse (Simulator). Ausführungszeit = jetzt.
        self._sim_fill_at_prices(now)
        self._after_prices(now, live=True)

        # 1b) Stufenwechsel: Werte der alten Stufe zuerst verkaufen – Käufe der neuen Stufe warten, bis das Geld frei ist
        waiting = self._unwind_leftovers(now)

        # 2) Signale aus der Zeit, als der Markt geschlossen war, jetzt zur Eröffnung ausführen
        if self.state is EngineState.RUNNING:
            max_age = float(self.cfg.risk.max_data_age_seconds)
            for symbol in list(self._pending_signals):
                if not self._open_for(symbol):
                    continue
                if new_by_symbol.get(symbol):
                    continue  # neuer Balken ersetzt das alte Signal
                price, pts = self.last_prices.get(symbol, (None, None))
                if price is None:
                    continue
                signal = self._pending_signals[symbol]
                if waiting and not self._reduces(symbol, signal, price):
                    continue  # Kauf wartet, bis die Verkäufe der alten Stufe ausgeführt sind
                if max_age > 0 and pts is not None and (now - pts).total_seconds() > max_age \
                        and not self._reduces(symbol, signal, price):
                    # Kurs noch vom Vortag (z. B. Yahoo ~15 Min. verzögert nach Börsenstart): Kauf wartet weiter,
                    # statt an der Datenprüfung zu scheitern. Verkäufe/Verkleinerungen gehen sofort raus.
                    continue
                self._pending_signals.pop(symbol)
                self._apply_signal(symbol, signal, now, price, pts, live=True)

        # 3) neue abgeschlossene Balken -> Strategie (nur der jüngste darf handeln)
        latest: dict[str, Bar] = {}
        for symbol, new in new_by_symbol.items():
            if not new:
                continue
            if len(new) > 1 and symbol in self.last_bar_ts:
                self.emit("warn", "data", f"{symbol}: {len(new) - 1} Balken verpasst (Datenlücke/Schlafmodus) – "
                                          "nur der jüngste Balken wird gehandelt", ts=now)
            for bar in new[:-1]:
                self._strategy_step(bar, now, live=True, warmup=True)
            self._append_bar(new[-1])
            latest[symbol] = new[-1]
        decided = []
        universe = self._universe() if latest else {}
        for symbol, bar in latest.items():
            # "veraltet" gemessen am Datenstand der Quelle (Xetra bei Yahoo ist ~15 Min. verzögert)
            behind = (feed_times.get(symbol, now) - (bar.ts + self.delta)).total_seconds()
            stale = behind > max(self.delta.total_seconds() * 2, 120)
            if stale:
                self._strategy_step(bar, now, live=True, warmup=True, append=False, universe=universe)
                continue
            signal = self._strategy_step(bar, now, live=True, warmup=False, apply=False, append=False,
                                         universe=universe)
            if signal is None or signal.target is None:
                continue
            # Stufenwechsel: Käufe warten, solange Verkäufe der alten Stufe offen sind (Geld noch gebunden)
            held_back = waiting and not self._reduces(symbol, signal,
                                                      self.last_prices.get(symbol, (bar.close, None))[0])
            if self._open_for(symbol) and not held_back:
                self._pending_signals.pop(symbol, None)
                decided.append((bar, signal))
            else:
                self._pending_signals[symbol] = signal
        self._apply_decided(decided, now, live=True)

        # 4) neue Market-Aufträge sofort zum aktuellen Kurs ausführen (Simulator)
        self._intraday_guard(now, live=True)
        if isinstance(self.broker, SimBroker) and self.broker.open_orders():
            self._sim_fill_at_prices(now)
            self._collect_fills()
        self._record_equity(now)
        self._persist_state()
        self._check_alerts(now)

        # Datenalter prüfen (nur Zustandswechsel melden)
        for symbol, (_, pts) in self.last_prices.items():
            age = (now - pts).total_seconds()
            old = self._open_for(symbol) and age > self.cfg.risk.max_data_age_seconds
            if old and symbol not in self._stale_warned:
                self._stale_warned.add(symbol)
                self.emit("warn", "data", f"{symbol}: Kurs ist {int(age)} s alt – keine neuen Positionen", ts=now)
            elif not old and symbol in self._stale_warned:
                self._stale_warned.discard(symbol)

    # ------------------------------------------------------------------ Dividenden und Splits
    def _process_corporate_actions(self, symbol: str, now: datetime) -> bool:
        if self.data is None:
            return False
        actions = self.data.corporate_actions(symbol)
        if not actions:
            return False
        key = f"ca:{symbol}"
        since = self._ca_since.get(symbol)
        if since is None:
            stored = self.store.get_checkpoint(self.run_id, key) if self.store and self.run_id else None
            since = datetime.fromisoformat(stored) if stored else (self._run_started or now)
        split = False
        for action in actions:
            if action.ts <= since or action.ts > now:
                continue
            if action.kind == "dividend":
                self._apply_dividend(action)
            elif action.kind == "split":
                self._apply_split(action)
                split = True
            since = action.ts
        self._ca_since[symbol] = since
        if self.store and self.run_id:
            self.store.set_checkpoint(self.run_id, key, since.isoformat())
        return split

    def _apply_dividend(self, action) -> None:
        symbol = action.symbol
        qty = self.broker.acct.position_qty(symbol) if isinstance(self.broker, SimBroker) else self._pos(symbol)
        if qty == 0:
            return
        ccy = self.cfg.currency
        if isinstance(self.broker, SimBroker):
            amount = self.broker.acct.apply_dividend(symbol, action.value)
            if self.store and self.run_id:
                self.store.add_ledger(self.run_id, action.ts, "dividend", amount, f"{symbol}|{action.ts.isoformat()}",
                                      f"Dividende {fmt_qty(qty)} × {action.value}")
            if self.risk.capital_limit is not None:
                self._budget_account().apply_dividend(symbol, action.value)
                self._persist_budget()
            verb = "gutgeschrieben" if amount >= 0 else "belastet (Short-Position zahlt die Dividende)"
            self.emit("trade", "fill", f"Dividende {self.display_name(symbol)}: {fmt_qty(qty)} × {action.value} = "
                                       f"{fmt_money(amount, ccy, signed=True)} {verb}", ts=action.ts)
        else:
            self.emit("info", "fill", f"Dividende {self.display_name(symbol)} ({action.value} je Anteil) – bucht der "
                                      "Broker selbst", ts=action.ts)

    def _apply_split(self, action) -> None:
        symbol, ratio = action.symbol, action.value
        for order in self._open_orders():
            if order.symbol == symbol:
                self._cancel(order, "Aktiensplit")
        if isinstance(self.broker, SimBroker):
            self.broker.acct.apply_split(symbol, ratio)
            if self.store and self.run_id:
                self.store.add_ledger(self.run_id, action.ts, "split", 0, f"{symbol}|{action.ts.isoformat()}|{ratio}",
                                      f"Aktiensplit {symbol} {ratio}:1")
        if self.risk.capital_limit is not None:
            self._budget_account().apply_split(symbol, ratio)
        if symbol in self._seen_pos:
            self._seen_pos[symbol] = self._seen_pos[symbol] * ratio
        if self.store and self.run_id:
            start = self.store.get_checkpoint(self.run_id, f"start_price:{symbol}")
            if start:
                self.store.set_checkpoint(self.run_id, f"start_price:{symbol}", str(D(start) / ratio))
        self.last_prices.pop(symbol, None)
        self.emit("warn", "fill", f"Aktiensplit {self.display_name(symbol)} {fmt_qty(ratio)}:1 – Stückzahl × "
                                  f"{fmt_qty(ratio)}, Kurs ÷ {fmt_qty(ratio)}, Wert unverändert. Kurshistorie wird "
                                  "neu geladen.", ts=action.ts)

    def _rewarm(self) -> None:
        """Nach einem Split: bereinigte Kurshistorie neu laden und die Strategie neu aufwärmen."""
        self.history.clear()
        self.last_bar_ts.clear()
        self.strategy.reset()
        self.warmup()

    def _sim_fill_at_prices(self, now: datetime) -> None:
        if not isinstance(self.broker, SimBroker):
            return
        for symbol, (p, pts) in self.last_prices.items():
            if self._open_for(symbol):
                q = self.quotes.get(symbol)
                self.broker.process_price(symbol, p, max(now, pts), q.bid if q else None, q.ask if q else None)
            else:
                self.broker.mark(symbol, p, pts)

    def run_live(self) -> None:
        """Endlosschleife (im Worker-Thread). Beenden mit stop()/kill()."""
        if self.run_id is None:
            self.start_run()
        self._thread_alive_hint = True
        try:
            self.warmup()
        except Exception as exc:
            self.emit("error", "data", f"Aufwärmphase fehlgeschlagen: {exc}")
        self._publish()
        while not self._stop_event.is_set():
            self._process_commands()
            if self._stop_event.is_set():
                break
            stop_file = next((f for f in (self.kill_file, self.global_kill_file) if f and f.exists()), None)
            if stop_file is not None:
                self._do_kill(f"Not-Aus-Datei gefunden: {stop_file}")
                break
            if self.state in (EngineState.RUNNING, EngineState.PAUSED):
                if self.state is EngineState.RUNNING and getattr(self.cfg.extras, "keep_awake", True):
                    keep_awake()                       # Windows nicht schlafen lassen, solange gehandelt wird
                try:
                    with self._lock:
                        self.live_tick()
                    self._consecutive_errors = 0
                    self._auto_resume_after_errors()
                except (DataError, BrokerError) as exc:
                    self._consecutive_errors += 1
                    self._ok_since_error_pause = 0
                    self.emit("warn", "data" if isinstance(exc, DataError) else "order",
                              f"Abruf fehlgeschlagen ({self._consecutive_errors}x): {exc}")
                    if self._consecutive_errors >= 5 and self.state is EngineState.RUNNING:
                        self.emit("error", "system", "5 Fehler in Folge – Lauf wird pausiert (läuft von selbst "
                                                     "weiter, sobald Kurse und Broker wieder stabil antworten)")
                        self._do_pause()
                        self._error_paused = True
                except Exception as exc:
                    log.exception("Unerwarteter Fehler im Live-Zyklus")
                    self.emit("error", "system", f"Unerwarteter Fehler: {exc} – Lauf pausiert")
                    if self.state is EngineState.RUNNING:
                        self._do_pause()
            self._publish()
            wait = self.cfg.trading.poll_seconds
            if self._consecutive_errors:
                wait = min(wait * (2 ** min(self._consecutive_errors, 4)), 600)
            self._wake.wait(timeout=wait)
            self._wake.clear()
        self._process_commands()
        self._thread_alive_hint = False
        self._flush_equity()
        self._publish()

    # ================================================================== Manuelle Orders
    def _do_manual(self, req: ManualOrderRequest) -> tuple[bool, str]:
        now = self.clock()
        # Version 4.2: auch bei angehaltenem Autopiloten – „Pause“ heißt: der Autopilot handelt nicht; von Hand geht
        if self.state not in (EngineState.RUNNING, EngineState.PAUSED):
            return False, f"Engine ist {self.state.label} – bitte zuerst starten"
        symbol = req.symbol.strip()
        if not symbol:
            return False, "Symbol fehlt"
        from .market_calendar import trades_around_the_clock
        if trades_around_the_clock(symbol) and not self.calendar.always_open and symbol not in self._always_open:
            self._always_open.add(symbol)                 # Krypto von Hand: rund um die Uhr, auch im Xetra-Depot
            self.risk.always_open_symbols.add(symbol)
        price, pts = self.last_prices.get(symbol, (None, None))
        if price is None and self.data is not None:
            try:
                bars = self.data.recent(symbol, self.interval, 2, now)
                if bars:
                    price, pts = bars[-1].close, min(now, bars[-1].ts + self.delta)
                    self.last_prices[symbol] = (price, pts)
            except DataError as exc:
                return False, f"Kein Kurs für {symbol}: {exc}"
        if price is None:
            return False, f"Kein aktueller Kurs für {symbol}"
        ref = req.limit_price or req.stop_price or price
        current = self._pos(symbol)
        qty = req.qty
        if qty is None and req.amount is not None:
            qty = D(req.amount) / ref
        if qty is None or qty <= 0:
            return False, "Menge oder Betrag angeben"
        action = req.action
        # Bruchstücke: Kauf/Verkauf; Short/Zurückkaufen nur bei Krypto (Margin) – Aktien-Shorts in ganzen Stück
        fractional = self.allow_fractional and (action in ("buy", "sell") or trades_around_the_clock(symbol))
        qty = round_qty(qty, fractional, self.broker.qty_step)
        if action == "sell":
            if current <= 0:
                return False, "Keine Long-Position zum Verkaufen (für Leerverkauf 'Short' wählen)"
            qty = min(qty, current)
            delta = -qty
        elif action == "cover":
            if current >= 0:
                return False, "Keine Short-Position zum Eindecken"
            qty = min(qty, -current)
            delta = qty
        elif action == "short":
            if not self.allow_short:
                return False, "Leerverkäufe sind in den Einstellungen deaktiviert"
            if current > 0:
                return False, "Erst die Long-Position verkaufen, dann shorten"
            delta = -qty
        elif action == "buy":
            if current < 0:
                return False, "Erst die Short-Position schließen („Zurückkaufen“ bzw. „Eindecken“), dann kaufen"
            delta = qty
        else:
            return False, f"Unbekannte Aktion {action}"
        if delta == 0:
            return False, "Menge ist nach Rundung 0"
        order = self._new_order(symbol, delta, "manuell", now, req.order_type, req.limit_price, req.stop_price,
                                req.tif)
        ok = self._submit(order, ref, pts, now)
        if ok and symbol not in self.symbols:
            self._extra.add(symbol)                       # Wert außerhalb der Stufe: weiter Kurse (Bewertung)
        if ok and isinstance(self.broker, SimBroker) and (symbol in self._always_open or self._market_open_now(now)):
            q = self.quotes.get(symbol)
            self.broker.process_price(symbol, price, max(now, pts) if pts else now, q.bid if q else None,
                                      q.ask if q else None)
            self._collect_fills()
            self._publish()
        return ok, order.reason or ("ausgeführt" if order.status is OrderStatus.FILLED else "übermittelt")

    def _learning(self) -> dict | None:
        fn = getattr(self.strategy, "learning_summary", None)
        try:
            return fn() if callable(fn) else None
        except Exception:
            return None

    def _do_report(self, day=None) -> tuple[bool, str]:
        if not self.store or not self.run_id:
            return False, "Kein gespeicherter Lauf"
        if not self.reports_enabled:
            return False, "Vergleichsdepot ohne eigene Berichte"
        from .report import write_report
        day = day or self.calendar.session_date(self.clock())
        try:
            self._publish()
            self._flush_equity()
            path, analysis = write_report(self.store, self.run_id, day, self.cfg, self.snapshot(), self._learning(),
                                          self.calendar.tz)
        except Exception as exc:
            log.exception("Bericht fehlgeschlagen")
            return False, f"Bericht fehlgeschlagen: {exc}"
        problems = [f for f in analysis["findings"] if f.level in ("warn", "error")]
        self.emit("info", "system", f"Tagesbericht {day:%d.%m.%Y} geschrieben – "
                                    + (f"{len(problems)} Auffälligkeit(en)" if problems else "keine Probleme")
                                    + " (Menü Berichte)",
                  {"path": str(path), "kind": "daily_report", "day": day.isoformat(),
                   "equity": str(analysis["equity_end"]), "day_pnl": str(analysis["day_pnl"]),
                   "total_pnl": str(analysis["total_pnl"]), "currency": analysis["currency"],
                   "problems": [f.title for f in problems][:5]})
        return True, str(path)

    def _maybe_daily_report(self, now: datetime) -> None:
        day = self.calendar.session_date(now)
        if self._report_day is None:
            self._report_day = day
        elif day != self._report_day:
            previous, self._report_day = self._report_day, day
            self._do_report(previous)
            if previous.isocalendar()[:2] != day.isocalendar()[:2]:
                self._do_period_report("woche", previous)
            if (previous.year, previous.month) != (day.year, day.month):
                self._do_period_report("monat", previous)

    def _forward_check(self, day) -> dict | None:
        """Vorwärtstest: dieselbe Strategie als Simulation über denselben Monat, mit denselben Kursen und derselben
        Vorgeschichte. Zeigt im Monatsbericht, ob der echte Lauf hält, was die Simulation verspricht."""
        import copy
        from .factory import make_sim_broker
        from .report_period import _utc, month_bounds
        from .strategies import create_strategy
        p0, p1 = month_bounds(day)
        start, end = _utc(p0, self.calendar.tz), _utc(p1, self.calendar.tz)
        bars = {s: [b for b in (self.history.get(s) or []) if b.final and b.ts < end] for s in self.symbols}
        if not bars or any(not any(b.ts >= start for b in v) or not any(b.ts < start for b in v)
                           for v in bars.values()):
            return None
        cfg = copy.deepcopy(self.cfg)
        cfg.mode, cfg.broker, cfg.starting_cash = "backtest", "simulator", 10000.0
        cfg.trading.capital_limit = 0.0
        cfg.savings.amount = 0.0
        # Verlustsperren hängen vom Startzeitpunkt ab (die Simulation beginnt früher als der Lauf) – ohne sie
        # vergleicht der Test nur die Entscheidungen und Ausführungen der Strategie
        cfg.risk.max_drawdown_pct, cfg.risk.max_daily_loss_pct, cfg.risk.max_orders_per_day = 1.0, 1.0, 10000
        sim = TradingEngine(cfg, make_sim_broker(cfg, self.calendar), None,
                            create_strategy(cfg.strategy.name, cfg.strategy.params), store=None,
                            calendar=self.calendar)
        r = sim.run_backtest(bars)
        before = [v for ts, v in r.equity_curve if ts < start]
        inside = [v for ts, v in r.equity_curve if start <= ts < end]
        if not before or not inside or before[-1] <= 0:
            return None
        return {"sim_return": float(inside[-1] / before[-1] - 1)}

    def _do_period_report(self, kind: str, day) -> tuple[bool, str]:
        """Wochen-/Monatsbericht (HTML mit Grafiken)."""
        if not self.store or not self.run_id or not self.reports_enabled:
            return False, "Kein gespeicherter Lauf"
        from .report_period import write_period_report
        try:
            self._flush_equity()
            forward = None
            if kind == "monat":
                try:
                    forward = self._forward_check(day)
                except Exception:
                    log.exception("Vorwärtstest fehlgeschlagen")
            path, a = write_period_report(self.store, self.run_id, self.cfg, kind, day, self.snapshot(),
                                          self.calendar.tz, forward=forward)
            if forward and a.get("return") is not None:
                from .report_period import forward_verdict
                diff, verdict = forward_verdict(float(a["return"]), forward["sim_return"])
                self.emit("warn" if abs(diff) > 3 else "info", "system",
                          f"Vorwärtstest {a['title'].replace('Monatsbericht ', '')}: dieser Lauf "
                          f"{float(a['return']) * 100:+.1f} %, Simulation {forward['sim_return'] * 100:+.1f} % – {verdict}")
        except Exception as exc:
            log.exception("Zeitraum-Bericht fehlgeschlagen")
            return False, f"Bericht fehlgeschlagen: {exc}"
        self.emit("info", "system", f"{a['title']} geschrieben (Menü Berichte)",
                  {"path": str(path), "kind": "period_report", "title": a["title"], "currency": a["currency"],
                   "result": str(a["result"]), "return": str(a["return"]) if a["return"] is not None else "",
                   "equity": str(a["equity_end"]), "trades": len(a["fills"])})
        if kind == "woche":
            self._weekly_share_report()
        return True, str(path)

    def _weekly_share_report(self) -> None:
        """Jede Woche zusätzlich den Testbericht zum Weitergeben (Berichte/zum-weitergeben) – nie störend."""
        try:
            from .analysis_report import build_report, save_report
            from .config import active_account
            from .report import reports_dir
            title = "Depot"
            if active_account():
                from .accounts import get_account
                account = get_account(active_account())
                title = account.name if account else title
            text = build_report(self.store, self.run_id, title=title, cfg=self.cfg, snapshot=self.snapshot())
            save_report(text, reports_dir() / "zum-weitergeben", f"{title}-woche")
        except Exception:
            log.exception("Testbericht zum Weitergeben fehlgeschlagen")

    def _record_start_prices(self) -> None:
        if not self.store or not self.run_id:
            return
        for symbol, (price, _) in self.last_prices.items():
            key = f"start_price:{symbol}"
            if self.store.get_checkpoint(self.run_id, key) is None:
                self.store.set_checkpoint(self.run_id, key, str(price))

    # ================================================================== Zustand über Neustarts
    def _persist_state(self) -> None:
        """Sichert, was nicht aus Kursen neu berechenbar ist: Wahl der Strategie, Risikosperre."""
        if not self.store or not self.run_id:
            return
        import json
        state = self.strategy.export_state()
        values = {"strategy_state": json.dumps(state, sort_keys=True) if state else "",
                  "strategy_key": self.strategy.key,       # nach einem Stufenwechsel: fremden Zustand nicht laden
                  "savings_budget": str(self._savings_budget),
                  "risk_lock": f"{self.risk.lock_kind}|{self.risk.lock_reason}"
                  if self.risk.lock_kind in ("drawdown", "manual", "kill", "margin") else ""}
        for key, value in values.items():
            if self._saved_state.get(key) != value:
                self.store.set_checkpoint(self.run_id, key, value)
                self._saved_state[key] = value

    def _restore_after_resume(self) -> None:
        """Nach dem Fortsetzen: Strategie-Wahl, Höchststände (Drawdown, Gewinnsicherung) und Sperre wie vorher."""
        import json
        self._resumed = False
        raw = self.store.get_checkpoint(self.run_id, "strategy_state") if self.store else None
        saved_key = self.store.get_checkpoint(self.run_id, "strategy_key") if self.store else None
        if raw and saved_key and saved_key != self.strategy.key:
            log.info("Strategie-Zustand von „%s“ passt nicht zu „%s“ (Stufenwechsel) – wird neu bestimmt",
                     saved_key, self.strategy.key)
            raw = None
        if raw:
            try:
                self.strategy.import_state(json.loads(raw))
                for symbol in self.symbols:
                    sig = self.strategy.signal_for(symbol)
                    if sig is not None:
                        self._last_signal[symbol] = sig
                        self.signals[symbol] = (sig.target, sig.reason)
            except (ValueError, TypeError):
                log.warning("Gespeicherter Strategie-Zustand unlesbar – wird neu bestimmt")
        budget = self.store.get_checkpoint(self.run_id, "savings_budget") if self.store else None
        if budget:
            self._savings_budget = D(budget)
        lock = self.store.get_checkpoint(self.run_id, "risk_lock") if self.store else None
        if lock:
            kind, _, reason = lock.partition("|")
            self.risk.lock(kind, reason)
            self.emit("warn", "risk", f"Risikosperre besteht weiter: {reason}")
        # Höchststände aus dem gespeicherten Depotverlauf – bereinigt um Ein-/Auszahlungen
        curve = self.store.equity_curve(self.run_id) if self.store else []
        if not curve:
            return
        ledger = [r for r in self.store.ledger(self.run_id) if r["kind"] == "deposit"]
        # Startkapital gilt ab dem ersten Depotwert (sein Zeitstempel kann minimal nach dem ersten Punkt liegen)
        initial = sum((D(r["amount"]) for r in ledger if r["ref"] == "start"), ZERO)
        flows = sorted((datetime.fromisoformat(r["ts"]), D(r["amount"])) for r in ledger if r["ref"] != "start")
        total = initial + sum((a for _, a in flows), ZERO)
        idx, cum, net = 0, initial, []
        for ts, eq in curve:
            while idx < len(flows) and flows[idx][0] <= ts:
                cum += flows[idx][1]
                idx += 1
            net.append((ts, eq + (total - cum)))          # in heutigen Einzahlungen gerechnet
        self.risk.peak_equity = max(v for _, v in net)
        if self.cfg.trading.protection > 0:
            self._protect_peaks = deque()
            for ts, value in net:
                self._update_protection_peak(ts, value)

    # ================================================================== Sparplan
    def _savings_key(self) -> str:
        return f"savings:{self.mode.value}:{self.broker.name}"

    def _maybe_savings(self, now: datetime) -> None:
        """Sparplan: einmal pro Monat ab dem eingestellten Tag nachlegen.

        Testbetrieb: virtuelle Einzahlung (Kassenbuch, idempotent je Monat). Broker-Konten: TRAID darf ab
        jetzt um die Rate mehr einsetzen (Budget-Deckel steigt) – überweisen musst du das Geld selbst."""
        sp = getattr(self.cfg, "savings", None)
        if sp is None or sp.amount <= 0 or not self.run_id or self.state is not EngineState.RUNNING:
            return
        local = now.astimezone(BERLIN).date()
        due_day = max(1, min(int(sp.day or 1), 28))
        month = f"{local:%Y-%m}"
        if local.day < due_day or self._savings_month == month:
            return
        self._savings_month = month
        started = self._run_started.astimezone(BERLIN).date() if self._run_started else local
        if started > local.replace(day=due_day):
            return                       # erst nach dem Spartag gestartet: ab dem nächsten Monat
        amount = cents(D(str(sp.amount)))
        ccy = self.cfg.currency
        if self.mode in (Mode.PAPER, Mode.BACKTEST) and isinstance(self.broker, SimBroker):
            if self.store and not self.store.add_ledger(self.run_id, now, "deposit", amount, f"sparplan:{month}",
                                                        "Sparplan (virtuell)"):
                return                   # in diesem Monat schon gebucht (z. B. vor einem Neustart)
            acct = self.broker.acct
            acct.deposit(amount)
            self.risk.adjust_for_cash_flow(amount)
            self._protect_peaks = deque((d, v + float(amount)) for d, v in self._protect_peaks)
            self._savings_budget += amount
            self.emit("info", "system", f"Sparplan: {fmt_money(amount, ccy)} virtuell eingezahlt – der Autopilot "
                                        "verteilt das Geld beim nächsten Handelssignal.", ts=now)
            self._record_equity(now, force=True)
            return
        if self.risk.capital_limit is None or self.store is None:
            return
        marker = f"{self._savings_key()}:last"
        if self.store.get_checkpoint("__global__", marker) == month:
            return
        total = D(self.store.get_checkpoint("__global__", self._savings_key()) or "0") + amount
        self.store.set_checkpoint("__global__", self._savings_key(), str(total))
        self.store.set_checkpoint("__global__", marker, month)
        self.risk.capital_limit += amount
        self._savings_budget += amount
        if self._sub_account is not None:
            self._sub_account.deposit(amount)
        self.emit("warn", "system", f"Sparplan: Budget-Deckel um {fmt_money(amount, ccy)} erhöht (jetzt "
                                    f"{fmt_money(self.risk.capital_limit, ccy)}). Bitte überweise den Betrag selbst "
                                    "auf dein Broker-Konto – TRAID kann kein Geld bewegen.", ts=now)

    def _topup_ok(self, value: Decimal) -> bool:
        """Sparplan-Nachkauf: nur mit noch nicht investierten Raten und nur, wenn die Gebühr höchstens 1 % des
        Auftrags ausmacht. Sonst gilt die normale Umschicht-Schwelle (kein Kauf bei jedem kleinen Kursrückgang)."""
        sp = getattr(self.cfg, "savings", None)
        if sp is None or sp.amount <= 0 or value > self._savings_budget:
            return False
        return value >= self.risk.min_order_value and self.fee_profile.fee(value) <= value * D("0.01")

    def _do_cash(self, amount) -> tuple[bool, str]:
        if not isinstance(self.broker, SimBroker):
            return False, "Ein-/Auszahlungen gibt es nur im virtuellen Testbetrieb – beim Broker direkt einzahlen."
        try:
            amount = cents(D(amount))
        except ValueError as exc:
            return False, str(exc)
        if amount == 0:
            return False, "Betrag ist 0"
        acct = self.broker.acct
        if amount < 0 and -amount > acct.cash:
            return False, f"Es sind nur {fmt_money(acct.cash, acct.currency)} Cash frei (Rest steckt in Positionen)"
        now = self.clock()
        acct.deposit(amount)
        if self.store and self.run_id:
            self.store.add_ledger(self.run_id, now, "deposit", amount, f"cash-{now.isoformat()}-{uuid.uuid4().hex[:8]}",
                                  "virtuelle Einzahlung" if amount > 0 else "virtuelle Auszahlung")
        self.risk.adjust_for_cash_flow(amount)
        self._protect_peaks = deque((d, v + float(amount)) for d, v in self._protect_peaks)
        word = "Einzahlung" if amount > 0 else "Auszahlung"
        self.emit("info", "system", f"Virtuelle {word} {fmt_money(abs(amount), acct.currency)} – Testbetrag jetzt "
                                    f"{fmt_money(acct.deposits, acct.currency)}, Depotwert "
                                    f"{fmt_money(acct.equity, acct.currency)}", ts=now)
        self._record_equity(now, force=True)
        self._publish()
        return True, f"{word} gebucht"

    def _open_for(self, symbol: str) -> bool:
        """Handelbar? Börsenwerte nach Kalender, Krypto immer."""
        return self._market_open or symbol in self._always_open

    def _market_open_now(self, now: datetime) -> bool:
        return self.calendar.is_open(now)

    # ================================================================== Snapshot für die Oberfläche
    def _publish(self) -> None:
        try:
            snap = self._own_view(self._account())
        except Exception as exc:  # Broker nicht erreichbar
            self.emit("warn", "order", f"Kontostand nicht abrufbar: {exc}")
            return
        self._snapshot = EngineSnapshot(
            ts=self.clock(), state=self.state, mode=self.mode, run_id=self.run_id, account=snap,
            open_orders=list(self._open_orders()), recent_fills=list(self._fills[-200:]),
            equity_curve=thin_curve(self.equity_curve, 5000), last_prices=dict(self.last_prices),
            signals=dict(self.signals), risk=self.risk.status(), market_open=self._market_open,
            max_leverage=D(str(self.cfg.risk.max_leverage)), strategy_info=self.strategy_info(),
            history={s: [(b.ts, b.close) for b in list(h)[-400:]] for s, h in self.history.items()},
            names={s: self.display_name(s) for s in [*self.symbols, *sorted(self._extra)]},
            pending={s: sig.target for s, sig in self._pending_signals.items()}, interval=self.interval,
            strategy_key=self.strategy.key, strategy_label=getattr(self.strategy, "current_label", ""),
            choices=list(getattr(self.strategy, "history_of_choices", []))[-20:],
            shadow=self._shadow(),
            protection=self.protection_factor() if self.cfg.trading.protection > 0 else None,
            protection_limit=float(self.cfg.trading.protection), ticks=self._ticks,
            leftover=self.leftover_status())

    def _shadow(self) -> list:
        fn = getattr(self.strategy, "shadow_summary", None)
        try:
            return fn(self.bars_per_year) if callable(fn) else []
        except Exception:
            return []

    def strategy_info(self) -> str:
        explain = getattr(self.strategy, "explain", None)
        try:
            return explain() if callable(explain) else self.strategy.describe()
        except Exception:
            return self.strategy.describe()

    def display_name(self, symbol: str) -> str:
        name = None
        if self.data is not None:
            try:
                name = self.data.display_name(symbol)
            except Exception:
                name = None
        return name or symbol

    def snapshot(self) -> EngineSnapshot | None:
        return self._snapshot
