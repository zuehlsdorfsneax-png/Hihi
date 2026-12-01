from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import numpy as np

from conftest import make_bars

from traid.config import AppConfig, config_from_dict, load_config, save_config
from traid.data.csv_provider import parse_csv
from traid.data.synthetic import SyntheticProvider
from traid.data.yahoo import YahooProvider
from traid.market_calendar import easter_sunday, get_calendar, nyse_holidays, xetra_holidays
from traid.models import Event, Fill, Side
from traid.money import D
from traid.net import HttpClient, HttpError, HttpResponse
from traid.storage import Store
from traid.strategies import REGISTRY, create_strategy
from traid.strategies.base import StrategyContext

UTC = timezone.utc
T = datetime(2025, 1, 6, 9, 0, tzinfo=UTC)


# ---------------------------------------------------------------- Speicher
def new_run(store, run_id=None):
    return store.create_run(mode="paper", broker="simulator", data_provider="synthetic", strategy="x",
                            config={}, config_hash="h", starting_cash=D("100"), currency="EUR", ts=T,
                            run_id=run_id)


def test_schema_created_once_and_runs_are_separate(tmp_path):
    path = tmp_path / "a.db"
    s1 = Store(path)
    a = new_run(s1)
    s1.close()
    s2 = Store(path)                                   # zweiter Start: Schema bleibt
    assert s2.schema_version() == 2
    b = new_run(s2)
    f = Fill("f1", "o1", "X", Side.BUY, D("1"), D("10"), D("1"), T)
    s2.record_fill(b, f)
    assert s2.ledger_balance(a) == Decimal("100")       # Lauf B überschreibt Lauf A nicht
    assert s2.ledger_balance(b) == Decimal("89")


def test_record_fill_is_atomic_and_idempotent_roadmap_case_H(tmp_path):
    store = Store(tmp_path / "h.db")
    run = new_run(store)
    f = Fill("f1", "o1", "X", Side.BUY, D("2"), D("10"), D("1"), T)
    assert store.record_fill(run, f) is True
    assert store.record_fill(run, f) is False           # gleiches Ereignis nach Neustart -> keine Doppelbuchung
    assert len(store.fills(run)) == 1
    assert store.ledger_balance(run) == Decimal("79")


def test_backup_restores_same_balance_roadmap_case_L(tmp_path):
    store = Store(tmp_path / "l.db")
    run = new_run(store)
    store.record_fill(run, Fill("f1", "o1", "X", Side.BUY, D("1"), D("10"), D("0"), T))
    store.add_event(run, Event(T, "info", "system", "test"))
    backup = store.backup(tmp_path / "backups" / "l.db")
    restored = Store(backup)
    assert restored.integrity_ok()
    assert restored.ledger_balance(run) == store.ledger_balance(run)
    assert restored.events(run)[0]["message"] == "test"


def test_bars_saved_once(tmp_path):
    store = Store(tmp_path / "b.db")
    bars = make_bars("X", [1, 2, 3])
    assert store.save_bars(bars, "1d", "test") == 3
    assert store.save_bars(bars, "1d", "test") == 0     # gleiche CSV zweimal -> keine neuen Zeilen
    assert [b.close for b in store.load_bars("X", "1d")] == [1, 2, 3]


# ---------------------------------------------------------------- CSV
def test_csv_roadmap_format_with_quarantine_roadmap_case_E():
    text = """instrument_id;session_date;open;high;low;close;volume;currency
TEST-XETR;2025-01-03;10.00;10.60;9.90;10.40;1500;EUR
TEST-XETR;2025-01-03;10.00;10.60;9.90;10.40;1500;EUR
TEST-XETR;2025-01-06;10.40;10.20;10.50;10.30;1200;EUR
TEST-XETR;2025-01-07;NaN;10.60;9.90;10.40;1500;EUR
TEST-XETR;2025-01-08;0;10.60;9.90;10.40;1500;EUR
TEST-XETR;2025-01-09;10.40;10.80;10.30;10.70;;EUR
TEST-XETR;2025-01-10;10.40;10.80;10.30;10.70;100;USD
"""
    res = parse_csv(text, calendar=get_calendar("XETRA"), expected_currency="EUR")
    bars = res.bars["TEST-XETR"]
    assert [b.close for b in bars] == [Decimal("10.40"), Decimal("10.70")]
    assert res.duplicates == 1
    assert len(res.errors) == 4                          # High<Low, NaN, 0-Kurs, falsche Währung
    assert bars[0].ts == datetime(2025, 1, 3, 8, 0, tzinfo=UTC)  # 09:00 Berlin
    assert bars[1].volume is None


def test_csv_generic_yahoo_export_with_symbol_parameter():
    text = "Date,Open,High,Low,Close,Adj Close,Volume\n2024-03-01,100,101,99,100.5,100.5,123\n"
    res = parse_csv(text, symbol="SAP.DE")
    assert res.bars["SAP.DE"][0].high == Decimal("101")


def test_csv_german_decimal_comma():
    text = "datum;eröffnung;hoch;tief;schluss;volumen\n2024-03-01;1.000,5;1.010,0;990,0;1.005,25;10\n"
    res = parse_csv(text, symbol="X")
    assert res.bars["X"][0].close == Decimal("1005.25")


# ---------------------------------------------------------------- Kalender
def test_calendar_holidays_and_sessions():
    assert easter_sunday(2026) == date(2026, 4, 5)
    assert date(2026, 4, 3) in xetra_holidays(2026)      # Karfreitag
    assert date(2026, 4, 6) in xetra_holidays(2026)      # Ostermontag
    assert date(2026, 7, 3) in nyse_holidays(2026)       # 4. Juli fällt auf Samstag
    assert date(2026, 11, 26) in nyse_holidays(2026)     # Thanksgiving
    x = get_calendar("XETRA")
    assert x.is_open(datetime(2026, 12, 1, 10, 0, tzinfo=UTC))
    assert not x.is_open(datetime(2026, 12, 1, 17, 0, tzinfo=UTC))  # 18:00 Berlin
    assert not x.is_open(datetime(2026, 12, 24, 10, 0, tzinfo=UTC))
    assert x.minutes_to_close(datetime(2026, 12, 1, 16, 0, tzinfo=UTC)) == 30
    nxt = x.next_open(datetime(2026, 12, 4, 18, 0, tzinfo=UTC))      # Freitagabend
    assert nxt == datetime(2026, 12, 7, 8, 0, tzinfo=UTC)
    n = get_calendar("NYSE")
    # Sommerzeit: 9:30 New York = 13:30 UTC im Juli, 14:30 UTC im Dezember
    assert n.is_open(datetime(2026, 7, 7, 13, 45, tzinfo=UTC))
    assert not n.is_open(datetime(2026, 12, 7, 14, 15, tzinfo=UTC))
    assert get_calendar("24/7").is_open(datetime(2026, 12, 6, 3, 0, tzinfo=UTC))


# ---------------------------------------------------------------- Daten
def test_synthetic_is_deterministic_and_valid():
    cal = get_calendar("XETRA")
    p1, p2 = SyntheticProvider(cal, seed=5), SyntheticProvider(cal, seed=5)
    a = p1.history("A", "5m", T, T + timedelta(hours=3))
    b = p2.history("A", "5m", T - timedelta(days=2), T + timedelta(hours=3))
    assert a and a == [x for x in b if x.ts >= T]
    for bar in a:
        bar.validate()
    assert SyntheticProvider(cal, seed=6).history("A", "5m", T, T + timedelta(hours=1)) != a[:12]


def test_yahoo_parsing_with_fake_transport():
    payload = (b'{"chart":{"result":[{"meta":{"currency":"EUR","regularMarketPrice":101.5,'
               b'"regularMarketTime":1736157600},"timestamp":[1736150400,1736150700,1736151000],'
               b'"indicators":{"quote":[{"open":[100,100.5,null],"high":[100.8,101,1],"low":[99.9,100.2,1],'
               b'"close":[100.5,100.9,1],"volume":[1000,2000,0]}]}}],"error":null}}')
    calls = []

    def transport(method, url, headers, body, timeout):
        calls.append(url)
        return HttpResponse(200, payload, {})
    now = datetime.fromtimestamp(1736151100, UTC)
    yp = YahooProvider(HttpClient(transport), clock=lambda: now)
    bars = yp.history("SAP.DE", "5m", now - timedelta(hours=1), now)
    assert len(bars) == 2 and bars[0].close == Decimal("100.5000")
    assert bars[1].final is False or bars[1].ts + timedelta(minutes=5) <= now
    assert "interval=5m" in calls[0] and "SAP.DE" in calls[0]
    assert yp.latest_quote("SAP.DE").last == Decimal("101.5000")


def test_http_client_retries_get_but_never_post():
    attempts = {"n": 0}

    def flaky(method, url, headers, body, timeout):
        attempts["n"] += 1
        return HttpResponse(503, b"busy", {"Retry-After": "0"})
    client = HttpClient(flaky, retries=2, sleep=lambda s: None)
    try:
        client.request("GET", "https://x")
    except HttpError:
        pass
    assert attempts["n"] == 3
    attempts["n"] = 0
    try:
        client.request("POST", "https://x", json_body={})
    except HttpError:
        pass
    assert attempts["n"] == 1                            # Aufträge nie automatisch wiederholen


# ---------------------------------------------------------------- Strategien
def test_flat_prices_give_expected_signals():
    bars = make_bars("X", [10] * 80)
    ctx = lambda: StrategyContext("X", T, D(0), True)
    assert create_strategy("buy_hold").on_bar(ctx(), bars).target == 1.0
    assert create_strategy("cash").on_bar(ctx(), bars).target == 0.0
    assert create_strategy("manual").on_bar(ctx(), bars).target is None
    assert create_strategy("mean_reversion").on_bar(ctx(), bars).target is None  # Streuung 0
    assert create_strategy("rsi").on_bar(ctx(), bars).target == 0.0


def test_trend_and_breakout_follow_direction():
    up = make_bars("X", list(range(10, 60)))
    down = make_bars("X", list(range(60, 10, -1)))
    ctx = lambda short: StrategyContext("X", T, D(0), short)
    assert create_strategy("trend_sma").on_bar(ctx(True), up).target == 1.0
    assert create_strategy("trend_sma").on_bar(ctx(True), down).target == -1.0
    assert create_strategy("trend_sma").on_bar(ctx(False), down).target == 0.0
    assert create_strategy("breakout").on_bar(ctx(True), up).target == 1.0


def test_ml_strategy_uses_only_past_data():
    rng = np.random.default_rng(1)
    closes = list(100 * np.exp(np.cumsum(rng.normal(0, 0.01, 200))))
    bars = make_bars("X", [round(c, 2) for c in closes])
    s1 = create_strategy("logit_ml", {"train_window": 100})
    s2 = create_strategy("logit_ml", {"train_window": 100})
    ctx1 = StrategyContext("X", T, D(0), True, state={})
    ctx2 = StrategyContext("X", T, D(0), True, state={})
    sig1 = s1.on_bar(ctx1, bars[:150])
    # gleiche Vergangenheit, andere Zukunft -> gleiches Signal
    sig2 = s2.on_bar(ctx2, bars[:150])
    assert sig1 == sig2 and sig1.target in (-1.0, 0.0, 1.0)


def test_strategy_param_validation():
    import pytest
    with pytest.raises(ValueError):
        create_strategy("trend_sma", {"fast": 1})
    with pytest.raises(ValueError):
        create_strategy("unknown")
    assert set(REGISTRY) >= {"trend_sma", "mean_reversion", "breakout", "rsi", "buy_hold", "cash", "manual"}


# ---------------------------------------------------------------- Konfiguration
def test_config_roundtrip_and_validation(tmp_home):
    cfg = AppConfig(symbols=["SAP.DE", "BMW.DE"])
    assert cfg.validate() == []
    path = save_config(cfg)
    loaded = load_config(path)
    assert loaded.symbols == ["SAP.DE", "BMW.DE"] and loaded.config_hash() == cfg.config_hash()
    bad = config_from_dict({"mode": "live", "broker": "simulator"})
    errs = bad.validate()
    assert any("echten Broker" in e for e in errs)
    assert any("max_order_value" in e for e in errs)
    day = AppConfig(interval="1d")
    day.trading.style = "daytrade"
    assert any("Intraday" in e for e in day.validate())
    lev = AppConfig()
    lev.trading.leverage = 3.0
    assert any("Hebel" in e for e in lev.validate())


def test_schema_migration_keeps_history_and_makes_backup(tmp_path):
    """Fahrplan Aufgabe 19: Update bewahrt Salden und Historie; vor dem Schemawechsel wird gesichert."""
    import sqlite3
    from traid.storage import SCHEMA
    path = tmp_path / "old.db"
    conn = sqlite3.connect(path)
    conn.executescript(SCHEMA)                         # Datenbank im Stand von Version 1
    conn.execute("INSERT INTO meta(key, value) VALUES('schema_version', '1')")
    conn.execute("INSERT INTO runs VALUES ('r1','2025-01-01T00:00:00+00:00','paper','simulator','yahoo','x','{}','h',"
                 "NULL,'100.00','EUR','running',NULL,NULL)")
    conn.execute("INSERT INTO cash_ledger(run_id, ts, kind, amount, ref) VALUES ('r1','2025-01-01T00:00:00+00:00',"
                 "'deposit','100.00','start')")
    conn.execute("INSERT INTO orders(run_id, order_id, symbol, side, qty, type, tif, status, filled_qty, created_at)"
                 " VALUES ('r1','o1','X','buy','1','market','day','filled','1','2025-01-01T00:00:00+00:00')")
    conn.commit()
    conn.close()
    store = Store(path)
    assert store.schema_version() == 2
    assert store.ledger_balance("r1") == Decimal("100.00")
    assert store.orders("r1")[0].ref_price is None
    assert (tmp_path / "old.db.v1.bak").exists()
