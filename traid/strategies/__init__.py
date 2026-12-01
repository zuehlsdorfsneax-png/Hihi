"""Strategie-Register."""
from __future__ import annotations

from .auto import AutoPilot
from .base import Param, Signal, Strategy, StrategyContext
from .ml import HAVE_SKLEARN, LogisticML
from .robust import Ensemble, MomentumRotation, TrendFilter, TrendMulti
from .rules import Breakout, BuyAndHold, Cash, ManualOnly, MeanReversion, RSIReversal, TrendSMA

REGISTRY: dict[str, type[Strategy]] = {
    cls.key: cls
    for cls in (AutoPilot, Ensemble, TrendMulti, TrendFilter, MomentumRotation, TrendSMA, MeanReversion, Breakout, RSIReversal, LogisticML,
                BuyAndHold, Cash, ManualOnly)
}


def available() -> dict[str, type[Strategy]]:
    return {k: v for k, v in REGISTRY.items() if k != "logit_ml" or HAVE_SKLEARN}


def create_strategy(name: str, params: dict | None = None) -> Strategy:
    try:
        cls = REGISTRY[name]
    except KeyError as exc:
        raise ValueError(f"Unbekannte Strategie: {name}. Verfügbar: {', '.join(REGISTRY)}") from exc
    return cls(**(params or {}))


__all__ = ["REGISTRY", "Param", "Signal", "Strategy", "StrategyContext", "available", "create_strategy"]
