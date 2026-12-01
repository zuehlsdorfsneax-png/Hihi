"""Maschinelles Lernen: logistische Regression mit rollierendem Training (walk-forward).

Strikt ohne Blick in die Zukunft: Trainiert wird nur auf Balken, deren
Ziel (Rendite des Folgebalkens) zum Entscheidungszeitpunkt bereits bekannt ist.
Skalierung wird nur auf den Trainingsdaten angepasst (Pipeline).
"""
from __future__ import annotations

import numpy as np

from .base import Param, Signal, Strategy, StrategyContext, clamp_short, closes

try:  # scikit-learn ist optional
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    HAVE_SKLEARN = True
except Exception:  # pragma: no cover
    HAVE_SKLEARN = False


def features(c: np.ndarray) -> np.ndarray:
    """Merkmale je Zeitpunkt t (nur Daten bis t). Erste 20 Zeilen sind NaN."""
    n = len(c)
    out = np.full((n, 5), np.nan)
    logc = np.log(c)
    r1 = np.diff(logc, prepend=np.nan)
    for t in range(20, n):
        out[t, 0] = logc[t] - logc[t - 1]
        out[t, 1] = logc[t] - logc[t - 5]
        out[t, 2] = logc[t] - logc[t - 20]
        out[t, 3] = np.nanstd(r1[t - 9:t + 1])
        out[t, 4] = c[t] / c[t - 19:t + 1].mean() - 1
    return out


class LogisticML(Strategy):
    key = "logit_ml"
    title = "ML – logistische Regression"
    description = ("Schätzt die Wahrscheinlichkeit eines steigenden Folgebalkens aus Renditen, "
                   "Streuung und Abstand zum Mittel. Rollierendes Training ohne Zukunftsdaten.")
    params_spec = (
        Param("train_window", 120, "Trainingsfenster (Balken)", 60, 5000),
        Param("retrain_every", 20, "Neu trainieren alle N Balken", 1, 1000),
        Param("long_above", 0.55, "Long ab Wahrscheinlichkeit", 0.5, 0.99),
        Param("short_below", 0.45, "Short unter Wahrscheinlichkeit", 0.01, 0.5),
        Param("C", 1.0, "Regularisierung C", 0.001, 100.0),
    )

    def __init__(self, **params):
        if not HAVE_SKLEARN:
            raise RuntimeError("Für die ML-Strategie bitte scikit-learn installieren (pip install scikit-learn)")
        super().__init__(**params)

    @property
    def warmup_bars(self) -> int:
        return int(self.params["train_window"]) + 25

    def on_bar(self, ctx: StrategyContext, bars) -> Signal:
        window = int(self.params["train_window"])
        if len(bars) < window + 22:
            return Signal(None, "Aufwärmphase")
        c = closes(bars, window + 22)
        X = features(c)
        y = (np.diff(c, append=np.nan) > 0).astype(float)
        # Trainingsdaten: Zeilen mit gültigen Merkmalen UND bekanntem Ziel (nicht der letzte Balken)
        train_idx = np.arange(20, len(c) - 1)
        st = ctx.state
        st["since"] = st.get("since", 10**9) + 1
        model = st.get("model")
        if model is None or st["since"] >= int(self.params["retrain_every"]):
            Xt, yt = X[train_idx], y[train_idx]
            mask = np.isfinite(Xt).all(axis=1)
            Xt, yt = Xt[mask], yt[mask]
            if len(np.unique(yt)) < 2:
                return Signal(None, "Training nicht möglich (nur eine Klasse)")
            model = make_pipeline(StandardScaler(), LogisticRegression(C=float(self.params["C"]), max_iter=500))
            model.fit(Xt, yt)
            st["model"] = model
            st["since"] = 0
        x_now = X[-1:]
        if not np.isfinite(x_now).all():
            return Signal(None, "Merkmale unvollständig")
        prob = float(model.predict_proba(x_now)[0, 1])
        if prob >= float(self.params["long_above"]):
            return Signal(1.0, f"P(steigt)={prob:.2f}")
        if prob <= float(self.params["short_below"]):
            return Signal(clamp_short(-1.0, ctx.allow_short), f"P(steigt)={prob:.2f}")
        return Signal(0.0, f"P(steigt)={prob:.2f} – neutral")
