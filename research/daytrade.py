"""Daytrading-Messung: Strategien auf Stundenkursen (Krypto, Kraken-Gebühren) gegen den Tages-Supertrend und
einfaches Halten im selben Zeitraum (die letzten ~2 Jahre – länger liefert Yahoo keine Stundenkurse).

* „1h“: Strategie auf Stundenbalken, Positionen dürfen über Nacht bleiben (kurzfristiges Swing-Trading).
* „1h tags“: echtes Daytrading – nur 06–22 Uhr UTC handeln, nachts nichts halten.
* Gebühren: Kraken Taker 0,40 % (Market) oder Maker 0,25 % (Limit), dazu Spread/Schlupf des Simulators.

Aufruf:  python research/daytrade.py research/data [BTC-EUR,ETH-EUR]
Stundendaten vorher holen: python research/fetch_extra.py research/data
"""
import logging
import sys
from datetime import timedelta
from pathlib import Path

logging.disable(logging.CRITICAL)
from traid.config import AppConfig  # noqa: E402
from traid.data.csv_provider import load_csv  # noqa: E402
from traid.engine import TradingEngine  # noqa: E402
from traid.factory import make_calendar, make_sim_broker  # noqa: E402
from traid.strategies import create_strategy  # noqa: E402
from traid.strategies.base import Signal, Strategy  # noqa: E402

DATA = Path(sys.argv[1])
SYMS = sys.argv[2].split(",") if len(sys.argv) > 2 else ["BTC-EUR", "ETH-EUR"]


class DayOnly(Strategy):
    """Echtes Daytrading: nur zwischen 06 und 22 Uhr UTC investiert, nachts immer flach."""
    key = "dayonly"
    title = "Nur tagsüber"

    def __init__(self, inner: Strategy, start_hour: int = 6, end_hour: int = 22):
        super().__init__()
        self.inner, self.start_hour, self.end_hour = inner, start_hour, end_hour

    @property
    def warmup_bars(self) -> int:
        return self.inner.warmup_bars

    def on_bar(self, ctx, bars) -> Signal:
        sig = self.inner.on_bar(ctx, bars)
        hour = (bars[-1].ts + timedelta(hours=1)).hour          # Entscheidung am Ende des Stundenbalkens
        if not (self.start_hour <= hour < self.end_hour):
            return Signal(0.0, "Nacht – flach")
        return sig


def run(interval: str, name: str, params: dict, fee: str, lev: float = 1.0, dayonly: bool = False,
        start=None, end=None):
    cfg = AppConfig(mode="backtest", starting_cash=10000.0, fee_profile=fee, market="24/7", interval=interval)
    cfg.autopilot.enabled = False
    cfg.symbols = SYMS
    cfg.risk.max_drawdown_pct = 1.0
    cfg.risk.max_daily_loss_pct = 1.0
    cfg.risk.max_orders_per_day = 100000
    cfg.trading.rebalance_threshold = 0.10
    cfg.trading.use_stop_loss = False
    if lev > 1:
        cfg.trading.leverage = lev
        cfg.risk.max_leverage = lev
        cfg.risk.max_position_pct = lev
        cfg.financing.margin_rate_pa = 0.30                       # Kraken-Margin (0,01–0,02 % je 4 h)
    cal = make_calendar(cfg)
    bars = {}
    for s in SYMS:
        path = DATA / (f"{s}_1h.csv" if interval == "1h" else f"{s}.csv")
        b = load_csv(path, s, cal).bars[s]
        bars[s] = [x for x in b if (start is None or x.ts >= start) and (end is None or x.ts <= end)]
    strat = create_strategy(name, params)
    if dayonly:
        strat = DayOnly(strat)
    eng = TradingEngine(cfg, make_sim_broker(cfg, cal), None, strat, store=None, calendar=cal)
    r = eng.run_backtest(bars)
    curve = r.equity_curve
    return r, curve


def stats(curve, t0, t1):
    """Rendite und größter Rückgang im Messfenster [t0, t1]."""
    pts = [(t, float(v)) for t, v in curve if t0 <= t <= t1]
    if len(pts) < 2:
        return None
    peak, dd = pts[0][1], 0.0
    for _, v in pts:
        peak = max(peak, v)
        dd = max(dd, 1 - v / peak)
    years = (pts[-1][0] - pts[0][0]).days / 365.25
    total = pts[-1][1] / pts[0][1]
    return total - 1, total ** (1 / years) - 1 if years > 0 else 0.0, dd


def main():
    cal = make_calendar(AppConfig(market="24/7"))
    hourly = load_csv(DATA / f"{SYMS[0]}_1h.csv", SYMS[0], cal).bars[SYMS[0]]
    # Messfenster: nach 60 Tagen Vorlauf der Stundenstrategien
    t0 = hourly[0].ts + timedelta(days=60)
    t1 = hourly[-1].ts
    print(f"Messfenster {t0:%d.%m.%Y} – {t1:%d.%m.%Y}, Werte {', '.join(SYMS)}, 10.000 € Start, Kraken-Gebühren")
    print(f"{'Variante':58} {'Gesamt':>8} {'p. a.':>7} {'Rückgang':>9} {'Trades':>7} {'Gebühren':>9}")
    rows = [
        ("Halten (Tageskurse)", "1d", "buy_hold", {}, "kraken", 1.0, False),
        ("Tages-Supertrend (heutige Krypto-Regel)", "1d", "supertrend", {}, "kraken", 1.0, False),
        ("Tages-Supertrend, Limit (Maker)", "1d", "supertrend", {}, "kraken_maker", 1.0, False),
        ("1h Supertrend ATR 10×3", "1h", "supertrend", {}, "kraken", 1.0, False),
        ("1h Supertrend ATR 10×3, Maker", "1h", "supertrend", {}, "kraken_maker", 1.0, False),
        ("1h Supertrend ATR 50×4 (langsam), Maker", "1h", "supertrend", {"atr": 50, "mult": 4.0},
         "kraken_maker", 1.0, False),
        ("1h Supertrend ATR 100×5 (sehr langsam), Maker", "1h", "supertrend", {"atr": 100, "mult": 5.0},
         "kraken_maker", 1.0, False),
        ("1h Ausbruch 48/24 Std., Maker", "1h", "breakout", {"lookback": 48, "exit_lookback": 24},
         "kraken_maker", 1.0, False),
        ("1h Ausbruch 168/72 Std. (Wochenhoch), Maker", "1h", "breakout", {"lookback": 168, "exit_lookback": 72},
         "kraken_maker", 1.0, False),
        ("1h RSI-Umkehr 14 (30/70), Maker", "1h", "rsi", {}, "kraken_maker", 1.0, False),
        ("1h Gleitende Schnitte 24/96, Maker", "1h", "trend_sma", {"fast": 24, "slow": 96}, "kraken_maker", 1.0,
         False),
        ("Daytrading 06–22 Uhr: 1h Supertrend 10×3, Maker", "1h", "supertrend", {}, "kraken_maker", 1.0, True),
        ("Daytrading 06–22 Uhr: 1h Ausbruch 48/24, Maker", "1h", "breakout", {"lookback": 48, "exit_lookback": 24},
         "kraken_maker", 1.0, True),
        ("Tages-Supertrend, Hebel 2x (Margin 30 %)", "1d", "supertrend", {}, "kraken", 2.0, False),
        ("1h Supertrend 50×4, Hebel 2x, Maker", "1h", "supertrend", {"atr": 50, "mult": 4.0}, "kraken_maker", 2.0,
         False),
    ]
    for label, interval, name, params, fee, lev, dayonly in rows:
        try:
            r, curve = run(interval, name, params, fee, lev, dayonly)
        except Exception as exc:
            print(f"{label:58} FEHLER {exc}")
            continue
        st = stats(curve, t0, t1)
        if st is None:
            print(f"{label:58} keine Daten")
            continue
        total, cagr, dd = st
        fills = [f for f in r.fills if t0 <= f.ts <= t1]
        fees = sum(float(f.fee) for f in fills)
        print(f"{label:58} {total * 100:+7.1f}% {cagr * 100:+6.1f}% {-dd * 100:8.1f}% {len(fills):7d} "
              f"{fees:8.0f} €", flush=True)


if __name__ == "__main__":
    main()
