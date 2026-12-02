"""KI-Kandidat: Gradient Boosting (Entscheidungsbaum-Ensemble) mit rollierendem Training.

Sagt nicht den nächsten Tag vorher (reines Rauschen), sondern ob der Kurs in ``horizon`` Handelstagen
(Standard 21 ≈ 1 Monat) höher steht. Merkmale: Renditen über 1 Woche bis 1 Jahr, Schwankung,
Abstand zu 50-/200-Tage-Linie, Abstand zum Jahreshoch.

Strikt ohne Blick in die Zukunft: Trainiert wird nur mit Zeitpunkten, deren Ergebnis zum
Entscheidungszeitpunkt schon feststand (t + horizon <= heute). Neu trainiert wird monatlich.
"""
from __future__ import annotations

import numpy as np

from .base import Param, Signal, Strategy, StrategyContext, closes

try:
    from sklearn.ensemble import HistGradientBoostingClassifier
    HAVE_GBM = True
except Exception:  # pragma: no cover
    HAVE_GBM = False

LOOKBACK = 252


def _rolling(x: np.ndarray, k: int, fn) -> np.ndarray:
    out = np.full(len(x), np.nan)
    if len(x) >= k:
        win = np.lib.stride_tricks.sliding_window_view(x, k)
        out[k - 1:] = fn(win, axis=1)
    return out


def gbm_features(c: np.ndarray) -> np.ndarray:
    """Merkmale je Zeitpunkt t (nur Daten bis t). Die ersten 252 Zeilen sind unvollständig (NaN)."""
    n = len(c)
    logc = np.log(c)

    def ret(k):
        out = np.full(n, np.nan)
        out[k:] = logc[k:] - logc[:-k]
        return out
    r1 = np.diff(logc, prepend=np.nan)
    r1f = np.where(np.isfinite(r1), r1, 0.0)
    cols = [ret(5), ret(21), ret(63), ret(126), ret(252),
            _rolling(r1f, 21, np.std), _rolling(r1f, 63, np.std),
            c / _rolling(c, 50, np.mean) - 1, c / _rolling(c, 200, np.mean) - 1,
            c / _rolling(c, 252, np.max) - 1]
    X = np.column_stack(cols)
    X[:LOOKBACK] = np.nan
    return X


class GradientBoostingTrend(Strategy):
    key = "gbm_trend"
    title = "KI – Gradient Boosting (Monatssicht)"
    description = ("Lernendes Modell (Entscheidungsbäume) schätzt, ob der Kurs in einem Monat höher steht. "
                   "Trainiert monatlich nur mit Vergangenheitsdaten. Investiert ab 55 %, steigt unter 45 % aus.")
    params_spec = (
        Param("horizon", 21, "Vorhersage-Horizont (Balken)", 5, 126),
        Param("train_window", 1000, "Trainingsfenster (Balken)", 250, 5000),
        Param("retrain_every", 21, "Neu trainieren alle N Balken", 1, 252),
        Param("long_above", 0.55, "Investieren ab Wahrscheinlichkeit", 0.5, 0.95),
        Param("exit_below", 0.45, "Aussteigen unter Wahrscheinlichkeit", 0.05, 0.5),
    )

    def __init__(self, **params):
        if not HAVE_GBM:
            raise RuntimeError("Für die KI-Strategie bitte scikit-learn installieren (pip install scikit-learn)")
        super().__init__(**params)

    @property
    def warmup_bars(self) -> int:
        return LOOKBACK + int(self.params["horizon"]) + 260

    def on_bar(self, ctx: StrategyContext, bars) -> Signal:
        h = int(self.params["horizon"])
        need = LOOKBACK + h + 250
        if len(bars) < need:
            return Signal(None, "Aufwärmphase (KI braucht gut 2 Jahre Kursgeschichte)")
        window = int(self.params["train_window"])
        c = closes(bars, min(len(bars), window + LOOKBACK + h))
        st = ctx.state
        st["since"] = st.get("since", 10 ** 9) + 1
        X = gbm_features(c)
        model = st.get("model")
        if model is None or st["since"] >= int(self.params["retrain_every"]):
            logc = np.log(c)
            last_known = len(c) - 1 - h                    # Ziel nur, wo t + h schon vorbei ist
            idx = np.arange(LOOKBACK, last_known + 1)
            y = (logc[idx + h] - logc[idx] > 0).astype(int)
            Xt = X[idx]
            mask = np.isfinite(Xt).all(axis=1)
            Xt, y = Xt[mask], y[mask]
            if len(y) < 200 or len(np.unique(y)) < 2:
                return Signal(None, "zu wenig Trainingsdaten")
            model = HistGradientBoostingClassifier(max_depth=3, learning_rate=0.05, max_iter=150,
                                                   l2_regularization=1.0, min_samples_leaf=40, random_state=7)
            model.fit(Xt, y)
            st["model"], st["since"] = model, 0
        x_now = X[-1:]
        if not np.isfinite(x_now).all():
            return Signal(None, "Merkmale unvollständig")
        p = float(model.predict_proba(x_now)[0, 1])
        prev = st.get("target", 0.0)
        if p >= float(self.params["long_above"]):
            target = 1.0
        elif p < float(self.params["exit_below"]):
            target = 0.0
        else:
            target = prev                                    # Zwischenzone: Position halten (weniger Handel)
        st["target"] = target
        return Signal(target, f"KI: P(höher in {h} Tagen)={p:.2f}")
