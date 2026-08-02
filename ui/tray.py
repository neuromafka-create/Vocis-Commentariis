"""System tray icon and menu."""

from __future__ import annotations

from PySide6.QtGui import QAction
from PySide6.QtWidgets import QMenu, QSystemTrayIcon, QWidget

from ui.icons import make_status_icon


class TrayController:
    def __init__(self, parent: QWidget) -> None:
        self.parent = parent
        self.icon = QSystemTrayIcon(make_status_icon(False), parent)
        self.icon.setToolTip("Vocis — диктофон")

        self.menu = QMenu(parent)

        self.act_show = QAction("Показать окно", parent)
        self.act_toggle = QAction("Запись", parent)
        self.act_settings = QAction("Настройки…", parent)
        self.act_quit = QAction("Выход", parent)

        self.menu.addAction(self.act_show)
        self.menu.addAction(self.act_toggle)
        self.menu.addSeparator()
        self.menu.addAction(self.act_settings)
        self.menu.addSeparator()
        self.menu.addAction(self.act_quit)

        self.icon.setContextMenu(self.menu)
        self.icon.activated.connect(self._on_activated)

    def show(self) -> None:
        self.icon.show()

    def hide(self) -> None:
        self.icon.hide()

    def set_recording(self, recording: bool) -> None:
        self.icon.setIcon(make_status_icon(recording))
        if recording:
            self.icon.setToolTip("Vocis — идёт запись…")
            self.act_toggle.setText("Стоп")
        else:
            self.icon.setToolTip("Vocis — диктофон")
            self.act_toggle.setText("Запись")

    def notify(self, title: str, message: str, msec: int = 3000) -> None:
        if self.icon.supportsMessages():
            self.icon.showMessage(title, message, QSystemTrayIcon.MessageIcon.Information, msec)

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.act_show.trigger()
        elif reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.act_show.trigger()
