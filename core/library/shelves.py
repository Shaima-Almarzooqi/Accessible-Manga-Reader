"""The list of books: their order, and adding and removing them."""

import shutil
from pathlib import Path
from weakref import WeakValueDictionary

from core import config, diagnostics, series

from .book import Book

# There is one Book of each folder, as long as somebody has it. Saving writes all of it, so with
# two an older one would put back what the other changed.
_in_use: WeakValueDictionary[Path, Book] = WeakValueDictionary()


def book_in(folder: Path) -> Book | None:
    """The book of this folder, or None. Raises OSError or ValueError when it cannot be read."""
    if not (folder / "book.json").exists():
        return None
    book = _in_use.get(folder)
    if book is None:
        book = _in_use[folder] = Book.load(folder)
    return book


def list_books() -> list[Book]:
    """By where the reader put them, then by title.

    One that cannot be read is left out, and left alone: saved from here, it would be empty.
    """
    books = []
    for path in config.books_dir().glob("*/book.json"):
        try:
            if book := book_in(path.parent):
                books.append(book)
        except (OSError, ValueError) as error:
            diagnostics.failure("library", "book not read", error, folder=path.parent.name)
    return sorted(books, key=lambda book: (book.position, book.title.lower()))


def move_book(book: Book, direction: int) -> bool:
    """Put it one place up (-1) or down (1). False when it is at that end already.

    The first move numbers the whole library; after that only the two that change places are
    saved.
    """
    books = list_books()
    place = books.index(book)
    target = place + direction
    if not 0 <= target < len(books):
        return False
    books[place], books[target] = books[target], books[place]
    for number, other in enumerate(books, start=1):
        if other.position != number:
            other.position = number
            other.save()
    return True


def create_book(folder: str, title: str, source: str, kind: str = "book") -> Book:
    """A new book, or the one that is in this folder already.

    In a library that was put in order it goes to the end. At the front it would push aside
    what the reader placed there.
    """
    workspace = config.books_dir() / folder
    if there := book_in(workspace):
        return there
    last = max((other.position for other in list_books()), default=0)
    book = Book(workspace, title, source, kind, position=last + 1 if last else 0)
    workspace.mkdir(exist_ok=True)
    book.set_finished(False)  # the mark of an older book, if deleting that left something
    book.save()
    _in_use[workspace] = book
    diagnostics.write(
        "library", "book created", title=title, kind=kind, folder=folder, position=book.position
    )
    return book


def delete_book(book: Book) -> None:
    diagnostics.write("library", "book deleted", title=book.title, folder=book.workspace.name)
    book.deleted = True
    _in_use.pop(book.workspace, None)
    shutil.rmtree(book.workspace, ignore_errors=True)


def rename_series(name: str, new_name: str) -> None:
    """Give a series another name: its bank, and the books that belong to it."""
    series.rename_series(name, new_name)
    for book in list_books():
        if series.same_series(book.series, name):
            book.series = new_name
            book.save()
