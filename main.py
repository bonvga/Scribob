import ctypes
import json
import shutil
import sys
from pathlib import Path

from cuda_runtime import setup_cuda_dlls
from logger import log
from paths import config_path, default_config_path


_MUTEX = None


def single_instance():
    global _MUTEX
    if sys.platform != "win32":
        return True

    _MUTEX = ctypes.windll.kernel32.CreateMutexW(
        None, False, "Scribob.Singleton.v1"
    )
    if ctypes.GetLastError() == 183:
        return False
    return True


def release_instance_lock():
    global _MUTEX
    if _MUTEX:
        ctypes.windll.kernel32.CloseHandle(_MUTEX)
        _MUTEX = None


def load_config():
    # config.json holds the user's own settings and is not versioned; it is
    # seeded from the versioned config.default.json on first launch.
    path = config_path()
    if not path.exists():
        default = default_config_path()
        if not default.exists():
            raise FileNotFoundError(f"Config introuvable : {path} (ni {default})")
        shutil.copyfile(default, path)
        log.info("config.json créé à partir de %s", default.name)
    return json.loads(path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    if not single_instance():
        message = "Scribob est déjà lancé (icône dans la zone de notification)."
        print(message)
        if sys.platform == "win32":
            ctypes.windll.user32.MessageBoxW(None, message, "Scribob", 0x40)
        raise SystemExit(0)

    try:
        from theme import enable_dpi_awareness

        enable_dpi_awareness()
        setup_cuda_dlls()
        from app import Scribob
        config = load_config()
        Scribob(config).run()
    except Exception as exc:
        log.exception("Démarrage impossible: %s", exc)
        print(f"ERREUR : {exc}")
        print(f"Journal : {Path(__file__).resolve().parent / 'Scribob.log'}")
        raise
    finally:
        release_instance_lock()
