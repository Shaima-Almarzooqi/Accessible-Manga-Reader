"""The score decides which model we recommend, so it is tested like the app."""

import re
from pathlib import Path

import pytest

from quality.score import Book, Line, load_book, score

BOOKS = sorted((Path(__file__).parent.parent / "quality" / "books").glob("*.toml"))


@pytest.fixture
def book() -> Book:
    return Book(
        title="Test",
        source="",
        pages=(),
        note="",
        cast="",
        people={
            "ann": re.compile("ann|woman"),
            "bob": re.compile("bob|bald"),
            "doc": re.compile("doctor"),
        },
        misnamed={"bob": "alan"},
        lines=(
            Line("ann", "Where have you been, Bob?"),
            Line("bob", "Out... for a walk."),
            Line("doc", "He needs to rest now."),
        ),
    )


def test_a_name_and_a_description_both_count_as_right(book: Book) -> None:
    result = score(
        'Woman in green: "WHERE HAVE YOU BEEN, BOB?"\nBob: "Out - for a walk"\n'
        "Doctor (thinking): He needs to rest now.",
        book,
    )
    assert (result.right, result.vague, result.wrong, result.missing) == (3, 0, 0, 0)
    assert result.words == 3


def test_somebody_else_is_wrong_and_nobody_is_vague(book: Book) -> None:
    result = score(
        'Bob: "Where have you been, Bob?"\nMan in hat: "Out for a walk."\n'
        'Doctor: "He needs to rest now."',
        book,
    )
    assert (result.right, result.vague, result.wrong) == (1, 1, 1)


def test_a_line_that_is_not_there_is_missing(book: Book) -> None:
    result = score('Ann: "Where have you been, Bob?"', book)
    assert (result.right, result.missing) == (1, 2)


def test_a_caption_is_not_somebody_speaking(book: Book) -> None:
    assert score("Narration: Where have you been, Bob?", book).missing == 3


def test_the_right_person_under_anothers_name_is_misnamed(book: Book) -> None:
    result = score('Alan, the bald man: "Out for a walk."', book)
    assert (result.right, result.misnamed, result.wrong) == (0, 1, 0)


@pytest.mark.parametrize("path", BOOKS, ids=lambda path: path.stem)
def test_a_perfect_script_gets_every_point(path: Path) -> None:
    """Guards the known lines: each speaker must be someone in the cast."""
    book = load_book(path)
    names = {
        name: next(word for word in candidates if pattern.search(word))
        for name, pattern in book.people.items()
        for candidates in [(name, *pattern.pattern.replace("\\b", "").split("|"))]
    }
    script = "\n".join(f'{names[line.who]}: "{line.text}"' for line in book.lines)
    result = score(script, book)
    assert (result.right, result.words) == (len(book.lines), len(book.lines)), result.mistakes
