"""What is read aloud of a book, and how it is cut into pieces."""

from pathlib import Path

import pytest

from core.library import Book
from core.speech import expected_seconds, lines_to_read
from core.speech.text import pieces, shortened


@pytest.fixture
def book(tmp_path: Path) -> Book:
    scripts = {1: 'Panel 1 (top right): A street.\nAiko: "Late."', 3: "Panel 1 (top): A clock."}
    return Book(tmp_path, title="Riverside Diary", page_count=4, scripts=scripts)


def test_a_heading_ends_before_the_text_begins(book: Book) -> None:
    assert lines_to_read(book, labels=True) == [
        "Riverside Diary.",
        "Panel 1 of 1 (top right).",
        "A street.",
        'Aiko: "Late."',
        "Panel 1 of 1 (top).",
        "A clock.",
    ]


def test_page_numbers_are_those_of_the_book(book: Book) -> None:
    spoken = lines_to_read(book, labels=False, pages=[2, 3, 4], page_numbers=True)
    assert spoken == ["Riverside Diary.", "Page 3 of 4.", "A clock."]


def test_a_story_has_no_panels_to_name(book: Book) -> None:
    book.script_style = "story"
    assert not any("Panel" in line for line in lines_to_read(book, labels=True))


def test_pages_without_a_text_are_not_mentioned(book: Book) -> None:
    assert lines_to_read(book, labels=True, pages=[2, 4], page_numbers=True) == []


@pytest.mark.parametrize(
    ("line", "seconds"),
    [
        # Each took Kokoro about as long as is said here.
        ("Rain falls on the harbour while two people wait under a lamp.", 3.7),
        ("雨落在港口上，两个人在路灯下等待。她望着他身后的水面。", 4.9),
    ],
)
def test_the_length_of_a_recording_is_guessed_in_any_script(line: str, seconds: float) -> None:
    assert expected_seconds([line]) == pytest.approx(seconds, abs=0.1)


def test_lines_go_together_up_to_the_limit_and_are_never_cut() -> None:
    assert pieces(["aaaa", "bbbb", "cc", "d" * 30, "e"], 10) == ["aaaa\nbbbb", "cc", "d" * 30, "e"]
    assert pieces([], 10) == []


@pytest.mark.parametrize(
    ("line", "parts"),
    [
        ("It fits.", ["It fits."]),
        ("One here. Two here!", ["One here.", "Two here!"]),
        ("one two three four five", ["one two", "three four", "five"]),
        ("a" * 25 + " b", ["a" * 10, "a" * 10, "aaaaa b"]),
        # No space after a sentence, nor between words.
        ("長い文章です。長い文章です。", ["長い文章です。", "長い文章です。"]),
        ("長" * 12, ["長" * 10, "長" * 2]),
    ],
)
def test_a_long_line_is_cut_where_it_is_heard_least(line: str, parts: list[str]) -> None:
    assert list(shortened(line, 10)) == parts
