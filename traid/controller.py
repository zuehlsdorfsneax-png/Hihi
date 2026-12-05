"""Verbindet Oberfläche und Engine: genau EIN Worker-Thread je Lauf, Ereignisse über eine Queue.

Die Oberfläche ruft nur Methoden dieses Controllers auf und liest
unveränderliche Snapshots – sie rechnet nie selbst und blockiert nie.
"""
from __future__ import annotations

import logging
import queue
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from .config import AppConfig, app_home, effective_config, load_config, save_config
from .engine import BacktestResult, EngineSnapshot, ManualOrderRequest, TradingEngine
from .factory import load_backtest_bars, make_broker, make_calendar, make_data, make_sim_broker, open_store
from .models import Event, Mode
from .storage import Store
from .strategies import create_strategy

log = logging.getLogger("traid.controller")


def connection_hint(error: str, cfg: AppConfig) -> str:
    text = error.lower()
    if "ib_async" in text:
        return "Paket für Interactive Brokers fehlt – in der EXE enthalten, im Quellcode: pip install ib_async."
    if cfg.broker == "ibkr" and any(k in text for k in ("refused", "verbindung", "timeout", "connect")):
        return ("Läuft TWS oder IB Gateway und bist du eingeloggt? API aktiviert (Konfiguration → API → "
                "Einstellungen → 'ActiveX- und Socket-Clients aktivieren')? Port: TWS Demo 7497 / echt 7496, "
                "Gateway Demo 4002 / echt 4001.")
    if "paper" in text or "echtgeld" in text:
        return "Konto-Art passt nicht zum Modus – Demokonto mit Demo-Port, echtes Konto mit Live-Port verbinden."
    if "base64" in text:
        return "Der Private Key (Secret) ist unvollständig – bei Kraken komplett kopieren (endet oft auf „==“)."
    if any(k in text for k in ("401", "403", "verweigert", "schlüssel")):
        return "API-Schlüssel fehlen oder gehören zur anderen Konto-Art (Paper-Schlüssel ≠ Live-Schlüssel)."
    return "Einstellungen prüfen und erneut testen. Details stehen im Protokoll."


class Controller:
    def __init__(self, config_path: str | Path | None = None, store: Store | None = None):
        self.config_path = config_path
        self.cfg: AppConfig = load_config(config_path)
        self.store = store or open_store()
        self.events: "queue.Queue[Event]" = queue.Queue()
        self.engine: TradingEngine | None = None
        self._thread: threading.Thread | None = None
        self._bt_thread: threading.Thread | None = None
        self._bt_cancel = threading.Event()
        self._starting = False
        self.compare: dict[str, tuple[TradingEngine, threading.Thread]] = {}
        self.timetravel = None                 # laufende Zeitreise (traid/timetravel.py), getrennt vom Depot
        self.display_quotes: dict[str, tuple] = {}   # Anzeige-Kurse (Symbol -> (Kurs, Zeit)), alle 20 s
        self._quotes_at = 0.0
        self._quotes_thread: threading.Thread | None = None
        self._compare_lock = threading.Lock()
        self._compare_gen = 0
        self.notifier = None
        self._make_notifier()
        self._daily_backup()
        for note in getattr(self.cfg, "_notes", []):       # Umstellungen beim Laden (z. B. Clever 3.0)
            self._push("info", "system", note)
        if self.cfg.autopilot.enabled:
            try:                                            # Konto-Angaben (Risikostufe) nach einer Umstellung
                from .config import active_account
                if getattr(self.cfg, "_notes", None) and active_account() and config_path is None:
                    from .accounts import sync_from_config
                    sync_from_config(active_account(), self.cfg)
            except Exception:
                log.warning("Konto-Angaben nach Umstellung nicht aktualisiert", exc_info=True)

    def _make_notifier(self) -> None:
        from .notify import Notifier
        if self.notifier is not None:
            self.notifier.close()
        self.notifier = Notifier(self.cfg) if self.cfg.notify.channel else None

    def _emit(self, ev: Event) -> None:
        """Ereignis an Oberfläche (Queue) und – gefiltert – ans Handy."""
        self.events.put(ev)
        if self.notifier is not None:
            self.notifier.on_event(ev)

    # ------------------------------------------------------------------ Hilfen
    def _push(self, level: str, category: str, message: str) -> None:
        self._emit(Event(datetime.now(timezone.utc), level, category, message))

    def _daily_backup(self) -> None:
        if self.store.path == ":memory:":
            return
        target = app_home() / "backups" / f"traid-{datetime.now():%Y%m%d}.db"
        if not target.exists():
            try:
                self.store.backup(target)
                backups = sorted((app_home() / "backups").glob("traid-*.db"))
                for old in backups[:-14]:   # 14 Tage aufbewahren
                    old.unlink(missing_ok=True)
            except Exception as exc:  # pragma: no cover
                log.warning("Backup fehlgeschlagen: %s", exc)

    @property
    def is_running(self) -> bool:
        return self._starting or (self._thread is not None and self._thread.is_alive())

    @property
    def is_backtesting(self) -> bool:
        return self._bt_thread is not None and self._bt_thread.is_alive()

    def save(self, cfg: AppConfig) -> list[str]:
        errors = effective_config(cfg).validate()
        if errors:
            return errors
        save_config(cfg, self.config_path)
        notify_changed = cfg.notify != self.cfg.notify
        self.cfg = cfg
        from .config import active_account
        if active_account() and self.config_path is None:
            try:                                   # Art, Startkapital, Risikostufe für die Kontenauswahl
                from .accounts import sync_from_config
                sync_from_config(active_account(), cfg)
            except Exception:
                log.warning("Konto-Angaben konnten nicht aktualisiert werden", exc_info=True)
        if notify_changed:
            self._make_notifier()
        self._push("info", "system", f"Einstellungen gespeichert (Version {cfg.config_hash()})")
        return []

    # ------------------------------------------------------------------ Live-/Paper-Lauf
    def resumable_run(self) -> dict | None:
        """Letzter nicht beendeter Simulationslauf (z. B. nach Absturz), passend zur aktuellen Konfiguration."""
        if self.cfg.mode_enum is not Mode.PAPER:
            return None
        eff = effective_config(self.cfg)
        for run in self.store.list_runs(20):
            if run["mode"] != Mode.PAPER.value or self.store.get_checkpoint(run["id"], "compare"):
                continue
            if run["status"] in ("running", "paused", "interrupted") and eff.matches_hash(run["config_hash"]):
                return run
            return None
        return None

    # ------------------------------------------------------------------ Konto: dauerhaftes Depot
    @property
    def account_mode(self) -> bool:
        """True bei einem Simulations-Konto: ein einziger, dauerhafter Lauf – wie ein echtes Depot."""
        from .config import active_account
        return bool(active_account()) and self.cfg.mode_enum is Mode.PAPER and self.config_path is None

    def account_run_id(self) -> str | None:
        """Der Lauf (Kassenbuch) dieses Kontos – egal ob gestoppt, unterbrochen oder mit anderen Einstellungen.

        Beim aus Version 2.2 übernommenen Depot ist das der zuletzt benutzte Simulationslauf."""
        if not self.account_mode:
            return None
        from .accounts import get_account
        from .config import active_account
        account = get_account(active_account())
        if account and account.run_id:
            run = self.store.get_run(account.run_id)
            if run is not None and run["mode"] == Mode.PAPER.value and run["status"] != "abandoned":
                return account.run_id
        for run in self.store.list_runs(50):
            if run["mode"] == Mode.PAPER.value and run["status"] != "abandoned" \
                    and not self.store.get_checkpoint(run["id"], "compare"):
                return run["id"]
        return None

    def remember_account_run(self, run_id: str | None) -> None:
        if not run_id or not self.account_mode:
            return
        from .accounts import get_account, update_snapshot
        from .config import active_account
        account = get_account(active_account())
        if account is not None and account.run_id != run_id:
            update_snapshot(account.id, seen=False, run_id=run_id)

    def watch(self) -> str | None:
        """Konto öffnen: Bestand laden und Kurse verfolgen, ohne zu handeln (Lauf bleibt pausiert)."""
        run_id = self.account_run_id()
        if run_id is None or self.is_running:
            return None
        return self.start(resume_run_id=run_id)

    def _plan_context(self):
        """(Snapshot, selbst gehandelte Werte, arbeitet der Autopilot?) für die Vorschauen in traid/levelswitch.py."""
        from .engine import EngineState
        snap = self.snapshot()
        engine = self.engine
        auto = None
        if snap is not None and snap.run_id and engine is not None and engine.store is not None:
            try:
                auto = (engine.store.auto_traded_symbols(run_id=snap.run_id) if engine.is_sim else
                        engine.store.auto_traded_symbols(mode=engine.mode.value, broker=engine.broker.name))
            except Exception:                     # Vorschau darf nie stören – dann gelten alle als von TRAID gekauft
                log.warning("Selbst gehandelte Werte nicht bestimmbar", exc_info=True)
        running = self.is_running and snap is not None and snap.state is EngineState.RUNNING
        return snap, auto, running

    def level_plan(self, key: str, name_of=None):
        """Vorschau für den Stufenwechsel ohne Ausverkauf (traid/levelswitch.py): was bleibt, was verkauft wird."""
        from .levelswitch import plan_switch
        snap, auto, running = self._plan_context()
        return plan_switch(self.cfg, key, snap, auto, name_of, running)

    def selection_plan(self, new_cfg: AppConfig, name_of=None):
        """Vorschau für eigene Häkchen „was der Autopilot kaufen darf“ (Version 4.2)."""
        from .levelswitch import plan_for
        snap, auto, running = self._plan_context()
        return plan_for(self.cfg, new_cfg, snap, auto, name_of, running)

    def asset_info(self, symbol: str, days: int = 260) -> dict:
        """Kurs, Verlauf und Bestand eines Werts für „Handel von Hand“ (Version 4.2): aus dem laufenden Depot, sonst
        frisch von der Kursquelle des Kontos. Wirft ``DataError``, wenn es keine Kurse gibt."""
        import time as _time
        from decimal import Decimal
        snap = self.snapshot()
        eff = effective_config(self.cfg)
        bars: list = []
        engine = self.engine
        if engine is not None:
            for _ in range(3):
                try:
                    bars = list(engine.history.get(symbol) or [])
                    break
                except RuntimeError:              # Engine hängt gerade einen Kurs an
                    _time.sleep(0.01)
        name = (snap.names.get(symbol) if snap is not None else None) or symbol
        if len(bars) < 20:
            provider = make_data(eff, make_calendar(eff))
            bars = provider.recent(symbol, "1d", days, datetime.now(timezone.utc))
            try:
                name = provider.display_name(symbol) or name
            except Exception:
                pass
        price, ts = (snap.last_prices.get(symbol) if snap is not None else None) or (None, None)
        if price is None and bars:
            price, ts = bars[-1].close, bars[-1].ts
        pos = snap.account.positions.get(symbol) if snap is not None else None
        return {"symbol": symbol, "name": name, "price": price, "ts": ts, "bars": bars[-days:],
                "held": pos.qty if pos is not None else Decimal(0), "avg": pos.avg_price if pos is not None else None,
                "in_level": symbol in eff.symbols}

    def start(self, live_confirmed: bool = False, resume_run_id: str | None = None,
              paused: bool = False) -> str | None:
        """Startet einen Lauf im Hintergrund. Rückgabe: Fehlermeldung oder None.

        ``paused``: Broker-Konto nach einem Stufenwechsel wieder so anlaufen lassen, wie es war (angehalten)."""
        if self.is_running:
            return "Es läuft bereits ein Lauf (ein zweiter Start ist gesperrt)."
        cfg = effective_config(self.cfg)
        mode = cfg.mode_enum
        if mode is Mode.BACKTEST:
            return "Modus 'Backtest' bitte im Bereich Strategien starten."
        errors = cfg.validate()
        if errors:
            return "Einstellungen ungültig:\n- " + "\n- ".join(errors)
        if mode is Mode.LIVE and not live_confirmed:
            return "Echtgeld wurde nicht bestätigt."
        if resume_run_id is None and self.account_mode:
            resume_run_id = self.account_run_id()     # Konto: immer das eigene Depot fortsetzen
        if resume_run_id:
            run = self.store.get_run(resume_run_id)
            if run is not None and run.get("starting_cash") is not None:
                # Startgeld kommt aus dem Kassenbuch, nicht aus den (vielleicht geänderten) Einstellungen
                cfg.starting_cash = float(run["starting_cash"])
        self._starting = True

        def worker():
            broker = None
            try:
                cal = make_calendar(cfg)
                self._push("info", "system", f"Verbinde – {mode.label} …")
                broker = make_broker(cfg, cal)
                broker.connect()
                if mode is Mode.BROKER_PAPER and broker.is_paper_account() is False:
                    raise PermissionError("Broker meldet ein ECHTGELD-Konto, Modus ist Papier – Abbruch.")
                data = make_data(cfg, cal)
                shared = None
                if self.cfg.extras.compare:
                    from .data.shared import SharedProvider
                    if cfg.data_provider == "yahoo":
                        data = shared = SharedProvider(data, ttl=90)
                    else:
                        shared = SharedProvider(make_data(cfg, cal, "yahoo"), ttl=90)
                strategy = create_strategy(cfg.strategy.name, cfg.strategy.params)
                engine = TradingEngine(cfg, broker, data, strategy, store=self.store, calendar=cal,
                                       live_confirmed=live_confirmed, listener=self._emit,
                                       kill_file=app_home() / "STOP")
                if resume_run_id:
                    engine.resume_run(resume_run_id)
                elif paused:
                    engine.start_run()
                    engine._do_pause()            # vor dem ersten Abfragezyklus: kein einziger Auftrag
                self.engine = engine
                self._starting = False
                if shared is not None:
                    self._start_compare(shared)
                engine.run_live()
            except Exception as exc:
                log.exception("Start fehlgeschlagen")
                self._push("error", "system", f"Start fehlgeschlagen: {exc}")
            finally:
                self._starting = False
                if broker is not None:
                    try:
                        broker.close()
                    except Exception:
                        pass

        self._thread = threading.Thread(target=worker, name="traid-engine", daemon=True)
        self._thread.start()
        return None

    def pause(self):
        if self.engine:
            self.engine.pause()

    def resume(self):
        if self.engine:
            self.engine.resume()

    def stop(self, flatten: bool = False):
        if self.engine:
            self.engine.stop(flatten)
        self._stop_compare()

    def kill(self):
        if self.engine:
            self.engine.kill()
        self._stop_compare()

    # ------------------------------------------------------------------ Vergleichsdepots
    def compare_config(self, key: str) -> AppConfig:
        """Virtuelles Depot mit der Risikostufe ``key`` (gleicher Startbetrag, echte Kurse)."""
        import copy
        from .config import apply_risk_preset
        c = copy.deepcopy(self.cfg)
        start = c.starting_cash if c.mode_enum is Mode.PAPER else (c.trading.capital_limit or c.starting_cash)
        c.mode, c.broker, c.data_provider = Mode.PAPER.value, "simulator", "yahoo"
        c.starting_cash = float(start) if start and start > 0 else 10000.0
        c.trading.capital_limit = 0.0
        apply_risk_preset(c.autopilot, key)
        return effective_config(c)

    def _new_compare_engine(self, cfg: AppConfig, data) -> TradingEngine:
        cal = make_calendar(cfg)
        engine = TradingEngine(cfg, make_sim_broker(cfg, cal), data,
                               create_strategy(cfg.strategy.name, cfg.strategy.params), store=self.store,
                               calendar=cal, kill_file=app_home() / "STOP")
        engine.reports_enabled = False
        return engine

    def _start_compare(self, data) -> None:
        from .config import RISK_PRESETS
        with self._compare_lock:
            generation = self._compare_gen
        for key in self.cfg.extras.compare:
            with self._compare_lock:
                if key not in RISK_PRESETS or key in self.compare or generation != self._compare_gen:
                    continue
            try:
                cfg = self.compare_config(key)
                engine = self._new_compare_engine(cfg, data)
                previous = self.store.get_checkpoint("__compare__", f"run:{key}")
                run = self.store.get_run(previous) if previous else None
                resumed = False
                if run and run["status"] in ("running", "paused", "interrupted") and \
                        cfg.matches_hash(run["config_hash"]):
                    try:
                        engine.resume_run(previous)
                        engine.state = engine.state.RUNNING      # unbeaufsichtigt weiter
                        self.store.set_run_status(previous, "running")
                        resumed = True
                    except Exception as exc:
                        # nicht fortsetzbar (z. B. Kassenbuch passt nicht): alten Lauf abschließen, neu beginnen
                        log.warning("Vergleichsdepot %s nicht fortsetzbar: %s", key, exc)
                        self.store.set_run_status(previous, "abandoned")
                        self._push("warn", "system", f"Vergleichsdepot „{RISK_PRESETS[key]['name']}“ konnte nicht "
                                                     f"fortgesetzt werden ({exc}) – beginnt neu.")
                        engine = self._new_compare_engine(cfg, data)
                if not resumed:
                    run_id = engine.start_run()
                    self.store.set_checkpoint("__compare__", f"run:{key}", run_id)
                    self.store.set_checkpoint(run_id, "compare", key)
            except Exception as exc:
                log.exception("Vergleichsdepot %s nicht gestartet", key)
                self._push("warn", "system", f"Vergleichsdepot „{RISK_PRESETS[key]['name']}“ nicht gestartet: {exc}")
                continue
            thread = threading.Thread(target=engine.run_live, name=f"traid-compare-{key}", daemon=True)
            with self._compare_lock:
                if generation != self._compare_gen:       # inzwischen gestoppt: nicht mehr starten
                    engine.stop(False, resumable=True)
                    break
                self.compare[key] = (engine, thread)
            thread.start()
        with self._compare_lock:
            names = ", ".join(RISK_PRESETS[k]["name"] for k in self.compare)
        if names:
            self._push("info", "system", f"Vergleichsdepots laufen mit: {names}")

    def _stop_compare(self, resumable: bool = False, timeout: float = 0.0) -> None:
        with self._compare_lock:
            self._compare_gen += 1
            running = list(self.compare.values())
            self.compare.clear()
        for engine, _ in running:
            engine.stop(False, resumable=resumable)
        if timeout:
            for _, thread in running:
                if thread.is_alive():
                    thread.join(timeout)

    def compare_snapshots(self) -> list[tuple[str, EngineSnapshot | None]]:
        with self._compare_lock:
            items = list(self.compare.items())
        return [(key, engine.snapshot()) for key, (engine, _) in items]

    def reset_risk(self):
        if self.engine:
            self.engine.reset_risk_lock()

    def manual_order(self, req: ManualOrderRequest) -> tuple[bool, str]:
        if not self.engine or not self.is_running:
            return False, "Kein laufender Lauf – zuerst im Dashboard starten."
        return self.engine.submit_manual(req, wait=True)

    @property
    def effective(self) -> AppConfig:
        """Die Konfiguration, mit der gehandelt wird (inkl. Autopilot-Vorgaben)."""
        return effective_config(self.cfg)

    def test_connection(self, cfg: AppConfig) -> dict:
        """Verbindet mit dem Broker, liest das Konto und trennt wieder. Sendet KEINE Aufträge."""
        eff = effective_config(cfg)
        broker = None
        try:
            broker = make_broker(eff, make_calendar(eff))
            broker.connect()
            snap = broker.account()
            paper = broker.is_paper_account()
            account = getattr(broker, "account_id", "") or str(getattr(broker, "_account_info", {}).get(
                "account_number", ""))
            masked = account[:3] + "…" + account[-2:] if len(account) > 6 else account
            result = {"ok": True, "broker": eff.broker, "paper": paper, "live_money": broker.is_live_money,
                      "account": masked, "currency": snap.currency, "equity": snap.equity, "cash": snap.cash,
                      "buying_power": snap.buying_power, "positions": len(snap.positions), "minimums": {}}
            result.update(self._budget_check(broker, eff))
            try:
                result["can_withdraw"] = broker.can_withdraw()
            except Exception:
                result["can_withdraw"] = None
            return result
        except Exception as exc:
            return {"ok": False, "broker": eff.broker, "error": str(exc), "hint": connection_hint(str(exc), eff)}
        finally:
            if broker is not None:
                try:
                    broker.close()
                except Exception:
                    pass

    @staticmethod
    def _budget_check(broker, eff: AppConfig) -> dict:
        """Reicht der Budget-Deckel für die Mindestaufträge des Brokers? (wichtig bei kleinen Beträgen wie 10 €)"""
        from .money import D
        minimums = {}
        if hasattr(broker, "min_value"):
            for symbol in eff.symbols:
                try:
                    value = broker.min_value(symbol)
                except Exception:
                    value = None
                if value is not None:
                    minimums[symbol] = value
        budget = D(str(eff.trading.capital_limit or 0))
        per_symbol = budget / len(eff.symbols) if eff.symbols and budget > 0 else None
        too_small = [s for s, v in minimums.items() if per_symbol is not None and per_symbol < v * D("1.15")]
        return {"minimums": minimums, "per_symbol": per_symbol, "too_small": too_small}

    def trial_trade(self, cfg: AppConfig, symbol: str | None = None, wait_s: float = 90, sleep=None) -> tuple[bool, str]:
        """Probehandel mit ECHTEM Geld (Kraken): kleinste erlaubte Menge kaufen und gleich wieder verkaufen.
        Prüft die ganze Kette – Auftrag, Ausführung, Gebühr, Verkauf – mit wenigen Cent Kosten."""
        import time as _time
        from decimal import ROUND_UP, Decimal
        from .models import Order, OrderStatus, Side
        from .money import D, fmt_money
        sleep = sleep or _time.sleep
        eff = effective_config(cfg)
        if eff.broker != "kraken":
            return False, "Probehandel gibt es nur für Kraken (dort ab ca. 3 € möglich)."
        symbol = symbol or eff.symbols[0]
        broker = None
        try:
            broker = make_broker(eff, make_calendar(eff))
            broker.connect()
            info = broker._pair_info(symbol)
            price = broker._prices([symbol]).get(symbol)
            if price is None:
                return False, f"Kein Kurs für {symbol}"
            step = Decimal(1).scaleb(-int(info.get("lot_decimals", 8)))
            ordermin, costmin = D(info.get("ordermin", "0")), D(info.get("costmin", "0"))
            qty = max(ordermin * D("1.05"), costmin * D("1.1") / price).quantize(step, rounding=ROUND_UP)
            value = qty * price
            limit = min(D(str(eff.risk.max_order_value or 0)), D(str(eff.trading.capital_limit or 0)))
            if limit and value > limit:
                return False, (f"Probehandel bräuchte ca. {fmt_money(value, 'EUR')} – mehr als dein Budget-Deckel bzw. "
                               f"max. Orderwert ({fmt_money(limit, 'EUR')}).")

            def run(order: Order) -> Order:
                order = broker.submit_order(order)
                waited = 0.0
                while not order.status.is_final and waited < wait_s:
                    sleep(2)
                    waited += 2
                    broker.poll_order_updates()
                return order

            stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
            buy = run(Order(f"probe-{stamp}-kauf", symbol, Side.BUY, qty, tag="probe"))
            if buy.status is not OrderStatus.FILLED:
                if not buy.status.is_final:
                    broker.cancel_order(buy.id)
                return False, f"Kauf nicht ausgeführt ({buy.status.value}): {buy.reason or 'keine Rückmeldung'}"
            held = broker.account().positions.get(symbol)
            spot = (held.qty + (broker.short_positions() or {}).get(symbol, D(0))) if held else D(0)
            sell_qty = min(buy.filled_qty, spot).quantize(step, rounding="ROUND_DOWN")
            if sell_qty < ordermin:
                return False, (f"Gekauft: {buy.filled_qty} {symbol} zu {buy.avg_fill_price}. Verkauf nicht möglich – "
                               f"im Konto liegen nur {spot} (Gebühr in {symbol.split('-')[0]}?). Bitte bei Kraken prüfen.")
            sell = run(Order(f"probe-{stamp}-verkauf", symbol, Side.SELL, sell_qty, tag="probe"))
            fills = broker.poll_fills()
            fees = sum((f.fee for f in fills if str(f.order_id).startswith(f"probe-{stamp}")), D(0))
            if sell.status is not OrderStatus.FILLED:
                return False, (f"Gekauft {buy.filled_qty} zu {buy.avg_fill_price}, Verkauf aber nicht ausgeführt "
                               f"({sell.status.value}: {sell.reason}). Bitte bei Kraken prüfen – {sell_qty} "
                               f"{symbol.split('-')[0]} liegen noch im Konto.")
            spent = buy.filled_qty * buy.avg_fill_price
            got = sell.filled_qty * sell.avg_fill_price
            result = got - spent - fees
            return True, (f"Probehandel {symbol} erfolgreich:\n"
                          f"  Kauf    {buy.filled_qty} zu {buy.avg_fill_price}  = {fmt_money(spent, 'EUR')}\n"
                          f"  Verkauf {sell.filled_qty} zu {sell.avg_fill_price}  = {fmt_money(got, 'EUR')}\n"
                          f"  Gebühren {fmt_money(fees, 'EUR')}  ·  Ergebnis {fmt_money(result, 'EUR', signed=True)}\n"
                          "Auftrag, Ausführung, Gebühr und Verkauf funktionieren mit deinem Konto. Diese beiden "
                          "Aufträge zählen nicht zu TRAIDs Budget.")
        except Exception as exc:
            return False, f"Probehandel fehlgeschlagen: {exc} – bitte das Kraken-Konto prüfen"
        finally:
            if broker is not None:
                try:
                    broker.close()
                except Exception:
                    pass

    def test_order(self, cfg: AppConfig, symbol: str | None = None, amount: float | None = None) -> tuple[bool, str]:
        """Testauftrag beim Broker PRÜFEN lassen (Kraken: validate, IBKR: What-If). Es wird nichts ausgeführt."""
        from .money import D, round_qty
        eff = effective_config(cfg)
        symbol = symbol or eff.symbols[0]
        broker = None
        try:
            broker = make_broker(eff, make_calendar(eff))
            broker.connect()
            price = None
            if hasattr(broker, "_prices"):
                price = broker._prices([symbol]).get(symbol)
            if price is None:
                bars = make_data(eff, make_calendar(eff)).recent(symbol, "1d", 3, datetime.now(timezone.utc))
                price = bars[-1].close if bars else None
            if price is None:
                return False, f"Kein Kurs für {symbol} – Testauftrag nicht möglich"
            budget = D(str(amount)) if amount else D(str(eff.trading.capital_limit or 10)) / len(eff.symbols)
            qty = round_qty(budget / price, True, getattr(broker, "qty_step", D("0.00000001")))
            minq = broker.min_qty(symbol)
            if minq and qty < minq:
                qty = minq
            ok, msg = broker.test_order(symbol, "buy", qty)
            msg += f"  (≈ {budget:.2f} € zu {price})"
            if ok and eff.trading.allow_short and eff.broker == "kraken":
                # Short über Kraken-Margin zusätzlich prüfen lassen
                ok, short_msg = broker.test_order(symbol, "sell", qty, margin=True)
                msg += f"\n{short_msg}"
            return ok, msg
        except Exception as exc:
            return False, f"Testauftrag fehlgeschlagen: {exc}"
        finally:
            if broker is not None:
                try:
                    broker.close()
                except Exception:
                    pass

    def budget_result(self, mode: str, broker: str):
        from .money import D
        value = self.store.get_checkpoint("__global__", f"budget:{mode}:{broker}")
        return D(value) if value else None

    def reset_budget(self, mode: str, broker: str) -> None:
        self.store.set_checkpoint("__global__", f"budget:{mode}:{broker}", "0")
        self.store.set_checkpoint("__global__", f"savings:{mode}:{broker}", "0")   # Sparplan-Erhöhungen auch

    def savings_total(self, mode: str, broker: str):
        from .money import D
        value = self.store.get_checkpoint("__global__", f"savings:{mode}:{broker}")
        return D(value) if value else D(0)

    def make_report(self) -> tuple[bool, str]:
        """Bericht für heute schreiben – vom laufenden Lauf oder vom zuletzt gespeicherten."""
        if self.engine and self.engine.run_id:
            return self.engine.request_report()
        runs = self.store.list_runs(1)
        if not runs:
            return False, "Noch kein Lauf vorhanden."
        from datetime import date
        from .report import write_report
        path, _ = write_report(self.store, runs[0]["id"], date.today(), self.cfg)
        return True, str(path)

    def make_period_report(self, kind: str) -> tuple[bool, str]:
        """Wochen- oder Monatsbericht (HTML) für den laufenden bzw. letzten Lauf."""
        from datetime import date
        from .report_period import write_period_report
        run_id = self.engine.run_id if self.engine and self.engine.run_id else None
        if run_id is None:
            runs = [r for r in self.store.list_runs(20) if r["mode"] != "backtest"]
            if not runs:
                return False, "Noch kein Lauf vorhanden."
            run_id = runs[0]["id"]
        try:
            path, _ = write_period_report(self.store, run_id, self.cfg, kind, date.today(), self.snapshot())
        except Exception as exc:
            log.exception("Zeitraum-Bericht fehlgeschlagen")
            return False, f"Bericht fehlgeschlagen: {exc}"
        return True, str(path)

    def diagnostics(self) -> str:
        from .diagnostics import create_bundle
        return str(create_bundle(self.store, self.cfg))

    def cash_transfer(self, amount) -> tuple[bool, str]:
        if not self.engine or not self.is_running:
            return False, "Kein laufender Testlauf – zuerst starten."
        return self.engine.cash_transfer(amount, wait=True)

    def tax_estimate(self, snap: EngineSnapshot | None, max_age: float = 30.0):
        """Steuer-Schätzung für den laufenden Lauf (zwischengespeichert, höchstens alle 30 s neu)."""
        import time
        if snap is None or not snap.run_id or not self.cfg.tax.enabled:
            return None
        key = (snap.run_id, len(snap.recent_fills), self.cfg.tax.allowance, self.cfg.tax.church_rate,
               self.cfg.tax.partial_exemption, self.cfg.tax.personal_rate)
        cached = getattr(self, "_tax_cache", None)
        if cached and cached[0] == key and time.monotonic() - cached[1] < max_age:
            return cached[2]
        from .tax import tax_for_run
        prices = {s: p.last_price for s, p in snap.account.positions.items() if p.last_price is not None}
        try:
            result = tax_for_run(self.store, snap.run_id, self.cfg, prices)
        except Exception as exc:  # Schätzung darf nie den Betrieb stören
            log.warning("Steuer-Schätzung fehlgeschlagen: %s", exc)
            result = None
        self._tax_cache = (key, time.monotonic(), result)
        return result

    def snapshot(self) -> EngineSnapshot | None:
        return self.engine.snapshot() if self.engine else None

    def make_analysis_report(self) -> tuple[bool, str, str]:
        """Testbericht zum Weitergeben für das Depot dieses Kontos: (ok, Pfad oder Meldung, Text)."""
        from .analysis_report import build_report, save_report
        from .config import active_account
        from .report import reports_dir
        snap = self.snapshot()
        run_id = snap.run_id if snap is not None and snap.run_id else self.account_run_id()
        if run_id is None:                      # sonst der letzte Lauf (Simulation vor Backtest)
            runs = self.store.list_runs(20)
            runs = [r for r in runs if r["mode"] != Mode.BACKTEST.value] or runs
            run_id = runs[0]["id"] if runs else None
        if run_id is None:
            return False, "Noch kein Lauf – zuerst den Autopiloten starten.", ""
        title = "Depot"
        if active_account():
            from .accounts import get_account
            account = get_account(active_account())
            title = account.name if account else title
        text = build_report(self.store, run_id, title=title, cfg=self.cfg,
                            snapshot=snap if snap is not None and snap.run_id == run_id else None)
        path = save_report(text, reports_dir() / "zum-weitergeben", title)
        return True, str(path), text

    def quotes_for_display(self, snap: EngineSnapshot | None, every: float = 20.0) -> dict:
        """Aktuelle Kurse NUR für die Anzeige (alle 20 s, im Hintergrund). Handelsentscheidungen nutzen weiter die
        Kurse der Engine – das hier zeigt nur schneller, wo die Werte gerade stehen."""
        import time
        if snap is None or not self.is_running or snap.mode is Mode.BACKTEST or self.cfg.data_provider == "synthetic":
            return self.display_quotes          # künstliche Demo-Kurse nie mit echten Yahoo-Kursen mischen
        busy = self._quotes_thread is not None and self._quotes_thread.is_alive()
        if busy or time.monotonic() - self._quotes_at < every:
            return self.display_quotes
        self._quotes_at = time.monotonic()
        symbols = [s for s in snap.names]

        def work():
            from .data.yahoo import YahooProvider
            yp = getattr(self, "_quote_provider", None) or YahooProvider()
            self._quote_provider = yp
            now = datetime.now(timezone.utc)
            fresh = {}
            for sym in symbols:
                try:
                    yp.recent(sym, "1d", 2, now)
                    q = yp.latest_quote(sym)
                except Exception:
                    continue
                if q is not None:
                    fresh[sym] = (q.last, q.ts)
            self.display_quotes = {**self.display_quotes, **fresh}
        self._quotes_thread = threading.Thread(target=work, name="anzeige-kurse", daemon=True)
        self._quotes_thread.start()
        return self.display_quotes

    def test_notification(self, cfg: AppConfig) -> tuple[bool, str]:
        from .notify import send_test
        return send_test(cfg)

    def shutdown(self, timeout: float = 5.0) -> None:
        self._bt_cancel.set()
        if self.notifier is not None:
            self.notifier.close()
        # Programm wird geschlossen: Läufe gelten als unterbrochen und werden beim nächsten Start fortgesetzt
        self._stop_compare(resumable=True, timeout=timeout)
        if self.engine and self.is_running:
            self.engine.stop(False, resumable=True)
            if self._thread:
                self._thread.join(timeout)

    # ------------------------------------------------------------------ Backtest
    def run_backtest(self, cfg: AppConfig, strategies: list[tuple[str, dict]],
                     on_progress: Callable[[float, str], None],
                     on_done: Callable[[list[BacktestResult], list[str], str | None], None]) -> str | None:
        if self.is_backtesting:
            return "Ein Backtest läuft bereits."
        cfg.mode = Mode.BACKTEST.value
        cfg.broker = "simulator"
        errors = cfg.validate()
        if errors:
            return "Einstellungen ungültig:\n- " + "\n- ".join(errors)
        self._bt_cancel.clear()

        def worker():
            results: list[BacktestResult] = []
            warnings: list[str] = []
            try:
                cal = make_calendar(cfg)
                on_progress(0.0, "Lade Kursdaten …")
                bars, dhash, warnings = load_backtest_bars(cfg, cal)
                if not bars:
                    raise RuntimeError("Keine Kursdaten gefunden. " + " ".join(warnings))
                for i, (name, params) in enumerate(strategies):
                    if self._bt_cancel.is_set():
                        break
                    strat = create_strategy(name, params)
                    engine = TradingEngine(cfg, make_sim_broker(cfg, cal), None, strat, store=self.store,
                                           calendar=cal)
                    label = strat.describe()
                    result = engine.run_backtest(
                        bars, dhash, cancel=self._bt_cancel,
                        progress=lambda p, i=i, label=label: on_progress((i + p) / len(strategies), label))
                    results.append(result)
                on_done(results, warnings, None)
            except Exception as exc:
                log.exception("Backtest fehlgeschlagen")
                on_done(results, warnings, str(exc))

        self._bt_thread = threading.Thread(target=worker, name="traid-backtest", daemon=True)
        self._bt_thread.start()
        return None

    def cancel_backtest(self) -> None:
        self._bt_cancel.set()
