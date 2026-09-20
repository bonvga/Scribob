import os
import sys
from pathlib import Path


def _candidate_dirs():
    paths = []

    if getattr(sys, "frozen", False):
        base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
        paths += [
            base / "nvidia" / "cublas" / "bin",
            base / "nvidia" / "cudnn" / "bin",
            base / "nvidia" / "cuda_nvrtc" / "bin",
        ]

    site = Path(sys.prefix) / "Lib" / "site-packages"
    paths += [
        site / "nvidia" / "cublas" / "bin",
        site / "nvidia" / "cudnn" / "bin",
        site / "nvidia" / "cuda_nvrtc" / "bin",
    ]

    # PyInstaller can also expose collected DLLs directly beside the executable.
    if getattr(sys, "frozen", False):
        base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
        paths += [base]

    return [p for p in paths if p.exists()]


def setup_cuda_dlls():
    for path in _candidate_dirs():
        os.environ["PATH"] = str(path) + os.pathsep + os.environ.get("PATH", "")
        if hasattr(os, "add_dll_directory"):
            try:
                os.add_dll_directory(str(path))
            except OSError:
                pass
    return _candidate_dirs()
