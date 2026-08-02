"""Background workers for Qt (transcription etc.)."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QThread, Signal

from core.transcriber import TranscriptResult, Transcriber


class TranscribeWorker(QThread):
    """One audio file → transcript. Emits the path so the UI can match the job."""

    progress = Signal(str)
    finished_ok = Signal(object, object)  # Path, TranscriptResult
    failed = Signal(object, str)  # Path, error

    def __init__(
        self,
        transcriber: Transcriber,
        audio_path: Path,
        language: str,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.transcriber = transcriber
        self.audio_path = Path(audio_path)
        self.language = language

    def run(self) -> None:
        try:
            result: TranscriptResult = self.transcriber.transcribe(
                self.audio_path,
                language=self.language,
                on_progress=lambda msg: self.progress.emit(msg),
            )
            self.finished_ok.emit(self.audio_path, result)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(self.audio_path, str(exc))


class ModelLoadWorker(QThread):
    progress = Signal(str)
    finished_ok = Signal()
    failed = Signal(str)

    def __init__(self, transcriber: Transcriber, parent=None) -> None:
        super().__init__(parent)
        self.transcriber = transcriber

    def run(self) -> None:
        try:
            self.transcriber.load(on_progress=lambda msg: self.progress.emit(msg))
            self.finished_ok.emit()
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))
