import sys
from pathlib import Path


def app_dir() -> Path:
    """Where the user's files live: next to Scribob.exe (or to the sources)."""
    return Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent


def bundle_dir() -> Path:
    """Where the read-only files shipped with the app live.

    In the built app that is _internal\\, so the folder next to Scribob.exe
    holds only the user's own files.
    """
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", app_dir()))
    return Path(__file__).resolve().parent


def config_path() -> Path:
    return app_dir() / "config.json"


def default_config_path() -> Path:
    return bundle_dir() / "config.default.json"


def log_path() -> Path:
    return app_dir() / "Scribob.log"


def history_path() -> Path:
    return app_dir() / "history.json"


def logo_path() -> Path:
    return bundle_dir() / "logo.png"


def version_path() -> Path:
    return app_dir() / "VERSION"


def icon_tk_path() -> Path:
    return bundle_dir() / "icon_tk.ico"


def models_dir() -> Path:
    path = app_dir() / "models"
    path.mkdir(parents=True, exist_ok=True)
    return path
