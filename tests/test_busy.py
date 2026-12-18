from collections.abc import Iterator

import pytest

from core import jobs
from core.library import Book
from gui import busy

from .conftest import Keep, MakeBook, Questions


@pytest.fixture
def being_read(make_book: MakeBook) -> Iterator[Book]:
    book = make_book("Harbour Lights")
    jobs.registry.start(book)
    yield book
    jobs.registry.finish()


def test_another_book_has_to_wait(keep: Keep, questions: Questions, being_read: Book) -> None:
    assert busy.any_book(None)
    assert "'Harbour Lights' is still being processed" in questions.asked[0]


def test_the_book_that_is_read_cannot_change_but_others_can(
    keep: Keep, make_book: MakeBook, questions: Questions, being_read: Book
) -> None:
    assert not busy.this_book(None, make_book("Another"))
    assert questions.asked == []
    assert busy.this_book(None, being_read)
    assert "'Harbour Lights' is being processed right now" in questions.asked[0]


def test_nothing_waits_when_no_book_is_read(make_book: MakeBook, questions: Questions) -> None:
    assert not busy.any_book(None)
    assert not busy.this_book(None, make_book("A"))
    assert questions.asked == []
