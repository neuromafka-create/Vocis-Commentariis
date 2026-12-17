"""Global hotkey manager (keyboard lib) → Qt signals."""

from __future__ import annotations

from PySide6.QtCore import QObject, Signal

# keyboard uses low-level hooks; import lazily to avoid import-time issues in tests
_keyboard = None


def _kb():
    global _keyboard
    if _keyboard is None:
        import keyboard as kb

        _keyboard = kb
    return _keyboard


class HotkeyManager(QObject):
    """
    Registers a global hotkey. Emits `triggered` on the Qt thread via Signal.
    The keyboard hook runs in its own thread; Signal is thread-safe in Qt.
    """

    # HWND of the foreground window at the moment the hook fired (0 off Windows).
    triggered = Signal(object)
    error = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._hotkey: str | None = None
        self._handle = None
        self._paused_hotkey: str | None = None

    @property
    def current(self) -> str | None:
        return self._hotkey

    def set_hotkey(self, hotkey: str) -> bool:
        """Register or re-register hotkey. Returns True on success."""
        hotkey = (hotkey or "").strip().lower()
        if not hotkey:
            self.error.emit("Пустой хоткей")
            return False

        self.clear()
        try:
            # suppress=True so the key combo doesn't leak into focused apps
            self._handle = _kb().add_hotkey(hotkey, self._on_hotkey, suppress=False)
            self._hotkey = hotkey
            return True
        except Exception as exc:  # noqa: BLE001
            self._hotkey = None
            self._handle = None
            self.error.emit(f"Не удалось зарегистрировать хоткей «{hotkey}»: {exc}")
            return False

    def clear(self) -> None:
        if self._hotkey:
            try:
                _kb().remove_hotkey(self._hotkey)
            except Exception:
                try:
                    _kb().unhook_all_hotkeys()
                except Exception:
                    pass
        self._hotkey = None
        self._handle = None

    def _on_hotkey(self) -> None:
        # Capture before the event is queued onto the Qt thread. By the time
        # the slot runs, focus may already have moved.
        from core.paste import current_foreground_hwnd

        self.triggered.emit(current_foreground_hwnd())

    def pause(self) -> None:
        """Drop the low-level hook so an injected Ctrl+V is not swallowed."""
        self._paused_hotkey = self._hotkey
        self.clear()

    def resume(self) -> None:
        hotkey = self._paused_hotkey
        self._paused_hotkey = None
        if hotkey:
            self.set_hotkey(hotkey)

    def shutdown(self) -> None:
        self.clear()
        try:
            _kb().unhook_all()
        except Exception:
            pass
