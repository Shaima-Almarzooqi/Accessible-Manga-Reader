"""The books of the reader: what is in one, and the list of them all."""

from .book import Book
from .ranges import current_page_of, parse_pages, range_for_scope, write_pages
from .shelves import book_in, create_book, delete_book, list_books, move_book, rename_series
from .status import status_text

__all__ = [
    "Book",
    "book_in",
    "create_book",
    "current_page_of",
    "delete_book",
    "list_books",
    "move_book",
    "parse_pages",
    "range_for_scope",
    "rename_series",
    "status_text",
    "write_pages",
]
