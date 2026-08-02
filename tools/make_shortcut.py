"""Create a desktop shortcut with the Vocis .ico."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main() -> int:
    # Need QGuiApplication for painting the icon
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])

    from ui.icons import ensure_app_ico
    from utils.paths import project_root

    ico = ensure_app_ico()
    root = project_root()
    target = root / "run.bat"
    if not target.exists():
        print(f"Not found: {target}")
        return 1

    desktop = Path.home() / "Desktop"
    if not desktop.is_dir():
        # Localized Windows desktop via shell folder
        try:
            import winreg

            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders",
            ) as key:
                desktop_val, _ = winreg.QueryValueEx(key, "Desktop")
            desktop = Path(str(desktop_val).replace("%USERPROFILE%", str(Path.home())))
        except Exception:
            desktop = Path.home() / "Desktop"

    desktop.mkdir(parents=True, exist_ok=True)
    lnk_path = desktop / "Vocis.lnk"

    # Use Win32 COM via powershell for reliability without pywin32
    ps = f"""
$WshShell = New-Object -ComObject WScript.Shell
$Shortcut = $WshShell.CreateShortcut('{lnk_path.as_posix()}')
$Shortcut.TargetPath = '{target.resolve()}'
$Shortcut.WorkingDirectory = '{root.resolve()}'
$Shortcut.IconLocation = '{ico.resolve()},0'
$Shortcut.Description = 'Vocis — offline dictaphone'
$Shortcut.WindowStyle = 7
$Shortcut.Save()
"""
    import subprocess

    result = subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-Command",
            ps,
        ],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        print(result.stderr or result.stdout or "PowerShell failed")
        return result.returncode

    print(f"Created: {lnk_path}")
    print(f"Icon:    {ico}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
