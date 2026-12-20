import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from core.library import Book, current_page_of, parse_pages, range_for_scope, write_pages


@pytest.mark.parametrize(
    ("left_at", "reader", "page"), [(42, None, 42), (42, 77, 77), (5000, None, 189), (0, None, 1)]
)
def test_a_window_proposes_the_page_that_is_open_or_was_last(
    left_at: int, reader: int | None, page: int
) -> None:
    book = Book(Path("nowhere"), page_count=189, last_page=left_at)
    assert current_page_of(book, SimpleNamespace(current_page=reader)) == page


@pytest.mark.parametrize(("left_at", "page"), [(1, 2), (4, 3), (9, 8)])
def test_a_page_that_is_left_out_is_not_proposed(left_at: int, page: int) -> None:
    book = Book(Path("nowhere"), page_count=9, last_page=left_at, left_out=[1, 4, 5, 9])
    assert current_page_of(book) == page


@pytest.mark.parametrize(
    ("scope", "page", "pages", "span"),
    [
        ("whole", 42, 189, (1, 189)),
        ("range", 42, 189, (42, 189)),
        ("current", 42, 189, (42, 42)),
        ("range", 500, 189, (189, 189)),
        ("range", 0, 189, (1, 189)),
        ("whole", 1, 1, (1, 1)),
    ],
)
def test_the_numbers_fit_the_choice(
    scope: str, page: int, pages: int, span: tuple[int, int]
) -> None:
    assert range_for_scope(scope, page, pages) == span


@pytest.mark.parametrize(
    ("typed", "pages", "written"),
    [
        ("2-4", [2, 3, 4], "2-4"),
        (" 1 - 3 , 5", [1, 2, 3, 5], "1-3,5"),
        ("7", [7], "7"),
        ("5,4,3,9", [3, 4, 5, 9], "3-5,9"),
        ("4-2", [2, 3, 4], "2-4"),
    ],
)
def test_pages_are_written_down_as_a_reader_would(
    typed: str, pages: list[int], written: str
) -> None:
    assert parse_pages(typed) == pages
    assert write_pages(pages) == written


@pytest.mark.parametrize("typed", ["one", "1-", "1;2", "1,,2", "1-2-3", "1-9999999999"])
def test_what_is_no_choice_of_pages_is_refused(typed: str) -> None:
    with pytest.raises(ValueError, match=re.escape(typed)):
        parse_pages(typed)
