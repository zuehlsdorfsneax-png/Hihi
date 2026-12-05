---
tags: [regeln, stil, oberflaeche, sprache]
---
# Stil: Sprache, Oberfläche, Doku

Zurück: [[start]] · Nutzer: [[nutzer]]

## Sprache (Oberfläche, Meldungen, Doku, Antworten)
- Deutsch, Alltagssprache, kurze Sätze. Fachwörter vermeiden oder erklären („Short = Wette auf fallende Kurse“).
- Konkrete Zahlen statt Adjektive; Zahlen aus Messungen mit Zeitraum, „vor Steuern“, „keine Vorhersage“.
- Keine KI-Floskeln, keine Übertreibung, keine Emojis in der Oberfläche. „Gewinn ist nicht garantiert.“
- Begriffe einheitlich (siehe [[glossar]]): „Stufe“ (nicht Modus/Profil), „Autopilot“, „Depot“, „Kassenbuch“,
  „Budget-Deckel“, „Not-Aus“, „Simulation“ (virtuelles Geld), „Demokonto“, „echtes Geld“.
- Geldformat deutsch: `fmt_money` (traid/money.py) → `1.234,56 €`; Prozent `fmt_pct` mit „ %“ (schmal, mit Leerzeichen).
- Ereignis-Texte der Engine dürfen Symbole enthalten (`BTC-EUR`); Oberflächen zeigen Klarnamen (`texts.short_name`,
  `_plain_name`, `FRIENDLY` in traid/ui/texts.py).

## Oberfläche (beide)
- Ruhig, sachlich, „nicht nach KI/Vibe-Code aussehend“ (Version 2.2/3.6/4.0): Farbtokens, wenige Akzente,
  Zahlen rechtsbündig, Grün = Kauf/Gewinn, Rot = Verkauf/Verlust, keine Verläufe/Glitzer.
- Neue Oberfläche: Farben nur als CSS-Variablen (`:root`, hell/dunkel), Schrift Inter-artig über `--font`,
  Komponenten: `.card`, `.btn(.primary|.danger)`, `.tag`, `.seg`, `table.t`, `.dialog`, `.toast`. Siehe
  [[architektur/oberflaeche-neu]].
- Klassisch: Palette `app.pal` (Schlüssel `panel, fg, muted, accent, neg, pos, border, chip, bg …`), ttk-Stile
  (`H2.TLabel`, `Muted.TLabel`, `Panel.TLabel`, `Accent.TButton`, `Danger.TButton`, `Badge.<sim|paper|live>.TLabel`),
  Abstände `XS,S,M,L,XL = 4,8,12,16,24` (traid/ui/theme.py), `px()` für Skalierung.
- Jede riskante Aktion mit Rückfrage; Not-Aus immer sichtbar.

## Doku
- README „Neu in Version X.Y“: Vorher/Jetzt, Beispiele, ehrliche Grenzen. CHANGELOG knapp, mit Dateinamen.
- Quellen als Markdown-Links. Messergebnisse mit Pfad unter `research/ergebnisse/`.
