from pathlib import Path
from types import SimpleNamespace

import pytest

from core.library import Book, current_page_of, range_for_scope


@pytest.mark.parametrize(
    ("left_at", "reader", "page"), [(42, None, 42), (42, 77, 77), (5000, None, 189), (0, None, 1)]
)
def test_a_window_proposes_the_page_that_is_open_or_was_last(
    left_at: int, reader: int | None, page: int
) -> None:
    book = Book(Path("nowhere"), page_count=189, last_page=left_at)
    assert current_page_of(book, SimpleNamespace(current_page=reader)) == page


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
