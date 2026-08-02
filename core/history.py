"""Recording history (JSON index + files on disk)."""

from __future__ import annotations

import json
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from utils.paths import history_file


@dataclass
class HistoryItem:
    id: str
    created_at: str
    audio_path: str
    text_path: str = ""
    md_path: str = ""
    text: str = ""
    language: str = ""
    duration_sec: float | None = None
    model: str = ""

    @staticmethod
    def new(
        audio_path: Path,
        text: str = "",
        text_path: Path | None = None,
        md_path: Path | None = None,
        language: str = "",
        duration_sec: float | None = None,
        model: str = "",
    ) -> "HistoryItem":
        return HistoryItem(
            id=uuid.uuid4().hex[:12],
            created_at=datetime.now().isoformat(timespec="seconds"),
            audio_path=str(audio_path),
            text_path=str(text_path) if text_path else "",
            md_path=str(md_path) if md_path else "",
            text=text,
            language=language,
            duration_sec=duration_sec,
            model=model,
        )


class HistoryManager:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or history_file()
        self._items: list[HistoryItem] = []
        self.load()

    def load(self) -> None:
        if not self.path.exists():
            self._items = []
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            items: list[HistoryItem] = []
            for row in raw if isinstance(raw, list) else []:
                if not isinstance(row, dict):
                    continue
                items.append(
                    HistoryItem(
                        id=str(row.get("id", uuid.uuid4().hex[:12])),
                        created_at=str(row.get("created_at", "")),
                        audio_path=str(row.get("audio_path", "")),
                        text_path=str(row.get("text_path", "")),
                        md_path=str(row.get("md_path", "")),
                        text=str(row.get("text", "")),
                        language=str(row.get("language", "")),
                        duration_sec=row.get("duration_sec"),
                        model=str(row.get("model", "")),
                    )
                )
            self._items = items
        except (OSError, json.JSONDecodeError):
            self._items = []

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload: list[dict[str, Any]] = [asdict(i) for i in self._items]
        self.path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def add(self, item: HistoryItem) -> None:
        self._items.insert(0, item)
        self.save()

    def update_text(self, item_id: str, text: str) -> HistoryItem | None:
        for item in self._items:
            if item.id == item_id:
                item.text = text
                if item.text_path:
                    try:
                        Path(item.text_path).write_text(text, encoding="utf-8")
                    except OSError:
                        pass
                if item.md_path:
                    try:
                        Path(item.md_path).write_text(text + "\n", encoding="utf-8")
                    except OSError:
                        pass
                self.save()
                return item
        return None

    def remove(self, item_id: str, delete_files: bool = False) -> None:
        kept: list[HistoryItem] = []
        for item in self._items:
            if item.id != item_id:
                kept.append(item)
                continue
            if delete_files:
                for p in (item.audio_path, item.text_path, item.md_path):
                    if not p:
                        continue
                    try:
                        Path(p).unlink(missing_ok=True)
                    except OSError:
                        pass
        self._items = kept
        self.save()

    def all(self) -> list[HistoryItem]:
        return list(self._items)

    def get(self, item_id: str) -> HistoryItem | None:
        for item in self._items:
            if item.id == item_id:
                return item
        return None
