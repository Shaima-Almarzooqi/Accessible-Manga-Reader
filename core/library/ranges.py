"""Which pages a window proposes when it asks for some."""

from typing import Any

from .book import Book


def current_page_of(book: Book, reader: Any = None) -> int:
    """The page that is open in the reader, or else where the book was left."""
    page = getattr(reader, "current_page", None) or book.last_page
    return max(1, min(page, book.page_count))


def range_for_scope(scope: str, current_page: int, page_count: int) -> tuple[int, int]:
    """The first and last page of "whole", "current", or "range": from here to the end.

    Their fields can always be reached, so what is in them has to be true for every choice.
    """
    page = max(1, min(current_page, page_count))
    return {"whole": (1, page_count), "current": (page, page)}.get(scope, (page, page_count))
