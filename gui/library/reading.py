"""Reading a book: first by a model, then by the reader."""

from typing import TYPE_CHECKING

import wx

from core import library
from core.library import Book
from core.texts import tr
from gui import bank, busy, reading_options
from gui.messages import ask, tell
from gui.processing import has_key, start_processing
from gui.reader import ReaderFrame
from gui.reprocess_dialog import clear_pages

if TYPE_CHECKING:
    from .window import MainFrame


class Reading:
    """What gets the selected book read, and opens it."""

    def __init__(self, window: "MainFrame") -> None:
        self.window = window
        self.list = window.book_list

    # The reader.

    def read(self) -> None:
        book = self.list.the_one()
        if not book:
            return
        if not book.can_be_read():
            question = tr("library-has-not-been-processed", title=book.title)
            if ask(self.window, question, tr("library-not-processed-yet")):
                self.process()
        elif book.is_complete():
            self._open(book)
        else:
            answer = self._read_half_of(book)
            if answer == wx.ID_YES:
                self._open(book)
            elif answer == wx.ID_NO:
                self.process()

    def _read_half_of(self, book: Book) -> int:
        dialog = wx.MessageDialog(
            self.window,
            tr(
                "library-has-pages-processed-what",
                title=book.title,
                done=book.processed_count(),
                page_count=book.page_count,
            ),
            tr("library-partially-processed"),
            wx.YES_NO | wx.CANCEL | wx.ICON_QUESTION,
        )
        # A button that says what it does, instead of Yes and No.
        dialog.SetYesNoCancelLabels(
            tr("library-read-now"), tr("library-resume-processing"), tr("common-cancel")
        )
        answer = int(dialog.ShowModal())
        dialog.Destroy()
        return answer

    def _open(self, book: Book) -> None:
        ReaderFrame(self.window, book, self.window.settings).Show()

    # The model.

    def process(self, asked: bool = False) -> None:
        """Read the pages that are not read yet. asked: the options were just chosen."""
        book = self.list.the_one()
        if not book or busy.any_book(self.window):
            return
        if not has_key(self.window, self.window.settings):
            return
        if book.is_complete():
            tell(self.window, tr("library-book-already-fully-processed"))
        elif not book.has_page_images():
            tell(self.window, tr("library-has-unprocessed-pages-but", title=book.title))
        elif asked or self._options_settled(book):
            self._start(book)

    def _options_settled(self, book: Book) -> bool:
        """Asked once, before the first page: afterwards the style cannot change."""
        if book.processed_count() or not self.window.settings["show_reading_options"]:
            return True
        if not reading_options.show(
            self.window, book, self.window.settings, before_processing=True
        ):
            return False
        self.list.reload(select=book)
        return True

    def _start(self, book: Book, pages: list[int] | None = None) -> None:
        """In a window of its own, so another book can be read meanwhile."""

        def closed(read_now: bool) -> None:
            self.list.reload(select=book)
            if read_now:
                self._open(book)

        if start_processing(self.window, book, self.window.settings, pages, closed):
            self.list.reload(select=book)

    def reprocess(self) -> None:
        """Read pages again that were read before."""
        book = self.list.the_one()
        if not book:
            return
        if book.processed_count() == 0:
            self.process()
            return
        page = library.current_page_of(book)
        cleared = clear_pages(self.window, book, self.window.settings, page)
        if cleared:
            self.list.reload(select=book)
            if cleared.whole:
                self.process()
            else:
                self._start(book, cleared.pages)

    # What the model is told.

    def options(self) -> None:
        book = self.list.the_one()
        if not book or busy.this_book(self.window, book):
            return
        was_read = book.processed_count() > 0
        if not reading_options.show(self.window, book, self.window.settings):
            return
        self.list.reload(select=book)
        if was_read and not book.processed_count():
            # Another style cleared the pages, so they have to be read again.
            self.process(asked=True)

    def characters(self) -> None:
        """The character bank of the series. Asks which series, if the book has none."""
        book = self.list.the_one()
        if not book:
            return
        if not book.series:
            if busy.this_book(self.window, book):
                return
            if name := bank.choose_series(self.window, book):
                book.series = name
                book.save()
        if book.series:
            bank.edit_characters(self.window, book.series)
        self.list.SetFocus()
