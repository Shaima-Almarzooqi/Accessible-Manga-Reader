"""Reading a book: first by a model, then by the reader."""

from typing import TYPE_CHECKING

import wx

from core import library
from core.library import Book
from core.services import api_keys
from core.texts import tr
from gui import busy, character_bank, reading_options
from gui.messages import ask, tell
from gui.processing_dialog import start_processing
from gui.reader_frame import ReaderFrame
from gui.reprocess_dialog import SCOPE_WHOLE_BOOK, ReprocessDialog

if TYPE_CHECKING:
    from .window import MainFrame


class Reading:
    """What gets the selected book read, and opens it."""

    def __init__(self, window: "MainFrame") -> None:
        self.window = window
        self.list = window.book_list

    def has_key(self) -> bool:
        settings = self.window.settings
        return bool(api_keys.for_service(settings, settings["provider"]))

    # The reader.

    def read(self) -> None:
        book = self.list.the_one()
        if not book:
            return
        if book.processed_count() == 0:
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

    def process(self) -> None:
        """Read the pages that are not read yet."""
        book = self.list.the_one()
        if not book or busy.any_book(self.window):
            return
        if not self.has_key():
            tell(self.window, tr("library-enter-api-key-settings"), tr("library-api-key-required"))
        elif book.is_complete():
            tell(self.window, tr("library-book-already-fully-processed"))
        elif not book.has_page_images():
            tell(self.window, tr("library-has-unprocessed-pages-but", title=book.title))
        elif self._options_settled(book):
            self._start(book)

    def _options_settled(self, book: Book) -> bool:
        """Asked once, before the first page: afterwards the style cannot change."""
        if book.processed_count() or not self.window.settings["show_reading_options"]:
            return True
        if not reading_options.show(self.window, book, before_processing=True):
            return False
        self.list.reload(select=book)
        return True

    def _start(self, book: Book, pages: list[int] | None = None) -> None:
        """In a window of its own, so another book can be read meanwhile."""

        def closed(_result: object, read_now: bool) -> None:
            self.list.reload(select=book)
            if read_now:
                self._open(book)

        settings = library.processing_settings(book, self.window.settings)
        if start_processing(self.window, book, settings, pages=pages, on_finished=closed):
            self.list.reload(select=book)

    def reprocess(self) -> None:
        """Read pages again that were read before."""
        book = self.list.the_one()
        if not book or busy.this_book(self.window, book) or busy.any_book(self.window):
            return
        if not book.has_page_images():
            tell(
                self.window,
                tr("library-has-no-stored-page", title=book.title),
                tr("common-reprocess-pages"),
            )
        elif book.processed_count() == 0:
            self.process()
        elif not self.has_key():
            tell(
                self.window,
                tr("library-enter-api-key-settings-first"),
                tr("library-api-key-required"),
            )
        else:
            dialog = ReprocessDialog(self.window, book, current_page=library.current_page_of(book))
            chosen = dialog.ShowModal() == wx.ID_OK
            scope, pages = dialog.scope, list(dialog.pages)
            dialog.Destroy()
            if chosen and scope == SCOPE_WHOLE_BOOK:
                self._read_all_again(book)
            elif chosen:
                self._read_again(book, pages)

    def _read_all_again(self, book: Book) -> None:
        book.scripts = {}
        book.character_notes = ""
        book.script_style = ""
        book.save()
        self.list.reload(select=book)
        self.process()

    def _read_again(self, book: Book, pages: list[int]) -> None:
        """The character notes stay: in the middle of a book a model needs to know the cast."""
        cleared = book.clear_pages(pages)
        if not cleared:
            tell(self.window, tr("library-those-pages-have-not"), tr("common-reprocess-pages"))
            return
        book.save()
        self.list.reload(select=book)
        self._start(book, cleared)

    # What the model is told.

    def options(self) -> None:
        book = self.list.the_one()
        if not book or busy.this_book(self.window, book):
            return
        before = library.script_style_of(book)
        if not reading_options.show(self.window, book):
            return
        self.list.reload(select=book)
        if before and library.script_style_of(book) != before:
            # Another style cleared the pages, so they have to be read again.
            self.process()

    def characters(self) -> None:
        """The character bank of the series. Asks which series, if the book has none."""
        book = self.list.the_one()
        if not book:
            return
        if not book.series and (name := character_bank.choose_series(self.window, book)):
            book.series = name
            book.save()
        if book.series:
            dialog = character_bank.CharactersDialog(self.window, book.series)
            dialog.ShowModal()
            dialog.Destroy()
        self.list.SetFocus()
