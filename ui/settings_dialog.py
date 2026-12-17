"""Settings dialog."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core.dictionary import DictionaryEntry, PronunciationDictionary
from core.recorder import list_input_devices
from utils.config import Config


class SettingsDialog(QDialog):
    def __init__(self, config: Config, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.config = config
        self.setWindowTitle("Настройки — Vocis")
        self.setMinimumWidth(520)
        self._dict_entries: list[DictionaryEntry] = []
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
        self.paste_check = QCheckBox("Вставлять текст в окно, где начали запись")
        self.paste_check.setToolTip(
            "Запоминается редактор (или другое окно), который был на переднем "
            "плане перед началом записи. Готовый текст вставляется туда. "
            "Окно самого Vocis не используется."
        )
        self.clean_check = QCheckBox("Чистить речь и выполнять голосовые команды")
        self.clean_check.setToolTip(
            "Убирает «э», «эм», «uh» и повтор фальстарта. "
            "«Отмени последнее», «удали последнее», «сотри последнее», "
            "«забудь это» или «scratch that» стирает предыдущую фразу. "
            "«Новая строка» в конце, «новый абзац» и «новый пункт» задают разметку."
        )
        self.pause_check = QCheckBox("Распознавать уже сказанное на паузах")
        self.pause_check.setToolTip(
            "Пауза в речи отправляет готовый кусок в распознавание, пока запись "
            "ещё идёт. Вставка и история — один раз, когда фраза собрана целиком. "
            "«Отмени последнее» после паузы всё равно видит предыдущую фразу."
        )
        pause_row = QHBoxLayout()
        self.pause_spin = QDoubleSpinBox()
        self.pause_spin.setRange(0.6, 4.0)
        self.pause_spin.setSingleStep(0.1)
        self.pause_spin.setDecimals(1)
        self.pause_spin.setSuffix(" с")
        pause_row.addWidget(QLabel("Пауза"))
        pause_row.addWidget(self.pause_spin)
        pause_row.addStretch()
        self.pause_check.toggled.connect(self.pause_spin.setEnabled)
        self.save_txt_check = QCheckBox("Сохранять .txt")
        self.save_md_check = QCheckBox("Сохранять .md")
        self.minimized_check = QCheckBox("Запускать свёрнутым в трей")

        layout.addLayout(form)
        layout.addWidget(self.copy_check)
        layout.addWidget(self.paste_check)
        layout.addWidget(self.clean_check)
        layout.addWidget(self.pause_check)
        layout.addLayout(pause_row)
        layout.addWidget(self.save_txt_check)
        layout.addWidget(self.save_md_check)
        layout.addWidget(self.minimized_check)

        self.dict_check = QCheckBox("Подставлять написание из словаря")
        self.dict_check.setToolTip(
            "Пара «как слышится → как писать» для имён и терминов. "
            "Меняется целое слово или фраза, середина другого слова не трогается."
        )
        self.dict_spoken = QLineEdit()
        self.dict_spoken.setPlaceholderText("как слышится, например вай вай")
        self.dict_written = QLineEdit()
        self.dict_written.setPlaceholderText("как писать, например WaiWai")
        dict_row = QHBoxLayout()
        dict_row.addWidget(self.dict_spoken)
        dict_row.addWidget(self.dict_written)
        add_entry = QPushButton("Добавить")
        add_entry.clicked.connect(self._add_dictionary_entry)
        dict_row.addWidget(add_entry)
        self.dict_list = QListWidget()
        self.dict_list.setMaximumHeight(110)
        remove_entry = QPushButton("Удалить выбранное")
        remove_entry.clicked.connect(self._remove_dictionary_entry)

        layout.addWidget(self.dict_check)
        layout.addLayout(dict_row)
        layout.addWidget(self.dict_list)
        layout.addWidget(remove_entry)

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
        self.paste_check.setChecked(bool(c.get("paste_to_active_window", True)))
        self.clean_check.setChecked(bool(c.get("clean_speech", True)))
        self.pause_check.setChecked(bool(c.get("pause_chunks", True)))
        try:
            pause_seconds = float(c.get("pause_seconds", 1.5))
        except (TypeError, ValueError):
            pause_seconds = 1.5
        self.pause_spin.setValue(min(4.0, max(0.6, pause_seconds)))
        self.pause_spin.setEnabled(self.pause_check.isChecked())
        self.dict_check.setChecked(bool(c.get("use_dictionary", True)))
        self._dict_entries = list(PronunciationDictionary().entries)
        self._refresh_dictionary_list()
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
                "paste_to_active_window": self.paste_check.isChecked(),
                "clean_speech": self.clean_check.isChecked(),
                "pause_chunks": self.pause_check.isChecked(),
                "pause_seconds": float(self.pause_spin.value()),
                "use_dictionary": self.dict_check.isChecked(),
                "save_txt": self.save_txt_check.isChecked(),
                "save_md": self.save_md_check.isChecked(),
                "start_minimized": self.minimized_check.isChecked(),
            }
        )
        self.config.save()
        book = PronunciationDictionary()
        book.replace(self._dict_entries)
        book.save()
        self.accept()

    def _refresh_dictionary_list(self) -> None:
        self.dict_list.clear()
        for entry in self._dict_entries:
            self.dict_list.addItem(f"{entry.spoken}  →  {entry.written}")

    def _add_dictionary_entry(self) -> None:
        spoken = self.dict_spoken.text().strip()
        written = self.dict_written.text().strip()
        if not spoken or not written:
            QMessageBox.warning(self, "Словарь", "Нужны обе части: как слышится и как писать.")
            return
        self._dict_entries = [
            entry for entry in self._dict_entries if entry.spoken.casefold() != spoken.casefold()
        ]
        self._dict_entries.append(DictionaryEntry(spoken, written))
        self.dict_spoken.clear()
        self.dict_written.clear()
        self._refresh_dictionary_list()

    def _remove_dictionary_entry(self) -> None:
        row = self.dict_list.currentRow()
        if row < 0 or row >= len(self._dict_entries):
            return
        del self._dict_entries[row]
        self._refresh_dictionary_list()
