# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller recipe for Scribob, run by build.ps1 (onedir build).

The build bundles only what Scribob loads at run time. The rest is left
out on purpose: Python sources (they are compiled into the archive),
C headers and .lib import libraries, other platforms' DLLs, unused
Tcl/Tk data, and the espeak-ng dictionaries of languages other than French.

Result: dist\\Scribob\\ holds only Scribob.exe and _internal\\. The user's
files (config.json, history.json, models\\, Scribob.log) are created next to
the executable at run time.
"""
from pathlib import Path

from PyInstaller.utils.hooks import (
    collect_data_files,
    collect_dynamic_libs,
    collect_submodules,
    copy_metadata,
    get_package_paths,
)

# --- Native libraries loaded by name rather than imported --------------------------
# CTranslate2 (Whisper) loads cuBLAS 12, cuDNN 9 and NVRTC from the nvidia.*
# packages (cuda_runtime.py points the DLL search path there); llama.cpp loads
# its own DLLs, plus the CUDA Toolkit's cuBLAS/cudart that build.ps1 copies
# next to them.
binaries = []
for package in ("ctranslate2", "llama_cpp", "nvidia.cublas", "nvidia.cudnn",
                "nvidia.cuda_nvrtc"):
    binaries += collect_dynamic_libs(package)

datas = [
    # Read-only app files, found through paths.bundle_dir().
    ("logo.png", "."),
    ("icon_tk.ico", "."),
    ("config.default.json", "."),
]

# Whisper's voice activity detection model.
datas += collect_data_files("faster_whisper")

# espeak-ng data for Piper's French voices: phoneme tables, intonations, the
# French dictionary and voice definitions, and English for the words French
# rules hand over to it. The other ~120 languages are left out.
_piper_dir = Path(get_package_paths("piper")[1])
for rel in ("phondata", "phonindex", "phontab", "intonations", "fr_dict", "en_dict",
            "lang/roa/fr", "lang/roa/fr-BE", "lang/roa/fr-CH", "lang/gmw/en"):
    source = _piper_dir / "espeak-ng-data" / rel
    datas.append((str(source), str(Path("piper/espeak-ng-data", rel).parent)))

# Package metadata: wyoming reads its own version at import; the others are
# kept for their license, which must ship with the binary (GPL-3.0 for Piper
# and the espeak-ng it embeds, LGPL for zeroconf and pystray).
for dist in ("wyoming", "piper-tts", "zeroconf", "pystray"):
    datas += copy_metadata(dist)

# Modules imported from compiled code, which PyInstaller cannot see.
hiddenimports = collect_submodules("zeroconf") + ["ifaddr"]

a = Analysis(
    ["main.py"],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=["runtime_hook_cuda.py"],
    # Piper's training code (PyTorch) and HTTP server (Flask) are never used.
    excludes=["piper.train", "piper.http_server", "torch", "flask"],
    noarchive=False,
    optimize=0,
)

# --- Drop files that hooks collect but Scribob never uses ---------------------------


def _unused(dest):
    dest = dest.replace("\\", "/")
    name = dest.rsplit("/", 1)[-1].lower()
    return (
        # Tcl/Tk: time zones and clock translations (Tcl's `clock`), the
        # http/opt packages, and the images of Tk's demos.
        dest.startswith(("_tcl_data/tzdata/", "_tcl_data/msgs/", "_tcl_data/http1.0/",
                         "_tcl_data/opt0.4/", "_tk_data/images/"))
        # NVIDIA: the CPU BLAS shim, and NVRTC's alternate build (cuDNN loads
        # nvrtc64_120_0.dll by name).
        or name in ("nvblas64_12.dll", "nvrtc64_120_0.alt.dll")
        # PortAudio builds for 32-bit, ARM64, macOS and ASIO: only the 64-bit
        # Windows one is loaded.
        or (name.startswith("libportaudio") and name != "libportaudio64bit.dll")
    )


a.binaries = [entry for entry in a.binaries if not _unused(entry[0])]
a.datas = [entry for entry in a.datas if not _unused(entry[0])]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Scribob",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=["icon.ico"],
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="Scribob",
)
