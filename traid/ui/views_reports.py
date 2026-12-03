"""Ansicht 'Berichte': Tagesberichte lesen, neu erstellen, Diagnosepaket für die Fehlersuche."""
from __future__ import annotations

import os
import subprocess
import sys
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

from ..report import list_reports, reports_dir
from ..report_period import list_period_reports
from .theme import ui_font
from .views_main import View


def open_path(path: Path) -> None:
    try:
        if sys.platform.startswith("win"):
            os.startfile(path)  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])
    except Exception:
        messagebox.showinfo("Ordner", str(path))



def _plain(line: str) -> str:
    """Emoji älterer Berichte entfernen – die Farbe der Zeile und das Kennwort tragen die Bedeutung."""
    for mark in ("❌ ", "⚠️ ", "✅ ", "ℹ️ ", "❌", "⚠️", "✅", "ℹ️"):
        line = line.replace(mark, "")
    return line

def copy_text(widget, text: str) -> None:
    """Text in die Windows-Zwischenablage (zum Einfügen mit Strg+V)."""
    try:
        widget.clipboard_clear()
        widget.clipboard_append(text)
        widget.update_idletasks()
    except Exception:
        pass


class ReportsView(View):
    title = "Berichte"

    def __init__(self, parent, app):
        super().__init__(parent, app)
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(0, 8))
        ttk.Button(bar, text="Bericht für heute erstellen", style="Accent.TButton", command=self._make).pack(side="left")
        ttk.Button(bar, text="Wochenbericht", command=lambda: self._period("woche")).pack(side="left", padx=(8, 0))
        ttk.Button(bar, text="Monatsbericht", command=lambda: self._period("monat")).pack(side="left", padx=(8, 0))
        ttk.Button(bar, text="Testbericht zum Weitergeben", command=self._analysis).pack(side="left", padx=(8, 0))
        ttk.Button(bar, text="Berichte-Ordner öffnen", command=lambda: open_path(reports_dir())).pack(side="left", padx=8)
        ttk.Button(bar, text="Diagnosepaket erstellen …", command=self._diagnose).pack(side="right")
        ttk.Label(self, style="MutedBg.TLabel", wraplength=1000, justify="left", text=(
            "TRAID schreibt jeden Tag automatisch einen Bericht (nach Mitternacht für den Vortag und beim Stoppen): "
            "was gekauft/verkauft wurde, was schieflief – mit Tipps – und was der Autopilot daraus lernt. "
            "Wochen- und Monatsberichte (mit Grafik und Monatsrenditen) entstehen automatisch zum Wochen-/"
            "Monatswechsel und öffnen sich im Browser – dort per Strg+P auch als PDF speicherbar. "
            "Das Diagnosepaket enthält Protokolle und Berichte ohne Schlüssel/Passwörter – zum Weitergeben bei Problemen."
        )).pack(anchor="w", pady=(0, 8))
        body = ttk.Frame(self)
        body.pack(fill="both", expand=True)
        left = ttk.Frame(body, style="Panel.TFrame", padding=6)
        left.pack(side="left", fill="y")
        self.listbox = tk.Listbox(left, width=28, activestyle="none", borderwidth=0, highlightthickness=0,
                                  font=ui_font(10))
        self.listbox.pack(fill="both", expand=True)
        self.listbox.bind("<<ListboxSelect>>", lambda e: self._show_selected())
        self.listbox.bind("<Double-Button-1>", lambda e: self._open_selected())
        right = ttk.Frame(body, style="Panel.TFrame", padding=6)
        right.pack(side="left", fill="both", expand=True, padx=(12, 0))
        self.text = tk.Text(right, wrap="word", borderwidth=0, highlightthickness=0, padx=12, pady=10,
                            font=ui_font(10))
        vsb = ttk.Scrollbar(right, orient="vertical", command=self.text.yview)
        self.text.configure(yscrollcommand=vsb.set)
        self.text.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")
        self._paths: list[Path] = []
        self._listing = None

    def on_palette(self, pal):
        for w in (self.listbox, self.text):
            w.configure(bg=pal["panel"], fg=pal["fg"], selectbackground=pal["select"], selectforeground=pal["fg"])
        self.text.configure(insertbackground=pal["fg"])
        self.text.tag_configure("h1", font=ui_font(16, True), spacing3=6)
        self.text.tag_configure("h2", font=ui_font(12, True), spacing1=10, spacing3=4, foreground=pal["accent"])
        self.text.tag_configure("warn", foreground=pal["warn"])
        self.text.tag_configure("error", foreground=pal["neg"])
        self.text.tag_configure("ok", foreground=pal["pos"])
        self.text.tag_configure("tip", foreground=pal["muted"], lmargin1=28, lmargin2=28)
        self.text.tag_configure("muted", foreground=pal["muted"])

    def on_show(self):
        self._reload()

    def refresh(self, snap):
        pass

    def _reload(self, select: Path | None = None):
        paths = sorted(list_reports() + list_period_reports(), key=lambda p: p.stat().st_mtime, reverse=True)
        listing = [str(p) for p in paths]
        if listing != self._listing:
            self._listing = listing
            self._paths = paths
            self.listbox.delete(0, "end")
            for p in paths:
                kind = "  · Grafik" if p.suffix == ".html" else ""
                self.listbox.insert("end", f"{p.stem}   ({p.parent.name[:6]}){kind}")
        if not self._paths:
            self._render("# Noch keine Berichte\n\nBerichte entstehen automatisch täglich und beim Stoppen – "
                         "oder sofort mit „Bericht für heute erstellen“.")
            return
        index = self._paths.index(select) if select in self._paths else 0
        self.listbox.selection_clear(0, "end")
        self.listbox.selection_set(index)
        self._show(self._paths[index])

    def _show_selected(self):
        sel = self.listbox.curselection()
        if sel:
            self._show(self._paths[sel[0]])

    def _show(self, path: Path):
        if path.suffix == ".html":
            self._render(f"# {path.stem}\n\nGrafischer Bericht (HTML) mit Depotwert-Kurve, Monatsrenditen, Käufen/"
                         "Verkäufen und Steuer-Schätzung.\n\n- Doppelklick auf den Eintrag links öffnet ihn im "
                         f"Browser.\n- Datei: {path}")
            return
        try:
            self._render(path.read_text(encoding="utf-8"))
        except OSError as exc:
            self._render(f"# Bericht nicht lesbar\n\n{exc}")

    def _render(self, markdown: str):
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        for line in markdown.splitlines():
            clean = line.replace("**", "").replace("`", "")
            if line.startswith("# "):
                self.text.insert("end", clean[2:] + "\n", "h1")
            elif line.startswith("## "):
                self.text.insert("end", clean[3:] + "\n", "h2")
            elif line.strip().startswith("- Tipp:"):
                self.text.insert("end", clean.strip()[2:] + "\n", "tip")
            elif "❌" in line or line.startswith("- Fehler:"):          # ❌/⚠️/✅: ältere Berichte
                self.text.insert("end", _plain(clean) + "\n", "error")
            elif "⚠️" in line or line.startswith("- Achtung:"):
                self.text.insert("end", _plain(clean) + "\n", "warn")
            elif "✅" in line or line.startswith("- OK:"):
                self.text.insert("end", _plain(clean) + "\n", "ok")
            elif line.startswith("_"):
                self.text.insert("end", clean.strip("_") + "\n", "muted")
            else:
                self.text.insert("end", clean + "\n")
        self.text.configure(state="disabled")

    def _open_selected(self):
        sel = self.listbox.curselection()
        if sel and self._paths[sel[0]].suffix == ".html":
            open_path(self._paths[sel[0]])

    def _period(self, kind: str):
        ok, msg = self.app.controller.make_period_report(kind)
        if not ok:
            messagebox.showinfo("Bericht", msg)
            return
        self._listing = None
        self._reload(Path(msg))
        open_path(Path(msg))

    def _make(self):
        ok, msg = self.app.controller.make_report()
        if ok:
            self._listing = None
            self._reload(Path(msg))
        else:
            messagebox.showinfo("Bericht", msg)

    def _analysis(self):
        ok, msg, text = self.app.controller.make_analysis_report()
        if not ok:
            messagebox.showinfo("Testbericht", msg)
            return
        copy_text(self, text)
        messagebox.showinfo("Testbericht", f"Gespeichert:\n{msg}\n\nDer Text liegt auch in der Zwischenablage – du "
                                           "kannst ihn direkt in einen Chat einfügen (Strg+V), z. B. zur Auswertung "
                                           "und Verbesserung des Algorithmus. Er enthält nur Zahlen des Laufs, keine "
                                           "Schlüssel oder PIN.")
        open_path(Path(msg).parent)

    def _diagnose(self):
        try:
            path = self.app.controller.diagnostics()
        except Exception as exc:
            messagebox.showerror("Diagnosepaket", f"Konnte nicht erstellt werden: {exc}")
            return
        messagebox.showinfo("Diagnosepaket", f"Erstellt:\n{path}\n\nEnthält Protokolle, Berichte und Einstellungen – "
                                             "keine API-Schlüssel oder Passwörter.")
        open_path(Path(path).parent)
