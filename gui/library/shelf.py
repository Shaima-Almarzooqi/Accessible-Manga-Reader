"""Keeping the library in order: naming, moving, marking and removing books."""

from typing import TYPE_CHECKING

import wx

from core import library
from core.texts import tr
from gui import busy
from gui.messages import ask, ask_text, complain, tell

if TYPE_CHECKING:
    from .window import MainFrame


class Shelf:
    """What the reader changes about the books that are selected."""

    def __init__(self, window: "MainFrame") -> None:
        self.window = window
        self.list = window.book_list

    def rename(self) -> None:
        book = self.list.the_one()
        if not book:
            return
        title = ask_text(
            self.window, tr("library-new-title"), tr("library-rename-book"), book.title
        )
        if title:
            book.title = title
            book.save()
            self.list.reload(select=book)

    def move_up(self) -> None:
        self._move(-1)

    def move_down(self) -> None:
        self._move(1)

    def _move(self, direction: int) -> None:
        book = self.list.the_one()
        if not book:
            return
        if not library.move_book(book, direction):
            # Already at the end. Who holds the key to get there needs no window about it.
            wx.Bell()
            return
        # Selecting the book again is what reads out where it is now.
        self.list.reload(select=book)
        self.list.SetFocus()

    def toggle_finished(self) -> None:
        book = self.list.the_one()
        if not book:
            return
        wanted = not book.finished
        became = book.set_finished(wanted)
        # Selecting the book again reads out its line, and so the mark.
        self.list.reload(select=book)
        self.list.SetFocus()
        if became != wanted:
            complain(self.window, tr("library-mark-could-not-saved"))

    def free_space(self) -> None:
        """Remove the page images of a book that is read; its text stays."""
        book = self.list.the_one()
        if not book or busy.this_book(self.window, book):
            return
        title = tr("library-free-up-space")
        if not book.has_page_images():
            tell(self.window, tr("library-books-page-images-have"), title)
            return
        if not book.is_complete():
            tell(self.window, tr("library-not-fully-processed-yet", title=book.title), title)
            return
        size = f"{book.page_images_size() / 1024**2:.1f}"
        question = tr("library-remove-stored-page-images", title=book.title, size_mb=size)
        if unread := [page for page in book.left_out if page not in book.scripts]:
            question += "\n\n" + tr("library-left-out-unread", count=len(unread))
        if ask(self.window, question, title):
            book.delete_page_images()
            tell(self.window, tr("library-removed-mb", size_mb=size), title)

    def delete(self) -> None:
        books = self.list.selected()
        if not books:
            tell(self.window, tr("library-select-at-least-item"))
            return
        if any(busy.this_book(self.window, book) for book in books):
            return
        if len(books) > 1:
            question = tr("library-remove-these-items-all", selected=len(books))
        elif books[0].source_kind == "images":
            question = tr("library-remove-images", title=books[0].title)
        elif books[0].source_kind == "folder":
            question = tr("library-remove-folder", title=books[0].title)
        else:
            question = tr("library-remove-book", title=books[0].title)
        if ask(self.window, question, tr("library-remove-from-library"), danger=True):
            above = self.list.just_above()
            for book in books:
                library.delete_book(book)
            self.list.reload(select=above)
            self.list.SetFocus()
