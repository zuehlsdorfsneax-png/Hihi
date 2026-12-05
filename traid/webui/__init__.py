"""Neue Oberfläche (Version 4.0): HTML/CSS/JavaScript in einem eigenen Programmfenster.

Aufbau:
* ``server.py`` – kleiner Webserver nur auf diesem PC (127.0.0.1, zufälliger Port, Zugangscode je Start).
* ``bridge.py`` – Verbindung zwischen Webserver und Programm: liest den Zustand, reicht Befehle in den
  Takt des Programms weiter (dieselben Wege wie die Knöpfe der klassischen Ansicht).
* ``data.py`` – reine Funktionen: Zahlen und Sätze als JSON für die Seiten.
* ``window.py`` – öffnet das Fenster: Microsoft Edge WebView2 (pywebview) → Edge-App-Fenster → Browser.
* ``static/`` – die Seiten selbst (ohne Internet-Abhängigkeit; Diagramme mit TradingView Lightweight Charts).
"""
