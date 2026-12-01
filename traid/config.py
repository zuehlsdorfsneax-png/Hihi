"""Einstellungen (JSON) mit Validierung.

API-Schlüssel werden NIE in dieser Datei gespeichert – siehe ``secrets.py``.
Jede gespeicherte Änderung erzeugt einen neuen Konfigurations-Hash, der
beim Lauf mitprotokolliert wird.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from dataclasses import asdict, dataclass, field, fields, is_dataclass
from pathlib import Path

from .models import Mode

HARD_MAX_LEVERAGE = 10.0

STYLES = {
    "daytrade": "Daytrading – Positionen vor Handelsschluss schließen",
    "swing": "Swing – Positionen über Nacht/Tage halten",
    "hold": "Halten – langfristig, wenige Umschichtungen",
}

INTERVALS = ["1m", "2m", "5m", "15m", "30m", "1h", "1d"]


@dataclass
class StrategyConfig:
    name: str = "trend_sma"
    params: dict = field(default_factory=dict)


@dataclass
class TradingConfig:
    style: str = "swing"
    leverage: float = 1.0                # gewünschter Hebel (<= risk.max_leverage)
    allow_short: bool = False
    allow_fractional: bool = True
    intraday_flatten_minutes: int = 10   # Daytrading: so viele Minuten vor Schluss glattstellen
    no_new_entries_minutes: int = 30     # Daytrading: keine neuen Positionen kurz vor Schluss
    poll_seconds: int = 30
    rebalance_threshold: float = 0.10    # erst ab 10 % Abweichung vom Ziel umschichten
    min_order_value: float = 1.0
    sell_fee_reserve: bool = True        # Verkaufsgebühr beim Kauf reservieren (Fahrplan)
    use_stop_loss: bool = False
    stop_loss_pct: float = 0.05
    take_profit_pct: float = 0.0         # 0 = aus


@dataclass
class ExecutionConfig:
    half_spread_bps: float = 3.0
    slippage_bps: float = 2.0


@dataclass
class FinancingConfig:
    margin_rate_pa: float = 0.07
    borrow_rate_pa: float = 0.03
    maintenance_margin: float = 0.25


@dataclass
class RiskConfig:
    max_leverage: float = 1.0
    max_position_pct: float = 1.0        # je Wert, in Vielfachen des Depotwerts
    max_order_value: float = 0.0         # 0 = keine Grenze
    max_daily_loss_pct: float = 0.05
    max_drawdown_pct: float = 0.25
    max_orders_per_day: int = 50
    max_data_age_seconds: int = 1800    # Yahoo liefert Xetra ~15 Min. verzögert
    trading_hours_only: bool = True
    pdt_protection: bool = False         # US Pattern-Day-Trader-Regel (< 25.000 USD)


@dataclass
class BacktestConfig:
    source: str = "synthetic"            # synthetic | csv | yahoo | alpaca
    csv_path: str = ""
    start: str = ""
    end: str = ""
    days: int = 365
    seed: int = 173
    liquidate_at_end: bool = True


@dataclass
class AlpacaConfig:
    feed: str = "iex"                    # iex (kostenlos) | sip (Abo)


@dataclass
class IBKRConfig:
    host: str = "127.0.0.1"
    port: int = 7497                     # TWS Paper 7497, TWS Live 7496, Gateway Paper 4002, Live 4001
    client_id: int = 17
    exchange: str = "SMART"
    primary_exchange: str = "IBIS"       # IBIS = Xetra
    currency: str = "EUR"


@dataclass
class AutopilotConfig:
    enabled: bool = True                 # reiner Auto-Modus: TRAID wählt Werte, Strategie und Größe selbst
    profile: int = 1                     # 0 vorsichtig, 1 ausgewogen, 2 offensiv
    preset: str = "welt"                 # Anlagekorb, siehe PRESETS
    auto_start: bool = False             # beim Programmstart automatisch losgehen (inkl. Fortsetzen)
    notify: bool = True                  # Hinweisfenster bei Käufen/Verkäufen und Warnungen


#: Anlagekörbe für den Autopiloten (Yahoo-Symbole). Daten-Zeitraum der Forschung: siehe README.
PRESETS: dict[str, dict] = {
    "welt": {
        "name": "Welt-Portfolio (empfohlen)",
        "text": "Aktien weltweit + Schwellenländer + Euro-Staatsanleihen + Gold, alles als ETF auf Xetra.",
        "symbols": ["EUNL.DE", "IS3N.DE", "EUNH.DE", "4GLD.DE"], "market": "XETRA", "currency": "EUR",
    },
    "klassisch": {
        "name": "Klassisch: Aktien, Anleihen, Gold",
        "text": "MSCI World + Euro-Staatsanleihen + Gold (Xetra).",
        "symbols": ["EUNL.DE", "EUNH.DE", "4GLD.DE"], "market": "XETRA", "currency": "EUR",
    },
    "aktien": {
        "name": "Nur Aktien-ETFs (mehr Schwankung)",
        "text": "MSCI World + S&P 500 + DAX + Schwellenländer (Xetra).",
        "symbols": ["EUNL.DE", "SXR8.DE", "EXS1.DE", "IS3N.DE"], "market": "XETRA", "currency": "EUR",
    },
    "usa": {
        "name": "US-ETFs (für Alpaca/IBKR USA)",
        "text": "S&P 500, Nasdaq-100, lange US-Anleihen, Gold (US-Börse, USD).",
        "symbols": ["SPY", "QQQ", "TLT", "GLD"], "market": "NYSE", "currency": "USD",
    },
    "eigene": {
        "name": "Eigene Auswahl",
        "text": "Die Symbole aus den Einstellungen (mindestens 3 Werte für eine gute Streuung).",
        "symbols": [], "market": None, "currency": None,
    },
}

PROFILE_TEXT = {
    0: ("Vorsichtig", "Schützt vor großen Einbrüchen, verzichtet dafür auf etwas Rendite. Wählt bei unruhigen "
                      "Märkten eher kleinere Positionen."),
    1: ("Ausgewogen", "Empfohlen. Wechselt zwischen Halten, Trendschutz und Rotation – nur wenn sich die "
                      "Alternative über Jahre klar besser bewährt hat."),
    2: ("Offensiv", "Mehr Strategien zur Auswahl (auch kurzfristigere). Kann mehr verdienen, aber auch mehr "
                    "verlieren und öfter handeln."),
}


@dataclass
class AppConfig:
    mode: str = Mode.PAPER.value
    broker: str = "simulator"            # simulator | alpaca | ibkr
    data_provider: str = "yahoo"         # yahoo | alpaca | synthetic | csv
    market: str = "XETRA"                # XETRA | NYSE | 24/7
    currency: str = "EUR"
    symbols: list = field(default_factory=lambda: ["SAP.DE"])
    interval: str = "5m"
    starting_cash: float = 10000.0
    fee_profile: str = "trade_republic"
    theme: str = "light"
    extra_holidays: list = field(default_factory=list)
    strategy: StrategyConfig = field(default_factory=StrategyConfig)
    trading: TradingConfig = field(default_factory=TradingConfig)
    execution: ExecutionConfig = field(default_factory=ExecutionConfig)
    financing: FinancingConfig = field(default_factory=FinancingConfig)
    risk: RiskConfig = field(default_factory=RiskConfig)
    backtest: BacktestConfig = field(default_factory=BacktestConfig)
    alpaca: AlpacaConfig = field(default_factory=AlpacaConfig)
    ibkr: IBKRConfig = field(default_factory=IBKRConfig)
    autopilot: AutopilotConfig = field(default_factory=AutopilotConfig)
    ui_expert: bool = False              # Oberfläche: False = einfach, True = alle Expertenansichten

    # ----------------------------------------------------------- Hilfsfunktionen
    @property
    def mode_enum(self) -> Mode:
        return Mode(self.mode)

    def to_dict(self) -> dict:
        return asdict(self)

    def config_hash(self) -> str:
        payload = json.dumps(self.to_dict(), sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]

    def validate(self) -> list[str]:
        """Liefert eine Liste von Fehlern (leer = gültig)."""
        errors: list[str] = []
        try:
            mode = Mode(self.mode)
        except ValueError:
            return [f"Unbekannter Modus: {self.mode}"]
        if self.broker not in ("simulator", "alpaca", "ibkr"):
            errors.append(f"Unbekannter Broker: {self.broker}")
        if self.data_provider not in ("yahoo", "alpaca", "synthetic", "csv", "ibkr"):
            errors.append(f"Unbekannte Datenquelle: {self.data_provider}")
        if self.market not in ("XETRA", "NYSE", "24/7"):
            errors.append(f"Unbekannter Markt: {self.market}")
        if self.interval not in INTERVALS:
            errors.append(f"Unbekanntes Intervall: {self.interval}")
        if not self.symbols:
            errors.append("Mindestens ein Symbol angeben")
        if self.trading.style not in STYLES:
            errors.append(f"Unbekannter Handelsstil: {self.trading.style}")
        if self.trading.style == "daytrade" and self.interval == "1d":
            errors.append("Daytrading braucht Intraday-Kurse (z. B. 1m, 5m, 15m) statt Tageskursen")
        if self.trading.style == "daytrade" and self.market == "24/7":
            errors.append("Daytrading-Glattstellung braucht einen Markt mit Handelsschluss (Xetra/NYSE)")
        if self.starting_cash <= 0 and mode in (Mode.BACKTEST, Mode.PAPER):
            errors.append("Startkapital muss größer als 0 sein")
        if not 1.0 <= self.risk.max_leverage <= HARD_MAX_LEVERAGE:
            errors.append(f"Max. Hebel muss zwischen 1 und {HARD_MAX_LEVERAGE:g} liegen")
        if not 1.0 <= self.trading.leverage <= self.risk.max_leverage:
            errors.append("Gewünschter Hebel muss zwischen 1 und dem maximalen Hebel liegen")
        if self.trading.poll_seconds < 5:
            errors.append("Abfrageintervall mindestens 5 Sekunden")
        if not 0 < self.risk.max_daily_loss_pct <= 1:
            errors.append("Tagesverlustgrenze muss zwischen 0 und 100 % liegen")
        if not 0 < self.risk.max_drawdown_pct <= 1:
            errors.append("Drawdown-Grenze muss zwischen 0 und 100 % liegen")
        if mode in (Mode.BROKER_PAPER, Mode.LIVE) and self.broker == "simulator":
            errors.append("Broker-Papier und Echtgeld brauchen einen echten Broker (Alpaca oder IBKR)")
        if mode in (Mode.BACKTEST, Mode.PAPER) and self.broker != "simulator":
            errors.append("Backtest und Simulation laufen mit dem lokalen Simulator (broker = simulator)")
        if mode is Mode.LIVE:
            if self.risk.max_order_value <= 0:
                errors.append("Echtgeld: 'max_order_value' (max. Orderwert) muss gesetzt sein")
            if self.risk.max_daily_loss_pct > 0.2:
                errors.append("Echtgeld: Tagesverlustgrenze höchstens 20 %")
        if self.broker == "alpaca" and self.market != "NYSE":
            errors.append("Alpaca handelt US-Aktien – Markt 'NYSE' wählen")
        return errors


def effective_config(cfg: AppConfig) -> AppConfig:
    """Konfiguration, mit der tatsächlich gehandelt wird (Autopilot setzt seine Vorgaben ein)."""
    import copy
    eff = copy.deepcopy(cfg)
    ap = cfg.autopilot
    if not ap.enabled:
        return eff
    preset = PRESETS.get(ap.preset, PRESETS["welt"])
    if cfg.broker == "alpaca" and preset["market"] not in (None, "NYSE"):
        preset = PRESETS["usa"]          # Alpaca handelt nur US-Werte
    if preset["symbols"]:
        eff.symbols = list(preset["symbols"])
        eff.market = preset["market"]
        eff.currency = preset["currency"]
    eff.strategy = StrategyConfig("autopilot", {"profile": int(ap.profile)})
    eff.interval = "1d"
    eff.trading.style = "hold"
    eff.trading.poll_seconds = max(eff.trading.poll_seconds, 120)
    eff.trading.rebalance_threshold = max(eff.trading.rebalance_threshold, 0.10)
    eff.trading.use_stop_loss = False       # Risiko steuert der Autopilot selbst (Trendschutz)
    eff.backtest.days = max(eff.backtest.days, 365 * 8)
    if eff.data_provider == "csv":
        eff.data_provider = "yahoo"
    return eff


def _from_dict(cls, data: dict):
    if not isinstance(data, dict):
        return cls()
    kwargs = {}
    for f in fields(cls):
        if f.name not in data:
            continue
        value = data[f.name]
        default = f.default_factory() if callable(f.default_factory) else f.default  # type: ignore[misc]
        if is_dataclass(default):
            kwargs[f.name] = _from_dict(type(default), value)
        else:
            kwargs[f.name] = value
    return cls(**kwargs)


def config_from_dict(data: dict) -> AppConfig:
    return _from_dict(AppConfig, data)


# --------------------------------------------------------------------- Pfade
def app_home() -> Path:
    """Datenordner: %LOCALAPPDATA%\\TRAID (Windows) bzw. ~/.local/share/traid."""
    override = os.environ.get("TRAID_HOME")
    if override:
        base = Path(override)
    elif sys.platform.startswith("win"):
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "TRAID"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "traid"
    for sub in ("data", "logs", "backups"):
        (base / sub).mkdir(parents=True, exist_ok=True)
    return base


def settings_path() -> Path:
    return app_home() / "settings.json"


def load_config(path: str | Path | None = None) -> AppConfig:
    path = Path(path) if path else settings_path()
    if not path.exists():
        return AppConfig()
    with open(path, encoding="utf-8") as fh:
        return config_from_dict(json.load(fh))


def save_config(cfg: AppConfig, path: str | Path | None = None) -> Path:
    path = Path(path) if path else settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(cfg.to_dict(), fh, indent=2, ensure_ascii=False)
    os.replace(tmp, path)
    return path
