"""Deterministic cleanup of a finished transcript.

Spoken corrections, hesitation words, false-start repeats, and layout
commands. The recognizer's words stay as said: nothing is rephrased.
Rules follow the voice-command behavior described for dictation
(scratch-that, fillers, new line / paragraph / bullet), written for this
app rather than copied from another cleaner.
"""

from __future__ import annotations

import re

_WORD = re.compile(r"[0-9A-Za-zА-Яа-яЁё']+")
_SENTENCE_SPLIT = re.compile(r"([.!?]+)")

_COMMANDS: tuple[tuple[str, ...], ...] = (
    ("scratch", "that"),
    ("отмени", "последнее"),
    ("удали", "последнее"),
    ("сотри", "последнее"),
    ("забудь", "это"),
)

# A command after one of these is being quoted, not spoken as a command.
_SPEECH_VERBS = {
    "say",
    "says",
    "said",
    "saying",
    "quote",
    "quoting",
    "сказать",
    "скажи",
    "сказал",
    "сказала",
    "скажу",
    "говорю",
    "говорит",
    "говорил",
    "говорила",
    "произнеси",
    "произнес",
    "произнёс",
}

# Hesitations that are not words in Russian or English.
_PURE_FILLERS = {
    "uh",
    "uhh",
    "uhm",
    "umm",
    "um",
    "er",
    "erm",
    "hmm",
    "hm",
    "ээ",
    "эээ",
    "эмм",
    "мм",
    "ммм",
    "mmm",
}

# Also letter names. Drop them only when they are not spelling a letter.
_GUARDED_FILLERS = {"э", "эм"}

_LETTER_WORDS = {"буква", "букву", "буквы", "букве", "буквой", "letter"}
_LETTER_NAMES = {
    "эс",
    "эн",
    "эр",
    "эль",
    "эл",
    "эф",
    "ка",
    "тэ",
    "пэ",
    "бэ",
    "вэ",
    "гэ",
    "дэ",
    "зэ",
    "цэ",
    "ха",
    "ша",
    "си",
    "ай",
    "джи",
    "пи",
    "кью",
    "экс",
    "икс",
    "уай",
    "зи",
    "эм",
    "э",
}

_INTERJECTION_HEADS = {"uh", "um", "uhm", "mm", "mmm", "hm", "hmm"}
_INTERJECTION_TAILS = {"huh", "oh"}

# Immediate repeats of these are a stumble, not emphasis.
_STUTTER = {
    "i",
    "the",
    "a",
    "an",
    "we",
    "he",
    "she",
    "they",
    "our",
    "your",
    "but",
    "of",
    "with",
    "to",
    "and",
    "я",
    "мы",
    "ты",
    "вы",
    "он",
    "она",
    "оно",
    "они",
    "и",
    "но",
    "в",
    "на",
    "с",
    "к",
    "у",
    "по",
    "за",
    "из",
    "от",
    "это",
    "этот",
    "эта",
    "эти",
    "то",
    "что",
    "как",
}

_BULLET_RE = re.compile(
    r"(?i)(^|[.!?:]\s*|\n\s*)"
    r"(bullet point|new bullet|новый пункт|буллет)"
    r"\s*[,:;.]?\s+"
    r"(\S)"
)
_PARA_RE = re.compile(
    r"(?i)(?:^|(?<=[.!?])|(?<=\n))\s*(?:новый абзац|new paragraph)\s*[.!?]*"
)
_NEW_LINE_RE = re.compile(
    r"(?i)\s*(?:новая строка|с новой строки|new line)\s*[.!?]*\s*$"
)


def clean_transcript(text: str) -> str:
    """Return text ready to paste. Empty in, empty out."""
    cleaned = (text or "").strip()
    if not cleaned:
        return ""
    cleaned = _apply_corrections(cleaned)
    cleaned = _strip_fillers_and_stutters(cleaned)
    cleaned = _apply_layout(cleaned)
    return _tidy(cleaned)


def _apply_corrections(text: str) -> str:
    for _ in range(12):
        found = _find_command(text)
        if found is None:
            break
        start, end = found
        updated = _erase_command(text, start, end)
        if updated == text:
            break
        text = updated.strip()
    return text


def _find_command(text: str) -> tuple[int, int] | None:
    words = [(m.group(), m.start(), m.end()) for m in _WORD.finditer(text)]
    folded = [word.casefold() for word, _, _ in words]
    for index, _word in enumerate(words):
        for command in _COMMANDS:
            size = len(command)
            if folded[index : index + size] != list(command):
                continue
            start = words[index][1]
            end = words[index + size - 1][2]
            if not _command_boundary(text, start, end):
                continue
            if _is_quoted(text, words, folded, index):
                continue
            return start, end
    return None


def _command_boundary(text: str, start: int, end: int) -> bool:
    """A command sits at an edge or next to punctuation, not inside a phrase."""
    before = text[:start].rstrip()
    after = text[end:].lstrip()
    before_ok = before == "" or before[-1] in ".!?,;:"
    after_ok = after == "" or after[0] in ".!?,;:"
    return before_ok or after_ok


def _is_quoted(text: str, words: list[tuple[str, int, int]], folded: list[str], index: int) -> bool:
    seen = 0
    cursor = index
    while cursor > 0 and seen < 3:
        cursor -= 1
        gap = text[words[cursor][2] : words[cursor + 1][1]]
        if re.search(r"[.!?]", gap):
            break
        if folded[cursor] in _SPEECH_VERBS:
            return True
        seen += 1
    return False


def _erase_command(text: str, start: int, end: int) -> str:
    sentence_start = _current_sentence_start(text, start)
    before_in_sentence = text[sentence_start:start]
    has_words_before = _WORD.search(before_in_sentence) is not None
    after = text[end:]
    after_left = after.lstrip()
    own_sentence = not has_words_before and (
        after_left == "" or after_left[0] in ".!?"
    )

    if own_sentence:
        delete_from = _previous_sentence_start(text, start)
        rest = _skip_command_tail(after_left).lstrip()
        head = text[:delete_from].rstrip()
        return _join(head, rest)

    before = text[:start].rstrip()
    if before.endswith(","):
        delete_from = _comma_phrase_start(text, start)
        rest = _skip_command_tail(after_left).lstrip()
        head = text[:delete_from].rstrip()
        return _join(head, rest)

    if after_left == "" or after_left[0] in ".!?":
        rest = _skip_command_tail(after_left).lstrip()
        head = text[:sentence_start].rstrip()
        return _join(head, rest)

    # Command opens the sentence and the replacement follows immediately.
    rest = after.lstrip()
    head = text[:sentence_start].rstrip()
    if not has_words_before:
        previous = _previous_sentence_start(text, start)
        head = text[:previous].rstrip()
    return _join(head, rest)


def _join(head: str, rest: str) -> str:
    if head and rest:
        return head + " " + rest
    return head or rest


def _skip_command_tail(after_left: str) -> str:
    index = 0
    while index < len(after_left) and after_left[index] in ",:;":
        index += 1
    while index < len(after_left) and after_left[index] in ".!?":
        index += 1
    return after_left[index:]


def _current_sentence_start(text: str, pos: int) -> int:
    index = pos
    while index > 0 and text[index - 1] not in ".!?":
        index -= 1
    return index


def _previous_sentence_start(text: str, command_start: int) -> int:
    """Start of the sentence that precedes a command standing as its own sentence."""
    index = command_start
    while index > 0 and text[index - 1].isspace():
        index -= 1
    while index > 0 and text[index - 1] in ".!?":
        index -= 1
    while index > 0 and text[index - 1] not in ".!?":
        index -= 1
    return index


def _comma_phrase_start(text: str, command_start: int) -> int:
    """Start of the comma-separated phrase immediately before the command."""
    index = command_start
    while index > 0 and text[index - 1].isspace():
        index -= 1
    if index > 0 and text[index - 1] == ",":
        index -= 1
        while index > 0 and text[index - 1].isspace():
            index -= 1
    while index > 0 and text[index - 1] not in ",.!?":
        index -= 1
    return index


def _strip_fillers_and_stutters(text: str) -> str:
    parts = _SENTENCE_SPLIT.split(text)
    sentences: list[str] = []
    index = 0
    while index < len(parts):
        body = parts[index]
        punct = ""
        if index + 1 < len(parts) and _SENTENCE_SPLIT.fullmatch(parts[index + 1] or ""):
            punct = parts[index + 1]
            index += 2
        else:
            index += 1
        cleaned = _clean_sentence(body).strip()
        if cleaned:
            sentences.append(cleaned + punct)
    return " ".join(sentences)


def _clean_sentence(sentence: str) -> str:
    if not sentence.strip():
        return sentence
    pieces = re.findall(r"[0-9A-Za-zА-Яа-яЁё']+|[,.;:]", sentence)
    if not pieces:
        return sentence
    pieces = _drop_fillers(pieces)
    pieces = _collapse_repeats(pieces)
    if not any(_WORD.fullmatch(piece) for piece in pieces):
        return ""
    return _pieces_to_text(pieces)


def _drop_fillers(pieces: list[str]) -> list[str]:
    words = [piece for piece in pieces if _WORD.fullmatch(piece)]
    folded_words = [word.casefold() for word in words]
    drop_at: set[int] = set()
    word_index = 0
    for piece_index, piece in enumerate(pieces):
        if not _WORD.fullmatch(piece):
            continue
        folded = folded_words[word_index]
        previous = folded_words[word_index - 1] if word_index else ""
        following = folded_words[word_index + 1] if word_index + 1 < len(folded_words) else ""
        if _is_filler(folded, previous, following):
            drop_at.add(piece_index)
            _drop_filler_commas(pieces, piece_index, previous, drop_at)
        word_index += 1
    return [piece for index, piece in enumerate(pieces) if index not in drop_at]


def _drop_filler_commas(pieces: list[str], index: int, previous: str, drop_at: set[int]) -> None:
    """A comma hugging a hesitation is the pause, not a clause boundary.

    Between two commas, a function word loses both ("I, um, think").
    A content word keeps the comma before it ("Кстати, ээ, я").
    """
    has_before = index > 0 and pieces[index - 1] == ","
    has_after = index + 1 < len(pieces) and pieces[index + 1] == ","
    if has_before and has_after:
        drop_at.add(index + 1)
        if previous in _STUTTER:
            drop_at.add(index - 1)
        return
    if has_before:
        drop_at.add(index - 1)
    if has_after:
        drop_at.add(index + 1)


def _is_filler(word: str, previous: str, following: str) -> bool:
    if word in _INTERJECTION_HEADS and following in _INTERJECTION_TAILS:
        return False
    if previous in _INTERJECTION_HEADS and word in _INTERJECTION_TAILS:
        return False
    if word in _GUARDED_FILLERS:
        if previous in _LETTER_WORDS or previous in _LETTER_NAMES:
            return False
        if following in _LETTER_NAMES:
            return False
        return True
    return word in _PURE_FILLERS


def _collapse_repeats(pieces: list[str]) -> list[str]:
    changed = True
    while changed:
        changed = False
        word_indexes = [index for index, piece in enumerate(pieces) if _WORD.fullmatch(piece)]
        folded = [pieces[index].casefold() for index in word_indexes]
        for size in range(min(6, len(folded) // 2), 1, -1):
            cursor = 0
            while cursor + 2 * size <= len(folded):
                if folded[cursor : cursor + size] == folded[cursor + size : cursor + 2 * size]:
                    delete_from = word_indexes[cursor]
                    delete_to = word_indexes[cursor + size - 1]
                    pieces = _delete_span(pieces, delete_from, delete_to)
                    changed = True
                    break
                cursor += 1
            if changed:
                break
        if changed:
            continue
        word_indexes = [index for index, piece in enumerate(pieces) if _WORD.fullmatch(piece)]
        folded = [pieces[index].casefold() for index in word_indexes]
        for cursor in range(1, len(folded)):
            if folded[cursor] != folded[cursor - 1]:
                continue
            if folded[cursor] not in _STUTTER:
                continue
            pieces = _delete_span(pieces, word_indexes[cursor], word_indexes[cursor])
            changed = True
            break
    return pieces


def _delete_span(pieces: list[str], first: int, last: int) -> list[str]:
    end = last + 1
    while end < len(pieces) and pieces[end] in ",;:":
        end += 1
    start = first
    if start > 0 and pieces[start - 1] in ",;:" and end < len(pieces):
        start -= 1
    return pieces[:start] + pieces[end:]


def _pieces_to_text(pieces: list[str]) -> str:
    parts: list[str] = []
    for piece in pieces:
        if piece in ",.;:":
            if parts:
                parts[-1] = parts[-1].rstrip()
            parts.append(piece)
            continue
        if parts and not parts[-1].endswith((" ",)) and parts[-1] not in ",.;:":
            parts.append(" ")
        elif parts and parts[-1] in ",.;:":
            parts.append(" ")
        parts.append(piece)
    return "".join(parts).strip()


def _apply_layout(text: str) -> str:
    if not text:
        return ""

    def bullet(match: re.Match[str]) -> str:
        lead = match.group(1) or ""
        first = match.group(3)
        upper = first.upper()
        punct = ""
        for char in lead:
            if char in ".!?:":
                punct = char
        if punct:
            return punct + "\n- " + upper
        if match.start() == 0:
            return "- " + upper
        return "\n- " + upper

    text = _BULLET_RE.sub(bullet, text)

    def paragraph(match: re.Match[str]) -> str:
        return "\n\n" if match.start() else ""

    text = _PARA_RE.sub(paragraph, text)
    newline = _NEW_LINE_RE.search(text)
    if newline:
        head = text[: newline.start()].rstrip()
        text = (head + "\n") if head else ""
    return text


def _tidy(text: str) -> str:
    text = text.replace("\r\n", "\n")
    keep_break = text.endswith("\n")
    lines: list[str] = []
    for raw_line in text.split("\n"):
        line = re.sub(r"[ \t]+", " ", raw_line).strip()
        line = re.sub(r"\s+([,.;!?])", r"\1", line)
        line = re.sub(r",\s*,+", ",", line)
        line = re.sub(r"^[,;:\s]+", "", line)
        line = re.sub(
            r"(^|[\.!?]\s+|-\s+)([a-zа-яё])",
            lambda match: match.group(1) + match.group(2).upper(),
            line,
        )
        lines.append(line)
    tidied = "\n".join(lines)
    tidied = re.sub(r"\n{3,}", "\n\n", tidied)
    tidied = re.sub(r"[ \t]+\n", "\n", tidied)
    tidied = tidied.strip()
    if keep_break and tidied:
        return tidied + "\n"
    return tidied
