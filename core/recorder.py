"""Audio capture via sounddevice → WAV."""

from __future__ import annotations

import queue
import threading
import wave
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable

import numpy as np
import sounddevice as sd

from core.pause import PauseSplitter


@dataclass
class DeviceInfo:
    index: int
    name: str
    channels: int
    sample_rate: float


def list_input_devices() -> list[DeviceInfo]:
    devices: list[DeviceInfo] = []
    try:
        hostapis = sd.query_hostapis()
        default_input = sd.default.device[0]
    except Exception:
        hostapis = []
        default_input = None

    try:
        raw = sd.query_devices()
    except Exception:
        return devices

    for index, dev in enumerate(raw):
        if int(dev.get("max_input_channels", 0)) <= 0:
            continue
        name = str(dev.get("name", f"Device {index}"))
        # Prefer host API name prefix for clarity on Windows
        try:
            api_index = int(dev.get("hostapi", 0))
            api_name = hostapis[api_index]["name"] if hostapis else ""
            if api_name:
                name = f"{name} [{api_name}]"
        except Exception:
            pass
        if default_input is not None and index == default_input:
            name = f"{name} (default)"
        devices.append(
            DeviceInfo(
                index=index,
                name=name,
                channels=int(dev["max_input_channels"]),
                sample_rate=float(dev.get("default_samplerate", 16000)),
            )
        )
    return devices


class AudioRecorder:
    """Thread-safe microphone recorder that writes mono 16-bit PCM WAV."""

    def __init__(
        self,
        sample_rate: int = 16000,
        channels: int = 1,
        device: int | None = None,
        on_level: Callable[[float], None] | None = None,
        pause_seconds: float = 0,
    ) -> None:
        self.sample_rate = sample_rate
        self.channels = channels
        self.device = device
        self.on_level = on_level
        self.pause_seconds = pause_seconds

        self._q: queue.Queue[np.ndarray] = queue.Queue()
        self._ready: queue.Queue[Path] = queue.Queue()
        self._stream: sd.InputStream | None = None
        self._writer: threading.Thread | None = None
        self._stop = threading.Event()
        self._recording = False
        self._path: Path | None = None
        self._part = 0
        self._lock = threading.Lock()

    @property
    def is_recording(self) -> bool:
        return self._recording

    def start(self, output_path: Path) -> None:
        with self._lock:
            if self._recording:
                raise RuntimeError("Recording already in progress")

            output_path.parent.mkdir(parents=True, exist_ok=True)
            self._path = output_path
            self._stop.clear()
            self._q = queue.Queue()

            self._stream = sd.InputStream(
                samplerate=self.sample_rate,
                channels=self.channels,
                dtype="float32",
                device=self.device,
                callback=self._callback,
                blocksize=0,
            )
            self._stream.start()
            self._writer = threading.Thread(target=self._write_loop, daemon=True)
            self._writer.start()
            self._recording = True

    def stop(self) -> Path | None:
        with self._lock:
            if not self._recording:
                return None
            self._recording = False
            self._stop.set()

            if self._stream is not None:
                try:
                    self._stream.stop()
                    self._stream.close()
                except Exception:
                    pass
                self._stream = None

            writer = self._writer
            path = self._path

        if writer is not None:
            writer.join(timeout=5.0)
        return path

    def poll_chunks(self) -> list[Path]:
        """Pause-sized WAV paths written since the previous poll.

        Safe to call from the UI thread. After stop(), the tail phrase is
        included.
        """
        found: list[Path] = []
        while True:
            try:
                found.append(self._ready.get_nowait())
            except queue.Empty:
                return found

    def _callback(self, indata, frames, time_info, status) -> None:  # noqa: ANN001, ARG002
        if status:
            # Over/underrun — keep going
            pass
        chunk = indata.copy()
        self._q.put(chunk)
        if self.on_level is not None:
            level = float(np.sqrt(np.mean(np.square(chunk))))
            try:
                self.on_level(level)
            except Exception:
                pass

    def _write_loop(self) -> None:
        assert self._path is not None
        splitter = (
            PauseSplitter(self.sample_rate, pause_seconds=self.pause_seconds)
            if self.pause_seconds > 0
            else None
        )
        with wave.open(str(self._path), "wb") as wf:
            wf.setnchannels(self.channels)
            wf.setsampwidth(2)  # 16-bit
            wf.setframerate(self.sample_rate)

            while not self._stop.is_set() or not self._q.empty():
                try:
                    chunk = self._q.get(timeout=0.1)
                except queue.Empty:
                    continue
                mono = np.clip(chunk.reshape(-1), -1.0, 1.0)
                pcm_i16 = (mono * 32767.0).astype(np.int16)
                wf.writeframes(pcm_i16.tobytes())
                if splitter is not None:
                    for phrase in splitter.feed(mono):
                        self._write_part(phrase)
            if splitter is not None:
                tail = splitter.flush()
                if tail is not None:
                    self._write_part(tail)

    def _write_part(self, samples: np.ndarray) -> None:
        assert self._path is not None
        self._part += 1
        path = self._path.with_name(f"{self._path.stem}_part{self._part:02d}.wav")
        _write_wav(path, samples, self.sample_rate)
        self._ready.put(path)


def _write_wav(path: Path, samples: np.ndarray, sample_rate: int) -> None:
    pcm = np.clip(np.asarray(samples, dtype=np.float32).reshape(-1), -1.0, 1.0)
    pcm_i16 = (pcm * 32767.0).astype(np.int16)
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_i16.tobytes())


def make_recording_filename(prefix: str = "") -> str:
    # Milliseconds so back-to-back recordings never collide
    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S_%f")[:-3]
    return f"{prefix}{stamp}.wav" if prefix else f"{stamp}.wav"
