import os
import sys
from pathlib import Path


def set_autostart(enabled):
    """Add or remove a launcher in the user's Startup folder."""
    startup = Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs/Startup"
    startup.mkdir(parents=True, exist_ok=True)
    target = startup / "Scribob.cmd"

    if not enabled:
        try:
            target.unlink()
        except FileNotFoundError:
            pass
        return

    if getattr(sys, "frozen", False):
        command = f'start "" "{sys.executable}"'
    else:
        main = Path(__file__).resolve().parent / "main.py"
        command = f'start "" "{sys.executable}" "{main}"'

    target.write_text("@echo off\r\n" f"{command}\r\n", encoding="utf-8")
