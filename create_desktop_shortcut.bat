@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Virtual environment not found: .venv
    pause
    exit /b 1
)

".venv\Scripts\python.exe" -c "from tools.make_shortcut import main; raise SystemExit(main())"
if errorlevel 1 (
    echo Failed to create desktop shortcut.
    pause
    exit /b 1
)

echo.
echo Desktop shortcut created: Vocis.lnk
pause
