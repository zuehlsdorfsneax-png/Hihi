"""Stufe wechseln, ohne alles zu verkaufen (Version 4.1).

Bis Version 4.0 musste der Autopilot für einen Stufenwechsel ganz gestoppt werden – im Konto ging das nur über
„Alles verkaufen“. Werte, die die neue Stufe nicht kennt, blieben danach außerdem für immer im Depot liegen (ohne neue
Kurse, nie verkauft). Jetzt reicht ein Klick: Diese Vorschau zeigt vorher, was bleibt, was verkauft wird und was neu
dazukommt. Gehandelt werden nur die Unterschiede (traid/engine.py: ``_find_leftovers``/``_unwind_leftovers``).
"""
from __future__ import annotations

import copy
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Callable

from .config import RISK_PRESETS, AppConfig, apply_risk_preset, effective_config, matching_preset
from .money import fmt_money

ZERO = Decimal(0)


def level_title(key: str | None) -> str:
    """„Clever“ für den Schlüssel ``clever`` – „Eigene Auswahl“ ohne passende Stufe."""
    return RISK_PRESETS[key]["name"].split(" (")[0] if key in RISK_PRESETS else "Eigene Auswahl"


def current_level(cfg: AppConfig) -> str | None:
    return matching_preset(cfg.autopilot) if cfg.autopilot.enabled else None


def with_level(cfg: AppConfig, key: str) -> AppConfig:
    """Kopie der Einstellungen mit der Stufe ``key`` – alles andere (Broker, Benachrichtigungen …) bleibt."""
    new = copy.deepcopy(cfg)
    apply_risk_preset(new.autopilot, key)
    return new


def level_symbols(cfg: AppConfig, key: str) -> list[str]:
    """Werte, mit denen die Stufe ``key`` bei diesem Konto (Broker) handelt."""
    return list(effective_config(with_level(cfg, key)).symbols)


@dataclass
class Item:
    symbol: str
    name: str
    value: Decimal = ZERO
    pnl: Decimal | None = None
    short: bool = False


@dataclass
class SwitchPlan:
    key: str | None                                     # neue Stufe – None = eigene Auswahl (Häkchen, Version 4.2)
    current: str | None
    ccy: str = "EUR"
    keep: list[Item] = field(default_factory=list)      # bleibt – die neue Stufe passt nur die Größe an
    sell: list[Item] = field(default_factory=list)      # gehört nicht zur neuen Stufe – wird verkauft
    manual: list[Item] = field(default_factory=list)    # von Hand gekauft – bleibt unberührt
    new: list[Item] = field(default_factory=list)       # neu in der Auswahl – darf die neue Stufe zusätzlich kaufen
    drop: list[Item] = field(default_factory=list)      # fällt aus der Auswahl, gerade nicht im Depot (4.2)
    running: bool = False                               # Autopilot arbeitet gerade (sonst: beim nächsten Start)
    unchanged: bool = False                             # nichts würde sich ändern

    @property
    def title(self) -> str:
        return level_title(self.key)

    @property
    def same(self) -> bool:
        return self.unchanged

    @property
    def _goal(self) -> str:
        return f"zu „{self.title}“" if self.key else "zur neuen Auswahl"

    @property
    def sell_value(self) -> Decimal:
        return sum((abs(i.value) for i in self.sell), ZERO)

    @property
    def sell_pnl(self) -> Decimal:
        return sum((i.pnl or ZERO for i in self.sell), ZERO)

    def _names(self, items: list[Item], with_value: bool = False, closing: bool = False) -> str:
        out = []
        for i in items:
            label = i.name + ((" (Short – wird zurückgekauft)" if closing else " (Short)") if i.short else "")
            out.append(f"{label} ≈ {fmt_money(abs(i.value), self.ccy)}" if with_value and i.value else label)
        return ", ".join(out)

    def lines(self) -> list[tuple[str, str]]:
        """Die Vorschau als Sätze: (Art, Text). Art: keep | sell | new | drop | manual | info."""
        if self.same:
            return [("info", (f"„{self.title}“ ist" if self.key else "Diese Auswahl ist")
                     + " schon eingestellt – es ändert sich nichts.")]
        out: list[tuple[str, str]] = []
        if self.sell:
            text = (f"Wird verkauft, weil es nicht {self._goal} gehört: "
                    f"{self._names(self.sell, True, closing=True)}.")
            if len(self.sell) > 1:
                text += f" Zusammen ≈ {fmt_money(self.sell_value, self.ccy)}."
            if self.sell_pnl:
                text += f" Ergebnis dabei {fmt_money(self.sell_pnl, self.ccy, True)}."
            out.append(("sell", text))
        else:
            out.append(("sell", f"Verkauft wird nichts komplett – alle Werte gehören auch "
                                f"{'zur neuen Stufe' if self.key else 'zur neuen Auswahl'}."
                        if self.keep else "Verkauft wird nichts."))
        rules = "die neue Stufe" if self.key else "die neue Auswahl"
        if self.keep:
            out.append(("keep", f"Bleibt im Depot: {self._names(self.keep)}. {rules[0].upper() + rules[1:]} passt nur "
                                "die Größe an (nachgekauft oder teilweise verkauft wird nur der Unterschied)."))
        if self.new:
            out.append(("new", f"Neu dazu: {self._names(self.new)} – TRAID kauft, sobald die Regeln es sagen."))
        if self.drop:
            out.append(("drop", f"Kauft TRAID ab jetzt nicht mehr: {self._names(self.drop)} (gerade nicht im Depot)."))
        if self.manual:
            out.append(("manual", f"Von Hand gekauft, bleibt unberührt: {self._names(self.manual)}."))
        when = ("Ausgeführt wird zum nächsten Handelszeitpunkt (Börse offen, Krypto rund um die Uhr)."
                if self.running else "Ausgeführt wird, sobald der Autopilot arbeitet.")
        costs = "Gebühren fallen nur für die Unterschiede an."
        if self.sell_pnl > 0:
            costs += " Gewinne aus den Verkäufen können Steuer kosten (Schätzung in der Übersicht)."
        out.append(("info", f"{when} {costs}"))
        return out

    def as_dict(self) -> dict:
        def items(xs):
            return [{"symbol": i.symbol, "name": i.name, "short": i.short,
                     "valueText": fmt_money(abs(i.value), self.ccy) if i.value else "",
                     "pnlText": fmt_money(i.pnl, self.ccy, True) if i.pnl else ""} for i in xs]
        return {"key": self.key, "title": self.title, "current": self.current,
                "currentTitle": level_title(self.current), "same": self.same, "running": self.running,
                "keep": items(self.keep), "sell": items(self.sell), "new": items(self.new), "drop": items(self.drop),
                "manual": items(self.manual), "sellValueText": fmt_money(self.sell_value, self.ccy),
                "lines": [{"kind": k, "text": t} for k, t in self.lines()]}


def plan_switch(cfg: AppConfig, key: str, snap=None, auto_symbols: set[str] | None = None,
                name_of: Callable[[str], str] | None = None, running: bool = False) -> SwitchPlan:
    """Was passiert mit dem jetzigen Bestand, wenn das Konto auf die Stufe ``key`` wechselt?

    ``snap``: Engine-Schnappschuss (Bestand mit aktuellen Kursen) oder None (noch nichts gekauft).
    ``auto_symbols``: Werte, die TRAID selbst gehandelt hat (Store.auto_traded_symbols) – nur die verkauft der
    Stufenwechsel. None = alle gehaltenen Werte gelten als von TRAID gekauft.
    """
    if key not in RISK_PRESETS:
        raise ValueError(f"Unbekannte Stufe: {key}")
    plan = plan_for(cfg, with_level(cfg, key), snap, auto_symbols, name_of, running)
    plan.key, plan.unchanged = key, key == current_level(cfg)
    return plan


def plan_for(cfg: AppConfig, new_cfg: AppConfig, snap=None, auto_symbols: set[str] | None = None,
             name_of: Callable[[str], str] | None = None, running: bool = False) -> SwitchPlan:
    """Wie :func:`plan_switch`, aber für beliebige neue Einstellungen – z. B. eigene Häkchen „was der Autopilot
    kaufen darf“ (Version 4.2). Passt die Auswahl genau zu einer Stufe, heißt der Plan wie diese Stufe."""
    name_of = name_of or (lambda s: s)
    plan = SwitchPlan(key=current_level(new_cfg), current=current_level(cfg), running=running,
                      unchanged=(cfg.autopilot == new_cfg.autopilot and cfg.custom_assets == new_cfg.custom_assets))
    new_symbols = list(effective_config(new_cfg).symbols)
    target = set(new_symbols)
    old_symbols = list(effective_config(cfg).symbols)
    held: dict[str, Item] = {}
    if snap is not None:
        plan.ccy = snap.account.currency
        for symbol, pos in snap.account.positions.items():
            if not pos.qty:
                continue
            price = pos.last_price or pos.avg_price or ZERO
            pnl = (price - pos.avg_price) * pos.qty if pos.avg_price else None
            held[symbol] = Item(symbol, name_of(symbol), pos.qty * price, pnl, pos.qty < 0)
    for symbol, item in held.items():
        if symbol in target:
            plan.keep.append(item)
        elif auto_symbols is None or symbol in auto_symbols:
            plan.sell.append(item)
        else:
            plan.manual.append(item)
    # „neu“ heißt: war bisher nicht in der Auswahl (Werte, die nur gerade nicht im Depot sind, sind nicht neu)
    plan.new = [Item(s, name_of(s)) for s in new_symbols if s not in held and s not in old_symbols]
    plan.drop = [Item(s, name_of(s)) for s in old_symbols if s not in target and s not in held]
    for group in (plan.keep, plan.sell, plan.manual):
        group.sort(key=lambda i: -abs(i.value))
    return plan


def leftover_candidates(store, cfg: AppConfig) -> list[str]:
    """Broker-Konto vor dem Start (ohne Verbindung): Werte, die TRAID selbst gekauft hat und die nicht (mehr) zu den
    eingestellten Werten gehören – die verkauft der Lauf zum nächsten Handelszeitpunkt. Für die ECHTGELD-Bestätigung,
    damit kein Verkauf mit echtem Geld überrascht. Wie viel davon noch beim Broker liegt, prüft erst der Lauf."""
    if store is None or cfg.mode not in ("broker_paper", "live"):
        return []
    from .portfolio import Account
    acct = Account(ZERO, cfg.currency)
    for fill in store.fills_for_account(cfg.mode, cfg.broker):
        acct.apply_fill(fill)
    current = set(effective_config(cfg).symbols)
    auto = store.auto_traded_symbols(mode=cfg.mode, broker=cfg.broker)
    return sorted(s for s, p in acct.positions.items() if p.qty and s not in current and s in auto)
