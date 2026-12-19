"""What a reader can do with the book that is open, besides reading it."""

from typing import TYPE_CHECKING

import wx

from core import diagnostics
from core.exporting import language_of, web
from core.importing import add_images
from core.texts import tr
from gui import busy
from gui.ask_dialog import AskDialog
from gui.exporting import export_menu
from gui.file_types import IMAGES
from gui.html_view import show_html_view
from gui.messages import ask, complain, tell
from gui.processing import start_processing
from gui.reprocess_dialog import clear_pages

if TYPE_CHECKING:
    from .window import ReaderFrame


class Work:
    def __init__(self, window: "ReaderFrame") -> None:
        self.window = window
        self.book, self.settings = window.book, window.settings

    def ask(self) -> None:
        """Ask a model something about the page that is open."""
        if not self.book.has_page_images():
            tell(self.window, tr("reader-asking-needs-original-page"), tr("common-ask-about-page"))
            return
        page = self.window.pages.here.page
        dialog = AskDialog(self.window, self.book, self.settings, page)
        dialog.ShowModal()
        dialog.Destroy()
        self.window.pages.field.SetFocus()

    # Having pages read by a model.

    def reprocess(self) -> None:
        """Proposes the page that is open: seeing that it is wrong is the usual reason."""
        if cleared := clear_pages(
            self.window, self.book, self.settings, self.window.pages.here.page
        ):
            self._start(None if cleared.whole else cleared.pages)
            self.window.refresh_library()

    def _start(self, pages: list[int] | None) -> None:
        """In a window of its own, so this text can be read meanwhile."""
        start_processing(
            self.window, self.book, self.settings, pages, lambda _read_now: self._show_result()
        )

    def _show_result(self) -> None:
        if self.window:  # it can be closed by now, and then the library still shows it
            self.window.pages.reload()
            self.window.bar.refresh()
        self.window.refresh_library()

    def add_pages(self) -> None:
        """Only a book of images can grow. An archive or PDF is what it is."""
        if busy.this_book(self.window, self.book):
            return
        dialog = wx.FileDialog(
            self.window,
            tr("reader-import-more-image-files"),
            wildcard=IMAGES,
            style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST | wx.FD_MULTIPLE,
        )
        paths = dialog.GetPaths() if dialog.ShowModal() == wx.ID_OK else []
        dialog.Destroy()
        if not paths:
            return
        title = tr("reader-import-more-pages-title")
        first = self.book.page_count + 1
        try:
            added = add_images(self.book, paths)
        except Exception as error:  # noqa: BLE001 an image can be broken in many ways
            diagnostics.failure("library", "pages not added", error)
            complain(self.window, tr("reader-those-images-could-not", error=error), title)
            return
        last = self.book.page_count
        question = tr("reader-pages-added", added=added, first_new=first, page_count=last)
        if ask(self.window, question, title):
            self._start(list(range(first, last + 1)))
        self._show_result()

    # Other ways to read it.

    def show_html(self) -> None:
        language = language_of(self.book, self.settings)
        html = web.build(self.book, self.window.pages.labels, language)
        title = tr("reader-html-view-of", title=self.book.title or "Book")
        show_html_view(self.window, title, html, f"{self.book.title or 'book'}.html")

    def export_menu(self) -> wx.Menu:
        return export_menu(self.window, lambda: self.book, lambda: self.settings)

    def offer_exports(self) -> None:
        """The button, with the same list as the Book menu."""
        menu = self.export_menu()
        self.window.PopupMenu(menu)
        menu.Destroy()
