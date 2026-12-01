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
        self._daily_backup()

    # ------------------------------------------------------------------ Hilfen
    def _push(self, level: str, category: str, message: str) -> None:
        self.events.put(Event(datetime.now(timezone.utc), level, category, message))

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
        self.cfg = cfg
        self._push("info", "system", f"Einstellungen gespeichert (Version {cfg.config_hash()})")
        return []

    # ------------------------------------------------------------------ Live-/Paper-Lauf
    def resumable_run(self) -> dict | None:
        """Letzter nicht beendeter Simulationslauf (z. B. nach Absturz), passend zur aktuellen Konfiguration."""
        if self.cfg.mode_enum is not Mode.PAPER:
            return None
        wanted = effective_config(self.cfg).config_hash()
        for run in self.store.list_runs(10):
            if run["mode"] != Mode.PAPER.value:
                continue
            if run["status"] in ("running", "paused") and run["config_hash"] == wanted:
                return run
            return None
        return None

    def start(self, live_confirmed: bool = False, resume_run_id: str | None = None) -> str | None:
        """Startet einen Lauf im Hintergrund. Rückgabe: Fehlermeldung oder None."""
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
                strategy = create_strategy(cfg.strategy.name, cfg.strategy.params)
                engine = TradingEngine(cfg, broker, data, strategy, store=self.store, calendar=cal,
                                       live_confirmed=live_confirmed, listener=self.events.put,
                                       kill_file=app_home() / "STOP")
                if resume_run_id:
                    engine.resume_run(resume_run_id)
                self.engine = engine
                self._starting = False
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

    def kill(self):
        if self.engine:
            self.engine.kill()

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
            return {"ok": True, "broker": eff.broker, "paper": paper, "live_money": broker.is_live_money,
                    "account": masked, "currency": snap.currency, "equity": snap.equity, "cash": snap.cash,
                    "buying_power": snap.buying_power, "positions": len(snap.positions)}
        except Exception as exc:
            return {"ok": False, "broker": eff.broker, "error": str(exc), "hint": connection_hint(str(exc), eff)}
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

    def diagnostics(self) -> str:
        from .diagnostics import create_bundle
        return str(create_bundle(self.store, self.cfg))

    def cash_transfer(self, amount) -> tuple[bool, str]:
        if not self.engine or not self.is_running:
            return False, "Kein laufender Testlauf – zuerst starten."
        return self.engine.cash_transfer(amount, wait=True)

    def snapshot(self) -> EngineSnapshot | None:
        return self.engine.snapshot() if self.engine else None

    def shutdown(self, timeout: float = 5.0) -> None:
        self._bt_cancel.set()
        if self.engine and self.is_running:
            self.engine.stop(False)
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
