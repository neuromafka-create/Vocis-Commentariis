"""Clipboard helper."""

from __future__ import annotations

from PySide6.QtGui import QGuiApplication


def copy_text(text: str) -> bool:
    clipboard = QGuiApplication.clipboard()
    if clipboard is None:
        return False
    clipboard.setText(text or "")
    return True


def get_text() -> str:
    clipboard = QGuiApplication.clipboard()
    if clipboard is None:
        return ""
    return clipboard.text() or ""
