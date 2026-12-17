"""Pause splitting, take assembly, and the pronunciation dictionary."""

from __future__ import annotations

import unittest
from pathlib import Path

import numpy as np

from core.dictionary import DictionaryEntry, apply_dictionary, prepare_transcript
from core.pause import PauseSplitter
from core.takes import Take


class PauseSplitterTest(unittest.TestCase):
    def setUp(self) -> None:
        self.rate = 16000
        self.splitter = PauseSplitter(
            self.rate,
            pause_seconds=1.0,
            min_speech_seconds=0.2,
            threshold=0.02,
        )

    def test_pause_emits_the_phrase_and_flush_keeps_the_next(self) -> None:
        speech = np.full(int(0.5 * self.rate), 0.1, np.float32)
        silence = np.zeros(int(1.2 * self.rate), np.float32)
        lead = np.zeros(self.rate // 2, np.float32)
        emitted = self.splitter.feed(np.concatenate([lead, speech, silence]))
        self.assertEqual(len(emitted), 1)
        self.assertGreater(emitted[0].size, int(0.4 * self.rate))
        self.assertLess(emitted[0].size, int(0.9 * self.rate))

        nxt = np.full(int(0.4 * self.rate), 0.1, np.float32)
        self.assertEqual(self.splitter.feed(nxt), [])
        tail = self.splitter.flush()
        self.assertIsNotNone(tail)
        assert tail is not None
        self.assertGreaterEqual(tail.size, int(0.3 * self.rate))

    def test_short_gap_stays_one_phrase(self) -> None:
        speech = np.full(int(0.3 * self.rate), 0.1, np.float32)
        gap = np.zeros(int(0.3 * self.rate), np.float32)
        block = np.concatenate([speech, gap, speech])
        self.assertEqual(self.splitter.feed(block), [])
        tail = self.splitter.flush()
        self.assertIsNotNone(tail)
        assert tail is not None
        self.assertGreater(tail.size, int(0.8 * self.rate))

    def test_silence_only_flushes_empty(self) -> None:
        silence = np.zeros(2 * self.rate, np.float32)
        self.assertEqual(self.splitter.feed(silence), [])
        self.assertIsNone(self.splitter.flush())


class TakeTest(unittest.TestCase):
    def test_joins_in_order_only_when_closed(self) -> None:
        take = Take(Path("master.wav"), paste_hwnd=7)
        first = Path("a_part01.wav")
        second = Path("a_part02.wav")
        take.add_chunk(first)
        take.complete(first, "Встреча в пять.")
        self.assertFalse(take.ready())
        take.add_chunk(second)
        take.closed = True
        self.assertFalse(take.ready())
        take.complete(second, "Отмени последнее. Встреча в шесть.")
        self.assertTrue(take.ready())
        self.assertEqual(
            take.joined_text(),
            "Встреча в пять. Отмени последнее. Встреча в шесть.",
        )
        self.assertEqual(take.paste_hwnd, 7)


class DictionaryTest(unittest.TestCase):
    def test_phrase_replaces_whole_words_only(self) -> None:
        entries = [
            DictionaryEntry("вай вай", "WaiWai"),
            DictionaryEntry("мария", "Мария Ивановна"),
        ]
        self.assertEqual(
            apply_dictionary("это вай вай и марионетка", entries),
            "это WaiWai и марионетка",
        )
        self.assertEqual(
            apply_dictionary("Мария пришла", entries),
            "Мария Ивановна пришла",
        )

    def test_longer_phrase_wins(self) -> None:
        entries = [
            DictionaryEntry("санкт", "Санкт"),
            DictionaryEntry("санкт петербург", "Санкт-Петербург"),
        ]
        self.assertEqual(
            apply_dictionary("еду в санкт петербург", entries),
            "еду в Санкт-Петербург",
        )

    def test_prepare_cleans_the_joined_take_then_applies_dictionary(self) -> None:
        entries = [DictionaryEntry("вай вай", "WaiWai")]
        raw = "Встреча в пять. Отмени последнее. Встреча в шесть, вай вай."
        self.assertEqual(
            prepare_transcript(raw, clean=True, entries=entries),
            "Встреча в шесть, WaiWai.",
        )


if __name__ == "__main__":
    unittest.main()
