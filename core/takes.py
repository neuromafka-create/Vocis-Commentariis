"""One dictation take split into pause-sized audio chunks."""

from __future__ import annotations

from pathlib import Path


class Take:
    """Chunks stay in speak order. The take is ready when recording has
    stopped and every chunk has a transcript or an error."""

    def __init__(self, master: Path, paste_hwnd: int = 0) -> None:
        self.master = Path(master)
        self.paste_hwnd = int(paste_hwnd or 0)
        self.chunks: list[Path] = []
        self.closed = False
        self.texts: dict[str, str] = {}
        self.errors: dict[str, str] = {}
        self.durations: dict[str, float] = {}
        self.language = ""

    def add_chunk(self, path: Path) -> None:
        path = Path(path)
        key = str(path)
        if key not in {str(item) for item in self.chunks}:
            self.chunks.append(path)

    def complete(
        self,
        path: Path,
        text: str,
        duration: float | None = None,
        language: str = "",
    ) -> None:
        key = str(Path(path))
        self.texts[key] = (text or "").strip()
        if duration:
            self.durations[key] = float(duration)
        if language and not self.language:
            self.language = str(language)

    def fail(self, path: Path, err: str) -> None:
        key = str(Path(path))
        self.errors[key] = err
        self.texts.setdefault(key, "")

    def ready(self) -> bool:
        if not self.closed or not self.chunks:
            return False
        done = set(self.texts) | set(self.errors)
        return all(str(path) in done for path in self.chunks)

    def joined_text(self) -> str:
        parts = [self.texts.get(str(path), "").strip() for path in self.chunks]
        return " ".join(part for part in parts if part).strip()

    @property
    def duration(self) -> float | None:
        if not self.durations:
            return None
        return float(sum(self.durations.values()))
