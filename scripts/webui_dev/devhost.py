"""Neue Oberfläche ohne Windows testen (Entwicklung, Linux mit xvfb).

Startet TRAID wie im echten Betrieb (Tk unsichtbar, Engine, Webserver), aber statt des WebView2-Fensters schreibt es
nur die Adresse (mit Zugangscode) in die Datei ``URL_DATEI``. Ein Browser-Skript (Playwright, siehe README.md hier)
öffnet sie. Zwei Simulations-Konten mit künstlichen Kursen; die Zeitreise nutzt eine Wellen-Kursquelle (ohne Netz).
Beenden: Datei ``URL_DATEI.stop`` anlegen.

Aufruf:  xvfb-run -a .venv/bin/python scripts/webui_dev/devhost.py /tmp/url.txt
"""
import os, sys, tempfile, time, threading
os.environ.setdefault("TRAID_HOME", tempfile.mkdtemp())
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
out = sys.argv[1]
from traid import accounts as acc
from traid.config import load_config, save_config, set_active_account
from traid.data import sentiment
sentiment.OFFLINE = True
for name, preset, cash in (("Mein Depot", "clever", 10000), ("Mutig getestet", "mutig", 5000)):
    a = acc.create_account(name, "paper", cash, preset=preset)
    set_active_account(a.id)
    cfg = load_config(); cfg.data_provider = "synthetic"; cfg.extras.update_check = False; cfg.trading.poll_seconds = 5
    cfg.autopilot.auto_start = True; cfg.risk.max_data_age_seconds = 0
    save_config(cfg)
set_active_account(None)
import traid.webui.host as host

class Dummy:
    kind = "dev"
    def alive(self):
        return not os.path.exists(out + ".stop")
    def focus(self): pass
    def close(self): pass

def fake_open(url, bridge, prefer=None):
    open(out, "w").write(url)
    return Dummy()
host.open_window = fake_open
# Zeitreise mit künstlichen Kursen (kein Internet nötig)
import math
from datetime import date, timedelta
from traid.data.base import DataProvider
from traid.models import Bar
from traid.money import D
class Wave(DataProvider):
    def history(self, symbol, interval, start, end):
        o, day = [], start.replace(hour=0, minute=0, second=0, microsecond=0)
        while day <= end:
            if "-" in symbol or day.weekday() < 5:
                i = (day.date() - date(2015, 1, 1)).days
                px = 300 + 60 * math.sin(i / 37.0) + 0.05 * i + 8 * math.sin(i / 5.0 + len(symbol))
                p = D(str(round(px, 2)))
                o.append(Bar(symbol, day if "-" in symbol else day.replace(hour=8), p, p * D("1.01"), p * D("0.99"), p, 1, True))
            day += timedelta(days=1)
        return o
    def display_name(self, s): return None
import traid.data.yahoo as yahoo
yahoo.YahooProvider = Wave
host.run()
