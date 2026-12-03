"""Ansicht 'Nachrichten': Schlagzeilen aus dem Internet mit Schlagwort-Treffern (Nachrichten-Radar) und die
aktuelle Internet-Stimmung (Krypto-Angst-und-Gier-Index)."""
from __future__ import annotations

import threading
import tkinter as tk
import webbrowser
from tkinter import ttk

from .theme import ui_font
from .views_main import View

MOOD = {"alarm": "Alarm", "hype": "Hype", "gemischt": "gemischt", "neutral": ""}


def fng_word(value: float) -> str:
    if value < 25:
        return "extreme Angst"
    if value < 45:
        return "Angst"
    if value <= 55:
        return "neutral"
    if value < 75:
        return "Gier"
    return "extreme Gier"


class NewsView(View):
    title = "Nachrichten"

    def __init__(self, parent, app):
        super().__init__(parent, app)
        self._own_radar = None
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(0, 6))
        self.fetch_btn = ttk.Button(bar, text="Jetzt abrufen", style="Accent.TButton", command=self._fetch)
        self.fetch_btn.pack(side="left")
        self.only_mine = tk.BooleanVar(value=True)
        ttk.Checkbutton(bar, text="nur meine Werte", variable=self.only_mine, style="Bg.TCheckbutton",
                        command=lambda: self.refresh(None)).pack(side="left", padx=12)
        self.status = ttk.Label(bar, text="", style="MutedBg.TLabel")
        self.status.pack(side="left", padx=8)
        self._bar = bar
        # Stimmung erscheint erst, wenn ein Wert da ist – sonst stünde hier eine leere Zeile
        self.mood = ttk.Label(self, text="", style="H2Bg.TLabel")
        # Klartext: was TRAID mit Nachrichten macht – und was nicht
        from .components import InfoBar
        self.usage = InfoBar(self, app.pal)
        self.usage.pack(fill="x", pady=(0, 8), after=bar)
        ttk.Label(self, style="MutedBg.TLabel", wraplength=1000, justify="left", text=(
            "Das Radar liest öffentliche Nachrichten-Feeds (Google News, Cointelegraph, CoinDesk) und markiert "
            "Alarm-Wörter (Hack, Klage, Verbot, Insolvenz …) und Hype-Wörter (ETF-Zulassung, Rekordhoch, Zuflüsse …). "
            "Bei mehreren Alarm-Meldungen zu einem deiner Werte warnt TRAID und kauft ihn auf Wunsch 24 Stunden nicht "
            "nach. Gekauft wird nie wegen einer Schlagzeile – die ist meist schon im Kurs. Messbar hilft dagegen die "
            "Internet-Stimmung: In der Stufe „Maximal“ nutzt TRAID Hebel nur, wenn der Angst-und-Gier-Index Gier zeigt. "
            "Doppelklick öffnet die Meldung im Browser. Einschalten: Einstellungen → Nachrichten-Radar.")
        ).pack(anchor="w", pady=(0, 8))
        frame = ttk.Frame(self, style="Panel.TFrame", padding=4)
        frame.pack(fill="both", expand=True)
        cols = ("zeit", "wert", "signal", "titel", "quelle")
        self.tree = ttk.Treeview(frame, columns=cols, show="headings", height=18)
        for col, label, width, stretch in (("zeit", "Zeit", 90, False), ("wert", "Wert", 70, False),
                                           ("signal", "Signal", 110, False), ("titel", "Schlagzeile", 640, True),
                                           ("quelle", "Quelle", 150, False)):
            self.tree.heading(col, text=label, anchor="w")
            self.tree.column(col, width=width, stretch=stretch, anchor="w")
        sb = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.bind("<Double-1>", self._open)
        self._links: dict[str, str] = {}
        self._sig = None

    # ------------------------------------------------------------------ Daten
    def _radar(self):
        engine = getattr(self.app.controller, "engine", None)
        radar = getattr(engine, "news", None) if engine is not None else None
        if radar is not None:
            return radar
        if self._own_radar is None:
            from ..news import NewsRadar
            n = self.app.controller.cfg.news
            self._own_radar = NewsRadar(n.feeds, n.alarm_words, n.hype_words)
        return self._own_radar

    def _my_assets(self) -> set[str]:
        from ..config import effective_config
        from ..news import news_asset
        try:
            symbols = effective_config(self.app.controller.cfg).symbols
        except Exception:
            symbols = []
        return {a for a in (news_asset(s) for s in symbols) if a}

    def _fetch(self):
        self.fetch_btn.state(["disabled"])
        self.status.configure(text="Rufe Schlagzeilen und Stimmung ab …")
        radar = self._radar()

        def work():
            from ..config import base_home
            from ..data.sentiment import FNG, SENTIMENT, refresh
            try:
                new = radar.poll()
                err = "; ".join(radar.errors)
            except Exception as exc:
                new, err = [], str(exc)
            try:
                refresh(base_home() / "cache" / "sentiment", [], wiki=False)
                from datetime import datetime, timezone
                fng = SENTIMENT.value(FNG, datetime.now(timezone.utc).date())
            except Exception:
                fng = None
            self.after(0, lambda: self._done(len(new), err, fng))
        threading.Thread(target=work, daemon=True).start()

    def _done(self, count: int, err: str, fng):
        self.fetch_btn.state(["!disabled"])
        self.status.configure(text=f"{count} neue Schlagzeilen" + (f" · Fehler: {err[:120]}" if err else ""))
        if fng is not None:
            self.mood.configure(text=f"Internet-Stimmung Krypto (Angst-und-Gier-Index): {fng:.0f} – {fng_word(fng)}"
                                     + (" · Maximal handelt jetzt mit Hebel 2×" if fng >= 60 else
                                        " · Maximal handelt jetzt ohne Hebel (1×)"))
            if not self.mood.winfo_manager():
                self.mood.pack(anchor="w", pady=(2, 6), after=self._bar)
        self._sig = None
        self.refresh(None)

    def _usage_text(self) -> tuple[str, str]:
        n = self.app.controller.cfg.news
        maximal = int(self.app.controller.cfg.autopilot.profile) == 4
        parts = []
        if not n.enabled:
            parts.append("Nachrichten-Radar ist AUS – Schlagzeilen beeinflussen das Handeln nicht (Einschalten: "
                         "Einstellungen → Mehr).")
        else:
            parts.append("Nachrichten-Radar ist AN: Warnung im Verlauf und aufs Handy"
                         + (" und 24 Stunden Kaufsperre bei Alarm-Häufung zu einem deiner Werte." if n.block_buys
                            else ", aber keine Kaufsperre."))
        parts.append("Gekauft wird NIE wegen einer Schlagzeile.")
        if maximal:
            parts.append("Stufe „Maximal“ nutzt die Internet-Stimmung (Angst-und-Gier-Index) für den Hebel.")
        return " ".join(parts), ("sim" if n.enabled else "muted")

    def refresh(self, snap) -> None:
        self.usage.set(*self._usage_text())
        radar = self._radar()
        items = radar.recent(48)
        if self.only_mine.get():
            mine = self._my_assets()
            items = [h for h in items if set(h.assets) & mine]
        sig = tuple((h.link or h.title) for h in items[:300])
        if sig == self._sig:
            return
        self._sig = sig
        self.tree.delete(*self.tree.get_children())
        self._links.clear()
        for h in items[:300]:
            iid = self.tree.insert("", "end", values=(h.ts.astimezone().strftime("%d.%m. %H:%M"), ",".join(h.assets),
                                                      MOOD.get(h.mood, ""), h.title, h.source))
            self._links[iid] = h.link
        if not items and not self.status.cget("text"):
            enabled = self.app.controller.cfg.news.enabled
            self.status.configure(text="Noch keine Schlagzeilen – „Jetzt abrufen“ drücken" + (
                "" if enabled else " (automatisch: Einstellungen → Nachrichten-Radar einschalten)"))

    def _open(self, _event=None):
        sel = self.tree.selection()
        if sel and self._links.get(sel[0]):
            webbrowser.open(self._links[sel[0]])

    def on_palette(self, pal: dict) -> None:
        self.usage.set_palette(pal)
        style = ttk.Style(self)
        style.configure("Treeview", font=ui_font(10))
