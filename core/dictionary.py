"""Spoken form → written form for names and terms.

Matching is case-insensitive and stops at word boundaries, so a short
entry does not rewrite the inside of a longer word. Longer phrases win.
The written form is inserted as the user typed it.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from core.clean import clean_transcript
from utils.paths import dictionary_file


@dataclass(frozen=True)
class DictionaryEntry:
    spoken: str
    written: str


def apply_dictionary(text: str, entries: list[DictionaryEntry]) -> str:
    cleaned = text or ""
    usable = [entry for entry in entries if entry.spoken.strip() and entry.written.strip()]
    if not cleaned or not usable:
        return cleaned

    ranked = sorted(
        usable,
        key=lambda entry: (len(entry.spoken.split()), len(entry.spoken)),
        reverse=True,
    )
    patterns: list[str] = []
    written_by_group: dict[str, str] = {}
    for index, entry in enumerate(ranked):
        group = f"e{index}"
        words = [re.escape(word) for word in entry.spoken.split()]
        patterns.append(f"(?P<{group}>" + r"\s+".join(words) + ")")
        written_by_group[group] = entry.written.strip()

    pattern = re.compile(
        r"(?<![\w])(?:" + "|".join(patterns) + r")(?![\w])",
        re.IGNORECASE,
    )

    def replace(match: re.Match[str]) -> str:
        for group, written in written_by_group.items():
            if match.group(group) is not None:
                return written
        return match.group(0)

    return pattern.sub(replace, cleaned)


def prepare_transcript(
    text: str,
    *,
    clean: bool,
    entries: list[DictionaryEntry],
) -> str:
    """Clean the whole take first, then apply the dictionary.

    Pause chunks are joined before this runs, so a correction spoken after
    a pause still sees the phrase it cancels.
    """
    result = (text or "").strip()
    if result and clean:
        result = clean_transcript(result)
    if result and entries:
        result = apply_dictionary(result, entries)
    return result


class PronunciationDictionary:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or dictionary_file()
        self.entries: list[DictionaryEntry] = []
        self.load()

    def load(self) -> None:
        self.entries = []
        if not self.path.exists():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        if not isinstance(raw, list):
            return
        seen: set[str] = set()
        for row in raw:
            if not isinstance(row, dict):
                continue
            spoken = str(row.get("spoken", "")).strip()
            written = str(row.get("written", "")).strip()
            key = spoken.casefold()
            if not spoken or not written or key in seen:
                continue
            seen.add(key)
            self.entries.append(DictionaryEntry(spoken, written))

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = [
            {"spoken": entry.spoken, "written": entry.written}
            for entry in self.entries
        ]
        self.path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def replace(self, entries: list[DictionaryEntry]) -> None:
        seen: set[str] = set()
        kept: list[DictionaryEntry] = []
        for entry in entries:
            spoken = entry.spoken.strip()
            written = entry.written.strip()
            key = spoken.casefold()
            if not spoken or not written or key in seen:
                continue
            seen.add(key)
            kept.append(DictionaryEntry(spoken, written))
        self.entries = kept
