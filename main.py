"""Startpunkt der Windows-App (auch für PyInstaller)."""
import sys

from traid.cli import main

if __name__ == "__main__":
    # Ohne Argumente startet die Oberfläche, sonst die Kommandozeile.
    sys.exit(main(sys.argv[1:]))
