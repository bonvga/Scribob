@echo off
echo === Python ===
".venv\Scripts\python.exe" --version
echo.
echo === CUDA / DLL ===
".venv\Scripts\python.exe" -c "from cuda_runtime import setup_cuda_dlls; print(*setup_cuda_dlls(), sep='\n')"
echo.
echo === Microphones ===
".venv\Scripts\python.exe" list_microphones.py
echo.
echo === Packages ===
".venv\Scripts\python.exe" -m pip show faster-whisper ctranslate2 nvidia-cublas-cu12 nvidia-cudnn-cu12
pause
