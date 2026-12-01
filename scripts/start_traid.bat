@echo off
REM Startet TRAID aus dem Quellcode (vorher einmal: py -3.13 -m venv .venv  und  .venv\Scripts\pip install -r requirements.txt)
cd /d "%~dp0\.."
if not exist .venv\Scripts\pythonw.exe (
  echo Bitte zuerst die virtuelle Umgebung einrichten - siehe README.md
  pause
  exit /b 1
)
start "" .venv\Scripts\pythonw.exe main.py
