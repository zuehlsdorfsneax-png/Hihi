"""Dividenden und Aktiensplits im Live-Testbetrieb (Fahrplan Testfall E, live)."""
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from traid.config import AppConfig
from traid.data.base import DataProvider
from traid.data.yahoo import YahooProvider
from traid.engine import EngineState, TradingEngine
from traid.factory import make_calendar, make_sim_broker
from traid.models import Bar, CorporateAction, Side
from traid.money import D
from traid.net import HttpClient, HttpResponse
from traid.storage import Store
from traid.strategies import create_strategy

UTC = timezone.utc


def day(n):  # Mo 23.11.2026 + n Handelstage
    d, i = datetime(2026, 11, 23, 8, 0, tzinfo=UTC), 0
    while i < n:
        d += timedelta(days=1)
        if d.weekday() < 5:
            i += 1
    return d


class Feed(DataProvider):
    name = "feed"

    def __init__(self):
        self.prices = {day(i): D(100 + i) for i in range(11)}
        self.actions = []
        self.divisor = D(1)

    def history(self, symbol, interval, start, end):
        out = []
        for ts, p in sorted(self.prices.items()):
            if start <= ts <= end:
                p = p / self.divisor if ts < self.split_ts() else p
                out.append(Bar(symbol, ts, p, p, p, p, D(1000), final=ts + timedelta(days=1) <= end or
                               ts.date() < end.date()))
        return out

    def split_ts(self):
        return next((a.ts for a in self.actions if a.kind == "split"), datetime.max.replace(tzinfo=UTC))

    def corporate_actions(self, symbol):
        return list(self.actions)


def test_dividend_and_split_live_and_resume(tmp_path):
    cfg = AppConfig(mode="paper", symbols=["X"], interval="1d", starting_cash=10000.0, fee_profile="zero", market="XETRA")
    cfg.autopilot.enabled = False
    cfg.execution.half_spread_bps = 0
    cfg.execution.slippage_bps = 0
    cal = make_calendar(cfg)
    store = Store(tmp_path / "ca.db")
    feed = Feed()
    clock = {"t": day(10).replace(hour=18)}
    strat = create_strategy("trend_filter", {"sma": 5, "band": 0.0, "rebalance": 0})
    eng = TradingEngine(cfg, make_sim_broker(cfg, cal), feed, strat, store=store, calendar=cal, clock=lambda: clock["t"])
    run = eng.start_run()
    eng.warmup()
    clock["t"] = day(11) + timedelta(minutes=5)                 # Eröffnung: Startaufstellung kaufen
    feed.prices[day(11)] = D(111)
    eng.live_tick()
    qty = eng.broker.acct.position_qty("X")
    assert qty > 0
    # Dividende 1,00 € je Anteil mit Ex-Tag day(12)
    feed.actions.append(CorporateAction("X", day(12), "dividend", D("1.00")))
    feed.prices[day(12)] = D(112)
    clock["t"] = day(12) + timedelta(minutes=5)
    cash_before = eng.broker.acct.cash
    eng.live_tick()
    assert eng.broker.acct.cash - cash_before == (qty * D(1)).quantize(D("0.01"))
    # Split 2:1 mit Ex-Tag day(13): Kursquelle liefert ab jetzt rückwirkend bereinigte Kurse
    feed.actions.append(CorporateAction("X", day(13), "split", D(2)))
    feed.divisor = D(2)
    feed.prices[day(13)] = D("113") / 2
    clock["t"] = day(13) + timedelta(minutes=5)
    equity_before = eng.broker.acct.equity
    eng.live_tick()
    eng.live_tick()                                              # weiterer Takt nach dem Neuladen
    acct = eng.broker.acct
    assert acct.position_qty("X") == qty * 2                     # Stückzahl verdoppelt
    sells = [f for f in store.fills(run) if f.side is Side.SELL]
    assert not sells                                             # kein Panikverkauf durch "Kurssturz"
    assert abs(acct.equity - equity_before) < equity_before * D("0.02")
    assert store.ledger_balance(run) == acct.cash
    # Wiederanlauf: gleiches Depot aus Kassenbuch + Fills + Dividende + Split
    eng2 = TradingEngine(cfg, make_sim_broker(cfg, cal), feed, create_strategy("trend_filter", {"sma": 5}),
                         store=store, calendar=cal, clock=lambda: clock["t"])
    eng2.resume_run(run)
    assert eng2.broker.acct.position_qty("X") == acct.position_qty("X")
    assert eng2.broker.acct.cash == acct.cash
    assert eng2.state is EngineState.PAUSED
    # bereits gebuchte Ereignisse werden nach dem Neustart nicht doppelt gebucht
    eng2._do_resume()
    eng2.warmup()
    eng2.live_tick()
    assert eng2.broker.acct.position_qty("X") == acct.position_qty("X")


def test_yahoo_parses_dividends_and_splits():
    payload = json.dumps({"chart": {"error": None, "result": [{
        "meta": {"regularMarketPrice": 120.0, "regularMarketTime": 1718200000},
        "timestamp": [1718112600], "events": {
            "dividends": {"1718112600": {"amount": 0.01, "date": 1718112600}},
            "splits": {"1718026200": {"date": 1718026200, "numerator": 10.0, "denominator": 1.0}}},
        "indicators": {"quote": [{"open": [120], "high": [121], "low": [119], "close": [120], "volume": [1]}]}}]}}).encode()
    now = datetime.fromtimestamp(1718300000, UTC)
    yp = YahooProvider(HttpClient(lambda *a: HttpResponse(200, payload, {})), clock=lambda: now)
    yp.history("NVDA", "1d", now - timedelta(days=10), now)
    acts = yp.corporate_actions("NVDA")
    assert [(a.kind, a.value) for a in acts] == [("split", Decimal(10)), ("dividend", Decimal("0.01"))]
