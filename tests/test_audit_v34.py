"""Version 3.4: Befunde aus der Prüfung „wie ein Kritiker für Handel und Sicherheit“ – jeder Test hält einen
gefundenen Fehler fest, damit er nicht zurückkommt."""
from __future__ import annotations

import json
import zipfile
from datetime import timedelta

import pytest
from test_extras_v14 import SECRET, FakeKraken
from test_real_money_v16 import NOW, FakeExchange, _engine

from traid.brokers.kraken import KrakenBroker, userref_for
from traid.config import AppConfig
from traid.engine import TradingEngine
from traid.factory import make_calendar
from traid.models import Order, OrderStatus, Side
from traid.money import D
from traid.net import HttpClient
from traid.storage import Store
from traid.strategies import create_strategy


class PricedExchange(FakeExchange):
    """Wie FakeExchange, aber mit eigenem Kurs je Wert (sonst würde ETH zum Bitcoin-Kurs abgerechnet)."""

    def __init__(self, **kw):
        super().__init__(**kw)
        self.prices = {"BTC-EUR": self.price, "ETH-EUR": D("1500")}

    def account(self):
        from traid.models import AccountSnapshot, Position
        self.prices["BTC-EUR"] = self.price
        pos = {s: Position(s, q, self.prices[s], self.prices[s]) for s, q in self.positions.items() if q}
        value = sum((q * self.prices[s] for s, q in self.positions.items()), D(0))
        return AccountSnapshot(NOW, "EUR", self.cash, self.cash + value, value, D(0), D(0), D(0), D(0), D(0),
                               self.cash + value, self.cash, pos, "fake")

    def submit_order(self, order):
        from traid.models import Fill
        self.prices["BTC-EUR"] = self.price
        px = self.prices[order.symbol]
        self.sent.append(order)
        sgn = 1 if order.side is Side.BUY else -1
        self.positions[order.symbol] = self.positions.get(order.symbol, D(0)) + sgn * order.qty
        self.cash -= sgn * order.qty * px
        order.status, order.filled_qty, order.avg_fill_price = OrderStatus.FILLED, order.qty, px
        self._fills.append(Fill(f"f{len(self.sent)}", order.id, order.symbol, order.side, order.qty, px,
                                D("0.02"), NOW))
        return order


def _capped(broker, store, cap=100):
    eng = _engine(broker, store)
    eng.cfg.trading.capital_limit = float(cap)
    eng.risk.capital_limit = D(str(cap))
    eng.risk.cfg.max_order_value = float(cap)
    return eng


# ------------------------------------------------------------------ Budget-Deckel
def test_budget_cap_shrinks_a_buy_instead_of_rejecting_it_after_gains():
    """Befund: Nach Gewinnen lehnte die Risikoprüfung den nächsten Kauf ganz ab („würde 136 € einsetzen“) – TRAID
    blieb unnötig in Bargeld. Jetzt wird der Kauf auf den freien Rest des Deckels gekürzt."""
    store, b = Store(), PricedExchange(btc=D("0"), cash=D("1000"))
    eng = _capped(b, store)
    eng.start_run()
    eng._rebalance("BTC-EUR", 1.0, "T", NOW, b.price, NOW, "strategie:t")
    eng._collect_fills()
    b.price = D("75000")                                               # Bitcoin +50 %
    eng.last_prices["BTC-EUR"] = (b.price, NOW)
    eng._rebalance("ETH-EUR", 1.0, "T", NOW, D("1500"), NOW, "strategie:t")
    eng._collect_fills()
    eth = eng._pos("ETH-EUR")
    used = eng._pos("BTC-EUR") * b.price + eth * D("1500")
    assert eth > 0 and used <= D("100")                                # gekauft – und der Deckel hält
    assert not any("Budget-Deckel: TRAID würde" in e.message for e in eng.events)
    # will die Strategie mehr Bitcoin, als der Deckel noch zulässt: Bestand halten – der Deckel erzwingt keinen Verkauf
    btc = eng._pos("BTC-EUR")
    wanted = eng._target_qty("BTC-EUR", 1.0, b.price, eng._risk_view(), weight=1.0)
    assert abs(wanted - btc) < D("0.00001")


# ------------------------------------------------------------------ Risikosperre über Neustarts
def _crash(eng, b):
    eng.start_run()
    eng._rebalance("BTC-EUR", 1.0, "T", NOW, b.price, NOW, "strategie:t")
    eng._collect_fills()
    eng._after_prices(NOW, True)
    b.price = D("10000")                                               # −80 %
    eng.last_prices["BTC-EUR"] = (b.price, NOW)
    eng._after_prices(NOW, True)
    assert eng.risk.lock_kind == "drawdown"
    eng._do_stop(False)


def test_drawdown_lock_survives_a_restart_until_released():
    """Befund: Broker-Konten starten bei jedem Programmstart einen neuen Lauf – die Drawdown-Sperre („bis zur
    Freigabe von Hand“) und der Höchststand gingen verloren, nach einem Neustart kaufte TRAID sofort wieder."""
    store, b = Store(), FakeExchange(btc=D("0"), cash=D("1000"))
    _crash(_capped(b, store), b)
    eng2 = _capped(b, store)
    eng2.last_prices["BTC-EUR"] = (b.price, NOW)
    eng2.start_run()
    assert eng2.risk.lock_kind == "drawdown" and eng2.risk.peak_equity > D("90")
    assert any("besteht nach dem Neustart weiter" in e.message for e in eng2.events)
    eng2._after_prices(NOW, True)
    eng2._rebalance("ETH-EUR", 1.0, "T", NOW, D("1500"), NOW, "strategie:t")
    assert eng2._pos("ETH-EUR") == 0                                   # gesperrt: kein Neukauf
    eng2.reset_risk_lock()
    eng2._process_commands()                                           # „Sperre aufheben“ (mit PIN in der Oberfläche)
    eng3 = _capped(b, store)
    eng3.start_run()
    assert eng3.risk.lock_kind is None                                 # Freigabe gilt auch gespeichert


def test_daily_loss_lock_only_survives_on_the_same_day():
    store, b = Store(), FakeExchange(btc=D("0"), cash=D("1000"))
    eng = _capped(b, store)
    eng.risk.cfg.max_drawdown_pct = 0.9                                # nur die Tagesgrenze soll greifen
    eng.start_run()
    eng._rebalance("BTC-EUR", 1.0, "T", NOW, b.price, NOW, "strategie:t")
    eng._collect_fills()
    eng._after_prices(NOW, True)
    b.price = D("40000")
    eng.last_prices["BTC-EUR"] = (b.price, NOW)
    eng._after_prices(NOW, True)
    assert eng.risk.lock_kind == "daily"
    eng._do_stop(False)
    same_day = _capped(b, store)
    same_day.risk.cfg.max_drawdown_pct = 0.9
    same_day.start_run()
    assert same_day.risk.lock_kind == "daily"
    later = NOW + timedelta(days=1)
    next_day = TradingEngine(same_day.cfg, b, None, create_strategy("manual"), store=store,
                             calendar=make_calendar(same_day.cfg), clock=lambda: later)
    next_day.risk.capital_limit = D("100")
    next_day.start_run(ts=later)
    assert next_day.risk.lock_kind is None


# ------------------------------------------------------------------ Kraken: verspätet angekommener Auftrag
class LateKraken(FakeKraken):
    """Netzfehler beim Senden; Kraken kennt den Auftrag erst etwas später (Verzögerung im Orderbuch)."""

    def __init__(self):
        super().__init__()
        self.visible = False

    def __call__(self, method, url, headers, body, timeout):
        path = url.split("api.kraken.com")[1].split("?")[0]
        if path == "/0/private/AddOrder" and "validate" not in body.decode():
            import urllib.parse as up
            form = dict(up.parse_qsl(body.decode()))
            self.calls.append((path, form, headers))
            self.late_ref = int(form["userref"])
            raise ConnectionError("Antwort verloren")
        if path == "/0/private/OpenOrders" and self.visible:
            self.orders[self.late_ref] = "OQCLML-BW3P3-BUCMWZ"
        return super().__call__(method, url, headers, body, timeout)


def test_kraken_order_that_arrives_late_counts_as_traids_own():
    """Befund: Kam ein Auftrag nach einem Netzfehler erst verspätet bei Kraken an, stand er bei TRAID als
    abgelehnt – seine Ausführung galt als „fremd“ und TRAID hätte über das Budget hinaus nachkaufen können."""
    fake = LateKraken()
    br = KrakenBroker("KEY", SECRET, managed=["BTC-EUR"], http=HttpClient(fake, retries=0))
    o = br.submit_order(Order("o7", "BTC-EUR", Side.BUY, D("0.001")))
    assert o.status is OrderStatus.REJECTED and "nicht bestätigt" in o.reason
    assert sum(1 for c in fake.calls if c[0] == "/0/private/AddOrder") == 1          # nie doppelt gesendet
    fake.visible = True
    late = br.poll_order_updates()
    assert o in late and o.status in (OrderStatus.OPEN, OrderStatus.FILLED)
    assert o.broker_order_id == "OQCLML-BW3P3-BUCMWZ" and fake.late_ref == userref_for("o7")
    fills = br.poll_fills()
    assert fills and fills[0].order_id == "o7"                                       # zählt als TRAIDs eigener
    assert not br._unconfirmed


def test_kraken_unconfirmed_orders_are_forgotten_after_15_minutes():
    fake = LateKraken()
    clock = [NOW]
    br = KrakenBroker("KEY", SECRET, managed=["BTC-EUR"], http=HttpClient(fake, retries=0), clock=lambda: clock[0])
    br.submit_order(Order("o8", "BTC-EUR", Side.BUY, D("0.001")))
    clock[0] = NOW + timedelta(minutes=16)
    assert br.poll_order_updates() == [] and not br._unconfirmed


# ------------------------------------------------------------------ Echtgeld nie mit Auszahl-Schlüssel
class WithdrawBroker(FakeExchange):
    is_live_money = True

    def can_withdraw(self):
        return True


def test_live_trading_refuses_keys_that_can_withdraw():
    """Befund: Ein Schlüssel mit Auszahlungsrecht wurde nur im Verbindungstest gemeldet – starten ging trotzdem."""
    cfg = AppConfig(mode="live", broker="kraken", market="24/7", symbols=["BTC-EUR"], interval="1d",
                    fee_profile="kraken")
    cfg.autopilot.enabled = False
    cfg.trading.capital_limit, cfg.risk.max_order_value = 50.0, 25.0
    with pytest.raises(PermissionError, match="Geld abheben"):
        TradingEngine(cfg, WithdrawBroker(), None, create_strategy("manual"), calendar=make_calendar(cfg),
                      live_confirmed=True)


# ------------------------------------------------------------------ Diagnosepaket ohne Zugangsdaten
def test_diagnostics_bundle_contains_no_access_codes(tmp_home, tmp_path, monkeypatch):
    """Befund: Das Diagnosepaket (zum Weitergeben gedacht) enthielt ntfy-Thema, Zugangscode der Handy-Seite und
    E-Mail-Adresse – mit dem ntfy-Thema kann man mitlesen und im Server-Betrieb sogar „pause“/„NOTAUS“ schicken."""
    from traid import config as config_mod
    from traid.diagnostics import create_bundle
    monkeypatch.setattr(config_mod, "_ACTIVE_ACCOUNT", [None])
    cfg = AppConfig()
    cfg.notify.channel, cfg.notify.ntfy_topic = "ntfy", "traid-geheim12345"
    cfg.notify.email_user = "ich@example.org"
    cfg.web.token = "ZugangsCode123"
    home = config_mod.app_home()
    (home / "logs").mkdir(parents=True, exist_ok=True)
    (home / "logs" / "traid.log").write_text("Thema traid-geheim12345 abonniert, Code ZugangsCode123\n")
    path = create_bundle(Store(), cfg, tmp_path)
    with zipfile.ZipFile(path) as z:
        everything = "".join(z.read(n).decode("utf-8", "replace") for n in z.namelist())
        settings = json.loads(z.read("einstellungen.json"))
    for secret in ("traid-geheim12345", "ZugangsCode123", "ich@example.org"):
        assert secret not in everything
    assert settings["notify"]["channel"] == "ntfy"                    # Rest der Einstellungen bleibt lesbar


# ------------------------------------------------------------------ Handy-Seite
def test_phone_page_is_hardened():
    import socket
    import urllib.request

    from traid.webapp import MobileServer

    def boom():
        raise RuntimeError("interner Pfad C:\\Users\\geheim")
    srv = MobileServer(0, "Code12345678", boom, lambda c: (True, "ok"), host="127.0.0.1")
    ok, _ = srv.start()
    assert ok
    try:
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{srv.port}/api/status?k=Code12345678", timeout=5)
        except urllib.error.HTTPError as exc:
            body = exc.read().decode()
            assert exc.code == 500 and "geheim" not in body                # keine Interna nach außen
        # negative Länge: darf nicht hängen bleiben (früher read(-1) bis zum Verbindungsende)
        with socket.create_connection(("127.0.0.1", srv.port), timeout=5) as s:
            s.sendall(b"POST /api/cmd?k=Code12345678 HTTP/1.1\r\nHost: x\r\nContent-Length: -5\r\n\r\n")
            assert b"400" in s.recv(200)
    finally:
        srv.stop()


# ------------------------------------------------------------------ Höchstbetrag je Auftrag
def test_order_limit_splits_a_big_buy_instead_of_never_buying():
    """Befund: War der Kauf größer als der „Höchstbetrag je Auftrag“, wurde er bei jedem Signal ganz abgelehnt –
    mit nur einem Wert (z. B. nur Bitcoin) und Höchstbetrag = halbes Budget kaufte TRAID nie."""
    cfg = AppConfig(mode="broker_paper", broker="kraken", market="24/7", symbols=["BTC-EUR"], interval="1d",
                    fee_profile="kraken")
    cfg.autopilot.enabled = False
    cfg.trading.capital_limit, cfg.risk.max_order_value = 100.0, 50.0
    b = PricedExchange(btc=D("0"), cash=D("1000"))
    eng = TradingEngine(cfg, b, None, create_strategy("manual"), store=Store(), calendar=make_calendar(cfg),
                        clock=lambda: NOW)
    eng.last_prices = {"BTC-EUR": (b.price, NOW)}
    eng.start_run()
    eng._rebalance("BTC-EUR", 1.0, "T", NOW, b.price, NOW, "strategie:t")
    eng._collect_fills()
    assert len(b.sent) == 2 and all(o.qty * b.price <= D("50") for o in b.sent)   # zwei Teile ≤ 50 €
    assert D("95") <= eng._pos("BTC-EUR") * b.price <= D("100")                     # Deckel hält
    eng._rebalance("BTC-EUR", 0.0, "Ausstieg", NOW, b.price, NOW, "strategie:t")
    eng._collect_fills()
    assert len(b.sent) == 3 and eng._pos("BTC-EUR") == 0                            # Verkauf in einem Stück
