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
Remove-Item -Force Scribob.spec -ErrorAction SilentlyContinue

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
  main.py

Copy-Item -Force config.json dist\Scribob\config.json
Copy-Item -Force logo.png dist\Scribob\logo.png
Copy-Item -Force icon_tk.ico dist\Scribob\icon_tk.ico

Write-Host ""
Write-Host "============================================="
Write-Host "Build portable termine."
Write-Host ""
Write-Host "Executable : dist\Scribob\Scribob.exe"
Write-Host "Config     : dist\Scribob\config.json"
Write-Host ""
Write-Host "Le runtime CUDA est EXTERNE a l'EXE."
Write-Host "Les modeles (Whisper, LLM de post-traitement) sont dans dist\Scribob\models."
Write-Host "============================================="
