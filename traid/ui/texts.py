"""Erklärungen in Alltagssprache für die einfache Ansicht."""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from ..config import (ASSET_CLASSES, MAXIMAL_TEXT, PRESETS, PROFILE_TEXT, RISK_FLAGS, TURBO_TEXT, AppConfig, is_maximal,
                      is_turbo, risk_level)
from ..engine import EngineSnapshot, EngineState
from ..market_calendar import get_calendar
from ..models import Mode, Side
from ..money import fmt_money, fmt_pct, fmt_qty

STRATEGY_PLAIN = {
    "Halten": "hält alle Werte gestreut und gleicht nur bei größeren Abweichungen aus (wenig Gebühren).",
    "Trendfilter": "hält einen Wert nur, solange sein Kurs über dem 200-Tage-Durchschnitt liegt – "
                   "Schutz vor langen Crashs.",
    "Trendfilter+Risiko": "wie der Trendfilter, kauft aber weniger, wenn der Markt stark schwankt.",
    "Rotation": "setzt auf die Werte mit dem stärksten Trend der letzten 3–12 Monate und meidet schwache.",
    "Rotation Top 1": "setzt alles auf den Wert mit dem stärksten Trend (mehr Chance, mehr Risiko).",
    "Bargeld": "bleibt in Cash, weil zuletzt keine Strategie überzeugt hat.",
    "Trend 50/200": "kauft, wenn der 50-Tage-Durchschnitt über dem 200-Tage-Durchschnitt liegt.",
    "Rückkehr zum Mittel": "kauft nach starken Rückgängen und verkauft nach starken Anstiegen.",
    "Ausbruch": "kauft, wenn ein Kurs aus seiner Spanne nach oben ausbricht.",
}

MODE_PLAIN = {
    Mode.PAPER: "mit virtuellem Geld und echten Börsenkursen (Simulation)",
    Mode.BROKER_PAPER: "im Demokonto deines Brokers (kein echtes Geld)",
    Mode.LIVE: "mit ECHTEM GELD bei deinem Broker",
    Mode.BACKTEST: "im Backtest",
}


def name_of(snap: EngineSnapshot | None, symbol: str) -> str:
    if snap and snap.names.get(symbol) and snap.names[symbol] != symbol:
        return snap.names[symbol]
    return symbol


#: lesbare Namen, falls die Kursquelle keinen liefert (z. B. Krypto, Zeitreise ohne Netz)
FRIENDLY = {"BTC-EUR": "Bitcoin", "ETH-EUR": "Ether (Ethereum)", "SOL-EUR": "Solana", "VBTC.DE": "Bitcoin-ETN",
            "ZETH.DE": "Ether-ETN", "SXRV.DE": "Nasdaq-100 (iShares)", "EUNL.DE": "MSCI World (iShares)",
            "IS3N.DE": "Schwellenländer (iShares)", "4GLD.DE": "Gold (Xetra-Gold)", "EUNH.DE": "Euro-Staatsanleihen",
            "XEON.DE": "Geldmarkt (Xtrackers)", "SXR8.DE": "S&P 500 (iShares)", "EXSA.DE": "Europa (Stoxx 600)",
            "EUNN.DE": "Japan (iShares)", "XCS6.DE": "China (Xtrackers)", "QDV5.DE": "Indien (iShares)",
            "SAP.DE": "SAP", "SIE.DE": "Siemens", "ALV.DE": "Allianz", "DTE.DE": "Deutsche Telekom",
            "MUV2.DE": "Munich Re", "VGWD.DE": "Dividenden weltweit (Vanguard)", "XZW0.DE": "Welt nachhaltig (ESG)",
            "IQQ6.DE": "Immobilien weltweit (iShares)", "EXXY.DE": "Rohstoffe (iShares)"}


def short_name(snap: EngineSnapshot | None, symbol: str, limit: int = 38) -> str:
    name = name_of(snap, symbol)
    if name == symbol and symbol in FRIENDLY:
        name = FRIENDLY[symbol]
    for junk in (" UCITS ETF", " USD (Acc)", " EUR (Dist)", " (Acc)", " (Dist)", "State Street "):
        name = name.replace(junk, "")
    return name if len(name) <= limit else name[:limit - 1] + "…"


def status_line(snap: EngineSnapshot | None, cfg: AppConfig, running: bool) -> tuple[str, str]:
    """(Text, Ton) für das Statusband. Ton: sim | paper | live | warn | neg | muted."""
    mode = cfg.mode_enum
    who = "Der Autopilot" if cfg.autopilot.enabled else "TRAID"
    if not running and (snap is None or snap.state in (EngineState.STOPPED, EngineState.IDLE)):
        return f"{who} ist aus. Mit „Autopilot starten“ geht es los.", "muted"
    if snap is None:
        return "Verbinde und lade Kurse …", "muted"
    if snap.state is EngineState.PAUSED:
        return f"{who} ist pausiert – es werden keine Aufträge gesendet.", "warn"
    if snap.risk.get("locked"):
        return f"Schutzgrenze erreicht: {snap.risk.get('lock_reason')}", "neg"
    tone = {Mode.LIVE: "live", Mode.BROKER_PAPER: "paper"}.get(mode, "sim")
    market = "Börse offen" if snap.market_open else "Börse geschlossen"
    return f"{who} handelt {MODE_PLAIN.get(mode, '')} · {market}", tone


def next_check_text(snap: EngineSnapshot, cfg: AppConfig) -> str:
    cal = get_calendar(cfg.market)
    now = snap.ts
    if snap.interval == "1d":
        if cal.always_open:
            return "Nächste Prüfung: täglich um Mitternacht (UTC)."
        local = cal.local(now)
        _, end = cal.session_bounds(local.date())
        if cal.is_trading_day(local.date()) and local < end:
            when = f"heute nach Börsenschluss ({end:%H:%M} Uhr {cal.name})"
        else:
            nxt = cal.local(cal.next_open(now))
            _, nxt_end = cal.session_bounds(nxt.date())
            when = f"am {nxt:%d.%m.} nach Börsenschluss ({nxt_end:%H:%M} Uhr)"
        return f"Nächste Prüfung: {when}. Neue Aufträge werden zur folgenden Eröffnung ausgeführt."
    return f"Prüft alle {cfg.trading.poll_seconds} Sekunden neue Kurse ({snap.interval}-Kerzen)."


def _explain_rest(snap) -> list[str]:
    if snap is None:
        return ["Noch kein Lauf aktiv. Beim Start lädt TRAID mehrere Jahre Kursgeschichte und richtet das Depot danach "
                "aus."]
    up = [short_name(snap, s, 28) for s, (t, _) in snap.signals.items() if t and t > 0]
    return ["Investiert bzw. wird gekauft: " + ", ".join(up) + "."] if up else []


def explain(snap: EngineSnapshot | None, cfg: AppConfig) -> list[str]:
    """Sätze für 'Was macht TRAID gerade?'."""
    lines: list[str] = []
    if cfg.autopilot.enabled:
        ap = cfg.autopilot
        if ap.assets and cfg.broker != "alpaca":
            level, word = risk_level(ap)
            names = ", ".join(ASSET_CLASSES[a]["name"] for a in ap.assets if a in ASSET_CLASSES)
            extra = [RISK_FLAGS[k][0] for k in RISK_FLAGS if getattr(ap, k)]
            from ..config import RISK_PRESETS, preset_sleeves
            sleeves = preset_sleeves(ap)
            if sleeves:                      # Bausteine (Clever 3.0)
                parts = " + ".join(f"{share * 100:.0f} % „{RISK_PRESETS[k]['name'].split(' (')[0]}“"
                                   for k, share in sleeves)
                lines.append(f"Autopilot mit Risiko „{word}“ (Stufe {level} von 5) aus Bausteinen: {parts}. "
                             "Der riskante Teil folgt der Maximal-Regel (Nasdaq-100 und Krypto mit Supertrend, Hebel "
                             "nur in Gier-Phasen), der sichere Teil legt in Geldmarkt, Staatsanleihen und Gold an "
                             "statt als Bargeld zu liegen. Kein Ergebnis ist garantiert.")
                return lines + _explain_rest(snap)
            lines.append(f"Autopilot mit Risiko „{word}“ (Stufe {level} von 5): darf {names} kaufen"
                         + (f"; zusätzlich: {', '.join(extra)}" if extra else "")
                         + (". " + TURBO_TEXT if is_turbo(ap) else ". " + MAXIMAL_TEXT if is_maximal(ap) else
                            ". Er wählt Strategie, Aufteilung und Zeitpunkt selbst."))
        else:
            profile = PROFILE_TEXT.get(ap.profile, ("", ""))[0]
            preset = PRESETS.get(ap.preset, PRESETS["welt"])["name"]
            lines.append(f"Autopilot ({profile}) mit „{preset}“. Er wählt Strategie, Aufteilung und Zeitpunkt selbst.")
    if snap is None:
        lines.append("Noch kein Lauf aktiv. Beim Start lädt TRAID mehrere Jahre Kursgeschichte, bewertet alle "
                     "Strategien und richtet das Depot danach aus.")
        return lines
    if snap.strategy_key == "autopilot" and snap.strategy_label:
        plain = STRATEGY_PLAIN.get(snap.strategy_label, "")
        lines.append(f"Gewählte Strategie: {snap.strategy_label} – {plain}")
        if snap.shadow:
            years = 3 if snap.interval == "1d" else None
            ranked = sorted(snap.shadow, key=lambda x: x[1], reverse=True)
            parts = [f"{name} {ann * 100:+.1f} % p. a. (Einbruch max. {mdd * 100:.0f} %)"
                     + (" ← aktiv" if active else "") for name, ann, mdd, active in ranked]
            span = f"der letzten {years} Jahre" if years else "des Bewertungsfensters"
            lines.append(f"Schatten-Depots {span} (vor Steuern, nach geschätzten Kosten): " + "; ".join(parts) + ".")
        if snap.choices:
            ts, old, new = snap.choices[-1]
            lines.append(f"Letzter Wechsel: {ts:%d.%m.%Y} von „{old}“ zu „{new}“, weil sich „{new}“ "
                         "über die letzten Jahre klar besser bewährt hat.")
    elif snap.strategy_key == "supertrend":
        up = [short_name(snap, s, 28) for s, (t, _) in snap.signals.items() if t and t > 0]
        down = [short_name(snap, s, 28) for s, (t, _) in snap.signals.items() if t is not None and t <= 0]
        if up:
            lines.append("Im Aufwärtstrend (investiert bzw. wird gekauft): " + ", ".join(up) + ".")
        if down:
            lines.append("Im Abwärtstrend (kein Kauf, Geld bleibt in Cash): " + ", ".join(down) + ".")
    elif snap.strategy_info:
        lines.append(f"Strategie: {snap.strategy_info}")
    waiting = []
    for symbol, target in snap.pending.items():
        if not is_real_pending(snap, symbol, target):
            continue
        action = "kaufen" if target > 0 else ("verkaufen" if target == 0 else "short")
        waiting.append(f"{short_name(snap, symbol, 28)} {action}")
    if waiting:
        lines.append("Wartet auf die Börsenöffnung: " + "; ".join(waiting) + ".")
    if snap.protection is not None:
        share = snap.protection
        if share >= 0.999:
            lines.append(f"Gewinnsicherung aktiv (Verlust max. ca. {snap.protection_limit * 100:.0f} % vom Jahreshoch): "
                         "alles im grünen Bereich, voll investiert.")
        else:
            lines.append(f"Gewinnsicherung greift: nur {share * 100:.0f} % riskant investiert, der Rest ist geschützt. "
                         "Steigt das Depot wieder, wird schrittweise zurückinvestiert.")
    if snap.state is EngineState.RUNNING:
        lines.append(next_check_text(snap, cfg))
    a = snap.account
    if a.equity > 0:
        invested = (a.long_value + a.short_value) / a.equity
        lines.append(f"Investiert: {fmt_pct(invested, digits=0)} · Cash: {fmt_money(a.cash, a.currency)}.")
    return lines


def is_real_pending(snap: EngineSnapshot, symbol: str, target) -> bool:
    """Wartet wirklich ein Auftrag? (Ziel 0 ohne Position heißt nur 'nicht kaufen'.)"""
    if target is None:
        return False
    pos = snap.account.positions.get(symbol)
    return target != 0 or (pos is not None and pos.qty != 0)


def holding_rows(snap: EngineSnapshot) -> list[dict]:
    a = snap.account
    rows = []
    symbols = list(dict.fromkeys(list(snap.names) + list(a.positions)))
    for sym in symbols:
        pos = a.positions.get(sym)
        price = snap.last_prices.get(sym, (None, None))[0]
        target, reason = snap.signals.get(sym, (None, ""))
        if pos and pos.qty != 0:
            value = pos.market_value
            share = value / a.equity if a.equity > 0 else Decimal(0)
            pnl = pos.unrealized_pnl
            pct = (pos.last_price - pos.avg_price) / pos.avg_price * (1 if pos.qty > 0 else -1) \
                if pos.avg_price and pos.last_price else None
            state = "Short" if pos.qty < 0 else "gehalten"
        else:
            value = Decimal(0)
            share = Decimal(0)
            pnl = None
            pct = None
            state = "nicht investiert"
        if is_real_pending(snap, sym, snap.pending.get(sym)):
            state += " · Auftrag offen"
        rows.append({"symbol": sym, "name": short_name(snap, sym), "qty": pos.qty if pos else 0,
                     "price": price, "value": value, "share": share, "pnl": pnl, "pct": pct, "state": state,
                     "reason": reason})
    return rows


def display_qty(qty, symbol: str = "") -> str:
    """Stückzahl lesbar: Krypto bis 8 Nachkommastellen (kleine Mengen), sonst höchstens 4 – gleiche Regel überall."""
    q = Decimal(str(qty))
    digits = 8 if "-" in symbol else 4
    q = q.quantize(Decimal(1).scaleb(-digits)).normalize()
    return fmt_qty(q)


def trade_lines(snap: EngineSnapshot, limit: int = 6) -> list[tuple[str, str]]:
    """Letzte Käufe/Verkäufe als ausführlicher Text (Text, Farbton)."""
    out = []
    ccy = snap.account.currency
    for f in reversed(snap.recent_fills[-limit:]):
        verb = "Gekauft" if f.side is Side.BUY else "Verkauft"
        ts = f.ts.astimezone() if f.ts.tzinfo else f.ts
        text = (f"{ts:%d.%m. %H:%M}  {verb} {display_qty(f.qty, f.symbol)} × {short_name(snap, f.symbol, 30)} zu "
                f"{fmt_money(f.price, ccy)}  (zusammen {fmt_money(f.qty * f.price, ccy)})")
        out.append((text, "pos" if f.side is Side.BUY else "neg"))
    return out


def trade_rows(snap: EngineSnapshot, limit: int = 12, with_year: bool = False) -> list[tuple[str, str, str, str, str]]:
    """Letzte Käufe/Verkäufe für eine schmale Liste: (Zeitpunkt, „Kauf Name“, Betrag, Farbton, Details).
    Der Betrag steht rechtsbündig und bleibt sichtbar; Stückzahl und Kurs stehen in den Details (Tooltip)."""
    out = []
    ccy = snap.account.currency
    for f in reversed(snap.recent_fills[-limit:]):
        ts = f.ts.astimezone() if f.ts.tzinfo else f.ts
        buy = f.side is Side.BUY
        name = short_name(snap, f.symbol, 34)
        detail = (f"{'Gekauft' if buy else 'Verkauft'} am {ts:%d.%m.%Y %H:%M}: {display_qty(f.qty, f.symbol)} × "
                  f"{name} zu {fmt_money(f.price, ccy)}")
        out.append((f"{ts:%d.%m.%y}" if with_year else f"{ts:%d.%m. %H:%M}", f"{'Kauf' if buy else 'Verkauf'} {name}",
                    fmt_money(f.qty * f.price, ccy), "pos" if buy else "neg", detail))
    return out


def day_change(snap: EngineSnapshot) -> Decimal | None:
    start = snap.risk.get("day_start_equity")
    if not start:
        return None
    return snap.account.equity - start
