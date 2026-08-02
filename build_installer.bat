@echo off
setlocal EnableExtensions
cd /d "%~dp0"

echo ============================================
echo  Vocis — build EXE + installer
echo ============================================
echo.

if not exist ".venv\Scripts\python.exe" (
    echo [!] .venv not found. Creating...
    python -m venv .venv
    if errorlevel 1 exit /b 1
)

call ".venv\Scripts\activate.bat"
python -m pip install -q --upgrade pip
python -m pip install -q -r requirements.txt
python -m pip install -q "pyinstaller>=6.0"

if not exist "resources\icons\vocis.ico" (
    echo [!] Generating vocis.ico ...
    python -c "from PySide6.QtWidgets import QApplication; app=QApplication([]); from ui.icons import ensure_app_ico; print(ensure_app_ico())"
)

echo.
echo [1/3] PyInstaller (one-dir) ...
if exist "build" rmdir /s /q "build"
if exist "dist\Vocis" rmdir /s /q "dist\Vocis"
python -m PyInstaller --noconfirm --clean vocis.spec
if errorlevel 1 (
    echo [!] PyInstaller failed
    exit /b 1
)

if not exist "dist\Vocis\Vocis.exe" (
    echo [!] dist\Vocis\Vocis.exe missing
    exit /b 1
)
echo     OK: dist\Vocis\Vocis.exe

echo.
echo [2/3] Locate Inno Setup compiler (ISCC) ...
set "ISCC="
if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
where iscc >nul 2>&1 && for /f "delims=" %%I in ('where iscc') do set "ISCC=%%I"

if not defined ISCC (
    echo     Inno Setup 6 not found. Trying winget install...
    winget install --id JRSoftware.InnoSetup -e --accept-package-agreements --accept-source-agreements
    if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
    if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
    if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
)

if not defined ISCC (
    echo [!] ISCC.exe not found.
    echo     Install Inno Setup 6 from https://jrsoftware.org/isinfo.php
    echo     Then re-run this script.
    echo.
    echo     Portable folder is ready to zip: dist\Vocis\
    exit /b 2
)

echo     Using: %ISCC%

echo.
echo [3/3] Compile installer ...
if not exist "dist\installer" mkdir "dist\installer"
"%ISCC%" "installer\vocis.iss"
if errorlevel 1 (
    echo [!] Inno Setup compile failed
    exit /b 1
)

echo.
echo ============================================
echo  Done
echo  Installer: dist\installer\Vocis-Setup-1.0.0.exe
echo  Portable:  dist\Vocis\
echo ============================================
dir /b "dist\installer\*.exe" 2>nul
exit /b 0
