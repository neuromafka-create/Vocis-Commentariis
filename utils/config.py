"""Application settings (JSON on disk)."""

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from typing import Any

from utils.paths import default_recordings_dir, settings_file


DEFAULTS: dict[str, Any] = {
    "hotkey": "ctrl+shift+space",
    "language": "ru",  # ru | en | auto
    "model_size": "small",  # tiny | base | small | medium | large-v3
    "device": "cpu",  # cpu | cuda
    "compute_type": "int8",  # int8 | float16 | float32
    "sample_rate": 16000,
    "microphone_index": None,  # None = system default
    "recordings_dir": "",  # empty = default under app data
    "copy_to_clipboard": True,
    "paste_to_active_window": True,
    "clean_speech": True,
    "pause_chunks": True,
    "pause_seconds": 1.5,
    "use_dictionary": True,
    "save_txt": True,
    "save_md": True,
    "window_geometry": "",
    "start_minimized": False,
}


class Config:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or settings_file()
        self._data: dict[str, Any] = deepcopy(DEFAULTS)
        self.load()

    def load(self) -> None:
        if not self.path.exists():
            self.save()
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                for key, value in DEFAULTS.items():
                    if key in raw:
                        self._data[key] = raw[key]
        except (OSError, json.JSONDecodeError):
            self._data = deepcopy(DEFAULTS)

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(self._data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def get(self, key: str, default: Any = None) -> Any:
        return self._data.get(key, default if default is not None else DEFAULTS.get(key))

    def set(self, key: str, value: Any) -> None:
        self._data[key] = value

    def update(self, values: dict[str, Any]) -> None:
        for key, value in values.items():
            if key in DEFAULTS:
                self._data[key] = value

    def as_dict(self) -> dict[str, Any]:
        return deepcopy(self._data)

    def recordings_dir(self) -> Path:
        custom = (self.get("recordings_dir") or "").strip()
        if custom:
            path = Path(custom)
            path.mkdir(parents=True, exist_ok=True)
            return path
        return default_recordings_dir()
