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
from core.dictionary import PronunciationDictionary, prepare_transcript
from core.takes import Take
from core.paste import (
    choose_paste_target,
    current_foreground_hwnd,
    is_our_window,
    paste_into,
)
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
        # Hotkey stop remembers the foreground HWND so the finished text
        # is pasted there, even if transcription takes a while.
        self._paste_hwnd_by_path: dict[str, int] = {}
        # Last top-level window that was not Vocis. Recording freezes a copy
        # so the transcript returns to the editor even if Vocis is in front
        # when recognition finishes.
        self._external_hwnd = 0
        self._recording_target = 0
        self.dictionary = PronunciationDictionary()
        self._active_take: Take | None = None
        self._chunk_takes: dict[str, Take] = {}
        self._chunk_timer = QTimer(self)
        self._chunk_timer.setInterval(200)
        self._chunk_timer.timeout.connect(self._poll_pause_chunks)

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
        self._fg_timer = QTimer(self)
        self._fg_timer.timeout.connect(self._track_foreground)
        self._fg_timer.start(200)
        self._track_foreground()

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
        self.hotkeys.triggered.connect(self._on_hotkey_triggered)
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

    def _on_hotkey_triggered(self, hwnd: object) -> None:
        try:
            target = int(hwnd or 0)
        except (TypeError, ValueError):
            target = 0
        self._toggle_recording(paste_hwnd=target)

    def _update_hotkey_hint(self) -> None:
        hotkey = str(self.config.get("hotkey", "ctrl+shift+space"))
        extra = ""
        if self.config.get("paste_to_active_window", True):
            extra += " Готовый текст вставляется в окно, где начали запись."
        if self.config.get("pause_chunks", True):
            extra += " Пауза в речи уходит в распознавание сразу."
        self.hint_label.setText(
            f"Глобальный хоткей: {hotkey}  ·  стоп сохраняет аудио; "
            f"транскрипция идёт в фоне — можно сразу писать дальше.{extra}"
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

    def _track_foreground(self) -> None:
        if self._is_recording():
            return
        hwnd = current_foreground_hwnd()
        if hwnd and not is_our_window(hwnd):
            self._external_hwnd = hwnd

    def toggle_recording(self) -> None:
        """Button and tray. The paste target is the last non-Vocis window."""
        self._toggle_recording(paste_hwnd=0)

    def _toggle_recording(self, paste_hwnd: int) -> None:
        if self._is_recording():
            self._stop_recording(paste_hwnd=paste_hwnd)
        else:
            self._start_recording(paste_hwnd=paste_hwnd)

    def _make_recorder(self) -> AudioRecorder:
        mic = self.config.get("microphone_index")
        sr = int(self.config.get("sample_rate", 16000))
        pause = 0.0
        if self.config.get("pause_chunks", True):
            try:
                pause = float(self.config.get("pause_seconds", 1.5))
            except (TypeError, ValueError):
                pause = 1.5
            pause = min(4.0, max(0.6, pause))
        return AudioRecorder(sample_rate=sr, channels=1, device=mic, pause_seconds=pause)

    def _start_recording(self, paste_hwnd: int = 0) -> None:
        if self._is_recording():
            return
        self._track_foreground()
        self._recording_target = choose_paste_target(paste_hwnd, self._external_hwnd)
        try:
            out_dir = self.config.recordings_dir()
            path = out_dir / make_recording_filename()
            self.recorder = self._make_recorder()
            self.recorder.start(path)
            self._current_audio = path
            if self.recorder.pause_seconds > 0:
                self._active_take = Take(path, paste_hwnd=self._recording_target)
                self._chunk_timer.start()
            self._refresh_status()
            if self.tray:
                self.tray.notify("Vocis", "Запись начата")
        except Exception as exc:  # noqa: BLE001
            self.recorder = None
            self._current_audio = None
            QMessageBox.critical(self, "Запись", f"Не удалось начать запись:\n{exc}")
            self._refresh_status()

    def _stop_recording(self, paste_hwnd: int = 0) -> None:
        self._chunk_timer.stop()
        recorder = self.recorder
        if not recorder:
            return
        try:
            path = recorder.stop()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Запись", f"Ошибка остановки:\n{exc}")
            self.recorder = None
            self._active_take = None
            self._refresh_status()
            return
        late = recorder.poll_chunks()
        self.recorder = None

        if path is None or not path.exists() or path.stat().st_size < 100:
            self._active_take = None
            self._recording_target = 0
            QMessageBox.information(self, "Запись", "Запись слишком короткая или пустая.")
            self._refresh_status()
            return

        self._current_audio = path
        # Target was frozen at start: the editor in front when dictation
        # began. The stop key may arrive while Vocis itself is in front.
        target = self._recording_target
        if (not target or is_our_window(target)) and paste_hwnd:
            target = choose_paste_target(paste_hwnd, 0)
        self._recording_target = 0
        if not self.config.get("paste_to_active_window", True):
            target = 0

        take = self._active_take
        self._active_take = None
        if take is not None:
            for chunk in late:
                self._note_chunk(take, chunk)
            take.paste_hwnd = target
            take.closed = True
            if not take.chunks:
                try:
                    path.unlink(missing_ok=True)
                except OSError:
                    pass
                QMessageBox.information(self, "Запись", "В записи не слышно речи.")
                self._refresh_status()
                return
            if take.ready():
                self._finalize_take(take)
            else:
                self._refresh_status()
            if self.tray:
                self.tray.notify("Vocis", "Аудио сохранено — можно писать дальше")
            return

        self._enqueue_transcription(path, paste_hwnd=target)
        self._refresh_status()
        if self.tray:
            self.tray.notify("Vocis", "Аудио сохранено — можно писать дальше")

    # ── Transcription queue (background) ────────────────────────────

    def _enqueue_transcription(self, path: Path, paste_hwnd: int = 0) -> None:
        path = Path(path)
        if paste_hwnd:
            self._paste_hwnd_by_path[str(path)] = int(paste_hwnd)
        self._transcribe_queue.append(path)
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
        take = self._chunk_takes.get(str(path))
        if take is not None:
            self._finish_chunk(take, path, result)
            return

        paste_hwnd = self._paste_hwnd_by_path.pop(str(path), 0)
        text = self._postprocess(getattr(result, "text", None) or "")
        language = getattr(result, "language", None) or str(self.config.get("language", ""))
        duration = getattr(result, "duration", None)
        done = self._deliver_transcript(path, text, str(language or ""), duration, paste_hwnd)
        self._active_job = None
        self._worker = None
        self._pump_transcribe_queue()
        self._show_done(done)

    def _on_transcribe_failed(self, audio: object, err: str) -> None:
        path = Path(str(audio))
        take = self._chunk_takes.get(str(path))
        self._paste_hwnd_by_path.pop(str(path), None)
        self._active_job = None
        self._worker = None
        if take is not None:
            take.fail(path, err)
            if take.ready():
                self._finalize_take(take)
            self._pump_transcribe_queue()
            self._refresh_status()
            return
        self._pump_transcribe_queue()
        self._refresh_status()
        QMessageBox.critical(
            self,
            "Транскрипция",
            f"Не удалось распознать речь:\n{path.name}\n\n{err}",
        )

    def _poll_pause_chunks(self) -> None:
        recorder = self.recorder
        take = self._active_take
        if recorder is None or take is None:
            return
        for chunk in recorder.poll_chunks():
            self._note_chunk(take, chunk)

    def _note_chunk(self, take: Take, chunk: Path) -> None:
        take.add_chunk(chunk)
        self._chunk_takes[str(chunk)] = take
        self._enqueue_transcription(chunk, paste_hwnd=0)

    def _finish_chunk(self, take: Take, path: Path, result: object) -> None:
        take.complete(
            path,
            getattr(result, "text", None) or "",
            duration=getattr(result, "duration", None),
            language=str(getattr(result, "language", None) or ""),
        )
        self._active_job = None
        self._worker = None
        if take.ready():
            self._finalize_take(take)
        elif self._active_take is take:
            partial = take.joined_text()
            if partial:
                self.transcript.setPlainText(partial)
            self._refresh_status()
            self.statusBar().showMessage("Кусок распознан — запись продолжается", 3000)
        self._pump_transcribe_queue()

    def _finalize_take(self, take: Take) -> None:
        raw = take.joined_text()
        if not raw and take.errors and len(take.errors) == len(take.chunks):
            self._drop_chunk_files(take)
            self._refresh_status()
            QMessageBox.critical(
                self,
                "Транскрипция",
                "Не удалось распознать речь:\n\n" + "\n".join(take.errors.values()),
            )
            return
        text = self._postprocess(raw)
        done = self._deliver_transcript(
            take.master,
            text,
            take.language or str(self.config.get("language", "")),
            take.duration,
            take.paste_hwnd,
        )
        errors = list(take.errors.values())
        self._drop_chunk_files(take)
        self._show_done(done)
        if errors:
            QMessageBox.warning(
                self,
                "Транскрипция",
                "Часть записи не распозналась:\n\n" + "\n".join(errors),
            )

    def _drop_chunk_files(self, take: Take) -> None:
        for chunk in take.chunks:
            self._chunk_takes.pop(str(chunk), None)
            try:
                chunk.unlink(missing_ok=True)
            except OSError:
                pass

    def _postprocess(self, text: str) -> str:
        return prepare_transcript(
            text,
            clean=bool(self.config.get("clean_speech", True)),
            entries=self.dictionary.entries if self.config.get("use_dictionary", True) else [],
        )

    def _deliver_transcript(
        self,
        path: Path,
        text: str,
        language: str,
        duration: float | None,
        paste_hwnd: int,
    ) -> str:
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
            language=language,
            duration_sec=duration,
            model=str(self.config.get("model_size", "")),
        )
        self.history.add(item)

        want_copy = bool(text and self.config.get("copy_to_clipboard", True))
        want_paste = bool(
            text and paste_hwnd and self.config.get("paste_to_active_window", True)
        )
        pasted = False
        if want_paste:
            # Paste before touching Vocis widgets. The hotkey hook is paused
            # so it cannot eat the injected Ctrl+V. paste_into owns the
            # clipboard write; a Qt write before it races and blocks the keys.
            self.hotkeys.pause()
            try:
                pasted = paste_into(int(paste_hwnd), text)
            finally:
                self.hotkeys.resume()
        if text and not pasted and (want_copy or want_paste):
            copy_text(text)

        self.transcript.setPlainText(text)
        self._current_item_id = item.id
        self._current_audio = path
        self._reload_history_list(select_id=item.id)

        if text and (want_copy or want_paste) and self.tray:
            preview = text if len(text) < 80 else text[:77] + "…"
            title = "Текст вставлен" if pasted else "Транскрипт готов"
            self.tray.notify(title, preview)

        if pasted:
            return "Готово — текст вставлен в активное окно"
        if want_paste and want_copy:
            return "Готово — текст в буфере, вставить не удалось"
        if want_paste:
            return "Готово — вставить не удалось"
        if want_copy:
            return "Готово — текст в буфере обмена"
        return "Готово" if text else "Готово (пусто)"

    def _show_done(self, done: str) -> None:
        if self._is_recording():
            self._refresh_status()
            self.statusBar().showMessage(done, 5000)
        elif self._queue_depth() == 0:
            self._set_status(done, recording=False)
        else:
            self._refresh_status()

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
            self.dictionary.load()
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
