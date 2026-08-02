"""Offline speech-to-text via faster-whisper."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from utils.paths import models_cache_dir


@dataclass
class TranscriptResult:
    text: str
    language: str | None
    duration: float | None
    segments: list[str]


class Transcriber:
    """Lazy-loaded Whisper model wrapper."""

    def __init__(
        self,
        model_size: str = "small",
        device: str = "cpu",
        compute_type: str = "int8",
        download_root: Path | None = None,
    ) -> None:
        self.model_size = model_size
        self.device = device
        self.compute_type = compute_type
        self.download_root = Path(download_root) if download_root else models_cache_dir()
        self._model = None
        self._loaded_key: tuple[str, str, str] | None = None

    @property
    def is_loaded(self) -> bool:
        return self._model is not None

    def unload(self) -> None:
        self._model = None
        self._loaded_key = None

    def load(
        self,
        on_progress: Callable[[str], None] | None = None,
    ) -> None:
        key = (self.model_size, self.device, self.compute_type)
        if self._model is not None and self._loaded_key == key:
            return

        if on_progress:
            on_progress(f"Загрузка модели {self.model_size}…")

        from faster_whisper import WhisperModel

        self.download_root.mkdir(parents=True, exist_ok=True)
        self._model = WhisperModel(
            self.model_size,
            device=self.device,
            compute_type=self.compute_type,
            download_root=str(self.download_root),
        )
        self._loaded_key = key
        if on_progress:
            on_progress("Модель готова")

    def configure(
        self,
        model_size: str | None = None,
        device: str | None = None,
        compute_type: str | None = None,
    ) -> None:
        changed = False
        if model_size is not None and model_size != self.model_size:
            self.model_size = model_size
            changed = True
        if device is not None and device != self.device:
            self.device = device
            changed = True
        if compute_type is not None and compute_type != self.compute_type:
            self.compute_type = compute_type
            changed = True
        if changed:
            self.unload()

    def transcribe(
        self,
        audio_path: Path | str,
        language: str = "ru",
        on_progress: Callable[[str], None] | None = None,
    ) -> TranscriptResult:
        self.load(on_progress=on_progress)
        assert self._model is not None

        if on_progress:
            on_progress("Транскрипция…")

        lang = None if language == "auto" else language
        segments_iter, info = self._model.transcribe(
            str(audio_path),
            language=lang,
            beam_size=5,
            vad_filter=True,
            condition_on_previous_text=True,
        )

        texts: list[str] = []
        for segment in segments_iter:
            piece = (segment.text or "").strip()
            if piece:
                texts.append(piece)

        full = " ".join(texts).strip()
        # Normalize whitespace / punctuation spacing a bit
        full = " ".join(full.split())

        return TranscriptResult(
            text=full,
            language=getattr(info, "language", lang),
            duration=getattr(info, "duration", None),
            segments=texts,
        )
