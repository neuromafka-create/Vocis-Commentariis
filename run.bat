@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\pythonw.exe" (
    if not exist ".venv\Scripts\python.exe" (
        echo Virtual environment not found: .venv
        echo Create it with:
        echo   python -m venv .venv
        echo   .venv\Scripts\pip install -r requirements.txt
        pause
        exit /b 1
    )
)

REM Prefer pythonw (no console) so the taskbar shows Vocis, not a console host
if exist ".venv\Scripts\pythonw.exe" (
    start "" ".venv\Scripts\pythonw.exe" main.py %*
) else (
    start "" ".venv\Scripts\python.exe" main.py %*
)
