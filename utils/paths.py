"""Application paths (portable-friendly)."""

from __future__ import annotations

import os
import sys
from pathlib import Path


APP_NAME = "VocisCommentariis"
APP_DIR_NAME = "vocis-commentariis"


def project_root() -> Path:
    """Root of the source tree or the frozen executable directory."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def bundle_dir() -> Path:
    """
    Directory with bundled read-only assets.
    PyInstaller onefile extracts to sys._MEIPASS; onedir keeps files next to the exe.
    """
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)  # type: ignore[attr-defined]
    return project_root()


def resources_dir() -> Path:
    bundled = bundle_dir() / "resources"
    if bundled.is_dir():
        return bundled
    return project_root() / "resources"


def icons_dir() -> Path:
    return resources_dir() / "icons"


def app_data_dir() -> Path:
    """
    Writable data directory.
    Windows: %APPDATA%\\vocis-commentariis
    Portable override: VOCIS_DATA_DIR env or ./data next to exe if present.
    """
    env = os.environ.get("VOCIS_DATA_DIR")
    if env:
        path = Path(env)
        path.mkdir(parents=True, exist_ok=True)
        return path

    portable = project_root() / "data"
    if portable.exists():
        return portable

    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))

    path = base / APP_DIR_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def default_recordings_dir() -> Path:
    path = app_data_dir() / "recordings"
    path.mkdir(parents=True, exist_ok=True)
    return path


def history_file() -> Path:
    return app_data_dir() / "history.json"


def settings_file() -> Path:
    return app_data_dir() / "settings.json"


def dictionary_file() -> Path:
    return app_data_dir() / "dictionary.json"


def models_cache_dir() -> Path:
    path = app_data_dir() / "models"
    path.mkdir(parents=True, exist_ok=True)
    return path
