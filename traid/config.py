"""Einstellungen (JSON) mit Validierung.

API-Schlüssel werden NIE in dieser Datei gespeichert – siehe ``secrets.py``.
Jede gespeicherte Änderung erzeugt einen neuen Konfigurations-Hash, der
beim Lauf mitprotokolliert wird.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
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
    min_order_value: float = 0.01        # Kleinstbeträge: ab 1 Cent (Broker haben eigene Mindestwerte)
    sell_fee_reserve: bool = True        # Verkaufsgebühr beim Kauf reservieren (Fahrplan)
    use_stop_loss: bool = False
    stop_loss_pct: float = 0.05
    take_profit_pct: float = 0.0         # 0 = aus
    capital_limit: float = 0.0           # Budget-Deckel bei Broker-Konten: so viel darf TRAID nutzen (0 = alles)
    #: Gewinnsicherung (TIPP): max. Verlust vom Höchststand der letzten 12 Monate, 0 = aus (z. B. 0,2 = 20 %)
    protection: float = 0.0
    protection_multiplier: float = 5.0   # wie schnell bei Verlusten umgeschichtet wird
    protection_window_days: int = 365    # Höchststand rollierend – verhindert dauerhaftes Festhängen in Cash
    safe_symbol: str = ""                # sicherer Baustein für den geschützten Teil (z. B. XEON.DE), leer = Cash
    safe_extra: bool = False             # True = sicherer Baustein nur für den Schutz, nicht Teil der Strategie
    #: Anteil des Geldes, den die Strategie riskant anlegt (1 = alles); der Rest bleibt Bargeld (Stufe „Clever“)
    risk_share: float = 1.0
    #: Selbstkontrolle: liegt der Depotwert unter seinem Durchschnitt der letzten N Tage, arbeitet die Regel gerade
    #: gegen uns – Positionen nur ``self_check_factor`` so groß (0 = aus). README „Neu in Version 2.7“.
    self_check_days: int = 0
    self_check_factor: float = 0.5
    self_check_margin: float = 0.0       # erst, wenn der Depotwert so viel (Anteil) unter dem Durchschnitt liegt


@dataclass
class ExecutionConfig:
    half_spread_bps: float = 3.0
    slippage_bps: float = 2.0


@dataclass
class FinancingConfig:
    margin_rate_pa: float = 0.07
    borrow_rate_pa: float = 0.03
    maintenance_margin: float = 0.25
    cash_rate_pa: float = 0.0            # Guthabenzins auf Cash im Testbetrieb (z. B. 0,02 = 2 % p. a.)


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
    #: Kursprüfung: unplausible Kurssprünge (Datenfehler) zurückhalten, bis der nächste Kurs sie bestätigt
    price_check: bool = True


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
    profile: int = 1                     # 0 vorsichtig, 1 ausgewogen, 2 offensiv, 3 Turbo, 4 Maximal (Supertrend)
    preset: str = "welt"                 # Anlagekorb, siehe PRESETS
    auto_start: bool = False             # beim Programmstart automatisch losgehen (inkl. Fortsetzen)
    notify: bool = True                  # Hinweisfenster bei Käufen/Verkäufen und Warnungen
    #: Risiko zum Ankreuzen: erlaubte Anlageklassen (leer = Anlagekorb 'preset' verwenden)
    assets: list = field(default_factory=lambda: ["anleihen", "gold", "aktien_etf"])
    allow_short: bool = False            # auf fallende Kurse setzen
    allow_leverage: bool = False         # Hebel bis 2x
    short_term: bool = False             # auch kurzfristige Strategien (mehr Handel)
    protection: float = 0.0              # Gewinnsicherung: 0 = aus, 0,3 / 0,2 = max. Verlust vom Jahreshoch
    risk_share: float = 1.0              # Anteil im Risiko: 1 = alles, 0,3 = nur 30 %, Rest bleibt Bargeld
    self_check: str = "auto"             # Selbstkontrolle: auto (wo gemessen kostenlos) | an | aus
    #: Stufen aus Bausteinen (Ruhig, Clever, Mutig): Anteil der Maximal-Regel – 0 = Clever (30 %, wie bis 3.4)
    mix: float = 0.0


@dataclass
class TaxConfig:
    """Deutsche Abgeltungsteuer (Schätzung, keine Steuerberatung)."""
    enabled: bool = True
    allowance: float = 1000.0            # Sparerpauschbetrag (Verheiratete 2.000 €), bereits genutzt -> kleiner
    church_rate: float = 0.0             # Kirchensteuer: 0, 0,08 (BY/BW) oder 0,09
    partial_exemption: bool = True       # Teilfreistellung Aktien-ETFs 30 %
    #: Krypto/Gold: Verkauf mit Gewinn kurz vor Ablauf der 1-Jahres-Frist aufschieben (danach steuerfrei)
    hold_for_tax_free: bool = False
    #: Persönlicher Steuersatz (inkl. Soli) für Krypto/Gold-Gewinne unter 1 Jahr Haltedauer – Freigrenze 1.000 €/Jahr
    personal_rate: float = 0.30


@dataclass
class SavingsConfig:
    """Sparplan: jeden Monat automatisch nachlegen."""
    amount: float = 0.0                  # 0 = aus
    day: int = 1                         # Ausführungstag im Monat (1–28)


@dataclass
class NotifyConfig:
    """Benachrichtigungen aufs Handy (Token/Topics bleiben außerhalb dieser Datei, wo geheim)."""
    channel: str = ""                    # "" aus | ntfy | telegram | email
    ntfy_server: str = "https://ntfy.sh"
    ntfy_topic: str = ""                 # wie ein Passwort behandeln: zufälliger Name
    telegram_chat_id: str = ""
    email_server: str = ""               # SMTP, z. B. smtp.gmail.com (Passwort im Schlüsselbund, nie in Dateien)
    email_port: int = 587                # 587 = STARTTLS, 465 = SSL
    email_user: str = ""
    email_to: str = ""
    paused: bool = False                 # vorübergehend stumm (z. B. über die Handy-Webseite)
    trades: bool = True
    problems: bool = True
    daily_report: bool = True


@dataclass
class WebConfig:
    """Handy-Webseite im Heimnetz (traid/webapp.py): Mini-Übersicht, Benachrichtigungen an/aus, Autopilot anhalten."""
    enabled: bool = False
    port: int = 0                        # 0 = automatisch 8765 + Kontonummer − 1
    token: str = ""                      # Zugangscode (zufällig) – wie ein Passwort behandeln


@dataclass
class NewsConfig:
    """Nachrichten-Radar: Schlagzeilen aus dem Internet nach Schlagwörtern durchsuchen (traid/news.py)."""
    enabled: bool = False                # ruft öffentliche RSS-Feeds ab – deshalb erst nach Einschalten
    block_buys: bool = True              # bei Alarm-Häufung keine Neukäufe des Werts (Verkaufen bleibt erlaubt)
    alarm_threshold: int = 2             # so viele Alarm-Meldungen zum Wert in 6 Stunden
    block_hours: int = 24
    poll_minutes: int = 15
    feeds: list = field(default_factory=lambda: list(_news_defaults("feeds")))
    alarm_words: list = field(default_factory=lambda: list(_news_defaults("alarm")))
    hype_words: list = field(default_factory=lambda: list(_news_defaults("hype")))


def _news_defaults(kind: str):
    from .news import DEFAULT_ALARM, DEFAULT_FEEDS, DEFAULT_HYPE
    return {"feeds": DEFAULT_FEEDS, "alarm": DEFAULT_ALARM, "hype": DEFAULT_HYPE}[kind]


@dataclass
class ExtrasConfig:
    update_check: bool = True            # beim Start nach neuer Version fragen (GitHub-Releases)
    tray: bool = True                    # Symbol im Infobereich (Windows)
    compare: list = field(default_factory=list)   # zusätzliche Testdepots: Schlüssel aus RISK_PRESETS
    kraken_pair_quote: str = "EUR"
    #: Kraken: Strategie-Aufträge erst als Limit zum besten Kurs (Maker 0,25 % statt 0,40 %), Rest nach Wartezeit Market
    kraken_maker_first: bool = True
    kraken_maker_wait_s: int = 300
    #: Windows-Ruhezustand verhindern, solange ein Lauf aktiv ist (Bildschirm darf ausgehen)
    keep_awake: bool = True


#: Anlageklassen zum Ankreuzen – von sehr sicher bis sehr riskant (Yahoo-Symbole, Xetra/EUR)
ASSET_CLASSES: dict[str, dict] = {
    "geldmarkt": {"name": "Geldmarkt-ETF", "level": "sehr sicher", "stars": 1,
                  "text": "Wie Tagesgeld: kaum Schwankung, kleiner Zins.", "symbols": ["XEON.DE"]},
    "anleihen": {"name": "Euro-Staatsanleihen (ETF)", "level": "sicher", "stars": 2,
                 "text": "Schwankt wenig, gleicht Aktien-Einbrüche oft aus.", "symbols": ["EUNH.DE"]},
    "gold": {"name": "Gold", "level": "mittel", "stars": 3,
             "text": "Krisenschutz, schwankt aber deutlich.", "symbols": ["4GLD.DE"]},
    "aktien_etf": {"name": "Aktien weltweit (ETFs)", "level": "mittel", "stars": 3,
                   "text": "Tausende Firmen in einem Fonds – langfristig der Ertragsmotor.",
                   "symbols": ["EUNL.DE", "IS3N.DE"]},
    # Weltweit über europäische ETFs an der Xetra (in Euro) – mit Echtgeld aus Deutschland legal handelbar
    # (US-ETFs sind für EU-Privatanleger nicht erlaubt, PRIIPs-Regel). Version 2.5, gemessen in research/turbo.py.
    "usa": {"name": "Aktien USA (S&P 500, ETF)", "level": "mittel", "stars": 3,
            "text": "Die 500 größten US-Firmen in einem europäischen ETF – an der Xetra in Euro.",
            "symbols": ["SXR8.DE"]},
    "europa": {"name": "Aktien Europa (Stoxx 600, ETF)", "level": "mittel", "stars": 3,
               "text": "600 große Firmen aus Europa in einem ETF – an der Xetra in Euro.", "symbols": ["EXSA.DE"]},
    "dividenden": {"name": "Dividenden-ETF", "level": "mittel", "stars": 3,
                   "text": "Weltweit Firmen mit hoher Ausschüttung – etwas ruhiger als der Gesamtmarkt.",
                   "symbols": ["VGWD.DE"]},
    "esg": {"name": "Nachhaltig (ESG-ETF)", "level": "mittel", "stars": 3,
            "text": "Weltweite Aktien mit Nachhaltigkeitsfilter.", "symbols": ["XZW0.DE"]},
    "immobilien": {"name": "Immobilien (REIT-ETF)", "level": "mittel–hoch", "stars": 3,
                   "text": "Börsennotierte Immobilienfirmen weltweit; zinsempfindlich.", "symbols": ["IQQ6.DE"]},
    "asien": {"name": "Aktien Asien (Japan, China, Indien – ETFs)", "level": "mittel–hoch", "stars": 4,
              "text": "Japan, China und Indien über europäische ETFs an der Xetra – eigene Zyklen, stärkere "
                      "Schwankungen.", "symbols": ["EUNN.DE", "XCS6.DE", "QDV5.DE"]},
    "rohstoffe": {"name": "Rohstoffe (breit)", "level": "riskant", "stars": 4,
                  "text": "Energie, Metalle, Agrar – starke Schwankungen, Inflationsschutz.", "symbols": ["EXXY.DE"]},
    "tech": {"name": "Nasdaq-100 / Technologie", "level": "riskant", "stars": 4,
             "text": "US-Technologie (Apple, Microsoft, Nvidia …) – hohe Rendite möglich, tiefe Einbrüche.",
             "symbols": ["SXRV.DE"]},
    "einzelaktien": {"name": "Einzelaktien (DAX-Schwergewichte)", "level": "riskant", "stars": 4,
                     "text": "SAP, Siemens, Allianz, Telekom, Munich Re – einzelne Firmen können stark fallen.",
                     "symbols": ["SAP.DE", "SIE.DE", "ALV.DE", "DTE.DE", "MUV2.DE"]},
    "krypto": {"name": "Krypto (Bitcoin, Ether)", "level": "sehr riskant", "stars": 5,
               "text": "Extreme Schwankungen (−70 % kamen vor). Gehandelt rund um die Uhr (IBKR: Xetra-ETNs).",
               "symbols": ["BTC-EUR", "ETH-EUR"]},
    "eigene": {"name": "Eigene Werte (aus der Suche)", "level": "riskant", "stars": 4,
               "text": "Selbst gesuchte Aktien/ETFs – Einstellungen → „Wert suchen …“.", "symbols": []},
}

#: Maximal: Hebel nach Internet-Stimmung. Normal 1x (halbe Größe bei Hebel 2), volle 2x nur, wenn der Krypto-
#: Angst-und-Gier-Index ≥ 60 zeigt (Gier-Phase) und der Trend nach oben zeigt – gilt für Krypto und Nasdaq.
#: Gemessen 2018–2026 (research/turbo.py): wie 2x dauerhaft fast ganz die Rendite, aber deutlich kleinere Einbrüche.
#: Version 3.6 – Schwankungs-Bremse (Moreira/Muir 2017, Harvey u. a. 2018): Schwankt ein Wert in den letzten 60 Tagen
#: stärker als 80 % pro Jahr, wird er kleiner gekauft. Gemessen (research/zukunft.py, ergebnisse/v36_zukunft.txt):
#: US-Welt 2008–2026 und Xetra/Krypto 2018–2026 gleich oder besser, in allen künstlichen Krisen kleinere Verluste;
#: Preis: bei extrem wilden Coins (Solana) deutlich weniger Rendite.
MAXIMAL_PARAMS = {"base_size": 0.5, "fng_boost": 60, "sent_all": 1, "vol_target": 0.8}

#: Short bei Krypto (research/turbo.py, README „Neu in Version 1.7“): nur im Abwärtsjahr (Kurs unter dem von vor
#: 12 Monaten), eigene engere Short-Linie (ATR × 2), Aktien/ETFs nie short. Gemessen mit Kraken-Leihkosten 25 % p. a.
SHORT_PARAMS = {"short_mom": 365, "short_mult": 2.0, "short_crypto": 1}
#: Geschätzte Leihgebühr für Krypto-Shorts (Kraken-Margin: 0,01–0,02 % je 4 Stunden ≈ 22–44 % pro Jahr)
CRYPTO_BORROW_PA = 0.25

#: Krypto über Xetra-ETNs für Broker ohne Krypto-Direkthandel (IBKR)
CRYPTO_ETN = {"BTC-EUR": "VBTC.DE", "ETH-EUR": "ZETH.DE"}

RISK_FLAGS = {
    "allow_short": ("Auf fallende Kurse setzen (Short)",
                    "Krypto: Gewinn auch im Abwärtsmarkt; Leihgebühren, Verlust theoretisch unbegrenzt."),
    "allow_leverage": ("Hebel bis 2×", "Doppelte Gewinne und Verluste, Kreditzinsen; Zwangsverkauf möglich."),
    "short_term": ("Auch kurzfristige Strategien", "Mehr Käufe/Verkäufe; in Tests meist schlechter nach Kosten."),
}

#: Schnellwahl für die Häkchen – Version 3.5 (README „Neu in Version 3.5“): alle Stufen gleich gemessen (Backtest mit
#: Vorlauf in drei Zeiträumen, Live-Simulation, Prüfstand). Angeboten wird nur, was gemessen etwas bringt – von ruhig
#: nach riskant. Ruhig, Clever und Mutig sind Bausteine: x % Maximal-Regel + Rest „Sicher“ (Geldmarkt, Anleihen, Gold).
_SLEEVE_BASE = {"assets": ["tech", "krypto", "geldmarkt", "anleihen", "gold"], "allow_short": True,
                "allow_leverage": True, "short_term": False, "profile": 4, "protection": 0.0}
RISK_PRESETS: dict[str, dict] = {
    "sicher": {"name": "Sicher (ohne Aktien und Krypto)", "assets": ["geldmarkt", "anleihen", "gold"],
               "allow_short": False, "allow_leverage": False, "short_term": False},
    "ruhig": {"name": "Ruhig (15 % Maximal-Regel, Rest sicher)", **_SLEEVE_BASE, "mix": 0.15,
              "sleeves": [("maximal", 0.15), ("sicher", 0.85)]},
    # Clever 3.0 (README „Neu in Version 3.0“) – ohne „mix“ (= 0): so bleiben bestehende Clever-Depots erkannt
    "clever": {"name": "Clever (30 % Maximal-Regel, Rest sicher)", **_SLEEVE_BASE,
               "sleeves": [("maximal", 0.3), ("sicher", 0.7)]},
    "mutig": {"name": "Mutig (50 % Maximal-Regel, Rest sicher)", **_SLEEVE_BASE, "mix": 0.5,
              "sleeves": [("maximal", 0.5), ("sicher", 0.5)]},
    # Maximal: Nasdaq-100 + Bitcoin/Ether, Supertrend je Wert, Hebel 2x NUR in Gier-Phasen (Angst-und-Gier-Index ≥ 60),
    # sonst 1x, ohne Gewinnsicherung (README „Neu in Version 1.9“). Höchste gemessene Rendite – und tiefe Einbrüche.
    "maximal": {"name": "Maximal (100 %, Hebel nach Stimmung)", "assets": ["tech", "krypto"], "allow_short": True,
                "allow_leverage": True, "short_term": False, "profile": 4, "protection": 0.0},
    # Nicht mehr angeboten (Version 3.5, gemessen unterlegen) – nur noch, um bestehende Depots zu erkennen.
    # Simulationen wechseln beim Öffnen auf die Nachfolge-Stufe, echtes Geld läuft unverändert weiter.
    "ausgewogen": {"name": "Ausgewogen (nicht mehr angeboten)", "assets": ["anleihen", "gold", "aktien_etf"],
                   "allow_short": False, "allow_leverage": False, "short_term": False, "retired": "ruhig"},
    "wachstum": {"name": "Mehr Wachstum (nicht mehr angeboten)", "assets": ["gold", "aktien_etf", "einzelaktien"],
                 "allow_short": False, "allow_leverage": False, "short_term": False, "retired": "ruhig"},
    "riskant": {"name": "Auch mal Risiko (nicht mehr angeboten)",
                "assets": ["aktien_etf", "einzelaktien", "krypto", "gold"],
                "allow_short": False, "allow_leverage": False, "short_term": False, "retired": "clever"},
    "turbo": {"name": "Turbo (nicht mehr angeboten)", "assets": ["anleihen", "gold", "aktien_etf", "tech", "krypto"],
              "allow_short": False, "allow_leverage": True, "short_term": False, "profile": 3, "protection": 0.3,
              "retired": "mutig"},
}
#: Stufen, die angeboten werden (in dieser Reihenfolge: von ruhig nach riskant)
OFFERED_PRESETS = [k for k, p in RISK_PRESETS.items() if not p.get("retired")]
#: Empfehlung für neue Konten
RECOMMENDED_PRESET = "clever"

#: Gemessen mit echten Tageskursen 02.01.2018–30.11.2026, 10.000 € Start, 1 € je Auftrag, vor Steuern
#: (README Abschnitt 2b). Keine Vorhersage.
PRESET_FACTS = {
    "sicher": ("Live-Simulation, 10.000 € Start: 2018–2026 → 15.051 € (größter Rückgang −9 %), 2022–2026 → 13.502 € "
               "(−8 %). Ohne Aktien und Krypto – kleinste Schwankung, kleinste Rendite."),
    "ruhig": ("Live-Simulation, 10.000 € Start: 2018–2026 → 37.900 € (größter Rückgang −8 %), 2022–2026 → 19.152 € "
              "(−8 %). Nicht mehr Schwankung als „Sicher“, aber gut doppelt so viel Rendite. 15 % folgen der "
              "Maximal-Regel (Nasdaq-100, Bitcoin, Ether), 85 % liegen sicher."),
    "clever": ("Live-Simulation, 10.000 € Start: 2018–2026 → 91.199 € (größter Rückgang −13 %), 2022–2026 → "
               "28.095 € (−11 %). 30 % folgen der Maximal-Regel, 70 % liegen sicher in Geldmarkt, Staatsanleihen und "
               "Gold – kein Kredit für den sicheren Teil."),
    "mutig": ("Live-Simulation, 10.000 € Start: 2018–2026 → 248.863 € (größter Rückgang −19 %), 2022–2026 → "
              "42.215 € (−18 %). Halb Maximal-Regel, halb sicher. Ersetzt „Turbo“ (131.593 € bei −28 % bzw. "
              "21.067 € bei −23 %)."),
    "maximal": ("Live-Simulation, 10.000 € Start: 2018–2026 → 3,4 Mio. € (größter Rückgang −38 %), 2022–2026 → "
                "119.118 € (−37 %). Höchste Rendite, tiefste Einbrüche."),
    "ausgewogen": "Nicht mehr angeboten: „Ruhig“ brachte mehr Rendite bei kleineren Einbrüchen (README 3.5).",
    "wachstum": "Nicht mehr angeboten: entsprach genau einfachem Halten – „Ruhig“ brachte mehr bei viel kleineren "
                "Einbrüchen (README 3.5).",
    "riskant": "Nicht mehr angeboten: „Clever“ brachte mehr Rendite bei kleineren Einbrüchen (README 3.5).",
    "turbo": "Nicht mehr angeboten: „Mutig“ brachte mehr Rendite bei kleineren Einbrüchen (README 3.5).",
}
#: Dieselben Live-Simulationen als Zahlen (Assistent, Tabelle): Stufe → ((Endwert 2018–26, Rückgang %),
#: (Endwert 2022–26, Rückgang %)), jeweils 10.000 € Start, Gebühren eingerechnet, vor Steuern.
PRESET_LIVE = {
    "sicher": ((15051, 9), (13502, 8)),
    "ruhig": ((37900, 8), (19152, 8)),
    "clever": ((91199, 13), (28095, 11)),
    "mutig": ((248863, 19), (42215, 18)),
    "maximal": ((3416417, 38), (119118, 37)),
}
#: gilt für alle Stufen-Zahlen oben
PRESET_FACTS_NOTE = ("Vergangenheit mit starkem Nasdaq und Krypto-Boom – keine Vorhersage. Gewinn ist nicht garantiert.")
#: Gewinnsicherung (TIPP mit Umschichtung ab halbem Weg zur Grenze), gemessen auf 12 Märkten 2000–2026
PROTECTION_OPTIONS = {
    0.0: ("Aus", "Volle Investition. Test: Ø 8,6 % pro Jahr, Ø größter Einbruch −28 %."),
    0.3: ("Verlust max. ca. 30 % vom Jahreshoch",
          "Test: Ø 8,1 % pro Jahr, Ø größter Einbruch −23 % – kleiner Sicherheitsgurt."),
    0.2: ("Verlust max. ca. 20 % vom Jahreshoch",
          "Test: Ø 7,1 % pro Jahr, Ø größter Einbruch −21 % – sichert Gewinne stärker, kostet Rendite."),
}

FLAG_FACTS = {
    "allow_short": ("Nur Krypto und nur im Abwärtsjahr (Kurs unter dem von vor 12 Monaten), bei Kraken über "
                    "Margin; Leihgebühr ca. 25 % pro Jahr eingerechnet. Live-Simulation Krypto 2022–2026: 42.193 € "
                    "statt 24.097 €, aber 2019–2026: 409.168 € statt 438.636 € – kein sicherer Vorteil. "
                    "Aktien/ETFs werden nie geshortet (gemessen schlechter)."),
    "allow_leverage": "Test: 16,3 % statt 12,5 % pro Jahr – aber Einbruch −51 % statt −28 % und 13.125 € Kreditzinsen.",
    "short_term": "Test: nur 6,1 % statt 12,5 % pro Jahr, Einbruch −43 % statt −28 %. Nicht empfohlen.",
}


def risk_level(ap: "AutopilotConfig") -> tuple[int, str]:
    """Gesamtrisiko 1–5 aus den Häkchen, mit Beschreibung."""
    levels = [ASSET_CLASSES[a]["stars"] for a in ap.assets if a in ASSET_CLASSES] or [3]
    # Mischung aus riskantester Klasse und Durchschnitt (Streuung senkt das Risiko etwas)
    stars = int((max(levels) + sum(levels) / len(levels)) / 2 + 0.5 - 1e-9)   # x,5 wird abgerundet
    stars += int(ap.allow_short) + int(ap.allow_leverage) + int(ap.short_term and stars < 5)
    stars = max(1, min(stars, 5))
    sleeves = preset_sleeves(ap) if ap.assets else None
    if sleeves:                            # Bausteine: Risiko nach Anteil gewichtet (30 % Maximal + 70 % sicher)
        sub = []
        for key, part in sleeves:
            a = apply_risk_preset(AutopilotConfig(), key)
            sub.append((risk_level(a)[0], float(part)))
        stars = max(1, min(5, int(sum(st * w for st, w in sub) + 0.5)))
        words = {1: "sehr niedrig", 2: "niedrig", 3: "mittel", 4: "hoch", 5: "sehr hoch"}
        return stars, words[stars]
    share = float(getattr(ap, "risk_share", 1.0) or 1.0)
    if share < 0.99:                       # nur ein Teil im Risiko: ein Drittel ≈ zwei Stufen ruhiger (gemessen)
        stars = max(1, stars - (2 if share <= 0.35 else 1))
    words = {1: "sehr niedrig", 2: "niedrig", 3: "mittel", 4: "hoch", 5: "sehr hoch"}
    return stars, words[stars]


def drawdown_limit(cfg: "AppConfig") -> float:
    """Drawdown-Grenze, die tatsächlich gilt.

    Testbetrieb mit Autopilot: mindestens so groß, wie es für die Risikostufe normal ist – die Sperre („keine Käufe
    bis zur Freigabe“) soll ein Notfall-Stopp sein. Gefunden in der Live-Simulation: „Auch mal Risiko“ wurde 2022 bei
    −25,25 % gesperrt und verkaufte danach 4 Jahre lang nur noch (am Ende 84 % Cash). Bei echtem Geld und im
    Broker-Demokonto gilt unverändert die eigene Grenze. Absichtlich NICHT in effective_config (Konfigurations-
    Hash bleibt gleich, laufende Testläufe bleiben fortsetzbar)."""
    limit = float(cfg.risk.max_drawdown_pct)
    if cfg.mode_enum is Mode.PAPER and cfg.autopilot.enabled:
        stars, _ = risk_level(cfg.autopilot)
        limit = max(limit, {1: 0.25, 2: 0.25, 3: 0.35, 4: 0.50, 5: 0.60}[stars])
    return limit


#: Auswahl „Anteil im Risiko“ (Einstellungen und Assistent)
RISK_SHARE_OPTIONS = {
    1.0: ("Alles (100 %)", "Das ganze Geld folgt der Strategie."),
    0.5: ("Die Hälfte (50 %)", "Die Hälfte folgt der Strategie, die andere Hälfte bleibt Bargeld."),
    0.3: ("Ein knappes Drittel (30 %)", "30 % folgen der Strategie, 70 % bleiben Bargeld – so arbeitet „Clever“. "
                                        "Größte Einbrüche etwa ein Drittel so tief."),
}

PRESET_FIELDS = ("allow_short", "allow_leverage", "short_term")

#: Selbstkontrolle (README „Neu in Version 2.7“): liegt der Depotwert mehr als 5 % unter seinem Durchschnitt der
#: letzten 200 Tage, arbeitet die Regel gerade gegen uns – dann nur halbe Positionsgröße, bis es wieder aufwärts geht.
SELF_CHECK = {"days": 200, "margin": 0.05, "factor": 0.5}
#: „Automatisch“ = nur bei den Stufen, bei denen sie mit echten Kursen gemessen praktisch nichts kostet und in
#: künstlichen Krisen klar schützt (research/robust.py)
SELF_CHECK_PRESETS = ("ruhig", "clever", "mutig", "riskant")      # „riskant“: nur für bestehende Depots
SELF_CHECK_OPTIONS = {
    "auto": ("Automatisch (empfohlen)", "An bei „Ruhig“, „Clever“ und „Mutig“ – dort kostet sie mit echten Kursen "
                                        "gemessen praktisch nichts und halbiert fast die Verluste in künstlichen "
                                        "Krisen. Aus bei „Sicher“ und „Maximal“."),
    "an": ("Immer an", "Auch bei Maximal: schützt in unbekannten Krisen, kostet dort aber "
                       "gemessen Rendite (Maximal ab 2022: 42 % statt 52 % pro Jahr)."),
    "aus": ("Aus", "Keine Selbstkontrolle."),
}


def is_old_clever(ap: "AutopilotConfig") -> bool:
    """Clever bis Version 2.7: Maximal-Regel mit 30 % des Geldes, 70 % Bargeld."""
    return (sorted(ap.assets) == ["krypto", "tech"] and int(ap.profile) == 4 and bool(ap.allow_short)
            and bool(ap.allow_leverage) and abs(float(getattr(ap, "risk_share", 1.0) or 1.0) - 0.3) < 0.01)


def migrate_config(cfg: "AppConfig", retire: bool = True) -> list[str]:
    """Umstellungen beim Laden. Nur Simulationen – echtes Geld wechselt nie von selbst die Strategie.
    ``retire``: nicht mehr angebotene Stufen auf den Nachfolger umstellen (nur in eingerichteten Konten – dort hat
    jemand die Stufe bewusst gewählt; die Grundeinstellung ohne Konto bleibt unberührt)."""
    notes = []
    if cfg.mode == Mode.PAPER.value and cfg.autopilot.enabled and is_old_clever(cfg.autopilot):
        keep = cfg.autopilot.self_check
        apply_risk_preset(cfg.autopilot, "clever")
        cfg.autopilot.self_check = keep
        notes.append("„Clever“ auf Version 3.0 umgestellt: 70 % arbeiten jetzt sicher (Geldmarkt, Staatsanleihen, "
                     "Gold) statt als Bargeld zu liegen – gemessen mehr Rendite bei kleineren Einbrüchen.")
    key = matching_preset(cfg.autopilot) if cfg.autopilot.enabled and cfg.autopilot.assets else None
    successor = RISK_PRESETS[key].get("retired") if key else None
    if retire and successor and cfg.mode == Mode.PAPER.value:
        old_name = RISK_PRESETS[key]["name"].split(" (")[0]
        keep = cfg.autopilot.self_check
        apply_risk_preset(cfg.autopilot, successor)
        cfg.autopilot.self_check = keep
        new_name = RISK_PRESETS[successor]["name"].split(" (")[0]
        crypto = "" if "krypto" in RISK_PRESETS[key]["assets"] else (
            " Neu dabei: ein kleiner Teil Nasdaq-100 und Krypto (Bitcoin, Ether) – wer das nicht möchte, wählt „Sicher“.")
        notes.append(f"Stufe „{old_name}“ gibt es nicht mehr – gemessen brachte „{new_name}“ mehr Rendite bei "
                     f"kleineren Einbrüchen. Diese Simulation läuft jetzt mit „{new_name}“.{crypto}")
    return notes


def preset_sleeves(ap: "AutopilotConfig") -> list | None:
    """Bausteine der passenden Risikostufe (z. B. Clever: 30 % Maximal-Regel + 70 % Nur sehr sicher) – sonst None."""
    key = matching_preset(ap)
    return RISK_PRESETS[key].get("sleeves") if key else None


def _apply_sleeves(cfg: "AppConfig", eff: "AppConfig", sleeves) -> None:
    """Depot aus Bausteinen: jede Teil-Stufe liefert Werte, Regel und Hebel; zusammen eine Strategie „bausteine“."""
    import copy
    parts = []
    for key, share in sleeves:
        c = copy.deepcopy(cfg)
        apply_risk_preset(c.autopilot, key)
        c.autopilot.self_check = "aus"
        e = effective_config(c)
        parts.append({"name": RISK_PRESETS[key]["name"].split(" (")[0], "preset": key, "share": float(share),
                      "strategy": e.strategy.name, "params": dict(e.strategy.params), "symbols": list(e.symbols),
                      "leverage": float(e.trading.leverage), "short": bool(e.trading.allow_short),
                      "safe": key in ("sicher",)})
    lev = max(p["leverage"] for p in parts)
    eff.symbols = list(dict.fromkeys(s for p in parts for s in p["symbols"]))
    eff.strategy = StrategyConfig("bausteine", {"sleeves": parts, "leverage": lev})
    eff.trading.risk_share = 1.0                    # die Anteile stecken in den Bausteinen
    eff.trading.protection = 0.0


def self_check_on(ap: "AutopilotConfig") -> bool:
    mode = getattr(ap, "self_check", "auto") or "auto"
    if mode == "an":
        return True
    if mode == "aus":
        return False
    return matching_preset(ap) in SELF_CHECK_PRESETS


def apply_risk_preset(ap: "AutopilotConfig", key: str) -> "AutopilotConfig":
    """Risikostufe ``key`` auf die Autopilot-Einstellungen übertragen (an Ort und Stelle)."""
    p = RISK_PRESETS[key]
    ap.enabled = True
    ap.assets = list(p["assets"])
    for f in PRESET_FIELDS:
        setattr(ap, f, bool(p[f]))
    ap.profile = int(p.get("profile", 1))
    ap.protection = float(p.get("protection", 0.0))
    ap.risk_share = float(p.get("risk_share", 1.0))
    ap.mix = float(p.get("mix", 0.0))
    return ap


def matching_preset(ap: "AutopilotConfig") -> str | None:
    """Schlüssel der Risikostufe, die genau zu den Häkchen passt – sonst None („eigene Auswahl“)."""
    def special(profile) -> int:                 # nur Turbo (3) und Maximal (4) sind eigene Strategien
        return int(profile) if int(profile) in (3, 4) else 0
    for key, p in RISK_PRESETS.items():
        if sorted(p["assets"]) == sorted(ap.assets) and all(bool(p[f]) == bool(getattr(ap, f)) for f in PRESET_FIELDS) \
                and special(p.get("profile", 1)) == special(ap.profile) \
                and abs(float(p.get("risk_share", 1.0)) - float(getattr(ap, "risk_share", 1.0) or 1.0)) < 0.01 \
                and abs(float(p.get("mix", 0.0)) - float(getattr(ap, "mix", 0.0) or 0.0)) < 0.01:
            return key
    return None


def is_turbo(ap: "AutopilotConfig") -> bool:
    return int(ap.profile) == 3


def is_maximal(ap: "AutopilotConfig") -> bool:
    return int(ap.profile) == 4


def autopilot_profile(ap: "AutopilotConfig") -> int:
    """Kandidatenmenge des Autopiloten aus den Häkchen ableiten."""
    if not ap.assets:
        return int(ap.profile)
    if ap.short_term:
        return 2
    if all(a in ("geldmarkt", "anleihen", "gold") for a in ap.assets):
        return 0
    return 1


def autopilot_symbols(ap: "AutopilotConfig", custom: list | None = None) -> list[str]:
    out: list[str] = []
    for key in ASSET_CLASSES:              # feste Reihenfolge: sicher -> riskant
        if key in ap.assets:
            symbols = [a["symbol"] for a in custom or []] if key == "eigene" else ASSET_CLASSES[key]["symbols"]
            out += [s for s in symbols if s not in out]
    return out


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

TURBO_TEXT = ("Turbo: Supertrend je Wert (Nachlaufstopp nach Schwankung) über einen gestreuten Korb mit Krypto und "
              "Nasdaq-100, mit Hebel nur im Aufwärtstrend und Gewinnsicherung. Ziel: möglichst hohe Rendite – "
              "Einbrüche von 30 % und mehr sind möglich, kein Ergebnis ist garantiert.")

MAXIMAL_TEXT = ("Maximal: Nasdaq-100 und Krypto mit Supertrend je Wert. Hebel 2× nur, wenn das Internet in Gier-"
                "Stimmung ist (Krypto-Angst-und-Gier-Index ≥ 60) und der Trend steigt – sonst 1×. Krypto auch short, "
                "wenn der Kurs unter dem von vor 12 Monaten liegt. Ohne Gewinnsicherung. Höchste gemessene Rendite, "
                "aber Einbrüche um 50 % sind möglich. Kein Ergebnis ist garantiert. Hebel nur im Testbetrieb oder bei "
                "IBKR (bei Kraken ohne Hebel – Margin-Zinsen dort zu teuer).")

PROFILE_TEXT = {
    0: ("Vorsichtig", "Schützt vor großen Einbrüchen, verzichtet dafür auf etwas Rendite. Wählt bei unruhigen "
                      "Märkten eher kleinere Positionen."),
    1: ("Ausgewogen", "Empfohlen. Wechselt zwischen Halten, Trendschutz und Rotation – nur wenn sich die "
                      "Alternative über Jahre klar besser bewährt hat."),
    2: ("Offensiv", "Mehr Strategien zur Auswahl (auch kurzfristigere). Kann mehr verdienen, aber auch mehr "
                    "verlieren und öfter handeln."),
    3: ("Turbo", TURBO_TEXT),
}


NEW_IN_14 = ("tax", "savings", "notify", "extras", "custom_assets", "news", "ui_overview", "web", "ui_density",
             "alerts")  # + später neue reine Anzeige-Felder
NON_TRADING_KEYS = ("theme", "ui_expert", "ui_overview", "tax", "notify", "extras", "savings", "custom_assets", "news",
                    "web", "ui_density", "alerts")


#: Felder ab 2.6 in Unterabschnitten: mit Standardwert nicht im Hash (sonst passten alte Läufe nicht mehr)
NEW_NESTED_DEFAULTS = {("trading", "risk_share"): 1.0, ("autopilot", "risk_share"): 1.0,
                       ("autopilot", "self_check"): "auto", ("autopilot", "mix"): 0.0,
                       ("risk", "price_check"): True, ("trading", "self_check_days"): 0,
                       ("trading", "self_check_factor"): 0.5, ("trading", "self_check_margin"): 0.0}


def _hash_dict(data: dict) -> str:
    for (section, key), default in NEW_NESTED_DEFAULTS.items():
        part = data.get(section)
        if isinstance(part, dict) and key in part and part[key] == default:
            data = {**data, section: {k: v for k, v in part.items() if k != key}}
    payload = json.dumps(data, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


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
    ui_overview: str = "einfach"         # Übersicht: „einfach“ (große Zahl, Sätze) oder „genau“ (alle Kennzahlen)
    ui_density: str = "auto"             # Darstellung: auto (kompakt bei kleinen Fenstern) | kompakt | normal
    # --- ab 1.4 (eigene Abschnitte, damit alte Läufe fortgesetzt werden können) ---
    tax: TaxConfig = field(default_factory=TaxConfig)
    savings: SavingsConfig = field(default_factory=SavingsConfig)
    notify: NotifyConfig = field(default_factory=NotifyConfig)
    extras: ExtrasConfig = field(default_factory=ExtrasConfig)
    news: NewsConfig = field(default_factory=NewsConfig)
    web: WebConfig = field(default_factory=WebConfig)
    #: eigene Werte aus der Suche: [{"symbol": "AAPL", "name": "Apple", "exchange": "NMS"}]
    custom_assets: list = field(default_factory=list)
    #: Alarme (Version 4.0, traid/alerts.py): [{"kind": "depot_unter", "value": 9000, "symbol": ""}]
    alerts: list = field(default_factory=list)

    # ----------------------------------------------------------- Hilfsfunktionen
    @property
    def mode_enum(self) -> Mode:
        return Mode(self.mode)

    def to_dict(self) -> dict:
        return asdict(self)

    def config_hash(self) -> str:
        """Hash der handelsrelevanten Einstellungen (Anzeige, Steuer, Benachrichtigung zählen nicht)."""
        data = {k: v for k, v in self.to_dict().items() if k not in NON_TRADING_KEYS}
        return _hash_dict(data)

    def legacy_hash(self) -> str:
        """Hash wie bis Version 1.3 – damit vor dem Update begonnene Läufe fortgesetzt werden können."""
        data = {k: v for k, v in self.to_dict().items() if k not in NEW_IN_14}
        return _hash_dict(data)

    def matches_hash(self, value: str) -> bool:
        return value in (self.config_hash(), self.legacy_hash())

    def validate(self) -> list[str]:
        """Liefert eine Liste von Fehlern (leer = gültig)."""
        errors: list[str] = []
        try:
            mode = Mode(self.mode)
        except ValueError:
            return [f"Unbekannter Modus: {self.mode}"]
        if self.broker not in ("simulator", "alpaca", "ibkr", "kraken"):
            errors.append(f"Unbekannter Broker: {self.broker}")
        if self.data_provider not in ("yahoo", "alpaca", "synthetic", "csv", "ibkr", "kraken"):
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
            errors.append("Broker-Papier und Echtgeld brauchen einen echten Broker (Alpaca, IBKR oder Kraken)")
        if mode in (Mode.BACKTEST, Mode.PAPER) and self.broker != "simulator":
            errors.append("Backtest und Simulation laufen mit dem lokalen Simulator (broker = simulator)")
        if mode is Mode.LIVE:
            if self.trading.capital_limit <= 0:
                errors.append("Echtgeld: Budget-Deckel setzen (wie viel TRAID vom Konto höchstens nutzen darf)")
            if self.risk.max_order_value <= 0:
                errors.append("Echtgeld: 'max_order_value' (max. Orderwert) muss gesetzt sein")
            if self.risk.max_daily_loss_pct > 0.2:
                errors.append("Echtgeld: Tagesverlustgrenze höchstens 20 %")
        if self.broker == "alpaca" and self.market != "NYSE":
            errors.append("Alpaca handelt US-Aktien – Markt 'NYSE' wählen")
        if self.broker in ("ibkr", "alpaca") and any(s.upper().endswith(("-EUR", "-USD")) for s in self.symbols):
            errors.append("Krypto (z. B. BTC-EUR) gibt es nicht über IBKR/Alpaca – Krypto-Häkchen entfernen oder "
                          "Kraken verwenden")
        if self.broker == "kraken":
            if mode is Mode.BROKER_PAPER:
                errors.append("Kraken hat kein Demokonto – zum Üben den Testbetrieb mit virtuellem Geld nutzen")
            if self.market != "24/7":
                errors.append("Kraken handelt rund um die Uhr – Markt '24/7' wählen")
            if any("-" not in s for s in self.symbols):
                errors.append("Kraken handelt nur Krypto (z. B. BTC-EUR, ETH-EUR)")
            if self.trading.leverage > 1:
                errors.append("Kraken: TRAID handelt dort ohne Hebel (Short über Kraken-Margin ist möglich)")
        return errors


def effective_config(cfg: AppConfig) -> AppConfig:
    """Konfiguration, mit der tatsächlich gehandelt wird (Autopilot setzt seine Vorgaben ein)."""
    import copy
    eff = copy.deepcopy(cfg)
    ap = cfg.autopilot
    if not ap.enabled:
        return eff
    preset = PRESETS.get(ap.preset, PRESETS["welt"])
    if cfg.broker == "alpaca":
        preset = PRESETS["usa"]          # Alpaca handelt nur US-Werte
        eff.symbols, eff.market, eff.currency = list(preset["symbols"]), "NYSE", "USD"
    elif cfg.broker == "kraken":
        # Kraken: nur Krypto, rund um die Uhr, ohne Hebel (Short über Margin), Kraken-Gebühren
        crypto = [s for s in autopilot_symbols(ap, cfg.custom_assets) if "-" in s] or \
            list(ASSET_CLASSES["krypto"]["symbols"])
        eff.symbols, eff.market, eff.currency = crypto, "24/7", "EUR"
        eff.fee_profile = "kraken"
    elif ap.assets and autopilot_symbols(ap, cfg.custom_assets):
        eff.symbols = autopilot_symbols(ap, cfg.custom_assets)
        eff.market, eff.currency = "XETRA", "EUR"
    elif preset["symbols"]:
        eff.symbols = list(preset["symbols"])
        eff.market = preset["market"]
        eff.currency = preset["currency"]
    risky = any(a in ("einzelaktien", "krypto", "eigene") for a in ap.assets)
    params = {"profile": autopilot_profile(ap)}
    if risky and ap.assets:
        params["aggressive"] = 1              # wer Risiko ankreuzt, will Rendite – Schwankung bewusst in Kauf
    eff.strategy = StrategyConfig("autopilot", params)
    with_crypto = cfg.broker == "kraken" or "krypto" in ap.assets
    if is_turbo(ap) or is_maximal(ap) or with_crypto:
        # Turbo und jeder Korb mit Krypto (auch Kraken): feste Supertrend-Regel statt Strategiewechsel. Gemessen:
        # BTC+ETH mit Kraken-Gebühren 2017–2026 60 % statt 30 % (Halten) bzw. 29 % (Autopilot) pro Jahr, ab 2022
        # 14,6 % statt −3,6 % bzw. −8,1 %. Faire Live-Simulation mit Vorgeschichte (research/replay.py): Turbo-Korb
        # 2022–26 20.756 € statt 7.667 € (Autopilot), Krypto pur 24.097 € statt 5.192 €; „Auch mal Risiko“ gleiche
        # Rendite bei halb so tiefem Einbruch.
        eff.strategy = StrategyConfig("supertrend", dict(SHORT_PARAMS) if ap.allow_short else {})
    if is_maximal(ap) and ap.allow_leverage and cfg.broker != "kraken":
        # Hebel nach Stimmung – ohne Hebel (Kraken: Margin-Zinsen zu teuer, gemessen) bliebe nur halbe Größe übrig
        eff.strategy = StrategyConfig("supertrend", {**eff.strategy.params, **MAXIMAL_PARAMS})
    if cfg.broker == "ibkr":
        # IBKR handelt keine Krypto-Direktanlagen: stattdessen Xetra-ETNs in Euro (gleicher Kursverlauf, Börsenzeiten)
        eff.symbols = list(dict.fromkeys(CRYPTO_ETN.get(s, s) for s in eff.symbols))
    if ap.protection > 0:
        p = float(ap.protection)
        eff.trading.protection = p
        eff.trading.protection_multiplier = round((2 - p) / p, 2)   # erst ab halbem Weg zur Grenze umschichten
        eff.trading.protection_window_days = 365
        eff.trading.safe_symbol = ""                               # geschützter Teil bleibt Cash (s. README)
    eff.trading.allow_short = bool(ap.allow_short)
    eff.trading.risk_share = min(max(float(getattr(ap, "risk_share", 1.0) or 1.0), 0.05), 1.0)
    sleeves = preset_sleeves(ap)
    if sleeves and cfg.broker not in ("kraken", "alpaca"):
        _apply_sleeves(cfg, eff, sleeves)
    if self_check_on(ap):
        eff.trading.self_check_days = SELF_CHECK["days"]
        eff.trading.self_check_margin = SELF_CHECK["margin"]
        eff.trading.self_check_factor = SELF_CHECK["factor"]
    from .market_calendar import trades_around_the_clock
    if eff.trading.allow_short and any(trades_around_the_clock(s) for s in eff.symbols):
        # Krypto-Short über Margin: realistische Leihgebühr statt der Aktien-Leihgebühr (3 %)
        eff.financing.borrow_rate_pa = max(eff.financing.borrow_rate_pa, CRYPTO_BORROW_PA)
    if ap.allow_leverage and cfg.broker != "kraken":
        eff.trading.leverage = 2.0
        eff.risk.max_leverage = max(eff.risk.max_leverage, 2.0)
        eff.risk.max_position_pct = max(eff.risk.max_position_pct, 2.0)
    else:
        eff.trading.leverage = 1.0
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
ACCOUNTS_DIR = "konten"                     # je Konto ein Unterordner (traid/accounts.py)
_ACTIVE_ACCOUNT: list[str | None] = [None]


def base_home() -> Path:
    """Gemeinsamer Datenordner: %LOCALAPPDATA%\\TRAID (Windows) bzw. ~/.local/share/traid.

    Hier liegen die Konten (Unterordner ``konten``), der gemeinsame Kurs-Zwischenspeicher und die Update-Prüfung."""
    override = os.environ.get("TRAID_HOME")
    if override:
        base = Path(override)
    elif sys.platform.startswith("win"):
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "TRAID"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "traid"
    (base / "logs").mkdir(parents=True, exist_ok=True)
    return base


def active_account() -> str | None:
    """Kennung des Kontos, mit dem dieser Programmlauf arbeitet (None = ohne Konten, wie bis Version 2.2)."""
    return _ACTIVE_ACCOUNT[0] or os.environ.get("TRAID_ACCOUNT") or None


def set_active_account(account_id: str | None) -> None:
    if account_id is not None and not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,40}", account_id):
        raise ValueError(f"Ungültige Konto-Kennung: {account_id!r}")
    _ACTIVE_ACCOUNT[0] = account_id


def app_home() -> Path:
    """Datenordner des aktiven Kontos: Einstellungen, Kassenbuch, Berichte, PIN, Protokolle.

    Ohne aktives Konto (Tests, Kommandozeile ohne ``--konto``) ist es der gemeinsame Ordner – wie bis Version 2.2."""
    home = base_home()
    account = active_account()
    if account:
        home = home / ACCOUNTS_DIR / account
    for sub in ("data", "logs", "backups"):
        (home / sub).mkdir(parents=True, exist_ok=True)
    return home


def settings_path() -> Path:
    return app_home() / "settings.json"


def load_config(path: str | Path | None = None) -> AppConfig:
    path = Path(path) if path else settings_path()
    if not path.exists():
        return AppConfig()
    with open(path, encoding="utf-8") as fh:
        cfg = config_from_dict(json.load(fh))
    notes = migrate_config(cfg, retire=_account_ready(path))
    if notes:                                   # Umstellung gleich speichern und einmal im Verlauf melden
        save_config(cfg, path)
        cfg._notes = notes
    return cfg


def _account_ready(path: Path) -> bool:
    """Eingerichtetes Konto (Assistent fertig)? Nur dort wurde eine Stufe bewusst gewählt."""
    meta = path.parent / "konto.json"
    try:
        return not json.loads(meta.read_text(encoding="utf-8")).get("needs_setup", True)
    except (OSError, ValueError):
        return False


def save_config(cfg: AppConfig, path: str | Path | None = None) -> Path:
    path = Path(path) if path else settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(cfg.to_dict(), fh, indent=2, ensure_ascii=False)
    os.replace(tmp, path)
    return path
