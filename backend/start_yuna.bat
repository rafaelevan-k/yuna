@echo off
REM Menjalankan backend Yuna di http://127.0.0.1:8000
REM Python yang dipakai: %YUNA_VENV% -> F:\yuna_venv -> backend\venv
cd /d "%~dp0"

if defined YUNA_VENV (
    set "PY=%YUNA_VENV%\Scripts\python.exe"
) else if exist "F:\yuna_venv\Scripts\python.exe" (
    set "PY=F:\yuna_venv\Scripts\python.exe"
) else (
    set "PY=venv\Scripts\python.exe"
)

echo Menjalankan backend Yuna dengan %PY% ...
"%PY%" -m uvicorn app.main:app --host 127.0.0.1 --port 8000
pause
