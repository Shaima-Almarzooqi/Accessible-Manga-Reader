"""All a reader hears about a book while going through the list, word for word."""

import pytest

from core.library import status_text

from .conftest import MakeBook


@pytest.mark.parametrize(
    ("pages", "read", "finished", "processing", "said"),
    [
        (3, 3, False, False, "ready to read, 3 pages"),
        (1, 1, False, False, "ready to read, 1 page"),
        (3, 3, True, False, "finished, 3 pages"),
        (17, 12, False, False, "12 of 17 pages processed"),
        (17, 12, True, False, "finished, 12 of 17 pages processed"),
        (0, 0, False, False, "no pages"),
        (17, 2, False, True, "being processed now, 2 of 17 pages processed"),
        (3, 3, True, True, "finished, being processed now, 3 pages"),
    ],
)
def test_what_the_list_says(
    make_book: MakeBook, pages: int, read: int, finished: bool, processing: bool, said: str
) -> None:
    book = make_book("A", pages=0, read=read, page_count=pages)
    book.set_finished(finished)
    assert status_text(book, processing) == said


@pytest.mark.parametrize(
    ("read", "said"),
    [(4, "ready to read, 3 pages, 2 left out"), (2, "1 of 3 pages processed, 2 left out")],
)
def test_the_list_says_that_pages_are_left_out(make_book: MakeBook, read: int, said: str) -> None:
    assert status_text(make_book("A", pages=5, read=read, left_out=[1, 5])) == said
