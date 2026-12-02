"""Gebührenprofile, Spread/Slippage und Finanzierungskosten.

Die Profile bilden die im Fahrplan (Stand 01.12.2026) recherchierten
Standardtarife vereinfacht ab. Für echte Entscheidungen gilt immer das
aktuelle Preisverzeichnis des Brokers.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_DOWN, Decimal

from .money import CENT, ZERO, D, cents, price


@dataclass(frozen=True)
class FeeProfile:
    key: str
    name: str
    fixed: Decimal = ZERO          # Grundbetrag je Ausführung
    pct: Decimal = ZERO            # Anteil am Ordervolumen (0.0025 = 0,25 %)
    minimum: Decimal = ZERO        # Mindestprovision
    maximum: Decimal | None = None # Höchstprovision
    venue_fee: Decimal = ZERO      # Platzentgelt / Fremdspesen
    free_from: Decimal | None = None  # ab diesem Volumen 0 € Provision (z. B. PRIME+)
    note: str = ""

    def fee(self, notional) -> Decimal:
        """Gebühr für eine Ausführung mit dem Kurswert ``notional``."""
        notional = abs(D(notional))
        if notional == 0:
            return ZERO
        if self.free_from is not None and notional >= self.free_from:
            commission = ZERO
        else:
            commission = self.fixed + self.pct * notional
            if commission < self.minimum:
                commission = self.minimum
            if self.maximum is not None and commission > self.maximum:
                commission = self.maximum
        return cents(commission + self.venue_fee)


FEE_PROFILES: dict[str, FeeProfile] = {
    p.key: p
    for p in [
        FeeProfile("zero", "Gebührenfrei (Test)"),
        FeeProfile("trade_republic", "Trade Republic – 1 € je Order", fixed=D("1.00"),
                   note="Fremdkostenpauschale 1 €; Spread kommt zusätzlich."),
        FeeProfile("scalable_free", "Scalable Capital FREE – 0,99 € (EIX)", fixed=D("0.99"),
                   note="Xetra/gettex kosten 1,99 €."),
        FeeProfile("scalable_prime", "Scalable Capital PRIME+ – 0 € ab 250 €", fixed=D("0.99"),
                   free_from=D("250"), note="Monatsgebühr 4,99 € nicht enthalten."),
        FeeProfile("comdirect", "comdirect – 4,90 € + 0,25 % (min 9,90 / max 59,90)",
                   fixed=D("4.90"), pct=D("0.0025"), minimum=D("9.90"), maximum=D("59.90"),
                   note="Platzentgelte je Börse zusätzlich."),
        FeeProfile("ibkr_tiered", "Interactive Brokers – gestaffelt 0,05 % (min 1,25 €)",
                   pct=D("0.0005"), minimum=D("1.25"), note="Börsen-/Drittkosten zusätzlich."),
        FeeProfile("ibkr_fixed", "Interactive Brokers – Fixpreis 0,05 % (min 3 €)",
                   pct=D("0.0005"), minimum=D("3.00")),
        FeeProfile("kraken", "Kraken Pro – 0,40 % je Auftrag (Krypto)", pct=D("0.004"),
                   note="Taker-Gebühr der untersten Stufe; Maker 0,25 %, bei mehr Monatsvolumen günstiger."),
        FeeProfile("kraken_maker", "Kraken Pro – Limit (Maker) 0,25 % je Auftrag", pct=D("0.0025"),
                   note="Nur wenn der Limit-Auftrag als Maker ausgeführt wird; sonst gilt 0,40 %."),
        FeeProfile("alpaca", "Alpaca – US-Aktien provisionsfrei",
                   note="Regulatorische Gebühren beim Verkauf nicht modelliert."),
    ]
}


def get_fee_profile(key: str) -> FeeProfile:
    try:
        return FEE_PROFILES[key]
    except KeyError as exc:
        raise ValueError(f"Unbekanntes Gebührenprofil: {key}") from exc


@dataclass(frozen=True)
class ExecutionModel:
    """Modellierter Preisnachteil je Ausführung (Fahrplan S. 11: 0,03 % + 0,02 %)."""
    half_spread_bps: Decimal = D("3")
    slippage_bps: Decimal = D("2")

    def exec_price(self, is_buy: bool, ref_price, bid=None, ask=None) -> Decimal:
        ref_price = D(ref_price)
        slip = ref_price * self.slippage_bps / D(10000)
        if is_buy:
            base = D(ask) if ask is not None else ref_price * (1 + self.half_spread_bps / D(10000))
            return price(base + slip)
        base = D(bid) if bid is not None else ref_price * (1 - self.half_spread_bps / D(10000))
        return price(max(base - slip, CENT))


@dataclass(frozen=True)
class FinancingModel:
    """Kosten für Hebel (Sollzinsen) und Leerverkauf (Leihgebühr)."""
    margin_rate_pa: Decimal = D("0.07")
    borrow_rate_pa: Decimal = D("0.03")
    maintenance_margin: Decimal = D("0.25")   # Mindest-Eigenkapital je Brutto-Exposure
    day_count: int = 360
    cash_rate_pa: Decimal = D("0")            # Guthabenzins auf positives Cash (viele Broker zahlen 2–4 %)

    def daily_cost(self, cash: Decimal, short_value: Decimal, days: int = 1) -> tuple[Decimal, Decimal]:
        interest = ZERO
        borrow = ZERO
        if cash < 0:
            interest = cents(-cash * self.margin_rate_pa * days / self.day_count)
        if short_value > 0:
            borrow = cents(short_value * self.borrow_rate_pa * days / self.day_count)
        if cash > 0 and self.cash_rate_pa > 0:
            interest -= cents(cash * self.cash_rate_pa * days / 365)   # negativ = Gutschrift
        return interest, borrow


def affordable_notional(cash, fee_profile: FeeProfile, sell_reserve: bool = True) -> Decimal:
    """Größter Kurswert, der inkl. Kaufgebühr (und Verkaufsreserve) bezahlbar ist.

    Beispiel Fahrplan S. 9: 10 € Cash, 1 € Kauf, 1 € Verkaufsreserve -> 8 €.
    """
    cash = D(cash)
    if cash <= 0:
        return ZERO
    value = cash
    for _ in range(20):
        fees = fee_profile.fee(value) * (2 if sell_reserve else 1)
        new_value = cash - fees
        if new_value <= 0:
            return ZERO
        if new_value == value:
            break
        value = new_value
    # Sicherheitsprüfung wegen Stufen (Mindestprovision / free_from)
    while value > 0 and value + fee_profile.fee(value) * (2 if sell_reserve else 1) > cash:
        value -= CENT
    return max(value, ZERO).quantize(CENT, rounding=ROUND_DOWN)   # nie aufrunden: sonst fehlt ein halber Cent
