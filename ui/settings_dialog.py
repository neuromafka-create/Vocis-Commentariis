"""Settings dialog."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core.recorder import list_input_devices
from utils.config import Config


class SettingsDialog(QDialog):
    def __init__(self, config: Config, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.config = config
        self.setWindowTitle("Настройки — Vocis")
        self.setMinimumWidth(480)
        self._build_ui()
        self._load_from_config()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)

        self.hotkey_edit = QLineEdit()
        self.hotkey_edit.setPlaceholderText("ctrl+shift+space")
        form.addRow("Горячая клавиша:", self.hotkey_edit)

        self.mic_combo = QComboBox()
        self.mic_combo.setMinimumWidth(320)
        self._populate_mics()
        form.addRow("Микрофон:", self.mic_combo)

        self.lang_combo = QComboBox()
        self.lang_combo.addItem("Русский", "ru")
        self.lang_combo.addItem("English", "en")
        self.lang_combo.addItem("Авто", "auto")
        form.addRow("Язык:", self.lang_combo)

        self.model_combo = QComboBox()
        for size in ("tiny", "base", "small", "medium", "large-v3"):
            self.model_combo.addItem(size, size)
        form.addRow("Модель Whisper:", self.model_combo)

        self.device_combo = QComboBox()
        self.device_combo.addItem("CPU", "cpu")
        self.device_combo.addItem("CUDA (GPU)", "cuda")
        form.addRow("Устройство:", self.device_combo)

        self.compute_combo = QComboBox()
        for ct in ("int8", "float16", "float32"):
            self.compute_combo.addItem(ct, ct)
        form.addRow("Compute type:", self.compute_combo)

        rec_row = QHBoxLayout()
        self.recordings_edit = QLineEdit()
        browse = QPushButton("…")
        browse.setFixedWidth(36)
        browse.clicked.connect(self._browse_recordings)
        rec_row.addWidget(self.recordings_edit)
        rec_row.addWidget(browse)
        form.addRow("Папка записей:", rec_row)

        self.copy_check = QCheckBox("Копировать результат в буфер обмена")
        self.save_txt_check = QCheckBox("Сохранять .txt")
        self.save_md_check = QCheckBox("Сохранять .md")
        self.minimized_check = QCheckBox("Запускать свёрнутым в трей")

        layout.addLayout(form)
        layout.addWidget(self.copy_check)
        layout.addWidget(self.save_txt_check)
        layout.addWidget(self.save_md_check)
        layout.addWidget(self.minimized_check)

        hint = QLabel(
            "После смены модели она загрузится при следующей транскрипции "
            "(или при старте, если уже была в кэше)."
        )
        hint.setWordWrap(True)
        hint.setStyleSheet("color: gray; font-size: 11px;")
        layout.addWidget(hint)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _populate_mics(self) -> None:
        self.mic_combo.clear()
        self.mic_combo.addItem("Системный по умолчанию", None)
        for dev in list_input_devices():
            self.mic_combo.addItem(dev.name, dev.index)

    def _load_from_config(self) -> None:
        c = self.config
        self.hotkey_edit.setText(str(c.get("hotkey", "ctrl+shift+space")))

        mic_index = c.get("microphone_index")
        idx = self.mic_combo.findData(mic_index)
        self.mic_combo.setCurrentIndex(idx if idx >= 0 else 0)

        lang_idx = self.lang_combo.findData(c.get("language", "ru"))
        self.lang_combo.setCurrentIndex(lang_idx if lang_idx >= 0 else 0)

        model_idx = self.model_combo.findData(c.get("model_size", "small"))
        self.model_combo.setCurrentIndex(model_idx if model_idx >= 0 else 0)

        dev_idx = self.device_combo.findData(c.get("device", "cpu"))
        self.device_combo.setCurrentIndex(dev_idx if dev_idx >= 0 else 0)

        ct_idx = self.compute_combo.findData(c.get("compute_type", "int8"))
        self.compute_combo.setCurrentIndex(ct_idx if ct_idx >= 0 else 0)

        self.recordings_edit.setText(str(c.get("recordings_dir") or ""))
        self.copy_check.setChecked(bool(c.get("copy_to_clipboard", True)))
        self.save_txt_check.setChecked(bool(c.get("save_txt", True)))
        self.save_md_check.setChecked(bool(c.get("save_md", True)))
        self.minimized_check.setChecked(bool(c.get("start_minimized", False)))

    def _browse_recordings(self) -> None:
        start = self.recordings_edit.text().strip() or str(self.config.recordings_dir())
        path = QFileDialog.getExistingDirectory(self, "Папка для записей", start)
        if path:
            self.recordings_edit.setText(path)

    def _on_accept(self) -> None:
        hotkey = self.hotkey_edit.text().strip().lower()
        if not hotkey:
            QMessageBox.warning(self, "Настройки", "Укажите горячую клавишу.")
            return

        self.config.update(
            {
                "hotkey": hotkey,
                "microphone_index": self.mic_combo.currentData(),
                "language": self.lang_combo.currentData(),
                "model_size": self.model_combo.currentData(),
                "device": self.device_combo.currentData(),
                "compute_type": self.compute_combo.currentData(),
                "recordings_dir": self.recordings_edit.text().strip(),
                "copy_to_clipboard": self.copy_check.isChecked(),
                "save_txt": self.save_txt_check.isChecked(),
                "save_md": self.save_md_check.isChecked(),
                "start_minimized": self.minimized_check.isChecked(),
            }
        )
        self.config.save()
        self.accept()
