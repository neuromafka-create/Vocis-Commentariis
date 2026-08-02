#!/usr/bin/env python3
"""Vocis Commentariis — offline voice dictaphone + transcriber."""

from __future__ import annotations

import sys
from pathlib import Path

# Ensure project root is on sys.path when launched as script
ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _set_windows_app_id() -> None:
    """
    Without an explicit AppUserModelID, Windows taskbar groups us under python.exe
    and shows the Python icon instead of ours.
    """
    if sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "Vocis.Commentariis.1"
        )
    except Exception:
        pass


def _wants_minimized(argv: list[str]) -> bool:
    flags = {"--minimized", "--start-minimized", "/minimized"}
    return any(a.lower() in flags for a in argv[1:])


def main() -> int:
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication

    _set_windows_app_id()

    # High-DPI is default on Qt6; keep style native
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    app = QApplication(sys.argv)
    app.setApplicationName("Vocis Commentariis")
    app.setOrganizationName("Vocis")
    app.setApplicationDisplayName("Vocis")
    app.setQuitOnLastWindowClosed(False)  # tray keeps app alive

    # Prefer system style / fusion as fallback
    try:
        app.setStyle("Fusion")
    except Exception:
        pass

    from ui.icons import app_icon, ensure_app_ico
    from ui.main_window import MainWindow
    from utils.config import Config

    # Generate multi-size .ico for shortcuts / shell; set as process + window icon
    ensure_app_ico()
    icon = app_icon()
    app.setWindowIcon(icon)

    config = Config()
    window = MainWindow(config)
    window.setWindowIcon(icon)

    # Autostart / CLI: start in tray; also honour saved preference
    if _wants_minimized(sys.argv) or config.get("start_minimized"):
        # Window stays hidden; tray icon is created in MainWindow
        pass
    else:
        window.show()

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
