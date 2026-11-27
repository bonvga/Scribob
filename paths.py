import sys
from pathlib import Path


def app_dir() -> Path:
    return Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent


def config_path() -> Path:
    return app_dir() / "config.json"


def default_config_path() -> Path:
    return app_dir() / "config.default.json"


def log_path() -> Path:
    return app_dir() / "Scribob.log"


def history_path() -> Path:
    return app_dir() / "history.json"


def logo_path() -> Path:
    return app_dir() / "logo.png"


def version_path() -> Path:
    return app_dir() / "VERSION"


def icon_tk_path() -> Path:
    return app_dir() / "icon_tk.ico"


def models_dir() -> Path:
    path = app_dir() / "models"
    path.mkdir(parents=True, exist_ok=True)
    return path
