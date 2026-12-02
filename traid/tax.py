"""Steuer-Schätzung nach deutschem Recht (Privatperson, Abgeltungsteuer) – KEINE Steuerberatung.

Was gerechnet wird
------------------
* Veräußerungsgewinne nach FIFO (in Deutschland vorgeschrieben), Kauf- und
  Verkaufsgebühren mindern den Gewinn. Splits werden berücksichtigt.
* Getrennte Verlusttöpfe: Verluste aus **Aktien** nur mit Aktiengewinnen
  verrechenbar; alle anderen Verluste (ETFs, Short, …) mit allem. Nicht
  genutzte Verluste wandern ins nächste Jahr.
* Teilfreistellung: 30 % der Erträge aus Aktien-ETFs sind steuerfrei.
* Dividenden und Guthabenzinsen sind Kapitalerträge; Sollzinsen und
  Leihgebühren sind steuerlich nicht abziehbar.
* Sparerpauschbetrag je Jahr (Standard 1.000 €), Abgeltungsteuer 25 %,
  Solidaritätszuschlag 5,5 % darauf, optional Kirchensteuer 8/9 %.
* Krypto und Xetra-Gold (4GLD): privates Veräußerungsgeschäft – nach mehr als
  einem Jahr Haltedauer steuerfrei, sonst persönlicher Steuersatz (Freigrenze
  1.000 €). Wird getrennt ausgewiesen und NICHT in die Abgeltungsteuer gerechnet.

Nicht berücksichtigt: Vorabpauschale thesaurierender ETFs, Quellensteuer,
Günstigerprüfung, Verluste aus anderen Depots. Echte Werte liefert die
Jahressteuerbescheinigung des Brokers.
"""
from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal

from .money import ZERO, D, cents

#: Steuerliche Einordnung bekannter Symbole
AKTIENFONDS = {"EUNL.DE", "IS3N.DE", "SXR8.DE", "EXS1.DE", "VGWD.DE", "XZW0.DE", "SXRV.DE", "EQQQ.DE",
               "EXSA.DE", "SPY", "QQQ", "VTI", "VOO", "IWDA.AS"}
#: Krypto-ETNs vorsichtig als voll steuerpflichtig (sonstige Kapitalerträge) – ob die 1-Jahres-Frist gilt, ist
#: je nach Produkt umstritten
FONDS = {"EUNH.DE", "XEON.DE", "IQQ6.DE", "EXXY.DE", "TLT", "GLD", "IEF", "SHY", "VBTC.DE", "ZETH.DE"}
PRIVAT_23 = {"4GLD.DE", "BTC-EUR", "ETH-EUR", "BTC-USD", "ETH-USD", "XBTEUR", "XETHZEUR"}

KIND_TEXT = {"aktie": "Aktien", "aktienfonds": "Aktien-ETFs", "fonds": "Sonstige Fonds/ETFs",
             "privat": "Krypto / Gold (privates Veräußerungsgeschäft)", "short": "Leerverkäufe"}


def classify(symbol: str, custom: dict[str, str] | None = None) -> str:
    """aktie | aktienfonds | fonds | privat"""
    s = symbol.upper()
    if custom and s in custom:
        return custom[s]
    if s in AKTIENFONDS:
        return "aktienfonds"
    if s in FONDS:
        return "fonds"
    if s in PRIVAT_23 or s.endswith("-EUR") or s.endswith("-USD"):
        return "privat"
    return "aktie"


@dataclass
class Lot:
    qty: Decimal          # > 0 Long-Los, < 0 Short-Los
    price: Decimal        # Einstand je Stück inkl. anteiliger Kaufgebühr
    ts: datetime


@dataclass
class YearTax:
    year: int
    aktien_gewinne: Decimal = ZERO
    aktien_verluste: Decimal = ZERO
    sonstige_ertraege: Decimal = ZERO      # nach Teilfreistellung
    sonstige_verluste: Decimal = ZERO
    dividenden: Decimal = ZERO
    zinsen: Decimal = ZERO
    teilfreistellung: Decimal = ZERO       # steuerfreier Anteil
    privat_kurzfristig: Decimal = ZERO     # Krypto/Gold < 1 Jahr (persönlicher Steuersatz)
    privat_steuerfrei: Decimal = ZERO      # Krypto/Gold > 1 Jahr
    verlust_aktien_vortrag: Decimal = ZERO   # aus dem Vorjahr übernommen
    verlust_sonst_vortrag: Decimal = ZERO
    verlust_aktien_rest: Decimal = ZERO      # ins nächste Jahr
    verlust_sonst_rest: Decimal = ZERO
    pauschbetrag_genutzt: Decimal = ZERO
    steuerpflichtig: Decimal = ZERO
    kapest: Decimal = ZERO
    soli: Decimal = ZERO
    kirchensteuer: Decimal = ZERO
    privat_steuer: Decimal = ZERO          # Krypto/Gold < 1 Jahr zum persönlichen Satz (ab 1.000 € Freigrenze)

    @property
    def steuer(self) -> Decimal:
        """Abgeltungsteuer + Soli (+ Kirchensteuer)."""
        return self.kapest + self.soli + self.kirchensteuer

    @property
    def gesamt(self) -> Decimal:
        """Alle geschätzten Steuern des Jahres (Abgeltungsteuer + Krypto/Gold kurzfristig)."""
        return self.steuer + self.privat_steuer

    @property
    def ertrag_vor_steuer(self) -> Decimal:
        """Realisierte Erträge im Jahr (inkl. steuerfreier Teile, ohne Verlustvorträge)."""
        return (self.aktien_gewinne - self.aktien_verluste + self.sonstige_ertraege - self.sonstige_verluste
                + self.teilfreistellung + self.privat_kurzfristig + self.privat_steuerfrei)


@dataclass
class TaxResult:
    years: dict[int, YearTax] = field(default_factory=dict)
    latent: Decimal = ZERO            # Steuer, falls heute alles verkauft würde (Schätzung)
    unrealized: Decimal = ZERO
    notes: list[str] = field(default_factory=list)

    def year(self, y: int) -> YearTax:
        return self.years.get(y) or YearTax(y)

    @property
    def total(self) -> Decimal:
        return sum((t.gesamt for t in self.years.values()), ZERO)


def _rates(church_rate: float) -> tuple[Decimal, Decimal, Decimal]:
    """(KapESt-Satz, Soli auf KapESt, KiSt auf KapESt). Mit Kirchensteuer: KapESt = e / (4 + k)."""
    k = D(str(church_rate or 0))
    kapest = Decimal("1") / (Decimal("4") + k)
    return kapest, Decimal("0.055"), k


class TaxCalculator:
    #: Private Veräußerungsgeschäfte (§ 23 EStG): unter 1.000 € Gesamtgewinn im Jahr steuerfrei, sonst ganz
    PRIVATE_EXEMPTION_LIMIT = Decimal("1000")

    def __init__(self, allowance=1000, church_rate: float = 0.0, partial_exemption: bool = True,
                 custom_kinds: dict[str, str] | None = None, personal_rate: float = 0.30):
        self.personal_rate = D(str(personal_rate or 0))
        self.allowance = D(str(allowance))
        self.church_rate = church_rate
        self.partial = partial_exemption
        self.custom = {k.upper(): v for k, v in (custom_kinds or {}).items()}

    # ---------------------------------------------------------------- Hilfen
    def _exempt(self, kind: str) -> Decimal:
        return Decimal("0.30") if (self.partial and kind == "aktienfonds") else ZERO

    def compute(self, fills: list[dict], ledger: list[dict], last_prices: dict[str, Decimal] | None = None,
                now: datetime | None = None) -> TaxResult:
        """fills: Zeilen aus ``Store.fill_rows``; ledger: Zeilen aus ``Store.ledger``."""
        events: list[tuple[datetime, int, dict]] = []
        for f in fills:
            events.append((datetime.fromisoformat(f["ts"]), 1, f))
        for row in ledger:
            if row["kind"] in ("dividend", "interest", "split"):
                events.append((datetime.fromisoformat(row["ts"]), 0, row))
        events.sort(key=lambda e: (e[0], e[1]))
        lots: dict[str, deque[Lot]] = defaultdict(deque)
        raw: dict[int, dict[str, Decimal]] = defaultdict(lambda: defaultdict(lambda: ZERO))

        def add(ts: datetime, key: str, amount: Decimal):
            raw[ts.year][key] += amount

        for ts, _, ev in events:
            if "kind" in ev:                       # Kassenbuch
                amount = D(ev["amount"])
                if ev["kind"] == "split":
                    symbol, _, ratio = ev["ref"].split("|")
                    for lot in lots[symbol]:
                        lot.qty *= D(ratio)
                        lot.price /= D(ratio)
                elif ev["kind"] == "dividend":
                    symbol = ev["ref"].split("|")[0]
                    kind = classify(symbol, self.custom)
                    exempt = cents(amount * self._exempt(kind)) if amount > 0 else ZERO
                    add(ts, "dividenden", amount)
                    add(ts, "teilfreistellung", exempt)
                    if amount >= 0:
                        add(ts, "sonst_plus", amount - exempt)
                    else:
                        add(ts, "sonst_minus", -amount)     # Short zahlt Dividende: negativer Ertrag
                elif ev["kind"] == "interest" and amount > 0:
                    add(ts, "zinsen", amount)               # Guthabenzinsen; Sollzinsen nicht abziehbar
                    add(ts, "sonst_plus", amount)
                continue
            symbol = ev["symbol"]
            kind = classify(symbol, self.custom)
            qty, px, fee = D(ev["qty"]), D(ev["price"]), D(ev["fee"])
            signed = qty if ev["side"] == "buy" else -qty
            fee_per = fee / qty if qty else ZERO
            queue = lots[symbol]
            remaining = signed
            while remaining != 0 and queue and (queue[0].qty > 0) != (remaining > 0):
                lot = queue[0]
                take = min(abs(lot.qty), abs(remaining))
                if lot.qty > 0:      # Long-Los wird verkauft
                    gain = (px - fee_per - lot.price) * take
                    short = False
                else:                # Short-Los wird zurückgekauft
                    gain = (lot.price - px - fee_per) * take
                    short = True
                self._book(add, ts, kind, cents(gain), lot.ts, short)
                lot.qty += take if lot.qty < 0 else -take
                remaining += -take if remaining > 0 else take
                if lot.qty == 0:
                    queue.popleft()
            if remaining != 0:
                # neues Los: Long-Einstand inkl. Gebühr, Short-Erlös abzüglich Gebühr
                unit = px + fee_per if remaining > 0 else px - fee_per
                queue.append(Lot(remaining, unit, ts))

        result = TaxResult()
        carry_a = carry_s = ZERO
        for year in sorted(raw):
            r = raw[year]
            t = YearTax(year, aktien_gewinne=r["a_plus"], aktien_verluste=r["a_minus"],
                        sonstige_ertraege=r["sonst_plus"], sonstige_verluste=r["sonst_minus"],
                        dividenden=r["dividenden"], zinsen=r["zinsen"], teilfreistellung=r["teilfreistellung"],
                        privat_kurzfristig=r["p_kurz"], privat_steuerfrei=r["p_frei"],
                        verlust_aktien_vortrag=carry_a, verlust_sonst_vortrag=carry_s)
            self._settle(t)
            if t.privat_kurzfristig >= self.PRIVATE_EXEMPTION_LIMIT:
                t.privat_steuer = cents(t.privat_kurzfristig * self.personal_rate)
            carry_a, carry_s = t.verlust_aktien_rest, t.verlust_sonst_rest
            result.years[year] = t

        # latente Steuer auf nicht realisierte Gewinne (falls heute alles verkauft würde)
        if last_prices:
            now = now or datetime.now().astimezone()
            unreal: dict[str, Decimal] = defaultdict(lambda: ZERO)
            for symbol, queue in lots.items():
                px = last_prices.get(symbol)
                if px is None:
                    continue
                kind = classify(symbol, self.custom)
                for lot in queue:
                    gain = (D(px) - lot.price) * lot.qty
                    result.unrealized += gain
                    if kind == "privat" and lot.qty > 0:
                        continue                # steuerfrei nach 1 Jahr bzw. persönlicher Steuersatz
                    gain -= gain * self._exempt(kind)
                    unreal["aktie" if (kind == "aktie" and lot.qty > 0) else "sonst"] += gain
            this_year = result.year(now.year)
            if now.year not in result.years:
                # noch nichts realisiert in diesem Jahr: Verlustvorträge aus dem Vorjahr trotzdem berücksichtigen
                earlier = [y for y in result.years if y < now.year]
                if earlier:
                    last = result.years[max(earlier)]
                    this_year = YearTax(now.year, verlust_aktien_vortrag=last.verlust_aktien_rest,
                                        verlust_sonst_vortrag=last.verlust_sonst_rest)
                    self._settle(this_year)
            base = YearTax(now.year, aktien_gewinne=this_year.aktien_gewinne, aktien_verluste=this_year.aktien_verluste,
                           sonstige_ertraege=this_year.sonstige_ertraege, sonstige_verluste=this_year.sonstige_verluste,
                           verlust_aktien_vortrag=this_year.verlust_aktien_vortrag,
                           verlust_sonst_vortrag=this_year.verlust_sonst_vortrag)
            for key, val in unreal.items():
                if key == "aktie":
                    base.aktien_gewinne += max(val, ZERO)
                    base.aktien_verluste += max(-val, ZERO)
                else:
                    base.sonstige_ertraege += max(val, ZERO)
                    base.sonstige_verluste += max(-val, ZERO)
            self._settle(base)
            result.latent = max(base.steuer - this_year.steuer, ZERO)
            result.unrealized = cents(result.unrealized)
        if any(classify(s, self.custom) == "privat" for s in lots):
            result.notes.append("Krypto/Gold: nach mehr als 1 Jahr Haltedauer steuerfrei, sonst persönlicher "
                                f"Steuersatz (angenommen {self.personal_rate * 100:.0f} %, Freigrenze 1.000 € im Jahr).")
        return result

    def _book(self, add, ts: datetime, kind: str, gain: Decimal, bought: datetime, short: bool) -> None:
        if kind == "privat" and not short:
            add(ts, "p_frei" if ts - bought > timedelta(days=365) else "p_kurz", gain)
            return
        if kind == "aktie" and not short:
            add(ts, "a_plus" if gain >= 0 else "a_minus", abs(gain))
            return
        exempt = cents(gain * self._exempt(kind)) if not short else ZERO
        if gain >= 0:
            add(ts, "teilfreistellung", exempt)
            add(ts, "sonst_plus", gain - exempt)
        else:
            add(ts, "teilfreistellung", exempt)          # Teilfreistellung gilt auch für Verluste (negativ)
            add(ts, "sonst_minus", -(gain - exempt))

    def _settle(self, t: YearTax) -> None:
        """Verlustverrechnung, Pauschbetrag und Steuer für ein Jahr."""
        aktien = t.aktien_gewinne - t.aktien_verluste - t.verlust_aktien_vortrag
        rest_a = ZERO
        if aktien < 0:
            rest_a, aktien = -aktien, ZERO
        sonst = t.sonstige_ertraege - t.sonstige_verluste - t.verlust_sonst_vortrag
        total = aktien + sonst
        rest_s = ZERO
        if total < 0:           # nur möglich, wenn der allgemeine Topf negativ ist
            rest_s, total = -total, ZERO
        t.verlust_aktien_rest, t.verlust_sonst_rest = rest_a, rest_s
        t.pauschbetrag_genutzt = min(total, self.allowance)
        t.steuerpflichtig = cents(max(total - self.allowance, ZERO))
        kap, soli, kist = _rates(self.church_rate)
        t.kapest = cents(t.steuerpflichtig * kap)
        t.soli = cents(t.kapest * soli)
        t.kirchensteuer = cents(t.kapest * kist)


def from_config(cfg) -> TaxCalculator:
    custom = {a["symbol"]: a.get("tax_kind", "aktie") for a in getattr(cfg, "custom_assets", []) or []}
    tax = cfg.tax
    return TaxCalculator(tax.allowance, tax.church_rate, tax.partial_exemption, custom,
                         getattr(tax, "personal_rate", 0.30))


def tax_for_run(store, run_id: str, cfg, last_prices: dict | None = None, now: datetime | None = None) -> TaxResult:
    return from_config(cfg).compute(store.fill_rows(run_id), store.ledger(run_id), last_prices, now)
