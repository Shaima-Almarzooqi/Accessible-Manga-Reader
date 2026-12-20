"""Saving a book as a file to read elsewhere.

Every format is made from one outline, so a book reads the same whichever is chosen. Its headings
are real ones in each, because that is how a screen reader goes through a long document.
"""

import time
from collections.abc import Callable
from pathlib import Path

from core import diagnostics
from core.app_settings import Settings
from core.library import Book

from . import epub, pdf, text, web, word

# By file ending, in the order the menus offer them. Each gets the book, where to write it, whether
# panels are numbered, and the language: its name as in Settings, or a tag.
WRITERS: dict[str, Callable[[Book, Path, bool, str], None]] = {
    ".txt": text.write,
    ".html": web.write,
    ".epub": epub.write,
    ".docx": word.write,
    ".pdf": pdf.write,
}


def save(book: Book, path: Path, labels: bool, language: str) -> None:
    """Save it in the format of the file's ending."""
    started = time.monotonic()
    kind = path.suffix
    diagnostics.write(
        "export",
        "started",
        format=kind,
        book=book.title,
        pages=book.page_count,
        scripts=len(book.scripts),
        file=path.name,
    )
    try:
        WRITERS[kind](book, path, labels, language)
    except Exception as error:
        seconds = time.monotonic() - started
        diagnostics.failure("export", "failed", error, format=kind, seconds=seconds)
        raise
    seconds = time.monotonic() - started
    diagnostics.write("export", "finished", format=kind, bytes=path.stat().st_size, seconds=seconds)


def language_of(book: Book, settings: Settings) -> str:
    """What it was read in, when that is known: the setting can be another by now."""
    return book.output_language or settings["output_language"]


__all__ = ["WRITERS", "language_of", "save"]
