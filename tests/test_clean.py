"""Behavior of the post-recognition cleaner."""

from __future__ import annotations

import unittest

from core.clean import clean_transcript


class CleanTranscriptTest(unittest.TestCase):
    def test_scratch_that_drops_previous_sentence(self) -> None:
        self.assertEqual(
            clean_transcript(
                "The meeting is at five. Scratch that. The meeting is at six."
            ),
            "The meeting is at six.",
        )

    def test_russian_correction_drops_previous_sentence(self) -> None:
        self.assertEqual(
            clean_transcript("Встреча в пять. Отмени последнее. Встреча в шесть."),
            "Встреча в шесть.",
        )

    def test_correction_between_commas_drops_previous_phrase(self) -> None:
        self.assertEqual(
            clean_transcript("Keep this, drop that, scratch that, stay."),
            "Keep this, stay.",
        )
        self.assertEqual(
            clean_transcript("Возьми красный, отмени последнее, синий."),
            "Синий.",
        )

    def test_correction_at_end_of_sentence(self) -> None:
        self.assertEqual(
            clean_transcript("Hello. I want coffee scratch that."),
            "Hello.",
        )

    def test_two_corrections_stack(self) -> None:
        self.assertEqual(
            clean_transcript("A. B. Scratch that. Scratch that."),
            "",
        )

    def test_quoted_command_stays(self) -> None:
        self.assertEqual(
            clean_transcript("Если я скажу отмени последнее, ничего не сотрётся."),
            "Если я скажу отмени последнее, ничего не сотрётся.",
        )
        self.assertEqual(
            clean_transcript("He said scratch that yesterday stays."),
            "He said scratch that yesterday stays.",
        )

    def test_command_inside_a_phrase_stays(self) -> None:
        self.assertEqual(
            clean_transcript("Please scratch that idea from the notes."),
            "Please scratch that idea from the notes.",
        )

    def test_fillers_go_real_words_stay(self) -> None:
        self.assertEqual(clean_transcript("Это, ээ, готово."), "Это готово.")
        self.assertEqual(clean_transcript("Кстати, ээ, я приду."), "Кстати, я приду.")
        self.assertEqual(clean_transcript("I, um, think so."), "I think so.")
        self.assertEqual(clean_transcript("Это эмблема фирмы."), "Это эмблема фирмы.")
        self.assertEqual(clean_transcript("Буква э в начале."), "Буква э в начале.")
        self.assertEqual(clean_transcript("Эс эм эс пришло."), "Эс эм эс пришло.")

    def test_interjection_and_emphasis_stay(self) -> None:
        self.assertEqual(clean_transcript("Uh huh, I agree."), "Uh huh, I agree.")
        self.assertEqual(clean_transcript("Очень очень важно."), "Очень очень важно.")
        self.assertEqual(clean_transcript("Да да, именно."), "Да да, именно.")

    def test_false_start_repeat(self) -> None:
        self.assertEqual(
            clean_transcript("Мы решили мы решили отложить."),
            "Мы решили отложить.",
        )
        self.assertEqual(clean_transcript("Я, я думаю да."), "Я думаю да.")
        self.assertEqual(clean_transcript("The the file is here."), "The file is here.")

    def test_layout_commands(self) -> None:
        self.assertEqual(clean_transcript("Первая строка. Новая строка"), "Первая строка.\n")
        self.assertEqual(
            clean_transcript("Абзац один. Новый абзац. Абзац два."),
            "Абзац один.\n\nАбзац два.",
        )
        self.assertEqual(
            clean_transcript("Список. Новый пункт молоко. Новый пункт хлеб."),
            "Список.\n- Молоко.\n- Хлеб.",
        )

    def test_new_line_only_at_the_end(self) -> None:
        self.assertEqual(
            clean_transcript("Новая строка в середине. Конец."),
            "Новая строка в середине. Конец.",
        )

    def test_empty(self) -> None:
        self.assertEqual(clean_transcript("   "), "")
        self.assertEqual(clean_transcript("Ээ. Um."), "")


if __name__ == "__main__":
    unittest.main()
