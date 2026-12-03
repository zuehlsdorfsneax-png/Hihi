"""Version 2.1: Ideen aus anderen Programmen und veröffentlichten Strategien – nachgebaut und gemessen.

* ADX-Filter, Wartezeit nach Verkauf und Momentum-Filter für den Supertrend (TradingView/Freqtrade-Ideen)
* HAA – Hybrid Asset Allocation (Keller/Keuning 2023)
* Time-Series Momentum über mehrere Zeiträume (Hurst/Ooi/Pedersen)
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import numpy as np
import pytest
from conftest import make_bars

from traid.models import Bar
from traid.money import D
from traid.strategies import create_strategy
from traid.strategies.base import StrategyContext
from traid.strategies.classic import _adx, momentum_13612

UTC = timezone.utc


def _bars(symbol, closes, spread=0.01):
    t0 = datetime(2024, 1, 1, tzinfo=UTC)
    return [Bar(symbol, t0 + timedelta(days=i), D(str(c)), D(str(round(c * (1 + spread), 6))),
                D(str(round(c * (1 - spread), 6))), D(str(c)), 1, True) for i, c in enumerate(closes)]


def _run(strategy, bars, qty=None):
    state: dict = {}
    out = []
    for i in range(1, len(bars) + 1):
        held = D(qty(i)) if qty else D(0)
        ctx = StrategyContext(bars[0].symbol, bars[i - 1].ts, held, False, state=state)
        out.append(strategy.on_bar(ctx, bars[:i]))
    return out


def test_adx_high_in_trend_low_in_sideways_market():
    trend = _bars("X", [100 * 1.01 ** i for i in range(120)])
    rng = np.random.default_rng(1)
    side = _bars("Y", list(100 + rng.normal(0, 1.0, 120)))
    assert _adx(trend, 14) > 40
    assert _adx(side, 14) < 30
    assert _adx(trend[:20], 14) is None                                  # zu wenig Verlauf


def test_entry_filters_are_off_by_default_and_do_not_change_signals():
    rng = np.random.default_rng(5)
    prices = list(100 * np.exp(np.cumsum(rng.normal(0.0005, 0.02, 400))))
    bars = make_bars("BTC-EUR", prices)
    plain = [s.target for s in _run(create_strategy("supertrend"), bars)]
    zero = [s.target for s in _run(create_strategy("supertrend", {"adx_min": 0, "cooldown": 0, "long_mom": 0}), bars)]
    assert plain == zero


def test_adx_gate_blocks_new_entry_in_weak_trend_but_keeps_running_position():
    # langer Seitwärtsmarkt mit kleinen Wellen: Supertrend dreht öfter auf „aufwärts“, ADX bleibt niedrig
    prices = [100 + 3 * np.sin(i / 6) for i in range(300)]
    bars = _bars("BTC-EUR", prices, spread=0.004)
    plain = [s.target for s in _run(create_strategy("supertrend"), bars)]
    gated = _run(create_strategy("supertrend", {"adx_min": 60}), bars)
    assert any(t and t > 0 for t in plain)
    assert all(not s.target for s in gated if s.target is not None)
    assert any("ADX" in s.reason for s in gated)
    # bereits gehaltene Position (z. B. nach Neustart) wird nicht durch den Filter verkauft
    held = _run(create_strategy("supertrend", {"adx_min": 60}), bars, qty=lambda i: "1")
    assert [s.target for s in held] == plain


def test_cooldown_waits_after_exit():
    up = [100 * 1.01 ** i for i in range(150)]
    down = [up[-1] * 0.97 ** i for i in range(1, 15)]
    again = [down[-1] * 1.04 ** i for i in range(1, 40)]
    bars = _bars("BTC-EUR", up + down + again)
    plain = [s.target for s in _run(create_strategy("supertrend"), bars)]
    cool = _run(create_strategy("supertrend", {"cooldown": 20}), bars)
    first_plain = next(i for i in range(164, len(bars)) if plain[i] and plain[i] > 0)
    first_cool = next(i for i in range(164, len(bars)) if cool[i].target and cool[i].target > 0)
    assert first_cool > first_plain
    assert any("Wartezeit" in s.reason for s in cool)


def test_long_momentum_filter_requires_price_above_past():
    prices = [200 - i * 0.5 for i in range(300)] + [50 + i * 0.6 for i in range(60)]   # Erholung nach langem Fall
    bars = _bars("BTC-EUR", prices)
    plain = [s.target for s in _run(create_strategy("supertrend"), bars)]
    mom = _run(create_strategy("supertrend", {"long_mom": 182}), bars)
    assert plain[-1] == 1.0 and mom[-1].target == 0.0
    assert "vor 182 Tagen" in mom[-1].reason


def _haa_universe(n=420, tip_up=True, stocks_up=True):
    days = range(n)
    g = 1.002 if stocks_up else 0.998
    uni = {
        "SPY": make_bars("SPY", [100 * g ** i for i in days]),
        "VEA": make_bars("VEA", [100 * (g ** 0.5) ** i for i in days]),
        "VWO": make_bars("VWO", [100 * 0.999 ** i for i in days]),
        "DBC": make_bars("DBC", [100 * 1.0001 ** i for i in days]),
        "IEF": make_bars("IEF", [100 * 1.0003 ** i for i in days]),
        "TIP": make_bars("TIP", [100 * (1.0002 if tip_up else 0.9997) ** i for i in days]),
        "BIL": make_bars("BIL", [100 * 1.0001 ** i for i in days]),
    }
    return uni


def _weights(strategy, uni):
    out = {}
    for sym, bars in uni.items():
        ctx = StrategyContext(sym, bars[-1].ts, D(0), False, universe=uni)
        out[sym] = strategy.on_bar(ctx, bars)
    return out


def test_haa_attack_mode_top4_with_absolute_momentum_replacement():
    sig = _weights(create_strategy("haa"), _haa_universe())
    w = {s: x.weight for s, x in sig.items()}
    assert w["SPY"] == pytest.approx(0.25) and w["VEA"] == pytest.approx(0.25)
    assert w["TIP"] == 0 and w["VWO"] == 0                                   # Frühwarn-Wert wird nie gekauft
    # 4 Plätze: SPY, VEA, IEF und DBC (positiv) – VWO (negativ) ist nicht unter den besten 4
    assert sum(w.values()) == pytest.approx(1.0)
    assert "Angriff" in sig["SPY"].reason


def test_haa_defense_mode_when_canary_falls():
    sig = _weights(create_strategy("haa"), _haa_universe(tip_up=False))
    w = {s: x.weight for s, x in sig.items()}
    assert w["IEF"] == pytest.approx(1.0) and w["SPY"] == 0                 # alles in den besten Fluchtwert
    assert "Verteidigung" in sig["SPY"].reason


def test_haa_replaces_negative_picks_with_safe_asset():
    uni = _haa_universe(stocks_up=False)
    sig = _weights(create_strategy("haa", {"top": 4}), uni)
    w = {s: x.weight for s, x in sig.items()}
    assert w["SPY"] == 0 and w["IEF"] >= 0.5                                # fallende Werte → Anleihen
    assert sum(w.values()) == pytest.approx(1.0)


def test_haa_waits_for_twelve_months_of_history():
    uni = {k: v[:200] for k, v in _haa_universe().items()}
    sig = _weights(create_strategy("haa"), uni)
    assert all(x.target is None for x in sig.values())


def test_momentum_13612_is_average_of_four_horizons():
    bars = make_bars("X", [100 * 1.001 ** i for i in range(400)])
    m = momentum_13612(bars)
    assert m is not None and 0.1 < m < 0.2


def test_tsmom_multi_horizon_full_size_and_weekly():
    up = make_bars("BTC-EUR", [100 * 1.002 ** i for i in range(420)])
    s = create_strategy("tsmom", {"multi": 1, "rebalance": 1, "vol_target": 0.0})
    out = _run(s, up)
    assert out[-1].target == 1.0 and "1/3/6/12" in out[-1].reason
    down = make_bars("BTC-EUR", [100 * 0.998 ** i for i in range(420)])
    assert _run(create_strategy("tsmom", {"multi": 1, "vol_target": 0.0}), down)[-1].target == 0.0   # ohne Short


def test_high_boost_gives_full_size_only_near_year_high():
    up = [100 * 1.004 ** i for i in range(400)]                                  # neues Hoch nach dem anderen
    bars = _bars("BTC-EUR", up)
    out = _run(create_strategy("supertrend", {"base_size": 0.5, "high_boost": 0.1}), bars)
    assert out[-1].target == 1.0 and "52-Wochen-Hoch" in out[-1].reason
    # Erholung nach einem Absturz: Aufwärtstrend, aber weit unter dem Jahreshoch → nur Grundgröße
    crash = [200.0] * 200 + [200 * 0.97 ** i for i in range(1, 60)] + [200 * 0.97 ** 59 * 1.01 ** i for i in range(1, 60)]
    out2 = _run(create_strategy("supertrend", {"base_size": 0.5, "high_boost": 0.1}), _bars("BTC-EUR", crash))
    assert out2[-1].target == 0.5


def test_research_params_are_hidden_in_settings_but_usable_in_research():
    from traid.strategies.classic import Supertrend
    hidden = {p.name for p in Supertrend.params_spec if p.research}
    assert {"adx_min", "cooldown", "long_mom", "concentrate", "high_boost"} <= hidden
    assert "fng_boost" not in hidden and "atr" not in hidden
    create_strategy("supertrend", {"adx_min": 20, "cooldown": 3})             # Messwerkzeuge können sie setzen


@pytest.mark.skipif(not __import__("os").environ.get("DISPLAY") and __import__("os").name != "nt",
                    reason="kein Bildschirm")
def test_param_editor_shows_only_regular_params():
    tk = pytest.importorskip("tkinter")
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"Tk nicht nutzbar: {exc}")
    try:
        from traid.ui.views_settings import ParamEditor
        ed = ParamEditor(root)
        ed.load("supertrend", {"atr": 12})
        assert "adx_min" not in ed.vars and "atr" in ed.vars
        vals = ed.values()
        assert vals["atr"] == 12 and "adx_min" not in vals
    finally:
        root.destroy()
