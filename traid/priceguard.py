"""Kursprüfung: Schutz vor Datenfehlern der Kursquelle.

Kursquellen liefern selten, aber immer wieder falsche Kurse – ein verrutschtes Komma (×10, ×0,1), ein nicht
eingerechneter Aktiensplit, ein Ausreißer für einen Tag. Ohne Prüfung würde TRAID darauf handeln: verkaufen, weil der
Kurs „abgestürzt“ ist, oder zehnmal zu viel kaufen, weil der Wert plötzlich „billig“ wirkt.

Regel (ohne Blick in die Zukunft): Ein neuer Kurs, der sich vom letzten geprüften Schlusskurs um mehr als das
Doppelte bzw. die Hälfte UND um mehr als das 12-Fache der üblichen Tagesbewegung (Median der letzten 60 Tage)
unterscheidet, wird zurückgehalten. Bestätigt der nächste Tageskurs das neue Niveau, gilt er (TRAID reagiert dann einen
Tag später). Kehrt der Kurs zurück, war es ein Datenfehler und wird nie gehandelt. Echte Bewegungen dieser Größe an
einem einzigen Tag sind bei großen Aktien, ETFs, Bitcoin und Ether in den Messdaten nicht vorgekommen.
"""
from __future__ import annotations

import math
from statistics import median

#: Mindestsprung (Faktor), ab dem ein Kurs überhaupt verdächtig ist: verdoppelt oder halbiert an einem Tag
MIN_FACTOR = 2.0
#: und das so Vielfache der üblichen Tagesbewegung
TYPICAL_MULT = 12.0
WINDOW = 60


def _typical_move(closes: list[float]) -> float | None:
    moves = [abs(math.log(b / a)) for a, b in zip(closes[:-1], closes[1:]) if a > 0 and b > 0]
    return median(moves) if len(moves) >= 20 else None


def limit_for(closes: list[float]) -> float | None:
    """Größte noch plausible Bewegung (Logarithmus) gegenüber dem letzten Schlusskurs – None = zu wenig Geschichte."""
    typical = _typical_move(closes[-(WINDOW + 1):])
    if typical is None:
        return None
    return max(math.log(MIN_FACTOR), TYPICAL_MULT * typical)


def plausible(price: float, closes: list[float]) -> bool:
    """Passt ``price`` zur bisherigen Kursgeschichte (``closes``, geprüfte Schlusskurse)?"""
    if not closes or price <= 0 or closes[-1] <= 0:
        return price > 0
    move = abs(math.log(price / closes[-1]))
    if move <= math.log(MIN_FACTOR):                # der Normalfall – ohne weitere Rechnung
        return True
    limit = limit_for(closes)
    return limit is None or move <= limit


class PriceGuard:
    """Hält verdächtige Tageskerzen je Wert zurück, bis der nächste Kurs sie bestätigt oder widerlegt."""

    def __init__(self):
        self.held: dict[str, float] = {}           # Wert -> zurückgehaltener Schlusskurs

    def check(self, symbol: str, close: float, closes: list[float]) -> str:
        """``ok`` (normal), ``confirm`` (neues Niveau bestätigt – gilt jetzt) oder ``hold`` (zurückhalten)."""
        if plausible(close, closes):
            self.held.pop(symbol, None)            # Ausreißer davor war ein Datenfehler
            return "ok"
        held = self.held.get(symbol)
        limit = limit_for(closes) or math.log(MIN_FACTOR)
        if held is not None and held > 0 and abs(math.log(close / held)) <= limit / 2:
            self.held.pop(symbol, None)
            return "confirm"
        self.held[symbol] = close
        return "hold"
