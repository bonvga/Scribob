$ErrorActionPreference = "Stop"

$Python = ".\.venv\Scripts\python.exe"

if (!(Test-Path $Python)) {
    throw "Venv introuvable. Creez-le avec: py -3.12 -m venv .venv"
}

# --- Import the Visual Studio x64 dev environment (cl.exe) and point at the
#     CUDA Toolkit (nvcc), so pip compiles llama-cpp-python's GPU backend
#     instead of silently falling back to a CPU-only build. ---
$vcvars = "C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat"
if (Test-Path $vcvars) {
    cmd /c "`"$vcvars`" && set" | ForEach-Object {
        if ($_ -match "^([^=]+)=(.*)$") {
            [Environment]::SetEnvironmentVariable($matches[1], $matches[2], "Process")
        }
    }
} else {
    Write-Warning "Visual Studio Build Tools introuvables ($vcvars). La compilation CUDA de llama-cpp-python risque d'echouer (repli CPU)."
}

$cudaRoot = Get-ChildItem "C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA" -Directory -ErrorAction SilentlyContinue |
    Sort-Object Name -Descending | Select-Object -First 1 -ExpandProperty FullName
if ($cudaRoot) {
    $env:CUDA_PATH = $cudaRoot
    $env:CMAKE_ARGS = "-DGGML_CUDA=on"
} else {
    Write-Warning "CUDA Toolkit introuvable. llama-cpp-python sera compile en CPU uniquement (repli automatique)."
}

& $Python -m pip install --upgrade pip
& $Python -m pip install -r requirements.txt
& $Python -m pip install pyinstaller

# llama-cpp-python's CUDA build links against cuBLAS/cudart but doesn't bundle
# them; copy the runtime DLLs next to its own so the app -- and the
# --collect-all llama_cpp below -- find them without relying on PATH.
if ($cudaRoot) {
    $cudaBin = Join-Path $cudaRoot "bin\x64"
    if (!(Test-Path $cudaBin)) { $cudaBin = Join-Path $cudaRoot "bin" }
    $llamaLib = ".venv\Lib\site-packages\llama_cpp\lib"
    if ((Test-Path $cudaBin) -and (Test-Path $llamaLib)) {
        Get-ChildItem $cudaBin -Filter "cublas*.dll" | Copy-Item -Destination $llamaLib -Force
        Get-ChildItem $cudaBin -Filter "cudart*.dll" | Copy-Item -Destination $llamaLib -Force
    }
}

Remove-Item -Recurse -Force build -ErrorAction SilentlyContinue
Remove-Item -Recurse -Force dist -ErrorAction SilentlyContinue
Remove-Item -Force Scribob.spec -ErrorAction SilentlyContinue

# Bake the version number into a Python module so PyInstaller compiles it
# into the app instead of shipping it as a loose, editable VERSION file.
$version = (Get-Content VERSION -Raw).Trim()
Set-Content -Path version_generated.py -Value "VERSION = `"$version`"" -Encoding utf8

# IMPORTANT:
# --onedir keeps the executable small and puts supporting files/DLLs beside it.
# This avoids embedding ~1.4 GB of CUDA libraries inside the EXE.
& $Python -m PyInstaller `
  --noconfirm `
  --clean `
  --onedir `
  --windowed `
  --name Scribob `
  --icon icon.ico `
  --runtime-hook runtime_hook_cuda.py `
  --collect-all faster_whisper `
  --collect-all ctranslate2 `
  --collect-all tokenizers `
  --collect-all sounddevice `
  --collect-all pystray `
  --collect-all PIL `
  --collect-all nvidia.cublas `
  --collect-all nvidia.cudnn `
  --collect-all nvidia.cuda_nvrtc `
  --collect-all llama_cpp `
  --collect-all piper `
  --collect-all wyoming `
  --collect-all zeroconf `
  main.py

Remove-Item -Force version_generated.py -ErrorAction SilentlyContinue

# Only the defaults ship; config.json is created from them on first launch,
# so personal settings from the dev folder never end up in a build.
Copy-Item -Force config.default.json dist\Scribob\config.default.json
Copy-Item -Force logo.png dist\Scribob\logo.png
Copy-Item -Force icon_tk.ico dist\Scribob\icon_tk.ico

Write-Host ""
Write-Host "============================================="
Write-Host "Build portable termine."
Write-Host ""
Write-Host "Executable : dist\Scribob\Scribob.exe"
Write-Host "Config     : dist\Scribob\config.default.json (config.json cree au 1er lancement)"
Write-Host ""
Write-Host "Le runtime CUDA est EXTERNE a l'EXE."
Write-Host "Les modeles (Whisper, LLM de post-traitement, voix Piper) sont dans dist\Scribob\models."
Write-Host "============================================="
