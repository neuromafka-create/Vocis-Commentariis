"""Split a live microphone stream on silence.

A finished phrase is returned as soon as speech has been followed by a
pause. The caller can transcribe that phrase while the next one is still
being recorded. Leading silence is dropped. A short gap inside a phrase
does not cut it.
"""

from __future__ import annotations

import numpy as np


class PauseSplitter:
    def __init__(
        self,
        sample_rate: int,
        pause_seconds: float = 1.5,
        min_speech_seconds: float = 0.2,
        threshold: float = 0.015,
        tail_seconds: float = 0.2,
    ) -> None:
        if sample_rate <= 0:
            raise ValueError("sample_rate must be positive")
        self.sample_rate = int(sample_rate)
        self.pause_samples = max(1, int(pause_seconds * self.sample_rate))
        self.min_speech_samples = max(1, int(min_speech_seconds * self.sample_rate))
        self.tail_samples = max(0, int(tail_seconds * self.sample_rate))
        self.threshold = float(threshold)
        self._hop = max(1, self.sample_rate // 50)
        self._buf: list[np.ndarray] = []
        self._speech_samples = 0
        self._silence_samples = 0
        self._heard = False

    def feed(self, samples: np.ndarray) -> list[np.ndarray]:
        """Return phrases that ended on a pause inside this block."""
        mono = np.asarray(samples, dtype=np.float32).reshape(-1)
        emitted: list[np.ndarray] = []
        for offset in range(0, mono.size, self._hop):
            frame = mono[offset : offset + self._hop]
            if frame.size == 0:
                continue
            loud = float(np.sqrt(np.mean(np.square(frame)))) >= self.threshold
            if not self._heard and not loud:
                continue
            self._buf.append(frame)
            if loud:
                self._heard = True
                self._speech_samples += int(frame.size)
                self._silence_samples = 0
                continue
            self._silence_samples += int(frame.size)
            if (
                self._speech_samples >= self.min_speech_samples
                and self._silence_samples >= self.pause_samples
            ):
                phrase = self._emit()
                if phrase is not None:
                    emitted.append(phrase)
        return emitted

    def flush(self) -> np.ndarray | None:
        """Return the unfinished phrase when recording stops."""
        # A short tail still counts when the user stops. A pause mid-take
        # keeps the higher minimum so a click does not become its own chunk.
        if self._speech_samples < int(0.08 * self.sample_rate) or not self._buf:
            self._reset()
            return None
        audio = np.concatenate(self._buf)
        self._reset()
        if audio.size == 0:
            return None
        return np.ascontiguousarray(audio)

    def _emit(self) -> np.ndarray | None:
        if not self._buf:
            self._reset()
            return None
        audio = np.concatenate(self._buf)
        drop = self._silence_samples - self.tail_samples
        if drop > 0:
            if drop >= audio.size:
                self._reset()
                return None
            audio = audio[:-drop]
        self._reset()
        if audio.size == 0:
            return None
        return np.ascontiguousarray(audio)

    def _reset(self) -> None:
        self._buf = []
        self._speech_samples = 0
        self._silence_samples = 0
        self._heard = False
