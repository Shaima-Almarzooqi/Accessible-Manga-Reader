"""From what the reader picked to a book in the library."""

import shutil
import time
from collections.abc import Mapping
from typing import Any

from core import config, diagnostics, library
from core.library import Book

from .copying import OnProgress, copy_pages
from .sources import Source


def import_book(
    source: Source, settings: Mapping[str, Any], on_progress: OnProgress | None = None
) -> tuple[Book, bool]:
    """The book, and whether it was there already. Whatever goes wrong is raised, and then
    nothing is left of it.

    A book whose images were removed gets them again and keeps its text.
    """
    folder = config.books_dir() / source.book_folder
    book = library.book_in(folder)
    if book and book.has_page_images():
        return book, True
    started = time.time()
    try:
        pages = copy_pages(source.files, folder / "pages", settings, on_progress)
    except Exception as error:
        diagnostics.failure("library", "pages not read", error, kind=source.kind)
        if not book:
            shutil.rmtree(folder, ignore_errors=True)
        raise
    diagnostics.write(
        "library", "pages read", kind=source.kind, pages=pages, seconds=time.time() - started
    )
    book = book or library.create_book(source.book_folder, source.title, source.name, source.kind)
    book.page_count = pages
    book.save()
    return book, False


def add_images(book: Book, files: list[str], settings: Mapping[str, Any]) -> int:
    """Add images to the end of a book, and return how many.

    Not to book.source: the folder of the book is named after that.
    """
    added = copy_pages(files, book.images, settings, first=book.page_count + 1)
    book.page_count += added
    book.save()
    return added
