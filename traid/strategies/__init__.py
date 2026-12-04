"""Strategie-Register."""
from __future__ import annotations

from .auto import AutoPilot
from .base import Param, Signal, Strategy, StrategyContext
from .classic import (AcceleratingMomentum, ConnorsRSI2, DualMomentum, HybridAssetAllocation, LeveragedTrend,
                      MACDTrend, Supertrend, TimeSeriesMomentum, Turtle)
from .gbm import HAVE_GBM, GradientBoostingTrend
from .ml import HAVE_SKLEARN, LogisticML
from .robust import Ensemble, MomentumRotation, TrendFilter, TrendMulti
from .rules import Breakout, BuyAndHold, Cash, ManualOnly, MeanReversion, RSIReversal, TrendSMA
from .sleeves import Sleeves

REGISTRY: dict[str, type[Strategy]] = {
    cls.key: cls
    for cls in (AutoPilot, Ensemble, TrendMulti, TrendFilter, MomentumRotation, TrendSMA, MeanReversion, Breakout,
                RSIReversal, LogisticML, GradientBoostingTrend, DualMomentum, AcceleratingMomentum,
                HybridAssetAllocation, Turtle, MACDTrend, ConnorsRSI2, Supertrend, TimeSeriesMomentum, LeveragedTrend,
                BuyAndHold, Cash, ManualOnly, Sleeves)
}


def available() -> dict[str, type[Strategy]]:
    return {k: v for k, v in REGISTRY.items()
            if (k != "logit_ml" or HAVE_SKLEARN) and (k != "gbm_trend" or HAVE_GBM)}


def create_strategy(name: str, params: dict | None = None) -> Strategy:
    try:
        cls = REGISTRY[name]
    except KeyError as exc:
        raise ValueError(f"Unbekannte Strategie: {name}. Verfügbar: {', '.join(REGISTRY)}") from exc
    return cls(**(params or {}))


__all__ = ["REGISTRY", "Param", "Signal", "Strategy", "StrategyContext", "available", "create_strategy"]
