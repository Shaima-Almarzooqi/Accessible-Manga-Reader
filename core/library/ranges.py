"""Which pages a window proposes when it asks for some, and how a reader writes them down."""

import re
from collections.abc import Iterable
from typing import Any

from .book import Book


def current_page_of(book: Book, reader: Any = None) -> int:
    """The page that is open in the reader, or else where the book was left, or else the nearest
    that was not left out."""
    here = getattr(reader, "current_page", None) or book.last_page
    return min(book.wanted_pages, key=lambda page: abs(page - here), default=1)


def range_for_scope(scope: str, current_page: int, page_count: int) -> tuple[int, int]:
    """The first and last page of "whole", "current", or "range": from here to the end.

    Their fields can always be reached, so what is in them has to be true for every choice.
    """
    page = max(1, min(current_page, page_count))
    return {"whole": (1, page_count), "current": (page, page)}.get(scope, (page, page_count))


def parse_pages(text: str) -> list[int]:
    """1-10,15 as the pages it means. ValueError for anything else."""
    pages: set[int] = set()
    for part in text.split(","):
        found = re.fullmatch(r"\s*(\d{1,5})(?:\s*-\s*(\d{1,5}))?\s*", part)
        if not found:
            raise ValueError(text)
        first, last = sorted((int(found[1]), int(found[2] or found[1])))
        pages.update(range(first, last + 1))
    return sorted(pages)


def write_pages(pages: Iterable[int]) -> str:
    """The other way round: as short as it can be said."""
    runs: list[list[int]] = []
    for page in sorted(pages):
        if runs and page == runs[-1][-1] + 1:
            runs[-1].append(page)
        else:
            runs.append([page])
    return ",".join(f"{run[0]}-{run[-1]}" if len(run) > 1 else str(run[0]) for run in runs)
