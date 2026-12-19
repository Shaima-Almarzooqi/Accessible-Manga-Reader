"""Plain text, as the reader shows it."""

from pathlib import Path

from core.library import Book
from core.prompts import strip_panel_labels


def write(book: Book, path: Path, labels: bool, _language: str) -> None:
    text = book.full_text()
    path.write_text(text if book.shows_labels(labels) else strip_panel_labels(text), "utf-8")
