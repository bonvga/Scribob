import ctypes
import json
import sys
from pathlib import Path

from cuda_runtime import setup_cuda_dlls
from logger import log
from paths import config_path


_MUTEX = None


def single_instance():
    global _MUTEX
    if sys.platform != "win32":
        return True

    _MUTEX = ctypes.windll.kernel32.CreateMutexW(
        None, False, "LocalDictation.Singleton.v1"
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
    path = config_path()
    if not path.exists():
        raise FileNotFoundError(f"Config introuvable : {path}")
    return json.loads(path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    if not single_instance():
        message = "Local Dictation est déjà lancé (icône dans la zone de notification)."
        print(message)
        if sys.platform == "win32":
            ctypes.windll.user32.MessageBoxW(None, message, "Local Dictation", 0x40)
        raise SystemExit(0)

    try:
        setup_cuda_dlls()
        from app import LocalDictation
        config = load_config()
        LocalDictation(config).run()
    except Exception as exc:
        log.exception("Démarrage impossible: %s", exc)
        print(f"ERREUR : {exc}")
        print(f"Journal : {Path(__file__).resolve().parent / 'LocalDictation.log'}")
        raise
    finally:
        release_instance_lock()
