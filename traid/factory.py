"""Baut Broker, Datenquelle, Strategie und Engine aus der Konfiguration."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from .brokers.base import Broker, BrokerError
from .brokers.simulator import SimBroker
from .config import AppConfig, app_home
from .data.base import DataError, DataProvider, data_hash
from .fees import ExecutionModel, FinancingModel, get_fee_profile
from .market_calendar import MarketCalendar, get_calendar
from .models import Bar, Mode
from .money import D
from .credentials import alpaca_keys
from .storage import Store
from .strategies import create_strategy


def make_calendar(cfg: AppConfig) -> MarketCalendar:
    return get_calendar(cfg.market, cfg.extra_holidays)


def make_sim_broker(cfg: AppConfig, calendar: MarketCalendar) -> SimBroker:
    return SimBroker(
        starting_cash=D(str(cfg.starting_cash)), currency=cfg.currency,
        fee_profile=get_fee_profile(cfg.fee_profile),
        execution=ExecutionModel(D(str(cfg.execution.half_spread_bps)), D(str(cfg.execution.slippage_bps))),
        financing=FinancingModel(D(str(cfg.financing.margin_rate_pa)), D(str(cfg.financing.borrow_rate_pa)),
                                 D(str(cfg.financing.maintenance_margin)),
                                 cash_rate_pa=D(str(cfg.financing.cash_rate_pa))),
        max_leverage=D(str(cfg.risk.max_leverage)), allow_short=cfg.trading.allow_short,
        allow_fractional=cfg.trading.allow_fractional, calendar=calendar)


def make_broker(cfg: AppConfig, calendar: MarketCalendar) -> Broker:
    mode = cfg.mode_enum
    if mode in (Mode.BACKTEST, Mode.PAPER):
        return make_sim_broker(cfg, calendar)
    live = mode is Mode.LIVE
    if cfg.broker == "alpaca":
        from .brokers.alpaca import AlpacaBroker
        key, secret = alpaca_keys(live)
        if not key or not secret:
            kind = "LIVE" if live else "PAPER"
            raise BrokerError(f"Alpaca-{kind}-Schlüssel fehlen. In Einstellungen > API-Schlüssel eintragen oder "
                              f"Umgebungsvariablen ALPACA_{kind}_KEY_ID / ALPACA_{kind}_SECRET setzen.")
        return AlpacaBroker(key, secret, live=live)
    if cfg.broker == "ibkr":
        from .brokers.ibkr import IBKRBroker
        c = cfg.ibkr
        return IBKRBroker(c.host, c.port, c.client_id, live=live, exchange=c.exchange,
                          primary_exchange=c.primary_exchange, currency=c.currency, managed=list(cfg.symbols))
    if cfg.broker == "kraken":
        if not live:
            raise BrokerError("Kraken hat kein Demokonto – Kraken nur im Modus 'Echtes Geld'")
        from .brokers.kraken import KrakenBroker
        from .credentials import get_secret
        return KrakenBroker(get_secret("KRAKEN_KEY"), get_secret("KRAKEN_SECRET"), quote=cfg.currency,
                            managed=list(cfg.symbols), allow_short=cfg.trading.allow_short,
                            maker_first=cfg.extras.kraken_maker_first, maker_wait_s=cfg.extras.kraken_maker_wait_s)
    raise BrokerError(f"Broker '{cfg.broker}' passt nicht zu Modus {mode.label}")


def make_data(cfg: AppConfig, calendar: MarketCalendar, source: str | None = None) -> DataProvider:
    source = source or cfg.data_provider
    if source == "synthetic":
        from .data.synthetic import SyntheticProvider
        return SyntheticProvider(calendar, seed=cfg.backtest.seed)
    if source == "yahoo":
        from .data.yahoo import YahooProvider
        return YahooProvider()
    if source == "alpaca":
        from .data.alpaca_data import AlpacaDataProvider
        key, secret = alpaca_keys(cfg.mode_enum is Mode.LIVE)
        if not key:
            key, secret = alpaca_keys(False)
        return AlpacaDataProvider(key or "", secret or "", cfg.alpaca.feed)
    if source == "ibkr":
        from .data.ibkr_data import IBKRDataProvider
        c = cfg.ibkr
        return IBKRDataProvider(c.host, c.port, c.client_id + 50, calendar, c.exchange, c.primary_exchange,
                                c.currency)
    if source == "kraken":
        from .data.kraken_data import KrakenDataProvider
        return KrakenDataProvider(quote=cfg.currency)
    if source == "csv":
        from .data.csv_provider import CSVProvider
        if not cfg.backtest.csv_path:
            raise DataError("Kein CSV-Pfad angegeben")
        return CSVProvider(cfg.backtest.csv_path, calendar)
    raise DataError(f"Unbekannte Datenquelle: {source}")


def open_store(path: str | Path | None = None) -> Store:
    path = Path(path) if path else app_home() / "data" / "traid.db"
    return Store(path)


def load_backtest_bars(cfg: AppConfig, calendar: MarketCalendar, data: DataProvider | None = None,
                       now: datetime | None = None) -> tuple[dict[str, list[Bar]], str, list[str]]:
    """Lädt Kurse für den Backtest. Liefert (bars, data_hash, warnungen)."""
    bt = cfg.backtest
    data = data or make_data(cfg, calendar, bt.source)
    now = now or datetime.now(timezone.utc)
    end = datetime.fromisoformat(bt.end).replace(tzinfo=timezone.utc) if bt.end else now
    if bt.start:
        start = datetime.fromisoformat(bt.start).replace(tzinfo=timezone.utc)
    elif bt.source == "csv":
        start = datetime(1900, 1, 1, tzinfo=timezone.utc)   # ganze Datei
    else:
        start = end - timedelta(days=bt.days)
    warnings: list[str] = []
    bars: dict[str, list[Bar]] = {}
    if bt.source == "csv":
        from .data.csv_provider import CSVProvider
        assert isinstance(data, CSVProvider)
        warnings.extend(data.result.errors[:20])
        symbols = cfg.symbols if all(s in data.result.bars for s in cfg.symbols) else data.symbols()
        if symbols != cfg.symbols:
            warnings.append(f"Symbole aus CSV übernommen: {', '.join(symbols)}")
            cfg.symbols = symbols
    for symbol in cfg.symbols:
        series = [b for b in data.history(symbol, cfg.interval, start, end) if b.final]
        if not series:
            warnings.append(f"{symbol}: keine Kurse im Zeitraum")
            continue
        bars[symbol] = series
    return bars, data_hash(bars), warnings
