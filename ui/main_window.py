"""Main application window and orchestration."""

from __future__ import annotations

import subprocess
import sys
from collections import deque
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QCloseEvent, QFont, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QStatusBar,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from core.clipboard import copy_text
from core.history import HistoryItem, HistoryManager
from core.hotkeys import HotkeyManager
from core.recorder import AudioRecorder, make_recording_filename
from core.transcriber import Transcriber
from core.workers import ModelLoadWorker, TranscribeWorker
from ui.icons import app_icon
from ui.settings_dialog import SettingsDialog
from ui.tray import TrayController
from utils.config import Config


class MainWindow(QMainWindow):
    def __init__(self, config: Config) -> None:
        super().__init__()
        self.config = config
        self.history = HistoryManager()
        self.transcriber = Transcriber(
            model_size=str(config.get("model_size", "small")),
            device=str(config.get("device", "cpu")),
            compute_type=str(config.get("compute_type", "int8")),
        )
        self.recorder: AudioRecorder | None = None
        self._current_audio: Path | None = None
        self._current_item_id: str | None = None
        self._worker: TranscribeWorker | None = None
        self._model_worker: ModelLoadWorker | None = None
        # Transcription runs in background; recording is never blocked by it
        self._transcribe_queue: deque[Path] = deque()
        self._active_job: Path | None = None

        self.setWindowTitle("Vocis — диктофон")
        self.setWindowIcon(app_icon())
        self.resize(720, 520)

        self._build_ui()
        self._build_tray()
        self._build_hotkeys()
        self._reload_history_list()
        self._apply_geometry()
        self._set_status("Готов")

        # Preload model in background so first stop is faster
        QTimer.singleShot(400, self._preload_model)

    # ── UI ──────────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)

        self.status_label = QLabel("Готов")
        font = QFont()
        font.setPointSize(12)
        font.setBold(True)
        self.status_label.setFont(font)
        root.addWidget(self.status_label)

        self.hint_label = QLabel()
        self.hint_label.setStyleSheet("color: gray;")
        root.addWidget(self.hint_label)
        self._update_hotkey_hint()

        btn_row = QHBoxLayout()
        self.btn_record = QPushButton("●  Запись")
        self.btn_record.setMinimumHeight(40)
        self.btn_record.clicked.connect(self.toggle_recording)

        self.btn_copy = QPushButton("Копировать")
        self.btn_copy.clicked.connect(self.copy_current_text)

        self.btn_folder = QPushButton("Папка записей")
        self.btn_folder.clicked.connect(self.open_recordings_folder)

        self.btn_settings = QPushButton("Настройки")
        self.btn_settings.clicked.connect(self.open_settings)

        btn_row.addWidget(self.btn_record)
        btn_row.addWidget(self.btn_copy)
        btn_row.addWidget(self.btn_folder)
        btn_row.addWidget(self.btn_settings)
        root.addLayout(btn_row)

        self.transcript = QPlainTextEdit()
        self.transcript.setPlaceholderText("Здесь появится транскрипт…")
        root.addWidget(self.transcript, stretch=3)

        root.addWidget(QLabel("История"))
        self.history_list = QListWidget()
        self.history_list.currentItemChanged.connect(self._on_history_selected)
        root.addWidget(self.history_list, stretch=2)

        hist_btns = QHBoxLayout()
        self.btn_delete = QPushButton("Удалить из истории")
        self.btn_delete.clicked.connect(self.delete_selected_history)
        hist_btns.addStretch()
        hist_btns.addWidget(self.btn_delete)
        root.addLayout(hist_btns)

        self.setStatusBar(QStatusBar())

        # Esc hides to tray
        QShortcut(QKeySequence(Qt.Key.Key_Escape), self, activated=self.hide)

    def _build_tray(self) -> None:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            QMessageBox.warning(
                self,
                "Трей",
                "Системный трей недоступен. Окно нельзя будет свернуть в трей.",
            )
            self.tray = None
            return

        self.tray = TrayController(self)
        self.tray.act_show.triggered.connect(self.show_from_tray)
        self.tray.act_toggle.triggered.connect(self.toggle_recording)
        self.tray.act_settings.triggered.connect(self.open_settings)
        self.tray.act_quit.triggered.connect(self.quit_app)
        self.tray.show()

    def _build_hotkeys(self) -> None:
        self.hotkeys = HotkeyManager(self)
        self.hotkeys.triggered.connect(self.toggle_recording)
        self.hotkeys.error.connect(self._on_hotkey_error)
        self._register_hotkey()

    def _register_hotkey(self) -> None:
        hotkey = str(self.config.get("hotkey", "ctrl+shift+space"))
        ok = self.hotkeys.set_hotkey(hotkey)
        if ok:
            self._update_hotkey_hint()
        else:
            self._set_status("Ошибка хоткея — см. уведомление")

    def _on_hotkey_error(self, message: str) -> None:
        self.statusBar().showMessage(message, 8000)
        if self.tray:
            self.tray.notify("Хоткей", message)

    def _update_hotkey_hint(self) -> None:
        hotkey = str(self.config.get("hotkey", "ctrl+shift+space"))
        self.hint_label.setText(
            f"Глобальный хоткей: {hotkey}  ·  стоп сохраняет аудио; "
            f"транскрипция идёт в фоне — можно сразу писать дальше"
        )

    def _apply_geometry(self) -> None:
        geo = self.config.get("window_geometry") or ""
        if geo:
            try:
                self.restoreGeometry(bytes.fromhex(str(geo)))
            except Exception:
                pass

    def _save_geometry(self) -> None:
        self.config.set("window_geometry", self.saveGeometry().toHex().data().decode("ascii"))
        self.config.save()

    # ── Status / model ──────────────────────────────────────────────

    def _is_recording(self) -> bool:
        return bool(self.recorder and self.recorder.is_recording)

    def _queue_depth(self) -> int:
        """Jobs waiting + the one currently running."""
        n = len(self._transcribe_queue)
        if self._active_job is not None:
            n += 1
        return n

    def _set_status(self, text: str, recording: bool | None = None) -> None:
        if recording is None:
            recording = self._is_recording()
        self.status_label.setText(text)
        if recording:
            self.status_label.setStyleSheet("color: #c62828;")
            self.btn_record.setText("■  Стоп")
        else:
            self.status_label.setStyleSheet("")
            self.btn_record.setText("●  Запись")
        self.btn_record.setEnabled(True)
        if self.tray:
            self.tray.set_recording(recording)
        self.statusBar().showMessage(text)

    def _refresh_status(self) -> None:
        """Compose status from recording + background transcription queue."""
        recording = self._is_recording()
        depth = self._queue_depth()

        if recording:
            msg = "Идёт запись…"
            if depth:
                msg += f"  ·  транскрипция в фоне: {depth}"
            self._set_status(msg, recording=True)
            return

        if depth:
            if depth == 1:
                self._set_status("Транскрипция…", recording=False)
            else:
                self._set_status(f"Транскрипция… (в очереди: {depth})", recording=False)
            return

        self._set_status("Готов", recording=False)

    def _preload_model(self) -> None:
        if self.transcriber.is_loaded or (
            self._model_worker is not None and self._model_worker.isRunning()
        ):
            return
        self._set_status("Загрузка модели Whisper…")
        self._model_worker = ModelLoadWorker(self.transcriber, self)
        self._model_worker.progress.connect(lambda m: self.statusBar().showMessage(m))
        self._model_worker.finished_ok.connect(self._on_model_ready)
        self._model_worker.failed.connect(self._on_model_load_failed)
        self._model_worker.start()

    def _on_model_ready(self) -> None:
        self._refresh_status()
        self._pump_transcribe_queue()

    def _on_model_load_failed(self, err: str) -> None:
        self._refresh_status()
        QMessageBox.warning(
            self,
            "Модель Whisper",
            f"Не удалось загрузить модель заранее:\n{err}\n\n"
            "Попробую снова при первой транскрипции.",
        )
        # Still try the queue — worker will load on demand
        self._pump_transcribe_queue()

    # ── Recording ───────────────────────────────────────────────────

    def toggle_recording(self) -> None:
        if self._is_recording():
            self._stop_recording()
        else:
            self._start_recording()

    def _make_recorder(self) -> AudioRecorder:
        mic = self.config.get("microphone_index")
        sr = int(self.config.get("sample_rate", 16000))
        return AudioRecorder(sample_rate=sr, channels=1, device=mic)

    def _start_recording(self) -> None:
        if self._is_recording():
            return
        try:
            out_dir = self.config.recordings_dir()
            path = out_dir / make_recording_filename()
            self.recorder = self._make_recorder()
            self.recorder.start(path)
            self._current_audio = path
            self._refresh_status()
            if self.tray:
                self.tray.notify("Vocis", "Запись начата")
        except Exception as exc:  # noqa: BLE001
            self.recorder = None
            self._current_audio = None
            QMessageBox.critical(self, "Запись", f"Не удалось начать запись:\n{exc}")
            self._refresh_status()

    def _stop_recording(self) -> None:
        if not self.recorder:
            return
        try:
            path = self.recorder.stop()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Запись", f"Ошибка остановки:\n{exc}")
            self.recorder = None
            self._refresh_status()
            return
        finally:
            self.recorder = None

        if path is None or not path.exists() or path.stat().st_size < 100:
            QMessageBox.information(self, "Запись", "Запись слишком короткая или пустая.")
            self._refresh_status()
            return

        self._current_audio = path
        # Free the record button immediately; transcribe in the background
        self._enqueue_transcription(path)
        self._refresh_status()
        if self.tray:
            self.tray.notify("Vocis", "Аудио сохранено — можно писать дальше")

    # ── Transcription queue (background) ────────────────────────────

    def _enqueue_transcription(self, path: Path) -> None:
        self._transcribe_queue.append(Path(path))
        self._pump_transcribe_queue()

    def _pump_transcribe_queue(self) -> None:
        """Start next job if idle. Only one Whisper job at a time (shared model)."""
        if self._worker is not None and self._worker.isRunning():
            return
        if self._model_worker is not None and self._model_worker.isRunning():
            # Avoid racing model load; resume when model is ready
            return
        if not self._transcribe_queue:
            return

        path = self._transcribe_queue.popleft()
        self._active_job = path

        self.transcriber.configure(
            model_size=str(self.config.get("model_size", "small")),
            device=str(self.config.get("device", "cpu")),
            compute_type=str(self.config.get("compute_type", "int8")),
        )

        language = str(self.config.get("language", "ru"))
        self._worker = TranscribeWorker(self.transcriber, path, language, self)
        self._worker.progress.connect(self._on_transcribe_progress)
        self._worker.finished_ok.connect(self._on_transcribe_ok)
        self._worker.failed.connect(self._on_transcribe_failed)
        self._worker.start()
        self._refresh_status()

    def _on_transcribe_progress(self, message: str) -> None:
        # Don't overwrite "recording" headline; keep details in the status bar
        if self._is_recording():
            self.statusBar().showMessage(message)
        else:
            depth = self._queue_depth()
            suffix = f"  ·  ещё в очереди: {depth - 1}" if depth > 1 else ""
            self._set_status(f"{message}{suffix}", recording=False)

    def _on_transcribe_ok(self, audio: object, result: object) -> None:
        path = Path(str(audio))
        text = (getattr(result, "text", None) or "").strip()
        language = getattr(result, "language", None) or str(self.config.get("language", ""))
        duration = getattr(result, "duration", None)

        text_path = None
        md_path = None
        stem = path.with_suffix("")
        if self.config.get("save_txt", True):
            text_path = Path(str(stem) + ".txt")
            text_path.write_text(text, encoding="utf-8")
        if self.config.get("save_md", True):
            md_path = Path(str(stem) + ".md")
            md_path.write_text(text + "\n", encoding="utf-8")

        item = HistoryItem.new(
            audio_path=path,
            text=text,
            text_path=text_path,
            md_path=md_path,
            language=str(language or ""),
            duration_sec=duration,
            model=str(self.config.get("model_size", "")),
        )
        self.history.add(item)

        # Show latest finished transcript unless the user is mid-edit of another item
        # Always surface the new result — expected for a dictaphone workflow
        self.transcript.setPlainText(text)
        self._current_item_id = item.id
        self._current_audio = path
        self._reload_history_list(select_id=item.id)

        if self.config.get("copy_to_clipboard", True) and text:
            copy_text(text)
            if self.tray:
                preview = text if len(text) < 80 else text[:77] + "…"
                self.tray.notify("Транскрипт готов", preview)

        self._active_job = None
        self._worker = None
        self._pump_transcribe_queue()

        if self._is_recording():
            self._refresh_status()
            note = "Транскрипт готов (в буфере)" if text else "Транскрипт готов (пусто)"
            self.statusBar().showMessage(note, 5000)
        elif self._queue_depth() == 0:
            if text and self.config.get("copy_to_clipboard", True):
                self._set_status("Готово — текст в буфере обмена", recording=False)
            else:
                self._set_status("Готово" if text else "Готово (пусто)", recording=False)
        else:
            self._refresh_status()

    def _on_transcribe_failed(self, audio: object, err: str) -> None:
        path = Path(str(audio))
        self._active_job = None
        self._worker = None
        self._pump_transcribe_queue()
        self._refresh_status()
        QMessageBox.critical(
            self,
            "Транскрипция",
            f"Не удалось распознать речь:\n{path.name}\n\n{err}",
        )

    # ── History / clipboard ─────────────────────────────────────────

    def _reload_history_list(self, select_id: str | None = None) -> None:
        self.history_list.clear()
        for item in self.history.all():
            preview = (item.text or "(без текста)").replace("\n", " ")
            if len(preview) > 60:
                preview = preview[:57] + "…"
            label = f"{item.created_at}  ·  {preview}"
            lw = QListWidgetItem(label)
            lw.setData(Qt.ItemDataRole.UserRole, item.id)
            self.history_list.addItem(lw)
            if select_id and item.id == select_id:
                self.history_list.setCurrentItem(lw)

    def _on_history_selected(self, current: QListWidgetItem | None, _prev) -> None:
        if current is None:
            return
        item_id = current.data(Qt.ItemDataRole.UserRole)
        item = self.history.get(item_id)
        if item:
            self.transcript.setPlainText(item.text)
            self._current_item_id = item.id
            if item.audio_path:
                self._current_audio = Path(item.audio_path)

    def copy_current_text(self) -> None:
        text = self.transcript.toPlainText().strip()
        if not text:
            self.statusBar().showMessage("Нечего копировать", 3000)
            return
        copy_text(text)
        # Persist edits into history if selected
        if self._current_item_id:
            self.history.update_text(self._current_item_id, text)
            self._reload_history_list(select_id=self._current_item_id)
        self.statusBar().showMessage("Скопировано в буфер", 3000)

    def delete_selected_history(self) -> None:
        row = self.history_list.currentItem()
        if row is None:
            return
        item_id = row.data(Qt.ItemDataRole.UserRole)
        answer = QMessageBox.question(
            self,
            "Удалить",
            "Удалить запись из истории и файлы с диска?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.history.remove(item_id, delete_files=True)
        if self._current_item_id == item_id:
            self._current_item_id = None
            self.transcript.clear()
        self._reload_history_list()

    def open_recordings_folder(self) -> None:
        path = self.config.recordings_dir()
        path.mkdir(parents=True, exist_ok=True)
        if sys.platform == "win32":
            subprocess.Popen(["explorer", str(path)])
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])

    # ── Settings / window lifecycle ─────────────────────────────────

    def open_settings(self) -> None:
        dlg = SettingsDialog(self.config, self)
        if dlg.exec():
            self._register_hotkey()
            self.transcriber.configure(
                model_size=str(self.config.get("model_size", "small")),
                device=str(self.config.get("device", "cpu")),
                compute_type=str(self.config.get("compute_type", "int8")),
            )
            self._update_hotkey_hint()
            self.statusBar().showMessage("Настройки сохранены", 3000)

    def show_from_tray(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        # Close to tray if available
        if self.tray and self.tray.icon.isVisible():
            self._save_geometry()
            event.ignore()
            self.hide()
            if self.tray:
                self.tray.notify("Vocis", "Приложение продолжает работать в трее")
            return
        self.quit_app()
        event.accept()

    def quit_app(self) -> None:
        if self.recorder and self.recorder.is_recording:
            try:
                self.recorder.stop()
            except Exception:
                pass
        self._transcribe_queue.clear()
        for worker in (self._worker, self._model_worker):
            if worker is not None and worker.isRunning():
                worker.requestInterruption()
                worker.wait(2000)
        self._active_job = None
        self._save_geometry()
        try:
            self.hotkeys.shutdown()
        except Exception:
            pass
        if self.tray:
            self.tray.hide()
        app = QApplication.instance()
        if app is not None:
            app.quit()
