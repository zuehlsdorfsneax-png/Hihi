"""Kommandozeile: Backtest, Live-/Paper-Betrieb, CSV-Import, Läufe, Not-Aus.

Beispiele
---------
    python -m traid backtest --strategy trend_sma --symbols SAP.DE --source yahoo --interval 1d --days 730
    python -m traid backtest --source synthetic --strategy breakout --interval 5m --style daytrade --short --leverage 2
    python -m traid run --mode paper --symbols SAP.DE,BMW.DE --interval 5m --strategy rsi
    python -m traid run --config meine.json --mode live --confirm-live ECHTGELD
    python -m traid flatten --config meine.json --mode broker_paper
"""
from __future__ import annotations

import argparse
import os
import json
import signal
import sys
from datetime import datetime, timezone
from pathlib import Path

from . import __version__
from .config import PRESETS, AppConfig, active_account, app_home, effective_config, load_config, save_config
from .engine import LIVE_CONFIRM_WORD, TradingEngine
from .factory import load_backtest_bars, make_broker, make_calendar, make_data, make_sim_broker, open_store
from .logsetup import setup_logging
from .models import Mode
from .money import fmt_money, fmt_pct
from .strategies import available, create_strategy


def _apply_overrides(cfg: AppConfig, args) -> AppConfig:
    if getattr(args, "mode", None):
        cfg.mode = args.mode
    if getattr(args, "broker", None):
        cfg.broker = args.broker
    if getattr(args, "symbols", None):
        cfg.symbols = [s.strip() for s in args.symbols.split(",") if s.strip()]
    if getattr(args, "interval", None):
        cfg.interval = args.interval
    if getattr(args, "market", None):
        cfg.market = args.market
    if getattr(args, "strategy", None):
        cfg.strategy.name = args.strategy
    if getattr(args, "params", None):
        cfg.strategy.params = json.loads(args.params)
    if getattr(args, "cash", None):
        cfg.starting_cash = args.cash
    if getattr(args, "fees", None):
        cfg.fee_profile = args.fees
    if getattr(args, "style", None):
        cfg.trading.style = args.style
    if getattr(args, "short", False):
        cfg.trading.allow_short = True
    if getattr(args, "leverage", None):
        cfg.trading.leverage = args.leverage
        cfg.risk.max_leverage = max(cfg.risk.max_leverage, args.leverage)
        cfg.risk.max_position_pct = max(cfg.risk.max_position_pct, args.leverage)
    if getattr(args, "data", None):
        cfg.data_provider = args.data
    if getattr(args, "source", None):
        cfg.backtest.source = args.source
    if getattr(args, "csv", None):
        cfg.backtest.csv_path = args.csv
        cfg.backtest.source = "csv"
    if getattr(args, "days", None):
        cfg.backtest.days = args.days
    if getattr(args, "start", None):
        cfg.backtest.start = args.start
    if getattr(args, "end", None):
        cfg.backtest.end = args.end
    return cfg


def _print_metrics(title: str, m: dict, currency: str = "EUR") -> None:
    print(f"\n== {title} ==")
    print(f"  Endwert:          {fmt_money(m['end_value'], currency)}  (Start {fmt_money(m['start_value'], currency)})")
    print(f"  Netto:            {fmt_money(m['net_pnl'], currency, signed=True)}  ({fmt_pct(m['total_return'], signed=True)})")
    if "cagr" in m:
        print(f"  Rendite p. a.:    {fmt_pct(m['cagr'], signed=True)}")
    print(f"  Max. Rückgang:    {fmt_pct(m['max_drawdown'])}")
    if "sharpe" in m:
        print(f"  Sharpe:           {m['sharpe']:.2f}")
    print(f"  Ausführungen:     {m['fills']}   Trades: {m['trades']}   Abgelehnt: {m.get('rejected', 0)}")
    if m.get("trades"):
        print(f"  Trefferquote:     {fmt_pct(m.get('win_rate', 0))}")
    print(f"  Gebühren:         {fmt_money(m['fees'], currency)}   Zinsen/Leihe: {fmt_money(m['financing'], currency)}")


def cmd_backtest(args) -> int:
    cfg = _apply_overrides(load_config(args.config) if args.config else AppConfig(), args)
    cfg.mode = Mode.BACKTEST.value
    cfg.broker = "simulator"
    errors = cfg.validate()
    if errors:
        print("Konfigurationsfehler:\n  - " + "\n  - ".join(errors))
        return 2
    cal = make_calendar(cfg)
    bars, dhash, warnings = load_backtest_bars(cfg, cal)
    for w in warnings:
        print("Hinweis:", w)
    if not bars:
        print("Keine Kursdaten – Abbruch.")
        return 1
    store = open_store(args.db) if not args.no_db else None
    names = [cfg.strategy.name] + (["buy_hold"] if args.compare and cfg.strategy.name != "buy_hold" else [])
    for name in names:
        params = cfg.strategy.params if name == cfg.strategy.name else {}
        engine = TradingEngine(cfg, make_sim_broker(cfg, cal), None, create_strategy(name, params),
                               store=store, calendar=cal)
        result = engine.run_backtest(bars, dhash)
        n = sum(len(v) for v in bars.values())
        _print_metrics(f"{result.strategy} | {', '.join(bars)} | {n} Balken {cfg.interval} | Daten {dhash}",
                       result.metrics, cfg.currency)
        if result.run_id and store:
            print(f"  Lauf-ID:          {result.run_id}")
    print("\nHinweis: Vergangene Ergebnisse sind keine Garantie für künftige Gewinne.")
    return 0


def cmd_run(args) -> int:
    cfg = _apply_overrides(load_config(args.config) if args.config else load_config(), args)
    mode = cfg.mode_enum
    if mode is Mode.BACKTEST:
        print("Für Backtests 'traid backtest' verwenden.")
        return 2
    if mode is Mode.PAPER:
        cfg.broker = "simulator"
    errors = cfg.validate()
    if errors:
        print("Konfigurationsfehler:\n  - " + "\n  - ".join(errors))
        return 2
    confirmed = False
    if mode is Mode.LIVE:
        print("!" * 70)
        print("  ECHTGELD-MODUS: Aufträge werden mit echtem Geld beim Broker ausgeführt.")
        print(f"  Broker: {cfg.broker} | Symbole: {', '.join(cfg.symbols)} | Strategie: {cfg.strategy.name}")
        print(f"  Max. Hebel {cfg.risk.max_leverage}x | Max. Order {cfg.risk.max_order_value} | "
              f"Tagesverlust-Stopp {cfg.risk.max_daily_loss_pct * 100:.1f} %")
        print("  Verluste können das eingesetzte Kapital übersteigen (Hebel/Short).")
        print("!" * 70)
        word = args.confirm_live or input(f"Zum Bestätigen '{LIVE_CONFIRM_WORD}' eingeben: ").strip()
        if word != LIVE_CONFIRM_WORD:
            print("Nicht bestätigt – Abbruch.")
            return 3
        if not _pin_ok():
            return 3
        confirmed = True
    cal = make_calendar(cfg)
    broker = make_broker(cfg, cal)
    broker.connect()
    if mode is Mode.BROKER_PAPER and broker.is_paper_account() is False:
        print("Broker meldet ein ECHTGELD-Konto, Modus ist Papier – Abbruch.")
        return 3
    data = make_data(cfg, cal)
    store = open_store(args.db)
    kill_file = app_home() / "STOP"
    engine = TradingEngine(cfg, broker, data, create_strategy(cfg.strategy.name, cfg.strategy.params),
                           store=store, calendar=cal, live_confirmed=confirmed, kill_file=kill_file)
    engine.listener = _with_notifier(cfg, lambda ev: print(f"{ev.ts.astimezone():%H:%M:%S} [{ev.level:5}] {ev.message}"))

    def handle_sigint(*_):
        print("\nStopp angefordert (Positionen bleiben bestehen, Lauf wird beim nächsten Start fortgesetzt). "
              "Not-Aus: Datei", kill_file, "anlegen.")
        engine.stop(flatten=False, resumable=True)
    signal.signal(signal.SIGINT, handle_sigint)
    print(f"TRAID {__version__} – {mode.label}. Beenden mit Strg+C. Not-Aus: Datei '{kill_file}' anlegen.")
    engine.run_live()
    broker.close()
    return 0


def _with_notifier(cfg, printer):
    """Konsolenausgabe plus Handy-Benachrichtigung (falls eingerichtet)."""
    if not cfg.notify.channel:
        return printer
    from .notify import Notifier
    notifier = Notifier(cfg)
    if notifier.error:
        print("Benachrichtigung nicht aktiv:", notifier.error)

    def listener(ev):
        printer(ev)
        notifier.on_event(ev)
    return listener


def _pin_ok() -> bool:
    """Echtgeld per Kommandozeile: PIN abfragen, falls gesetzt (unbeaufsichtigt: Umgebungsvariable TRAID_PIN)."""
    from . import pin as pinlib
    if not pinlib.has_pin():
        return True
    import getpass
    value = os.environ.get("TRAID_PIN") or getpass.getpass("PIN: ")
    try:
        if pinlib.verify(value.strip()):
            return True
        print("Falsche PIN – Abbruch.")
    except pinlib.PinError as exc:
        print(exc)
    return False


def _account_run(store) -> str | None:
    """Der dauerhafte Lauf des aktiven Kontos (wie in der Oberfläche): gespeicherter Kontolauf, sonst der zuletzt
    benutzte Simulationslauf. Ohne Konto: None (dann gilt die alte Fortsetzen-Regel)."""
    from .accounts import get_account
    account_id = active_account()
    if not account_id:
        return None
    account = get_account(account_id)
    if account and account.run_id:
        run = store.get_run(account.run_id)
        if run is not None and run["mode"] == Mode.PAPER.value and run["status"] != "abandoned":
            return account.run_id
    for run in store.list_runs(50):
        if run["mode"] == Mode.PAPER.value and run["status"] != "abandoned" \
                and not store.get_checkpoint(run["id"], "compare"):
            return run["id"]
    return None


def cmd_autopilot(args) -> int:
    """Reiner Auto-Modus ohne Oberfläche (z. B. per Windows-Aufgabenplanung beim Anmelden)."""
    cfg = load_config(args.config) if args.config else load_config()
    cfg.autopilot.enabled = True
    if args.profile is not None:
        cfg.autopilot.profile = args.profile
    if args.preset:
        cfg.autopilot.preset = args.preset
    if args.mode:
        cfg.mode = args.mode
    if args.cash:
        cfg.starting_cash = args.cash
    if cfg.mode_enum is Mode.PAPER:
        cfg.broker = "simulator"
    eff = effective_config(cfg)
    errors = eff.validate()
    if errors:
        print("Konfigurationsfehler:\n  - " + "\n  - ".join(errors))
        return 2
    confirmed = False
    if eff.mode_enum is Mode.LIVE:
        if args.confirm_live != LIVE_CONFIRM_WORD:
            print(f"ECHTGELD-Autopilot nur mit --confirm-live {LIVE_CONFIRM_WORD}.")
            return 3
        if not _pin_ok():
            return 3
        confirmed = True
    cal = make_calendar(eff)
    store = open_store(args.db)
    account_run = _account_run(store) if eff.mode_enum is Mode.PAPER else None
    if account_run is not None:
        # Konto: immer das eigene Depot fortsetzen – Startgeld aus dem Kassenbuch, nicht aus den Einstellungen
        eff.starting_cash = float(store.get_run(account_run)["starting_cash"])
    broker = make_broker(eff, cal)
    broker.connect()
    if eff.mode_enum is Mode.BROKER_PAPER and broker.is_paper_account() is False:
        print("Broker meldet ein ECHTGELD-Konto, Modus ist Papier – Abbruch.")
        return 3
    engine = TradingEngine(eff, broker, make_data(eff, cal), create_strategy(eff.strategy.name, eff.strategy.params),
                           store=store, calendar=cal, live_confirmed=confirmed, kill_file=app_home() / "STOP")
    engine.listener = _with_notifier(cfg, lambda ev: print(f"{ev.ts.astimezone():%d.%m. %H:%M:%S} [{ev.level:5}] "
                                                          f"{ev.message}", flush=True))
    if account_run is not None:
        engine.resume_run(account_run, announce=False)   # unbeaufsichtigt: keine „Fortsetzen drücken“-Warnung
        engine.state = engine.state.RUNNING      # unbeaufsichtigt: nach geprüftem Kassenbuch weiter
        store.set_run_status(account_run, "running")
        print(f"Konto-Depot (Lauf {account_run}) wird fortgesetzt.")
    elif eff.mode_enum is Mode.PAPER and active_account() is None:
        for run in store.list_runs(20):
            if run["mode"] != Mode.PAPER.value or store.get_checkpoint(run["id"], "compare"):
                continue                       # Vergleichsdepots sind kein Hauptlauf
            if run["status"] in ("running", "paused", "interrupted") and eff.matches_hash(run["config_hash"]):
                engine.resume_run(run["id"])
                engine.state = engine.state.RUNNING  # unbeaufsichtigt: nach geprüftem Kassenbuch weiter
                store.set_run_status(run["id"], "running")
                print(f"Simulationslauf {run['id']} wird fortgesetzt.")
                break
            break

    from .config import RISK_PRESETS, matching_preset
    from_preset = matching_preset(cfg.autopilot) if cfg.autopilot.assets else None
    preset = (RISK_PRESETS[from_preset]["name"] if from_preset else
              "eigene Auswahl" if cfg.autopilot.assets else PRESETS.get(cfg.autopilot.preset, {}).get("name", "–"))
    print(f"TRAID-Autopilot – {eff.mode_enum.label} – {preset}. Beenden mit Strg+C (Dienst: systemctl stop).")
    from .server import serve
    code = serve(engine, cfg, args)
    broker.close()
    return code


def cmd_accounts(args) -> int:
    """Konten anzeigen (Kennung für --konto)."""
    from .accounts import list_accounts
    rows = list_accounts()
    if not rows:
        print("Noch keine Konten. Vom PC übernehmen: python -m traid konto-import <datei.zip>")
        return 0
    for a in rows:
        value = fmt_money(a.last_value, a.currency) if a.last_value is not None else "–"
        print(f"{a.id:10} {a.name:28} {a.kind_label:12} {a.risk or '–':38} {value}")
    return 0


def cmd_account_export(args) -> int:
    from .accounts import AccountError, export_account
    account_id = active_account()
    if not account_id:
        print("Bitte das Konto angeben: python -m traid --konto konto-1 konto-export")
        return 2
    target = Path(args.ziel or f"{account_id}.zip")
    try:
        export_account(account_id, target)
    except AccountError as exc:
        print(exc)
        return 2
    print(f"Gespeichert: {target.resolve()}")
    return 0


def cmd_account_import(args) -> int:
    from .accounts import AccountError, import_account
    try:
        account = import_account(Path(args.datei), replace=args.ersetzen)
    except (AccountError, OSError, ValueError) as exc:
        print(f"Import fehlgeschlagen: {exc}")
        return 2
    print(f"Konto „{account.name}“ übernommen. Starten mit:\n  python -m traid --konto {account.id} autopilot --web")
    return 0


def cmd_phone_address(args) -> int:
    from .server import phone_address
    from .webapp import default_port
    import re
    note = app_home() / "handy-adresse.txt"
    found = re.search(r":(\d+)/\?k=([\w-]+)", note.read_text(encoding="utf-8")) if note.exists() else None
    if found:                                       # Port und Code vom laufenden Dienst; Adressen frisch (Tailscale)
        for url in phone_address(int(found.group(1)), found.group(2)):
            print(url)
        return 0
    cfg = load_config()
    if len(cfg.web.token or "") < 8:
        print("Noch kein Zugangscode – einmal mit --web starten: python -m traid --konto … autopilot --web")
        return 2
    for url in phone_address(cfg.web.port or default_port(active_account()), cfg.web.token):
        print(url)
    return 0


def _new_live_account(args) -> int:
    """Echtgeld-Konto mit Kraken direkt auf dem Server anlegen – ohne Schlüssel (die liegen in /etc/traid.env bzw.
    im Schlüsselbund, nie in den Einstellungen). Gestartet wird es erst nach ``echtgeld-pruefen`` und bewusster
    ECHTGELD-Bestätigung (``scripts/echtgeld_einrichten.sh``)."""
    from .accounts import AccountError, create_account, save_meta
    if args.echtgeld != "kraken":
        print("Echtes Geld auf dem Server geht hier nur mit Kraken (--echtgeld kraken).")
        return 2
    budget = float(args.budget or 0)
    max_order = float(args.max_auftrag or 0) or round(budget / 2, 2)
    if not 10 <= budget <= 1_000_000:
        print("Bitte einen Budget-Deckel zwischen 10 € und 1.000.000 € angeben (--budget), z. B. --budget 100.")
        return 2
    if not 0 < max_order <= budget:
        print("Der Höchstbetrag je Auftrag (--max-auftrag) muss größer als 0 und höchstens so groß wie das Budget sein.")
        return 2
    try:
        account = create_account(args.name, "live")
    except AccountError as exc:
        print(exc)
        return 2
    path = account.folder / "settings.json"
    cfg = load_config(path)
    cfg.mode, cfg.broker, cfg.market, cfg.currency, cfg.data_provider = "live", "kraken", "24/7", "EUR", "kraken"
    cfg.autopilot.enabled = True
    cfg.autopilot.assets = ["krypto"]
    cfg.autopilot.allow_short = bool(args.short)
    cfg.autopilot.allow_leverage = False
    cfg.autopilot.protection = 0.0
    cfg.trading.capital_limit = budget
    cfg.risk.max_order_value = max_order
    if args.ntfy:
        from .notify import random_topic
        cfg.notify.channel, cfg.notify.ntfy_topic = "ntfy", random_topic()
    errors = effective_config(cfg).validate()
    if errors:
        import shutil
        shutil.rmtree(account.folder, ignore_errors=True)
        print("Konto nicht angelegt:\n  - " + "\n  - ".join(errors))
        return 2
    save_config(cfg, path)
    account.needs_setup = False
    account.risk = "Krypto-Trend über Kraken (echtes Geld)" + (" mit Short" if args.short else "")
    save_meta(account)
    print(f"Echtgeld-Konto „{account.name}“ ({account.id}) angelegt: Kraken, Bitcoin und Ether, Budget-Deckel "
          f"{fmt_money(budget, 'EUR')}, höchstens {fmt_money(max_order, 'EUR')} je Auftrag"
          + (", auch Short über Kraken-Margin" if args.short else ", ohne Short") + ". Noch NICHT gestartet.")
    if args.ntfy:
        print(f"Handy-Nachrichten und -Befehle: App „ntfy“ → Thema abonnieren: {cfg.notify.ntfy_topic}")
    return 0


def cmd_account_new(args) -> int:
    """Konto direkt auf dem Server anlegen (ohne PC): Name, Risikostufe, Startgeld."""
    from .accounts import AccountError, create_account
    from .config import OFFERED_PRESETS, RISK_PRESETS
    if getattr(args, "echtgeld", None):
        return _new_live_account(args)
    if args.stufe not in OFFERED_PRESETS:
        hint = ""
        if args.stufe in RISK_PRESETS:                       # Version 3.5: gemessen unterlegen, nicht mehr angeboten
            hint = f" „{args.stufe}“ gibt es nicht mehr – Nachfolger: {RISK_PRESETS[args.stufe]['retired']}."
        print("Unbekannte Stufe." + hint + " Möglich: " + ", ".join(OFFERED_PRESETS))
        return 2
    try:
        account = create_account(args.name, "paper", args.geld, preset=args.stufe)
    except AccountError as exc:
        print(exc)
        return 2
    print(f"Konto „{account.name}“ ({account.id}) angelegt: {RISK_PRESETS[args.stufe]['name']}, "
          f"{fmt_money(args.geld, 'EUR')} virtuell. Starten mit:\n  python -m traid --konto {account.id} autopilot --web")
    if args.ntfy:                                   # Handy-Nachrichten gleich mit einrichten (kostenlose ntfy-App)
        from .config import load_config, save_config
        from .notify import random_topic
        path = account.folder / "settings.json"
        cfg = load_config(path)
        cfg.notify.channel, cfg.notify.ntfy_topic = "ntfy", random_topic()
        save_config(cfg, path)
        print(f"Handy-Nachrichten: App „ntfy“ installieren und das Thema abonnieren: {cfg.notify.ntfy_topic}")
    return 0


def cmd_live_check(args) -> int:
    """Echtgeld-Konto prüfen, OHNE etwas zu kaufen: Verbindung, Kontostand, Auszahlrecht des Schlüssels (darf es nicht
    haben), Mindestmengen gegen den Budget-Deckel, Testauftrag nur zur Prüfung. Optional Probehandel (wenige Cent).
    Rückgabe 0 = in Ordnung, 5 = Schlüssel darf Geld abheben (gefährlich), sonst Fehler."""
    from .controller import Controller
    cfg = load_config()
    if cfg.mode != "live" or cfg.broker != "kraken":
        print("Diese Prüfung ist für Echtgeld-Konten mit Kraken (python -m traid --konto … echtgeld-pruefen).")
        return 2
    checker = Controller.__new__(Controller)          # nur die Prüf-Funktionen, kein Depot, keine Oberfläche
    r = checker.test_connection(cfg)
    if not r.get("ok"):
        print(f"Verbindung zu Kraken fehlgeschlagen: {r.get('error')}\nTipp: {r.get('hint')}")
        return 1
    ccy = r.get("currency") or "EUR"
    print(f"Kraken verbunden: Kontowert {fmt_money(r['equity'], ccy)}, davon frei {fmt_money(r['cash'], ccy)}, "
          f"{r.get('positions', 0)} Bestände.")
    if r.get("can_withdraw") is True:
        print("GEFAHR: Dieser Schlüssel darf Geld abheben (Recht „Withdraw Funds“). TRAID startet damit nicht.\n"
              "Bei Kraken: Einstellungen → API → Schlüssel bearbeiten → „Withdraw Funds“ abwählen, oder einen neuen "
              "Schlüssel ohne dieses Recht anlegen.")
        return 5
    print("Gut: Der Schlüssel darf kein Geld abheben." if r.get("can_withdraw") is False else
          "Hinweis: Ob der Schlüssel Geld abheben darf, ließ sich nicht prüfen – bei Kraken nachsehen, dass "
          "„Withdraw Funds“ NICHT angehakt ist.")
    budget = cfg.trading.capital_limit
    print(f"Budget-Deckel: {fmt_money(budget, ccy)} · höchstens {fmt_money(cfg.risk.max_order_value, ccy)} je Auftrag.")
    if r.get("cash") is not None and float(r["cash"]) < float(budget):
        print(f"Hinweis: Frei verfügbar sind nur {fmt_money(r['cash'], ccy)} – TRAID nutzt höchstens das.")
    for symbol in r.get("too_small") or []:
        print(f"Achtung: Für {symbol} ist der Budget-Anteil kleiner als Krakens Mindestauftrag "
              f"({fmt_money(r['minimums'][symbol], ccy)}) – Budget erhöhen, sonst kauft TRAID diesen Wert nicht.")
    ok, msg = checker.test_order(cfg)
    print(msg)
    if not ok:
        return 1
    if getattr(args, "probehandel", False):
        ok, msg = checker.trial_trade(cfg)
        print(msg)
        if not ok:
            return 1
    print("Prüfung in Ordnung – es wurde nichts gekauft oder verkauft." if not getattr(args, "probehandel", False)
          else "Prüfung in Ordnung.")
    return 0


def cmd_tick(args) -> int:
    """Tagesbetrieb (siehe traid/tick.py): ein Durchgang, dann beenden."""
    from .tick import run_tick
    return run_tick(args)


def cmd_flatten(args) -> int:
    cfg = _apply_overrides(load_config(args.config) if args.config else load_config(), args)
    mode = cfg.mode_enum
    if mode in (Mode.BACKTEST, Mode.PAPER):
        print("Glattstellen betrifft nur Broker-Konten (broker_paper/live).")
        return 2
    if mode is Mode.LIVE and args.confirm_live != LIVE_CONFIRM_WORD:
        print(f"Echtgeld-Konto: mit --confirm-live {LIVE_CONFIRM_WORD} bestätigen.")
        return 3
    broker = make_broker(cfg, make_calendar(cfg))
    broker.connect()
    broker.cancel_all()
    broker.close_all_positions()
    print("Alle offenen Aufträge storniert und Schließaufträge für alle Positionen gesendet.")
    broker.close()
    return 0


def cmd_import(args) -> int:
    from .data.csv_provider import load_csv
    cfg = load_config(args.config) if args.config else AppConfig()
    if args.market:
        cfg.market = args.market
    res = load_csv(args.path, args.symbol, make_calendar(cfg), args.currency)
    store = open_store(args.db)
    total = 0
    for symbol, bars in res.bars.items():
        total += store.save_bars(bars, args.interval, f"csv:{Path(args.path).name}")
    print(f"{res.count} gültige Balken gelesen, {total} neu gespeichert, {res.duplicates} Duplikate, "
          f"{len(res.errors)} Zeilen in Quarantäne.")
    for err in res.errors[:20]:
        print("  Quarantäne:", err)
    return 0 if res.count else 1


def cmd_runs(args) -> int:
    store = open_store(args.db)
    for r in store.list_runs(args.limit):
        res = r["result"]
        end = res.get("end_value")
        print(f"{r['id']}  {r['created_at'][:19]}  {r['mode']:12} {r['status']:9} {r['strategy'][:40]:40} "
              f"Start {r['starting_cash']:>10} -> {end if end is not None else '–'}")
    return 0


def cmd_init(args) -> int:
    path = save_config(AppConfig(), args.path)
    print("Beispielkonfiguration geschrieben:", path)
    return 0


def cmd_strategies(args) -> int:
    for key, cls in available().items():
        params = ", ".join(f"{p.name}={p.default}" + (" (nur Forschung)" if p.research else "")
                           for p in cls.params_spec)
        print(f"{key:15} {cls.title}\n{'':15} {cls.description}\n{'':15} Parameter: {params or '–'}\n")
    return 0


def cmd_selftest(args) -> int:
    """Prüft das installierte Programm (auch die EXE): Bibliotheken, Oberfläche, Rechenkern, Datenbank."""
    import json
    import tempfile
    import time
    import traceback
    from datetime import timedelta
    results: dict = {"version": __version__, "frozen": bool(getattr(sys, "frozen", False)), "checks": {}}

    def check(name, fn):
        t0 = time.time()
        try:
            detail = fn()
            results["checks"][name] = {"ok": True, "detail": detail, "s": round(time.time() - t0, 2)}
        except Exception as exc:
            results["checks"][name] = {"ok": False, "detail": f"{exc}", "trace": traceback.format_exc()[-1500:]}

    def libs():
        import matplotlib
        import numpy
        import sklearn
        import ib_async  # noqa: F401
        import keyring  # noqa: F401
        from zoneinfo import ZoneInfo
        ZoneInfo("Europe/Berlin")
        ZoneInfo("America/New_York")
        return f"numpy {numpy.__version__}, matplotlib {matplotlib.__version__}, sklearn {sklearn.__version__}"

    def gui():
        if not sys.platform.startswith("win") and not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
            return "übersprungen – kein Bildschirm (Serverbetrieb, docs/SERVER.md)"
        import tkinter as tk
        from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg  # noqa: F401
        root = tk.Tk()
        root.withdraw()
        version = root.tk.call("info", "patchlevel")
        root.destroy()
        return f"Tk {version}"

    def backtest():
        from .data.synthetic import SyntheticProvider
        cfg = AppConfig(mode="backtest", symbols=["A", "B", "C"], interval="1d", starting_cash=10.0,
                        fee_profile="zero")
        cfg.autopilot.enabled = False
        cal = make_calendar(cfg)
        data = SyntheticProvider(cal, seed=1)
        end = datetime(2026, 6, 1, tzinfo=timezone.utc)
        bars = {s: [b for b in data.history(s, "1d", end - timedelta(days=900), end) if b.final] for s in cfg.symbols}
        eng = TradingEngine(cfg, make_sim_broker(cfg, cal), None, create_strategy("autopilot", {"window": 120,
                            "min_history": 60}), calendar=cal)
        r = eng.run_backtest(bars)
        if not r.fills:
            raise RuntimeError("keine Ausführungen")
        return f"{len(r.fills)} Ausführungen, Endwert {r.metrics['end_value']}"

    def live_loop():
        from .data.synthetic import SyntheticProvider
        from .storage import Store
        cfg = AppConfig(mode="paper", data_provider="synthetic", market="24/7", symbols=["A"], interval="1m",
                        starting_cash=0.10, fee_profile="zero")
        cfg.autopilot.enabled = False
        cfg.strategy.name = "buy_hold"
        cal = make_calendar(cfg)
        clock = {"t": datetime(2026, 3, 2, tzinfo=timezone.utc)}
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "selftest.db")
            eng = TradingEngine(cfg, make_sim_broker(cfg, cal), SyntheticProvider(cal), create_strategy("buy_hold"),
                                store=store, calendar=cal, clock=lambda: clock["t"])
            eng.start_run()
            eng.warmup()
            for _ in range(5):
                clock["t"] += timedelta(minutes=1)
                eng.live_tick()
            snap = eng.broker.account()
            ok = store.integrity_ok() and store.ledger_balance(eng.run_id) == eng.broker.acct.cash
            store.close()
        if not snap.positions or not ok:
            raise RuntimeError("Live-Simulation ohne Position oder Kassenbuch abweichend")
        return f"0,10 € Testbetrag investiert: {snap.positions['A'].qty} Stück"

    def extras():
        from datetime import date
        from decimal import Decimal
        from . import pin as pinlib
        from .report_period import write_period_report
        from .storage import Store
        from .tax import TaxCalculator
        t0 = datetime(2026, 1, 5, 12, tzinfo=timezone.utc)
        fills = [{"ts": t0.isoformat(), "symbol": "SAP.DE", "side": "buy", "qty": "10", "price": "100", "fee": "1"},
                 {"ts": (t0 + timedelta(days=90)).isoformat(), "symbol": "SAP.DE", "side": "sell", "qty": "10",
                  "price": "150", "fee": "1"}]
        tax = TaxCalculator(allowance=0).compute(fills, []).year(2026)
        if tax.steuer != Decimal("131.35"):
            raise RuntimeError(f"Steuer-Rechner: {tax.steuer}")
        with tempfile.TemporaryDirectory() as tmp:
            pinlib.set_pin("4826", home=Path(tmp))
            if not pinlib.verify("4826", Path(tmp)) or pinlib.verify("1111", Path(tmp)):
                raise RuntimeError("PIN-Prüfung")
            store = Store()
            run = store.create_run(mode="paper", broker="simulator", data_provider="-", strategy="test", config={},
                                   config_hash="x", starting_cash=Decimal(100), currency="EUR", ts=t0)
            for i in range(10):
                store.add_equity(run, t0 + timedelta(days=i), Decimal(100 + i), Decimal(100), 0, 0, 0)
            old = os.environ.get("TRAID_HOME")
            os.environ["TRAID_HOME"] = tmp
            try:
                path, _ = write_period_report(store, run, AppConfig(), "monat", date(2026, 1, 10))
            finally:
                if old is None:
                    os.environ.pop("TRAID_HOME", None)
                else:
                    os.environ["TRAID_HOME"] = old
            if "<svg" not in path.read_text(encoding="utf-8"):
                raise RuntimeError("Monatsbericht ohne Grafik")
        from .strategies import create_strategy as cs
        cs("gbm_trend")
        detail = "Steuer, PIN, Monatsbericht, KI-Modell ok"
        if sys.platform.startswith("win"):
            import pystray  # noqa: F401
            detail += ", Infobereich ok"
        return detail

    def web_ui():
        """Neue Oberfläche (Version 4.0): Dateien vorhanden, Server antwortet, Zugangscode wird verlangt."""
        import urllib.error
        import urllib.request
        from .webui.bridge import Bridge
        from .webui.server import UiServer
        from .webui.window import webview_available
        server = UiServer(Bridge())
        for need in ("/index.html", "/app.js", "/app.css", "/vendor/lightweight-charts.standalone.production.js"):
            if need not in server.files:
                raise RuntimeError(f"Datei fehlt: {need}")
        server.start()
        try:
            base = f"http://127.0.0.1:{server.port}"
            page = urllib.request.urlopen(base + "/", timeout=5).read().decode("utf-8")
            if "app.js" not in page:
                raise RuntimeError("Startseite unvollständig")
            try:
                urllib.request.urlopen(base + "/api/session", timeout=5)
                raise RuntimeError("Schnittstelle ohne Zugangscode erreichbar")
            except urllib.error.HTTPError as exc:
                if exc.code != 403:
                    raise
            req = urllib.request.Request(base + "/api/session", headers={"X-Traid-Token": server.token})
            session = json.loads(urllib.request.urlopen(req, timeout=5).read())
            if session.get("stage") != "login":
                raise RuntimeError(f"Sitzung unerwartet: {session}")
        finally:
            server.stop()
        detail = "Server und Seiten ok"
        if sys.platform.startswith("win"):
            if not webview_available():
                raise RuntimeError("pywebview fehlt – das Programmfenster der neuen Oberfläche kann nicht öffnen")
            import importlib
            importlib.import_module("webview")
            detail += ", Fenster-Bibliothek (pywebview) ok"
        return detail

    check("Bibliotheken", libs)
    check("Oberfläche", gui)
    check("Neue Oberfläche", web_ui)
    check("Zusatzfunktionen", extras)
    check("Backtest mit Autopilot", backtest)
    check("Live-Simulation mit Kleinstbetrag", live_loop)
    results["ok"] = all(c["ok"] for c in results["checks"].values())
    text = json.dumps(results, indent=2, ensure_ascii=False)
    out = Path(args.out) if args.out else app_home() / "selftest.json"
    out.write_text(text, encoding="utf-8")
    print(text)
    return 0 if results["ok"] else 1


def cmd_gui(args) -> int:
    from .ui.app import main as gui_main
    gui_main(getattr(args, "konto", None), classic=True if getattr(args, "klassisch", False) else None)
    return 0


def cmd_window(args) -> int:
    """Fensterprozess der neuen Oberfläche (wird von TRAID selbst gestartet)."""
    from .webui.window import run_child
    return run_child(args.url)


def _say(text: str) -> None:
    """Ausgabe, die auch in der Fenster-EXE ohne Konsole nicht abstürzt."""
    try:
        print(text, flush=True)
    except Exception:
        pass


def cmd_window_test(args) -> int:
    """Prüft, ob das Programmfenster der neuen Oberfläche aufgeht (für den Windows-Build). 0 = eigenes Fenster
    (WebView2), 2 = nur Edge-App-Fenster, 3 = gar nicht."""
    from .webui.bridge import Bridge
    from .webui.server import UiServer
    from .webui.window import open_window
    bridge = Bridge()
    server = UiServer(bridge)
    server.start()
    try:
        win = open_window(server.url(), bridge, prefer=getattr(args, "art", None))
        if win is None:
            _say("Fenster: keines ging auf")
            return 3
        _say(f"Fenster: {win.kind} geöffnet, Seite hat sich gemeldet")
        win.close()
        return 0 if win.kind == "webview" else 2
    finally:
        server.stop()


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="traid", description="TRAID – automatischer Handel")
    p.add_argument("--version", action="version", version=f"TRAID {__version__}")
    p.add_argument("--db", default=None, help="Pfad zur Datenbank (Standard: Datenordner)")
    p.add_argument("--konto", default=None, help="Konto-Kennung (z. B. konto-2) – Oberfläche öffnet es direkt, "
                                                 "Befehle arbeiten mit seinen Einstellungen und seinem Kassenbuch")
    p.add_argument("--klassisch", action="store_true", help="klassische Oberfläche statt der neuen (Version 4.0)")
    sub = p.add_subparsers(dest="cmd")
    fe = sub.add_parser("fenster", help=argparse.SUPPRESS)
    fe.add_argument("--url", required=True)
    fe.set_defaults(func=cmd_window)
    ft = sub.add_parser("fenstertest", help="prüfen, ob das Fenster der neuen Oberfläche aufgeht")
    ft.add_argument("--art", choices=["webview", "app"], default=None)
    ft.set_defaults(func=cmd_window_test)

    def common(sp):
        sp.add_argument("--config")
        sp.add_argument("--symbols", help="z. B. SAP.DE,BMW.DE oder AAPL,MSFT")
        sp.add_argument("--interval", choices=["1m", "2m", "5m", "15m", "30m", "1h", "1d"])
        sp.add_argument("--market", choices=["XETRA", "NYSE", "24/7"])
        sp.add_argument("--strategy", choices=sorted(available()))
        sp.add_argument("--params", help='JSON, z. B. \'{"fast": 10, "slow": 30}\'')
        sp.add_argument("--cash", type=float)
        sp.add_argument("--fees")
        sp.add_argument("--style", choices=["daytrade", "swing", "hold"])
        sp.add_argument("--short", action="store_true", help="Leerverkäufe erlauben")
        sp.add_argument("--leverage", type=float, help="Hebel (z. B. 2)")

    bt = sub.add_parser("backtest", help="historischer Test")
    common(bt)
    bt.add_argument("--source", choices=["synthetic", "csv", "yahoo", "alpaca"])
    bt.add_argument("--csv")
    bt.add_argument("--days", type=int)
    bt.add_argument("--start")
    bt.add_argument("--end")
    bt.add_argument("--compare", action="store_true", help="zusätzlich Kaufen & Halten")
    bt.add_argument("--no-db", action="store_true")
    bt.set_defaults(func=cmd_backtest)

    run = sub.add_parser("run", help="Live-Simulation, Broker-Papier oder Echtgeld")
    common(run)
    run.add_argument("--mode", choices=["paper", "broker_paper", "live"])
    run.add_argument("--broker", choices=["simulator", "alpaca", "ibkr"])
    run.add_argument("--data", choices=["yahoo", "alpaca", "synthetic"])
    run.add_argument("--confirm-live", help=f"'{LIVE_CONFIRM_WORD}' zum Bestätigen von Echtgeld")
    run.set_defaults(func=cmd_run)

    ap = sub.add_parser("autopilot", help="reiner Auto-Modus ohne Oberfläche")
    ap.add_argument("--config")
    ap.add_argument("--profile", type=int, choices=[0, 1, 2], help="0 vorsichtig, 1 ausgewogen, 2 offensiv")
    ap.add_argument("--preset", choices=sorted(PRESETS))
    ap.add_argument("--mode", choices=["paper", "broker_paper", "live"])
    ap.add_argument("--cash", type=float)
    ap.add_argument("--confirm-live")
    ap.add_argument("--web", action="store_true", help="Handy-Seite einschalten (auch wenn in den Einstellungen aus)")
    ap.add_argument("--web-port", type=int, help="Port der Handy-Seite (Standard 8765, zweites Konto 8766 …)")
    ap.add_argument("--web-host", default="0.0.0.0", help="nur 127.0.0.1 = nur auf dem Server selbst erreichbar")
    ap.set_defaults(func=cmd_autopilot)

    ko = sub.add_parser("konten", help="Konten anzeigen (Kennung für --konto)")
    ko.set_defaults(func=cmd_accounts)
    ke = sub.add_parser("konto-export", help="Konto als ZIP für den Umzug (mit --konto)")
    ke.add_argument("--ziel", help="Datei, Standard: <Kennung>.zip")
    ke.set_defaults(func=cmd_account_export)
    ki = sub.add_parser("konto-import", help="Konto aus einer Export-Datei übernehmen")
    ki.add_argument("datei")
    ki.add_argument("--ersetzen", action="store_true", help="vorhandenes Konto mit derselben Kennung überschreiben")
    ki.set_defaults(func=cmd_account_import)
    kn = sub.add_parser("konto-neu", help="Simulations-Konto direkt hier anlegen (z. B. auf dem Server)")
    kn.add_argument("name")
    kn.add_argument("--stufe", default="clever", help="Risikostufe: sicher, ruhig, clever, mutig oder maximal")
    kn.add_argument("--geld", type=float, default=10000.0, help="Startgeld (virtuell)")
    kn.add_argument("--ntfy", action="store_true", help="Handy-Nachrichten über ntfy gleich einrichten")
    kn.add_argument("--echtgeld", choices=["kraken"], help="Echtgeld-Konto (nur Kraken) statt Simulation")
    kn.add_argument("--budget", type=float, help="Echtgeld: Budget-Deckel in Euro (so viel darf TRAID höchstens nutzen)")
    kn.add_argument("--max-auftrag", type=float, help="Echtgeld: Höchstbetrag je Auftrag in Euro (Standard: halbes Budget)")
    kn.add_argument("--short", action="store_true", help="Echtgeld: auch auf fallende Kurse (Kraken-Margin)")
    kn.set_defaults(func=cmd_account_new)
    ep = sub.add_parser("echtgeld-pruefen", help="Echtgeld-Konto prüfen (Verbindung, Auszahlrecht, Testauftrag) – "
                                                 "kauft nichts")
    ep.add_argument("--probehandel", action="store_true", help="zusätzlich Mindestmenge kaufen und gleich verkaufen")
    ep.set_defaults(func=cmd_live_check)
    ha = sub.add_parser("handy-adresse", help="Adresse der Handy-Seite anzeigen (mit --konto)")
    ha.set_defaults(func=cmd_phone_address)
    tk = sub.add_parser("tick", help="Tagesbetrieb: einmal handeln, Stand schreiben, beenden (z. B. GitHub Actions)")
    tk.add_argument("--aktion", help="pause, weiter, stumm, laut oder jetzt (Standard: Umgebungsvariable "
                                     "TRAID_AKTION, sonst nur ein Lauf)")
    tk.add_argument("--status", help="Stand als Markdown in diese Datei schreiben (z. B. README.md)")
    tk.add_argument("--antwort", help="kurze Antwort auf den Befehl in diese Datei schreiben (für den Handy-Kommentar)")
    tk.add_argument("--github", action="store_true", help="Bedien-Hilfe für GitHub in die Statusseite aufnehmen")
    tk.set_defaults(func=cmd_tick)

    fl = sub.add_parser("flatten", help="Not-Aus beim Broker: alles stornieren und schließen")
    fl.add_argument("--config")
    fl.add_argument("--mode", choices=["broker_paper", "live"])
    fl.add_argument("--broker", choices=["alpaca", "ibkr"])
    fl.add_argument("--confirm-live")
    fl.set_defaults(func=cmd_flatten)

    im = sub.add_parser("import-csv", help="Kursdatei prüfen und speichern")
    im.add_argument("path")
    im.add_argument("--symbol")
    im.add_argument("--interval", default="1d")
    im.add_argument("--currency")
    im.add_argument("--market", choices=["XETRA", "NYSE", "24/7"])
    im.add_argument("--config")
    im.set_defaults(func=cmd_import)

    rs = sub.add_parser("runs", help="gespeicherte Läufe anzeigen")
    rs.add_argument("--limit", type=int, default=20)
    rs.set_defaults(func=cmd_runs)

    ini = sub.add_parser("init-config", help="Beispielkonfiguration schreiben")
    ini.add_argument("path", nargs="?")
    ini.set_defaults(func=cmd_init)

    st = sub.add_parser("strategies", help="verfügbare Strategien")
    st.set_defaults(func=cmd_strategies)

    stt = sub.add_parser("selftest", help="Programm prüfen (Bibliotheken, Oberfläche, Rechenkern)")
    stt.add_argument("--out", help="Ergebnis als JSON-Datei")
    stt.set_defaults(func=cmd_selftest)

    gui = sub.add_parser("gui", help="Windows-Oberfläche starten")
    gui.set_defaults(func=cmd_gui)
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.konto:
        from .accounts import get_account
        from .config import set_active_account
        if get_account(args.konto) is None:
            print(f"Fehler: Konto {args.konto} nicht gefunden (TRAID öffnen und Kontenauswahl prüfen).",
                  file=sys.stderr)
            return 2
        set_active_account(args.konto)
    elif getattr(args, "cmd", None) in ("run", "autopilot", "flatten", "tick"):
        from .accounts import list_accounts
        accounts = list_accounts()
        if accounts:                       # mit Konten: nie versehentlich mit Standard-Einstellungen handeln
            names = ", ".join(f"{a.id} „{a.name}“ ({a.kind_label})" for a in accounts)
            print(f"Fehler: Bitte das Konto angeben, z. B. traid --konto {accounts[0].id} {args.cmd} …\n"
                  f"Konten: {names}", file=sys.stderr)
            return 2
    setup_logging()
    if not getattr(args, "cmd", None):
        return cmd_gui(args)
    try:
        return args.func(args)
    except KeyboardInterrupt:
        return 130
    except Exception as exc:
        print(f"Fehler: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
