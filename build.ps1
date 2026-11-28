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

# Bake the version number into a Python module so PyInstaller compiles it
# into the app instead of shipping it as a loose, editable VERSION file.
$version = (Get-Content VERSION -Raw).Trim()
Set-Content -Path version_generated.py -Value "VERSION = `"$version`"" -Encoding utf8

# Everything about what gets bundled (and what is left out) lives in
# Scribob.spec. It is an --onedir build: the CUDA libraries (~2 GB) sit in
# _internal\ next to a small executable instead of being unpacked at each launch.
try {
    & $Python -m PyInstaller --noconfirm --clean Scribob.spec
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller a echoue (code $LASTEXITCODE)." }
    # build\ is PyInstaller's scratch folder, not something to install: only
    # dist\Scribob\ is. Kept after a failure, for its warn-Scribob.txt.
    Remove-Item -Recurse -Force build -ErrorAction SilentlyContinue
} finally {
    Remove-Item -Force version_generated.py -ErrorAction SilentlyContinue
}

$internal = "dist\Scribob\_internal"
$files = (Get-ChildItem $internal -Recurse -File | Measure-Object).Count
$sizeGb = [math]::Round((Get-ChildItem $internal -Recurse -File | Measure-Object Length -Sum).Sum / 1GB, 2)

Write-Host ""
Write-Host "============================================="
Write-Host "Build portable termine : $files fichiers, $sizeGb Go."
Write-Host ""
Write-Host "Executable : dist\Scribob\Scribob.exe (+ _internal\)"
Write-Host ""
Write-Host "Au 1er lancement, Scribob cree a cote de l'exe : config.json (reglages),"
Write-Host "history.json, Scribob.log et models\ (Whisper, modele IA, voix Piper)."
Write-Host "============================================="
