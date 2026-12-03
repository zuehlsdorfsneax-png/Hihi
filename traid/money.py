"""Geldrechnung mit Decimal – niemals float für Beträge.

Alle Beträge im Kassenbuch werden auf den Cent gerundet (ROUND_HALF_UP).
Stückzahlen werden immer abgerundet (ROUND_DOWN), damit nie mehr gekauft
wird, als bezahlt werden kann.
"""
from __future__ import annotations

from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal, InvalidOperation, getcontext

getcontext().prec = 28

ZERO = Decimal("0")
ONE = Decimal("1")
CENT = Decimal("0.01")
PRICE_STEP = Decimal("0.0001")
AVG_STEP = Decimal("0.00000001")
FRACTION_STEP = Decimal("0.00000001")   # Bruchstücke bis 1e-8 (Kleinstbeträge ab 1 Cent)


def D(value) -> Decimal:
    """Wandelt int/str/float/Decimal sicher in Decimal um.

    float wird über str() konvertiert, damit 0.1 nicht zu
    0.1000000000000000055511151231257827 wird.
    """
    if isinstance(value, Decimal):
        return value
    if value is None:
        raise ValueError("Wert fehlt (None)")
    if isinstance(value, bool):
        raise ValueError("bool ist kein Betrag")
    if isinstance(value, float):
        if value != value or value in (float("inf"), float("-inf")):
            raise ValueError(f"Ungültige Zahl: {value}")
        return Decimal(repr(value))
    if isinstance(value, str):
        text = value.strip().replace(" ", "")
        if not text:
            raise ValueError("Leerer Betrag")
        # Deutsches Format "1.234,56" akzeptieren
        if "," in text:
            text = text.replace(".", "").replace(",", ".")
        try:
            result = Decimal(text)
        except InvalidOperation as exc:
            raise ValueError(f"Kein gültiger Betrag: {value!r}") from exc
        if not result.is_finite():
            raise ValueError(f"Ungültige Zahl: {value!r}")
        return result
    return Decimal(value)


def cents(value) -> Decimal:
    """Rundet kaufmännisch auf den Cent."""
    return D(value).quantize(CENT, rounding=ROUND_HALF_UP)


def price(value) -> Decimal:
    return D(value).quantize(PRICE_STEP, rounding=ROUND_HALF_UP)


def round_qty(qty, fractional: bool, step: Decimal = FRACTION_STEP) -> Decimal:
    """Rundet eine Stückzahl betragsmäßig ab (Richtung null)."""
    qty = D(qty)
    unit = step if fractional else ONE
    sign = -1 if qty < 0 else 1
    rounded = (abs(qty) / unit).to_integral_value(rounding=ROUND_DOWN) * unit
    if not rounded:
        return ZERO
    return plain(rounded * sign)


def plain(value: Decimal) -> Decimal:
    """Entfernt überflüssige Nachkommanullen ohne Exponentenschreibweise (10 statt 1E+1)."""
    value = D(value)
    if value == value.to_integral_value():
        return value.quantize(ONE)
    return value.normalize()


def sign(value) -> int:
    value = D(value)
    if value > 0:
        return 1
    if value < 0:
        return -1
    return 0


def fmt_money(value, currency: str = "EUR", signed: bool = False) -> str:
    """Deutsches Format: 1.234,56 €"""
    if value is None:
        return "–"
    value = cents(value)
    symbol = {"EUR": "€", "USD": "$"}.get(currency, currency)
    text = f"{abs(value):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    prefix = "-" if value < 0 else ("+" if signed and value > 0 else "")
    return f"{prefix}{text} {symbol}"


def fmt_pct(value, signed: bool = False, digits: int = 2) -> str:
    if value is None:
        return "–"
    value = D(value) * 100
    text = f"{abs(value):.{digits}f}".replace(".", ",")
    prefix = "-" if value < 0 else ("+" if signed and value > 0 else "")
    return f"{prefix}{text} %"


def fmt_qty(value) -> str:
    value = D(value)
    if value == value.to_integral_value():
        return f"{int(value)}"
    return f"{value.normalize():f}".replace(".", ",")


def fmt_price(value) -> str:
    """Kurs im deutschen Format ohne Währung: 2 Nachkommastellen, bei Kleinstkursen (< 1) mehr – 1.058,80 / 0,4712."""
    if value is None:
        return "–"
    value = D(value)
    size = abs(value)
    digits = 2 if size >= 1 else (4 if size >= D("0.01") else 6)
    text = f"{size:,.{digits}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{'-' if value < 0 else ''}{text}"


def fmt_factor(value, digits: int = 2) -> str:
    """Faktor wie Hebel im deutschen Format: 1,17×"""
    if value is None:
        return "–"
    value = float(value)
    if value in (float("inf"), float("-inf")):
        return "∞"
    return f"{value:.{digits}f}".replace(".", ",") + "×"
