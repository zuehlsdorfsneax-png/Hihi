"""Version 1.9: Stufe „Maximal“ (Hebel nach Internet-Stimmung), Stimmungsdaten, Nachrichten-Radar."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pytest

import traid.data.sentiment as sentiment
from traid.config import MAXIMAL_PARAMS, RISK_PRESETS, AppConfig, effective_config, risk_level
from traid.data.sentiment import FNG, SENTIMENT, SentimentStore, base_asset, wiki_series
from traid.models import Bar
from traid.money import D
from traid.news import NewsRadar, news_asset, parse_feed
from traid.strategies import create_strategy
from traid.strategies.base import StrategyContext

UTC = timezone.utc


@pytest.fixture(autouse=True)
def clean_sentiment():
    SENTIMENT.clear()
    yield
    SENTIMENT.clear()


# ---------------------------------------------------------------- Stimmungsdaten
def test_sentiment_store_value_mean_and_asset_mapping():
    store = SentimentStore()
    store.set("X", {date(2026, 1, d): float(d) for d in range(1, 11)})
    assert store.value("X", date(2026, 1, 5)) == 5.0
    assert store.value("X", date(2026, 1, 12)) == 10.0                         # bis 3 Tage alt
    assert store.value("X", date(2026, 1, 20)) is None
    assert store.mean("X", date(2026, 1, 10), 5) == 8.0
    assert base_asset("BTC-EUR") == "BTC" and base_asset("VBTC.DE") == "BTC" and base_asset("SXRV.DE") is None
    assert wiki_series("ETH-EUR") == "WIKI_ETH" and news_asset("SXRV.DE") == "NDX"


def test_refresh_uses_cache_and_offline_flag(tmp_path, monkeypatch):
    calls = []

    def opener(url):
        calls.append(url)
        if "alternative.me" in url:
            return {"data": [{"value": "72", "timestamp": str(int(datetime(2026, 12, 1, tzinfo=UTC).timestamp()))}]}
        return {"items": [{"timestamp": "2026120100", "views": 5000}]}
    loaded, errors = sentiment.refresh(tmp_path, ["BTC-EUR"], opener=opener, today=date(2026, 12, 2))
    assert errors == [] and "FNG" in loaded and "WIKI_BTC" in loaded
    assert (tmp_path / "FNG.csv").exists() and SENTIMENT.value(FNG, date(2026, 12, 1)) == 72
    monkeypatch.setattr(sentiment, "OFFLINE", True)
    calls.clear()
    sentiment.refresh(tmp_path, ["BTC-EUR"], opener=opener)
    assert calls == []                                                         # Forschung: nie ins Netz


def _targets(symbol, closes, params, fng=None):
    if fng is not None:
        t0 = datetime(2024, 1, 1, tzinfo=UTC)
        SENTIMENT.set(FNG, {(t0 + timedelta(days=i)).date(): float(fng(i)) for i in range(len(closes))})
    st = create_strategy("supertrend", params)
    bars = [Bar(symbol, datetime(2024, 1, 1, tzinfo=UTC) + timedelta(days=i), D(str(c)), D(str(c * 1.01)),
                D(str(c * 0.99)), D(str(c)), 1, True) for i, c in enumerate(closes)]
    state: dict = {}
    out = []
    for i in range(1, len(bars) + 1):
        ctx = StrategyContext(symbol, bars[i - 1].ts, D(0), False, False, state=state)
        out.append(st.on_bar(ctx, bars[:i]).target)
    return out


def test_greed_boost_doubles_size_only_in_uptrend_with_greed():
    closes = [100 + i for i in range(120)]                                    # stetig aufwärts
    fng = lambda i: 75 if i >= 80 else 40                                      # ab Tag 80 Gier  # noqa: E731
    t = _targets("BTC-EUR", closes, MAXIMAL_PARAMS, fng)
    assert t[70] == 0.5 and t[100] == 1.0                                       # 1x normal, 2x in Gier
    etf = _targets("SXRV.DE", closes, MAXIMAL_PARAMS, fng)
    assert etf[100] == 1.0                                                      # sent_all: Nasdaq-Anteil auch
    SENTIMENT.clear()
    no_data = _targets("BTC-EUR", closes, MAXIMAL_PARAMS)
    assert no_data[100] == 0.5                                                  # ohne Daten: kein Hebel


def test_sentiment_rules_never_apply_without_params():
    closes = [100 + i for i in range(80)]
    SENTIMENT.set(FNG, {date(2024, 1, 1) + timedelta(days=i): 95.0 for i in range(80)})
    st = create_strategy("supertrend", {})
    assert not st.needs_sentiment
    assert _targets("BTC-EUR", closes, {})[-1] == 1.0


# ---------------------------------------------------------------- Stufe Maximal
def test_maximal_preset_uses_leverage_by_mood_and_falls_back_without_leverage():
    cfg = AppConfig()
    p = RISK_PRESETS["maximal"]
    cfg.autopilot.assets, cfg.autopilot.allow_leverage = list(p["assets"]), True
    cfg.autopilot.profile, cfg.autopilot.protection = p["profile"], p["protection"]
    eff = effective_config(cfg)
    assert eff.symbols == ["SXRV.DE", "BTC-EUR", "ETH-EUR"] and eff.strategy.name == "supertrend"
    assert eff.strategy.params == MAXIMAL_PARAMS and eff.trading.leverage == 2.0 and eff.trading.protection == 0
    assert risk_level(cfg.autopilot)[0] == 5
    cfg.autopilot.allow_short = True
    assert effective_config(cfg).strategy.params["short_mom"] == 365          # Short kombinierbar
    cfg.broker, cfg.mode, cfg.market = "kraken", "live", "24/7"
    eff = effective_config(cfg)
    assert eff.trading.leverage == 1.0 and "fng_boost" not in eff.strategy.params   # Kraken: ohne Hebel


def test_config_hash_unchanged_by_new_sections():
    cfg = AppConfig()
    before = cfg.config_hash()
    cfg.news.enabled = True
    cfg.news.alarm_words = ["hack"]
    assert cfg.config_hash() == before                                         # Radar ändert keinen Lauf-Hash


# ---------------------------------------------------------------- Nachrichten-Radar
RSS = b"""<?xml version="1.0"?><rss><channel>
<item><title>Major exchange hacked, Bitcoin withdrawals halted</title><link>https://x/1</link>
<pubDate>Tue, 02 Dec 2026 10:00:00 GMT</pubDate></item>
<item><title>Ethereum ETF approval sends ether to record high</title><link>https://x/2</link>
<pubDate>Tue, 02 Dec 2026 09:30:00 GMT</pubDate></item>
<item><title>Bitcoin price crash wipes out longs</title><link>https://x/3</link>
<pubDate>Tue, 02 Dec 2026 09:00:00 GMT</pubDate></item>
<item><title>SEC sues bitcoin lender for fraud</title><link>https://x/4</link>
<pubDate>Tue, 02 Dec 2026 08:00:00 GMT</pubDate></item>
</channel></rss>"""


def test_feed_parsing_and_buzzword_classification():
    items = parse_feed(RSS, "test")
    assert len(items) == 4 and items[0][2] == datetime(2026, 12, 2, 10, tzinfo=UTC)
    radar = NewsRadar(feeds=["https://example.test/rss"], opener=lambda url: RSS,
                      clock=lambda: datetime(2026, 12, 2, 12, tzinfo=UTC))
    new = radar.poll()
    by = {h.link: h for h in new}
    assert by["https://x/1"].assets == ("BTC",) and by["https://x/1"].mood == "alarm"
    assert by["https://x/2"].assets == ("ETH",) and by["https://x/2"].mood == "hype"
    assert by["https://x/3"].mood == "neutral"                                 # „crash“ ist kein Alarm-Wort
    assert set(by["https://x/4"].alarm) == {"sues", "fraud"}
    assert radar.poll() == []                                                  # nichts doppelt
    s = radar.summary("BTC", hours=6)
    assert s["count"] == 3 and s["alarm"] == 2 and s["spike"] == 0.0           # Häufung erst nach 1 Tag Verlauf


def test_engine_blocks_new_buys_after_news_alarm_but_allows_selling():
    from test_real_money_v16 import NOW, FakeExchange, _engine
    from traid.storage import Store
    broker = FakeExchange(btc=D("0"))
    eng = _engine(broker, Store())
    eng.cfg.news.enabled = True
    eng.start_run()
    rss = RSS.replace(b"</channel>", b"<item><title>Ether ETF inflows hit all-time high</title><link>https://x/5</link>"
                                     b"<pubDate>Tue, 02 Dec 2026 11:00:00 GMT</pubDate></item></channel>")
    radar = NewsRadar(feeds=["https://example.test/rss"], opener=lambda url: rss, clock=lambda: NOW)
    eng.news = radar
    eng._news_assets = {"BTC", "ETH"}
    eng._news_block, eng._news_said = {}, {}
    found = radar.poll()
    eng._news_evaluate(NOW, found)
    assert any("Nachrichten-Alarm BTC" in e.message for e in eng.events)
    eng._rebalance("BTC-EUR", 1.0, "Test", NOW, broker.price, NOW, "strategie:test")
    assert not broker.sent                                                     # Kauf gesperrt
    eng._rebalance("ETH-EUR", 1.0, "Test", NOW, D("1500"), NOW, "strategie:test")
    assert broker.sent and broker.sent[-1].symbol == "ETH-EUR"                 # anderer Wert: erlaubt
    assert any("Nachrichten-Hype ETH" in e.message for e in eng.events)


def test_news_tick_is_off_by_default_and_in_backtests():
    from test_real_money_v16 import NOW, FakeExchange, _engine
    from traid.storage import Store
    eng = _engine(FakeExchange(), Store())
    eng._news_tick(NOW)
    assert getattr(eng, "news", None) is None
