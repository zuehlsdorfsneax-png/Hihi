"""Schnittstelle, die jeder Broker (Simulator, Alpaca, IBKR) erfüllt."""
from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime
from decimal import Decimal

from ..models import AccountSnapshot, Fill, Order


class BrokerError(RuntimeError):
    """Fehler vom Broker (Verbindung, Ablehnung, Authentifizierung)."""


class Broker(ABC):
    name: str = "broker"
    #: True, wenn Aufträge echtes Geld bewegen
    is_live_money: bool = False
    #: True, wenn der Broker eigene Ausführungen erzeugt (Simulator braucht Kurse)
    needs_prices: bool = False
    #: kleinster Stückschritt für Bruchstücke beim Broker
    qty_step: Decimal = Decimal("0.00000001")
    #: kleinster Orderwert, den der Broker annimmt
    min_notional: Decimal = Decimal("0.01")

    def connect(self) -> None:  # pragma: no cover - Standard: nichts zu tun
        pass

    def close(self) -> None:  # pragma: no cover
        pass

    @abstractmethod
    def account(self) -> AccountSnapshot: ...

    @abstractmethod
    def submit_order(self, order: Order) -> Order:
        """Übermittelt einen Auftrag. Gibt den aktualisierten Auftrag zurück (Status/Broker-ID)."""

    @abstractmethod
    def cancel_order(self, order_id: str) -> None: ...

    @abstractmethod
    def open_orders(self) -> list[Order]: ...

    @abstractmethod
    def poll_fills(self) -> list[Fill]:
        """Neue Ausführungen seit dem letzten Aufruf."""

    def poll_order_updates(self) -> list[Order]:
        """Geänderte Aufträge (Status) seit dem letzten Aufruf."""
        return []

    def cancel_all(self) -> None:
        for order in self.open_orders():
            self.cancel_order(order.id)

    @abstractmethod
    def close_all_positions(self) -> None:
        """Alle Positionen zum Marktpreis schließen (Not-Aus)."""

    def market_is_open(self, now: datetime) -> bool | None:
        """Vom Broker gemeldeter Marktstatus (None = unbekannt)."""
        return None

    def is_paper_account(self) -> bool | None:
        """True/False wenn der Broker es weiß, sonst None."""
        return None

    def min_qty(self, symbol: str) -> Decimal | None:
        """Kleinste handelbare Stückzahl für ``symbol`` (None = keine bekannte Grenze)."""
        return None

    def financing_costs(self, since: datetime) -> Decimal | None:
        """Tatsächlich berechnete Leih-/Margin-Gebühren seit ``since`` in der Kontowährung (None = unbekannt,
        dann schätzt TRAID)."""
        return None

    def can_withdraw(self) -> bool | None:
        """Darf der API-Schlüssel Geld auszahlen? (None = nicht prüfbar)"""
        return None

    def short_positions(self) -> dict[str, Decimal] | None:
        """Short-Positionen getrennt von Spot-Beständen (Symbol -> Menge, positiv). None = der Broker meldet nur
        Netto-Positionen (Short = negative Menge), z. B. IBKR, Alpaca, Simulator."""
        return None

    def test_order(self, symbol: str, side: str, qty: Decimal, margin: bool = False) -> tuple[bool, str]:
        """Auftrag nur PRÜFEN lassen, nicht ausführen (Schlüssel, Rechte, Mindestmenge)."""
        return False, f"{self.name}: Testauftrag ohne Ausführung wird von diesem Broker nicht unterstützt"
