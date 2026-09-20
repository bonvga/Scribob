$ErrorActionPreference = "Stop"

$Python = ".\.venv\Scripts\python.exe"

if (!(Test-Path $Python)) {
    throw "Venv introuvable. Creez-le avec: py -3.12 -m venv .venv"
}

& $Python -m pip install --upgrade pip
& $Python -m pip install -r requirements.txt
& $Python -m pip install pyinstaller

Remove-Item -Recurse -Force build -ErrorAction SilentlyContinue
Remove-Item -Recurse -Force dist -ErrorAction SilentlyContinue
Remove-Item -Force LocalDictation.spec -ErrorAction SilentlyContinue

# IMPORTANT:
# --onedir keeps the executable small and puts supporting files/DLLs beside it.
# This avoids embedding ~1.4 GB of CUDA libraries inside the EXE.
& $Python -m PyInstaller `
  --noconfirm `
  --clean `
  --onedir `
  --windowed `
  --name LocalDictation `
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
  main.py

Copy-Item -Force config.json dist\LocalDictation\config.json

Write-Host ""
Write-Host "============================================="
Write-Host "Build portable termine."
Write-Host ""
Write-Host "Executable : dist\LocalDictation\LocalDictation.exe"
Write-Host "Config     : dist\LocalDictation\config.json"
Write-Host ""
Write-Host "Le runtime CUDA est EXTERNE a l'EXE."
Write-Host "Le modele Whisper reste dans le cache utilisateur."
Write-Host "============================================="
