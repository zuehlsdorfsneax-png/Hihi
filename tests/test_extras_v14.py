"""Zusatzfunktionen 1.4: PIN, Steuer, Sparplan, Benachrichtigung, Berichte, Suche, Updates, Vergleichsdepots."""
from __future__ import annotations

import pytest

from traid import pin as pinlib
from traid.config import AppConfig, AutopilotConfig, effective_config


# ---------------------------------------------------------------------------------------------- PIN
def test_pin_set_verify_and_lockout(tmp_path, monkeypatch):
    assert not pinlib.has_pin(tmp_path)
    assert pinlib.verify("", tmp_path)                      # ohne PIN ist alles erlaubt
    with pytest.raises(pinlib.PinError):
        pinlib.set_pin("12", home=tmp_path)                 # zu kurz
    with pytest.raises(pinlib.PinError):
        pinlib.set_pin("1234", home=tmp_path)               # zu leicht
    with pytest.raises(pinlib.PinError):
        pinlib.set_pin("abcd", home=tmp_path)               # keine Ziffern
    pinlib.set_pin("4711", home=tmp_path)
    assert pinlib.has_pin(tmp_path)
    assert "4711" not in (tmp_path / "pin.json").read_text()  # nur Hash gespeichert
    assert pinlib.verify("4711", tmp_path)
    for _ in range(pinlib.MAX_TRIES):
        assert not pinlib.verify("0000", tmp_path)
    assert pinlib.locked_for(tmp_path) > 0
    with pytest.raises(pinlib.PinError):
        pinlib.verify("4711", tmp_path)                     # gesperrt – auch mit richtiger PIN
    import time
    monkeypatch.setattr(time, "time", lambda: 10 ** 12)
    assert pinlib.verify("4711", tmp_path)


def test_pin_change_and_clear(tmp_path):
    pinlib.set_pin("4711", home=tmp_path)
    with pytest.raises(pinlib.PinError):
        pinlib.set_pin("8642", old_pin="9999", home=tmp_path)
    pinlib.set_pin("8642", old_pin="4711", home=tmp_path)
    assert pinlib.verify("8642", tmp_path) and not pinlib.verify("4711", tmp_path)
    with pytest.raises(pinlib.PinError):
        pinlib.clear_pin("4711", tmp_path)
    pinlib.clear_pin("8642", tmp_path)
    assert not pinlib.has_pin(tmp_path)


# ---------------------------------------------------------------------------------------------- Konfiguration
def test_legacy_hash_matches_version_131():
    """Vor dem Update begonnene Testläufe müssen fortsetzbar bleiben (Hashes aus Version 1.3.1)."""
    c = AppConfig()
    c2 = AppConfig(autopilot=AutopilotConfig(assets=["aktien_etf", "krypto"], protection=0.2))
    assert c.legacy_hash() == "6d023d8e36e27018"
    assert effective_config(c).legacy_hash() == "230b56ff1ed8ddf2"
    # Körbe mit Krypto nutzen ab 1.6 absichtlich die Supertrend-Regel (neuer Hash, Lauf beginnt neu)
    assert effective_config(c2).strategy.name == "supertrend"
    assert effective_config(c2).legacy_hash() != "1057b2ef257fc787"
    assert effective_config(c).matches_hash("230b56ff1ed8ddf2")


def test_display_settings_do_not_change_trading_hash():
    a, b = AppConfig(), AppConfig()
    b.theme, b.ui_expert = "dark", True
    b.tax.church_rate = 0.09
    b.notify.channel = "ntfy"
    b.savings.amount = 50
    assert a.config_hash() == b.config_hash()
    b.risk.max_drawdown_pct = 0.3
    assert a.config_hash() != b.config_hash()


# ---------------------------------------------------------------------------------------------- Steuer
from datetime import datetime, timezone
from decimal import Decimal

from traid.tax import TaxCalculator, classify


def _fill(ts, symbol, side, qty, price, fee="0"):
    return {"ts": ts.isoformat(), "symbol": symbol, "side": side, "qty": str(qty), "price": str(price), "fee": fee}


def _t(y, m=1, d=2):
    return datetime(y, m, d, 12, tzinfo=timezone.utc)


def test_tax_simple_gain_with_fees_and_soli():
    fills = [_fill(_t(2026), "SAP.DE", "buy", 10, 100, "1"), _fill(_t(2026, 6), "SAP.DE", "sell", 10, 150, "1")]
    r = TaxCalculator(allowance=0).compute(fills, [])
    y = r.year(2026)
    assert y.aktien_gewinne == Decimal("498.00")
    assert y.kapest == Decimal("124.50") and y.soli == Decimal("6.85") and y.steuer == Decimal("131.35")
    # mit Pauschbetrag 1.000 €: steuerfrei
    assert TaxCalculator().compute(fills, []).year(2026).steuer == 0


def test_tax_church_tax_formula():
    fills = [_fill(_t(2026), "SAP.DE", "buy", 10, 100), _fill(_t(2026, 6), "SAP.DE", "sell", 10, 200)]
    y = TaxCalculator(allowance=0, church_rate=0.09).compute(fills, []).year(2026)
    assert y.kapest == Decimal("244.50")          # 1000 / 4,09
    assert y.kirchensteuer == Decimal("22.01") and y.soli == Decimal("13.45")


def test_tax_fifo_not_average_cost():
    fills = [_fill(_t(2026), "SAP.DE", "buy", 1, 100), _fill(_t(2026, 2), "SAP.DE", "buy", 1, 200),
             _fill(_t(2026, 3), "SAP.DE", "sell", 1, 250)]
    assert TaxCalculator(allowance=0).compute(fills, []).year(2026).aktien_gewinne == Decimal("150.00")


def test_tax_loss_pots_and_partial_exemption():
    # Aktienverlust 300 darf ETF-Gewinn 1.000 (davon 30 % steuerfrei) NICHT mindern
    fills = [_fill(_t(2026), "SAP.DE", "buy", 1, 1000), _fill(_t(2026, 3), "SAP.DE", "sell", 1, 700),
             _fill(_t(2026), "EUNL.DE", "buy", 10, 100), _fill(_t(2026, 3), "EUNL.DE", "sell", 10, 200)]
    y = TaxCalculator(allowance=0).compute(fills, []).year(2026)
    assert y.teilfreistellung == Decimal("300.00") and y.steuerpflichtig == Decimal("700.00")
    assert y.verlust_aktien_rest == Decimal("300.00")
    # Fondsverlust 500 darf Aktiengewinn 800 mindern
    fills = [_fill(_t(2026), "SAP.DE", "buy", 1, 200), _fill(_t(2026, 3), "SAP.DE", "sell", 1, 1000),
             _fill(_t(2026), "EUNH.DE", "buy", 10, 100), _fill(_t(2026, 3), "EUNH.DE", "sell", 10, 50)]
    y = TaxCalculator(allowance=0).compute(fills, []).year(2026)
    assert y.steuerpflichtig == Decimal("300.00")


def test_tax_loss_carry_forward_and_split():
    fills = [_fill(_t(2025), "SAP.DE", "buy", 1, 1000), _fill(_t(2025, 3), "SAP.DE", "sell", 1, 600),
             _fill(_t(2026), "SAP.DE", "buy", 1, 100), _fill(_t(2026, 6), "SAP.DE", "sell", 2, 300)]
    ledger = [{"ts": _t(2026, 3).isoformat(), "kind": "split", "amount": "0", "ref": "SAP.DE|x|2"}]
    r = TaxCalculator(allowance=0).compute(fills, ledger)
    assert r.year(2025).verlust_aktien_rest == Decimal("400.00") and r.year(2025).steuer == 0
    y = r.year(2026)
    assert y.aktien_gewinne == Decimal("500.00")              # 2 × 300 − 100 nach Split 2:1
    assert y.steuerpflichtig == Decimal("100.00")             # 500 − 400 Vortrag


def test_tax_crypto_holding_period_and_dividends():
    fills = [_fill(_t(2024), "BTC-EUR", "buy", 1, 1000), _fill(_t(2025, 6), "BTC-EUR", "sell", Decimal("0.5"), 4000),
             _fill(_t(2025, 7), "BTC-EUR", "buy", 1, 1000), _fill(_t(2025, 9), "BTC-EUR", "sell", Decimal("1.5"), 2000)]
    ledger = [{"ts": _t(2025, 5).isoformat(), "kind": "dividend", "amount": "100", "ref": "EUNL.DE|x"},
              {"ts": _t(2025, 5).isoformat(), "kind": "interest", "amount": "-5", "ref": "d"}]
    y = TaxCalculator(allowance=0).compute(fills, ledger).year(2025)
    assert y.privat_steuerfrei == Decimal("1500.00") + Decimal("500.00")     # beide Teile des ersten Loses
    assert y.privat_kurzfristig == Decimal("1000.00")                       # zweites Los nach 2 Monaten
    assert y.dividenden == Decimal("100") and y.teilfreistellung == Decimal("30.00")
    assert y.steuerpflichtig == Decimal("70.00")                            # Krypto nicht in Abgeltungsteuer
    assert classify("4GLD.DE") == "privat" and classify("XEON.DE") == "fonds" and classify("BMW.DE") == "aktie"


def test_tax_latent_on_open_positions():
    fills = [_fill(_t(2026), "SAP.DE", "buy", 10, 100)]
    r = TaxCalculator(allowance=0).compute(fills, [], {"SAP.DE": Decimal("200")}, now=_t(2026, 6))
    assert r.unrealized == Decimal("1000.00") and r.latent == Decimal("263.75")   # 250 + 13,75 Soli


# ---------------------------------------------------------------------------------------------- Sparplan
from test_engine import cfg_for, engine  # noqa: E402

from traid.engine import TradingEngine  # noqa: E402
from traid.factory import make_calendar, make_sim_broker  # noqa: E402
from traid.money import D  # noqa: E402
from traid.storage import Store  # noqa: E402
from traid.strategies import create_strategy  # noqa: E402

UTC = timezone.utc


def _paper(clock, store, amount=50.0, day=1):
    cfg = AppConfig(mode="paper", symbols=["X"], interval="1d", starting_cash=1000.0, fee_profile="zero",
                    market="XETRA")
    cfg.autopilot.enabled = False
    cfg.savings.amount, cfg.savings.day = amount, day
    cal = make_calendar(cfg)
    return TradingEngine(cfg, make_sim_broker(cfg, cal), None, create_strategy("manual"), store=store, calendar=cal,
                         clock=lambda: clock["now"])


def test_savings_plan_paper_monthly_and_idempotent():
    store = Store()
    clock = {"now": datetime(2026, 11, 20, 10, tzinfo=UTC)}
    eng = _paper(clock, store)
    run = eng.start_run()
    eng._maybe_savings(clock["now"])
    assert eng.broker.acct.deposits == D("1000.00")            # nach dem Spartag gestartet -> erst nächster Monat
    clock["now"] = datetime(2026, 12, 1, 9, tzinfo=UTC)
    eng._maybe_savings(clock["now"])
    eng._maybe_savings(clock["now"])                          # zweiter Aufruf bucht nicht doppelt
    assert eng.broker.acct.deposits == D("1050.00") and eng.broker.acct.cash == D("1050.00")
    assert eng.broker.account().net_pnl == 0                  # Einzahlung ist kein Gewinn
    # Neustart im selben Monat: Kassenbuch verhindert eine zweite Buchung
    eng2 = _paper(clock, store)
    eng2.resume_run(run)
    eng2.state = eng2.state.RUNNING
    eng2._maybe_savings(clock["now"])
    assert eng2.broker.acct.deposits == D("1050.00")
    clock["now"] = datetime(2027, 1, 4, 9, tzinfo=UTC)
    eng2._maybe_savings(clock["now"])
    assert eng2.broker.acct.deposits == D("1100.00")
    assert [r["ref"] for r in store.ledger(run) if r["ref"].startswith("sparplan")] == ["sparplan:2026-12",
                                                                                         "sparplan:2027-01"]


def test_savings_topup_only_when_fees_are_small():
    store = Store()
    clock = {"now": datetime(2026, 12, 1, 9, tzinfo=UTC)}
    eng = _paper(clock, store)
    eng.fee_profile = __import__("traid.fees", fromlist=["get_fee_profile"]).get_fee_profile("trade_republic")
    assert not eng._topup_ok(D("150"))                        # ohne eingezahlte Rate: normale Schwelle
    eng._savings_budget = D("200")
    assert not eng._topup_ok(D("50"))                         # 1 € Gebühr auf 50 € = 2 % -> warten
    assert eng._topup_ok(D("150"))
    assert not eng._topup_ok(D("250"))                        # mehr als die Rate: normale Schwelle
    eng.cfg.savings.amount = 0
    assert not eng._topup_ok(D("150"))                        # ohne Sparplan: normale Umschicht-Schwelle


def test_savings_plan_raises_broker_budget_persistently(tmp_path):
    store = Store(tmp_path / "s.db")
    cfg = cfg_for(mode="broker_paper", trading__capital_limit=100.0)
    cfg.savings.amount = 25.0
    eng = engine(cfg, create_strategy("manual"), store=store)
    eng.start_run()
    eng._run_started = datetime(2026, 11, 1, tzinfo=UTC)
    eng._maybe_savings(datetime(2026, 12, 2, 9, tzinfo=UTC))
    assert eng.risk.capital_limit == D("125")
    eng2 = engine(cfg, create_strategy("manual"), store=store)
    assert eng2.risk.capital_limit == D("125")                # nach Neustart nicht vergessen
    eng2.start_run()
    eng2._run_started = datetime(2026, 11, 1, tzinfo=UTC)
    eng2._maybe_savings(datetime(2026, 12, 3, 9, tzinfo=UTC))
    assert eng2.risk.capital_limit == D("125")                # gleicher Monat: keine zweite Erhöhung


# ---------------------------------------------------------------------------------------------- Benachrichtigung
import json as _json  # noqa: E402

from traid.models import Event  # noqa: E402
from traid.net import HttpClient, HttpResponse  # noqa: E402
from traid.notify import Message, Notifier, NtfyChannel, TelegramChannel, random_topic  # noqa: E402


class Collect:
    name = "test"

    def __init__(self):
        self.sent = []

    def send(self, msg):
        self.sent.append(msg)


def _ev(level, category, message, data=None):
    return Event(datetime(2026, 12, 1, tzinfo=UTC), level, category, message, data or {})


def test_notifier_filters_dedups_and_limits():
    cfg = AppConfig()
    cfg.notify.channel = "ntfy"
    ch = Collect()
    now = {"t": 0.0}
    n = Notifier(cfg, channel=ch, start_thread=False, clock=lambda: now["t"])
    n.on_event(_ev("trade", "fill", "Ausgeführt: Kauf 1 SAP.DE @ 200"))
    n.on_event(_ev("trade", "fill", "Ausgeführt: Kauf 1 SAP.DE @ 200"))      # doppelt -> einmal
    n.on_event(_ev("info", "strategy", "Signal …"))                         # unwichtig -> nichts
    n.on_event(_ev("error", "system", "Start fehlgeschlagen"))
    n.on_event(_ev("info", "system", "Tagesbericht", {"kind": "daily_report", "day": "2026-12-01", "equity": "1010",
                                                       "day_pnl": "10", "total_pnl": "10", "currency": "EUR",
                                                       "problems": []}))
    msgs = [n._queue.get_nowait() for _ in range(n._queue.qsize())]
    assert [m.title for m in msgs] == ["TRAID: Kauf", "TRAID: Fehler", "TRAID Tagesbericht 2026-12-01"]
    assert "Keine Probleme" in msgs[2].text and "+10,00" in msgs[2].text
    cfg.notify.trades = False
    assert n.message_for(_ev("trade", "fill", "Ausgeführt: Verkauf")) is None
    for i in range(100):                                                     # Obergrenze pro Stunde
        n.push(Message("x", str(i)))
    assert len(n._sent) == 30
    now["t"] = 4000
    assert n.push(Message("x", "neu"))


def test_ntfy_and_telegram_requests():
    calls = []

    def transport(method, url, headers, body, timeout):
        calls.append((method, url, _json.loads(body) if body else None))
        if "getUpdates" in url:
            return HttpResponse(200, _json.dumps({"result": [{"message": {"chat": {"id": 42, "first_name": "Max"}}}]})
                                .encode(), {})
        return HttpResponse(200, b"{}", {})

    http = HttpClient(transport)
    NtfyChannel("https://ntfy.sh/", "traid-abc123", http).send(Message("Kauf ä", "Text ü", 4, ("tag",)))
    assert calls[-1][1] == "https://ntfy.sh/" and calls[-1][2]["topic"] == "traid-abc123"
    assert calls[-1][2]["title"] == "Kauf ä" and calls[-1][2]["priority"] == 4
    tg = TelegramChannel("123:ABC", "42", http)
    tg.send(Message("Titel", "Text"))
    assert calls[-1][1].endswith("/bot123:ABC/sendMessage") and calls[-1][2]["chat_id"] == "42"
    assert tg.find_chats() == [("42", "Max")]
    with pytest.raises(ValueError):
        NtfyChannel("", "kurz")
    assert random_topic().startswith("traid-") and len(random_topic()) == 18


# ---------------------------------------------------------------------------------------------- Wochen-/Monatsbericht
from datetime import date, timedelta  # noqa: E402

from traid.models import Fill, Side  # noqa: E402
from traid.report_period import monthly_returns, period_return, write_period_report  # noqa: E402


def _demo_run(store):
    t0 = datetime(2026, 10, 1, 8, tzinfo=UTC)
    run = store.create_run(mode="paper", broker="simulator", data_provider="yahoo", strategy="Autopilot",
                           config={}, config_hash="h", starting_cash=D("1000"), currency="EUR", ts=t0)
    eq = D("1000")
    for i in range(70):
        ts = t0 + timedelta(days=i)
        eq = eq * (D("1.002") if i % 5 else D("0.995"))
        if ts.date() == date(2026, 11, 2):
            store.add_ledger(run, ts, "deposit", D("100"), "sparplan:2026-11", "Sparplan")
            eq += 100
        store.add_equity(run, ts, eq, eq, 0, 0, 0)
    store.record_fill(run, Fill("f1", "o1", "EUNL.DE", Side.BUY, D("2"), D("100"), D("1"), t0 + timedelta(days=33)))
    return run


def test_period_reports_html(tmp_path, monkeypatch):
    monkeypatch.setenv("TRAID_HOME", str(tmp_path))
    store = Store()
    run = _demo_run(store)
    path, a = write_period_report(store, run, AppConfig(), "monat", date(2026, 11, 15))
    text = path.read_text(encoding="utf-8")
    assert path.name == "monat-2026-11.html" and "Monatsbericht Nov 2026" in text
    assert a["flow"] == D("100") and len(a["fills"]) == 1
    assert "<svg" in text and "Okt" in text and "Rendite je Monat" in text and "Steuern 2026" in text
    assert a["result"] == a["equity_end"] - a["equity_start"] - D("100")          # Einzahlung ist kein Gewinn
    path, a = write_period_report(store, run, AppConfig(), "woche", date(2026, 11, 4))
    assert path.name == "woche-2026-W45.html" and a["from"] == date(2026, 11, 2)
    months = monthly_returns(store.equity_curve(run), store.ledger(run), D("1000"))
    assert [(y, m) for y, m, _ in months] == [(2026, 10), (2026, 11), (2026, 12)]
    assert period_return(D("100"), D("110"), D("0")) == D("0.1")
    assert period_return(D("0"), D("0"), D("0")) is None


# ---------------------------------------------------------------------------------------------- Updates, Suche
from traid import updates  # noqa: E402
from traid.data.search import check_symbol, search  # noqa: E402


def test_update_check(tmp_path):
    def transport(method, url, headers, body, timeout):
        payload = {"tag_name": "v9.0.0", "html_url": "https://github.com/x/releases/tag/v9.0.0", "body": "Neu",
                   "assets": [{"name": "TRAID-Setup-9.0.0.exe", "browser_download_url": "https://x/setup.exe"}]}
        return HttpResponse(200, _json.dumps(payload).encode(), {})
    info, msg = updates.check(tmp_path, HttpClient(transport), force=True)
    assert info.version == "9.0.0" and info.setup_url == "https://x/setup.exe" and "Neue Version" in msg
    info, msg = updates.check(tmp_path, HttpClient(transport))
    assert info is None and "schon geprüft" in msg                 # höchstens einmal am Tag
    missing = HttpClient(lambda *a: HttpResponse(404, b"{}", {}))
    assert updates.check(tmp_path, missing, force=True)[0] is None
    assert updates.is_newer("1.10.0", "1.9.3") and not updates.is_newer("1.4.0", "1.4.0")


def test_symbol_search_prefers_euro_listings():
    def transport(method, url, headers, body, timeout):
        if "search" in url:
            quotes = [{"symbol": "AAPL", "exchange": "NMS", "exchDisp": "NASDAQ", "quoteType": "EQUITY",
                       "longname": "Apple Inc."},
                      {"symbol": "APC.DE", "exchange": "GER", "exchDisp": "XETRA", "quoteType": "EQUITY",
                       "shortname": "APPLE INC."},
                      {"symbol": "^NDX", "exchange": "NIM", "quoteType": "INDEX", "shortname": "Nasdaq"}]
            return HttpResponse(200, _json.dumps({"quotes": quotes}).encode(), {})
        payload = {"chart": {"result": [{"meta": {"currency": "EUR", "longName": "Apple Inc."},
                                         "indicators": {"quote": [{"close": [200.0, None, 210.5]}]}}]}}
        return HttpResponse(200, _json.dumps(payload).encode(), {})
    http = HttpClient(transport)
    hits = search("Apple", http)
    assert [h.symbol for h in hits] == ["APC.DE", "AAPL"] and hits[0].tax_kind == "aktie"
    info = check_symbol("APC.DE", http)
    assert info["currency"] == "EUR" and info["last"] == 210.5 and info["days"] == 2


def test_custom_assets_and_new_classes_in_autopilot():
    cfg = AppConfig()
    cfg.autopilot.assets = ["aktien_etf", "tech", "eigene"]
    cfg.custom_assets = [{"symbol": "APC.DE", "name": "Apple", "exchange": "XETRA", "tax_kind": "aktie"}]
    eff = effective_config(cfg)
    assert eff.symbols == ["EUNL.DE", "IS3N.DE", "SXRV.DE", "APC.DE"]
    assert eff.strategy.params.get("aggressive") == 1
    from traid.tax import from_config
    assert from_config(cfg).custom == {"APC.DE": "aktie"}


# ---------------------------------------------------------------------------------------------- Vergleichsdepots
from traid.data.shared import SharedProvider  # noqa: E402
from traid.models import Bar  # noqa: E402


class CountingProvider:
    name = "count"
    notice = ""

    def __init__(self):
        self.calls = 0

    def history(self, symbol, interval, start, end):
        self.calls += 1
        out, t = [], start.replace(hour=0, minute=0, second=0, microsecond=0)
        while t <= end:
            out.append(Bar(symbol, t, D(1), D(1), D(1), D(1), 0))
            t += timedelta(days=1)
        return out


def test_shared_provider_caches_overlapping_requests():
    inner = CountingProvider()
    clock = {"t": 0.0}
    sp = SharedProvider(inner, ttl=60, clock=lambda: clock["t"])
    end = datetime(2026, 12, 1, tzinfo=UTC)
    long = sp.history("X", "1d", end - timedelta(days=400), end)
    short = sp.history("X", "1d", end - timedelta(days=3), end + timedelta(seconds=30))
    assert inner.calls == 1 and len(long) == 401 and len(short) == 4
    clock["t"] = 120                                                     # abgelaufen -> neu holen
    sp.history("X", "1d", end - timedelta(days=3), end)
    assert inner.calls == 2 and sp.hits == 1


def test_compare_depots_start_and_resume(tmp_path, monkeypatch):
    monkeypatch.setenv("TRAID_HOME", str(tmp_path))
    from traid.controller import Controller
    from traid.factory import make_data
    store = Store(tmp_path / "c.db")
    ctl = Controller(config_path=tmp_path / "settings.json", store=store)
    ctl.cfg.extras.compare = ["sicher", "riskant"]
    cfg = ctl.compare_config("riskant")
    assert cfg.mode == "paper" and "BTC-EUR" in cfg.symbols and cfg.starting_cash == ctl.cfg.starting_cash
    data = make_data(cfg, make_calendar(cfg), "synthetic")
    ctl._start_compare(data)
    runs = {k: e.run_id for k, (e, _) in ctl.compare.items()}
    assert set(runs) == {"sicher", "riskant"} and all(runs.values())
    assert store.get_checkpoint(runs["sicher"], "compare") == "sicher"
    assert ctl.resumable_run() is None                                  # Vergleichsläufe sind kein Hauptlauf
    ctl._stop_compare(resumable=True, timeout=30)
    assert store.get_run(runs["sicher"])["status"] == "interrupted"
    ctl._start_compare(data)                                            # nächster Programmstart: fortsetzen
    assert {k: e.run_id for k, (e, _) in ctl.compare.items()} == runs
    ctl._stop_compare(timeout=30)


# ---------------------------------------------------------------------------------------------- Kraken, IBKR-Daten
import urllib.parse as _up  # noqa: E402
from types import SimpleNamespace  # noqa: E402

from traid.brokers.kraken import KrakenBroker, asset_to_symbol, sign, userref_for  # noqa: E402
from traid.brokers.symbols import from_ibkr, from_kraken, to_ibkr, to_kraken  # noqa: E402
from traid.data.kraken_data import KrakenDataProvider  # noqa: E402
from traid.models import Order, OrderStatus  # noqa: E402

SECRET = "kQH5HW/8p1uGOVjbgWA7FunAmGO8lsSUXNsu3eow76sz84Q18fWxnyRzBHCd3pd5nE9qa99HAZtuZuj6F1huXg=="


def test_kraken_signature_matches_documentation_example():
    data = {"nonce": "1616492376594", "ordertype": "limit", "pair": "XBTUSD", "price": 37500, "type": "buy",
            "volume": 1.25}
    assert sign("/0/private/AddOrder", data, SECRET) == \
        "4/dpxb3iT4tp/ZCVEwSnEsLxx0bqyhLpdfOpc6fn7OR8+UClSV5n9E6aSS8MPtnRfp32bAb0nmbRn6H8ndwLUQ=="


def test_symbol_mappings():
    assert to_ibkr("EUNL.DE") == to_ibkr("eunl.de") and to_ibkr("EUNL.DE").exchanges == ("IBIS", "IBIS2")
    assert to_ibkr("AAPL", "NASDAQ", "USD").currency == "USD"
    assert from_ibkr("EUNL", "IBIS2", "EUR") == "EUNL.DE" and from_ibkr("SPY", "ARCA", "USD") == "SPY"
    with pytest.raises(ValueError):
        to_ibkr("BTC-EUR")
    assert to_kraken("BTC-EUR") == "XBTEUR" and to_kraken("ETH-EUR") == "ETHEUR"
    assert from_kraken("XXBTZEUR") == "BTC-EUR" and from_kraken("XBTEUR") == "BTC-EUR"
    assert from_kraken("SOLEUR") == "SOL-EUR"
    assert asset_to_symbol("XXBT", "EUR") == "BTC-EUR" and asset_to_symbol("ZEUR", "EUR") is None
    assert asset_to_symbol("ETH2.S", "EUR") is None


class FakeKraken:
    """Antworten im Format der Kraken-REST-Doku."""

    def __init__(self):
        self.calls = []
        self.fail_addorder = False
        self.orders = {}

    def __call__(self, method, url, headers, body, timeout):
        path = url.split("api.kraken.com")[1].split("?")[0]
        form = dict(_up.parse_qsl(body.decode())) if body else {}
        self.calls.append((path, form, headers))
        if path.startswith("/0/private/"):
            assert headers["API-Key"] == "KEY" and headers["API-Sign"] == sign(path, form, SECRET)
        def ok(result):
            return HttpResponse(200, _json.dumps({"error": [], "result": result}).encode(), {})
        if path == "/0/private/Balance":
            return ok({"ZEUR": "100.5000", "XXBT": "0.0100000000", "XETH": "0.5", "ETH2.S": "1.0"})
        if path == "/0/public/Ticker":
            return ok({"XXBTZEUR": {"c": ["50000.0", "0.1"], "b": ["49990", "1", "1"], "a": ["50010", "1", "1"]},
                       "XETHZEUR": {"c": ["2000.0", "1"], "b": ["1999", "1", "1"], "a": ["2001", "1", "1"]}})
        if path == "/0/public/AssetPairs":
            return ok({"XXBTZEUR": {"lot_decimals": 8, "pair_decimals": 1, "ordermin": "0.00005"}})
        if path == "/0/private/AddOrder" and form.get("validate") == "true":
            return ok({"descr": {"order": f"{form['type']} {form['volume']} {form['pair']} @ market"}})
        if path == "/0/private/AddOrder":
            if self.fail_addorder:
                self.orders[int(form["userref"])] = "OAAAAA-BBBBB-CCCCCC"
                raise ConnectionError("Verbindung abgebrochen")
            self.orders[int(form["userref"])] = "OQCLML-BW3P3-BUCMWZ"
            return ok({"descr": {"order": "buy"}, "txid": ["OQCLML-BW3P3-BUCMWZ"]})
        if path == "/0/private/OpenOrders":
            ref = int(form.get("userref", -1))
            return ok({"open": {self.orders[ref]: {}} if ref in self.orders else {}})
        if path == "/0/private/ClosedOrders":
            return ok({"closed": {}})
        if path == "/0/private/QueryOrders":
            return ok({"OQCLML-BW3P3-BUCMWZ": {"status": "closed", "vol": "0.00100000", "vol_exec": "0.00100000",
                                               "price": "50005.0", "fee": "0.13"}})
        if path == "/0/private/TradesHistory":
            return ok({"trades": {"THVRQM-33VKH-UCI7BS": {"ordertxid": "OQCLML-BW3P3-BUCMWZ", "pair": "XXBTZEUR",
                                                          "time": 1764590000.1, "type": "buy", "price": "50005.0",
                                                          "fee": "0.13", "vol": "0.00100000"}}, "count": 1})
        if path in ("/0/private/CancelAll", "/0/private/CancelOrder"):
            return ok({"count": 0})
        return HttpResponse(404, b"{}", {})


def test_kraken_broker_account_orders_fills():
    fake = FakeKraken()
    br = KrakenBroker("KEY", SECRET, managed=["BTC-EUR"], http=HttpClient(fake))
    br.connect()
    snap = br.account()
    assert snap.cash == D("100.50") and set(snap.positions) == {"BTC-EUR", "ETH-EUR"}
    assert snap.equity == D("100.50") + D("500") + D("1000") and br.is_paper_account() is False
    o = br.submit_order(Order("o1", "BTC-EUR", Side.BUY, D("0.001234567891")))
    assert o.status is OrderStatus.OPEN and o.broker_order_id == "OQCLML-BW3P3-BUCMWZ"
    add = [c for c in fake.calls if c[0] == "/0/private/AddOrder"][-1][1]
    assert add["volume"] == "0.00123456" and add["pair"] == "XBTEUR" and int(add["userref"]) == userref_for("o1")
    tiny = br.submit_order(Order("o2", "BTC-EUR", Side.BUY, D("0.00001")))
    assert tiny.status is OrderStatus.REJECTED and "Mindestmenge" in tiny.reason      # nichts gesendet
    assert [o.status for o in br.poll_order_updates()] == [OrderStatus.FILLED]
    fills = br.poll_fills()
    assert len(fills) == 1 and fills[0].order_id == "o1" and fills[0].symbol == "BTC-EUR" and fills[0].fee == D("0.13")
    assert br.poll_fills() == []                                                     # nicht doppelt


def test_kraken_no_duplicate_after_network_error_and_safe_kill():
    fake = FakeKraken()
    fake.fail_addorder = True
    br = KrakenBroker("KEY", SECRET, managed=["BTC-EUR"], http=HttpClient(fake))
    o = br.submit_order(Order("o9", "BTC-EUR", Side.BUY, D("0.001")))
    assert o.status is OrderStatus.OPEN and o.broker_order_id == "OAAAAA-BBBBB-CCCCCC"   # angekommen, nicht neu
    assert sum(1 for c in fake.calls if c[0] == "/0/private/AddOrder") == 1
    fake.fail_addorder = False
    br.close_all_positions()
    sells = [c[1] for c in fake.calls if c[0] == "/0/private/AddOrder"][1:]
    assert [s["pair"] for s in sells] == ["XBTEUR"]                                 # ETH gehört nicht TRAID


def test_kraken_config_rules():
    cfg = AppConfig(mode="broker_paper", broker="kraken", market="24/7", symbols=["BTC-EUR"])
    cfg.autopilot.enabled = False
    assert any("kein Demokonto" in e for e in cfg.validate())
    cfg.mode = "live"
    cfg.trading.capital_limit, cfg.risk.max_order_value = 50, 25
    assert cfg.validate() == []
    cfg.autopilot.enabled = True
    cfg.autopilot.assets = ["aktien_etf", "krypto"]
    cfg.autopilot.allow_leverage = True
    eff = effective_config(cfg)
    assert eff.symbols == ["BTC-EUR", "ETH-EUR"] and eff.market == "24/7" and eff.trading.leverage == 1.0
    assert eff.validate() == []


def test_kraken_data_with_yahoo_fallback():
    now = datetime(2026, 12, 1, 12, tzinfo=UTC)
    day = 86400
    t0 = int(datetime(2026, 11, 28, tzinfo=UTC).timestamp())
    rows = [[t0 + i * day, "100", "110", "90", str(100 + i), "100", "5.5", 10] for i in range(4)]

    def transport(method, url, headers, body, timeout):
        if "OHLC" in url:
            return HttpResponse(200, _json.dumps({"error": [], "result": {"XXBTZEUR": rows, "last": 1}}).encode(), {})
        return HttpResponse(200, _json.dumps({"error": [], "result": {"XXBTZEUR": {
            "c": ["103.5", "1"], "b": ["103", "1", "1"], "a": ["104", "1", "1"]}}}).encode(), {})

    class Older:
        def history(self, symbol, interval, start, end):
            return [Bar(symbol, datetime(2026, 11, d, tzinfo=UTC), D(1), D(1), D(1), D(99), 0, True)
                    for d in range(20, 28)]
    k = KrakenDataProvider(http=HttpClient(transport), fallback=Older(), clock=lambda: now)
    bars = k.history("BTC-EUR", "1d", datetime(2026, 11, 20, tzinfo=UTC), now)
    assert len(bars) == 12 and bars[7].close == D(99) and bars[8].close == D(100)
    assert bars[-1].final is False and bars[-2].final is True                       # heutige Kerze läuft noch
    assert k.latest_quote("BTC-EUR").last == D("103.5")


class FakeIB:
    def __init__(self, known):
        self.known = known
        self.connected = False
        self.requests = []

    def isConnected(self):
        return self.connected

    def connect(self, host, port, clientId, timeout, readonly=False):
        self.connected = True
        self.client = clientId

    def reqMarketDataType(self, t):
        self.mdt = t

    def qualifyContracts(self, c):
        return [c] if (c.symbol, c.primaryExchange) in self.known else []

    def reqHistoricalData(self, contract, **kw):
        self.requests.append((contract, kw))
        return [SimpleNamespace(date=datetime(2026, 12, 1, 9, 0, tzinfo=UTC) + timedelta(minutes=5 * i),
                                open=10, high=11, low=9, close=10 + i, volume=100) for i in range(3)]


def test_ibkr_data_provider_maps_xetra_etf_and_marks_final():
    from traid.data.ibkr_data import IBKRDataProvider, duration_for
    mod = SimpleNamespace(Stock=lambda s, ex, ccy, primaryExchange="": SimpleNamespace(
        symbol=s, exchange=ex, currency=ccy, primaryExchange=primaryExchange, conId=1))
    ib = FakeIB({("EUNL", "IBIS2")})                                          # ETF nur im ETF-Segment
    cfg = AppConfig()
    now = datetime(2026, 12, 1, 9, 12, tzinfo=UTC)
    p = IBKRDataProvider("127.0.0.1", 7497, 67, make_calendar(cfg), ib=ib, ib_module=mod, clock=lambda: now)
    bars = p.history("EUNL.DE", "5m", now - timedelta(hours=1), now)
    contract, kw = ib.requests[0]
    assert contract.symbol == "EUNL" and contract.primaryExchange == "IBIS2" and kw["barSizeSetting"] == "5 mins"
    assert [b.final for b in bars] == [True, True, False] and p.feed_time("EUNL.DE") == now
    assert duration_for(now - timedelta(hours=1), now, "5m") == "3600 S"
    assert duration_for(now - timedelta(days=800), now, "1d") == "3 Y"
    with pytest.raises(Exception):
        p.history("XXXX.DE", "5m", now - timedelta(hours=1), now)
