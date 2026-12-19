"""Going through the text of a book."""

from typing import TYPE_CHECKING

import wx

from core import app_settings, config
from core.book_view import VIEWS, Place, WholeBook
from core.texts import tr
from gui.messages import ask_text, tell

if TYPE_CHECKING:
    from .window import ReaderFrame


class Pages:
    """The text on the screen, and the place in the book.

    After every move the focus is in the text, with the caret where reading goes on. Page by
    page that is a first line that says where you are.
    """

    def __init__(self, window: "ReaderFrame", field: wx.TextCtrl) -> None:
        self.window = window
        self.book, self.settings = window.book, window.settings
        self.field = field
        self.labels = self._labels_wanted()
        self._show_as(
            self.settings["reader_view"], Place(self.book.last_page, self.book.last_panel)
        )
        if isinstance(self.view, WholeBook):
            # On another page it is from before pages were left out, or from another view.
            caret = min(self.book.last_position, field.GetLastPosition())
            if self.view.page_at(caret) == self.here.page:
                self._put_caret(caret)

    def _labels_wanted(self) -> bool:
        return self.book.shows_labels(self.settings["show_panel_labels"])

    def reload(self) -> None:
        """Take the text from the book again. The reader stays at the same line, or goes to the
        start of the page when it is another text now."""
        old, here, caret = self.view, self.here, self.field.GetInsertionPoint()
        self.labels = self._labels_wanted()
        self._show_as(self.mode, here)
        if not self.view.same_page(old, here.page):
            self._go(Place(here.page))
        elif isinstance(self.view, WholeBook) and isinstance(old, WholeBook):
            self._put_caret(caret + self.view.starts[here.page] - old.starts[here.page])

    def _show_as(self, mode: str, place: Place) -> None:
        self.mode = mode
        self.view = VIEWS[mode](self.book, self.labels)
        if isinstance(self.view, WholeBook):
            self.field.SetValue(self.view.text(place))
            self.window.SetTitle(self._title())
        self._go(place)

    def _title(self, header: str = "") -> str:
        where = f" ({header})" if header else ""
        return f"{self.book.name}{where} - {config.APP_NAME}"

    # Where the reader is.

    @property
    def here(self) -> Place:
        if isinstance(self.view, WholeBook):
            return Place(self.view.page_at(self.field.GetInsertionPoint()))
        return self._place

    def _go(self, place: Place | None) -> None:
        if place is None:
            wx.Bell()
            return
        place = self.view.nearest(place)
        self._place = place
        if isinstance(self.view, WholeBook):
            self._put_caret(self.view.starts.get(place.page, 0))
        else:
            self.field.SetValue(self.view.text(place))
            self.field.SetInsertionPoint(0)
            self.window.SetTitle(self._title(self.view.header(place)))
        self.field.SetFocus()

    def _put_caret(self, offset: int) -> None:
        self.field.SetInsertionPoint(offset)
        self.field.ShowPosition(offset)

    def leave(self) -> None:
        """Keep the place with the book, for the next time."""
        self.book.last_page, self.book.last_panel = self.here
        if isinstance(self.view, WholeBook):
            self.book.last_position = self.field.GetInsertionPoint()

    # Moving.

    def next(self) -> None:
        self._go(self.view.after(self.here))

    def previous(self) -> None:
        """In the whole book first back to the start of this page."""
        here = self.here
        if isinstance(self.view, WholeBook):
            start = self.view.starts[here.page]
            if not self.view.before(here) or self.field.GetInsertionPoint() > start:
                self._go(here)
                return
        self._go(self.view.before(here))

    def first(self) -> None:
        self._go(Place(1))

    def last(self) -> None:
        self._go(Place(self.book.page_count))

    def go_to(self) -> None:
        title = tr("reader-go-page-title")
        question = tr("reader-page-number", page_count=self.book.page_count)
        typed = ask_text(self.window, question, title)
        if typed is None:
            return
        page = int(typed) if typed.isdecimal() else 0
        self.reload()  # it can have been left out or brought back while this was open
        if page in self.book.wanted_pages:
            self._go(Place(page))
        elif page in self.book.pages:
            tell(self.window, tr("reader-page-left-out", page=page), title)
        else:
            tell(self.window, tr("reader-no-such-page", typed=typed), title)

    def find(self) -> None:
        """From the caret on, and from the start of the book when there is no more."""
        title = tr("reader-find-title")
        if not isinstance(self.view, WholeBook):
            tell(self.window, tr("reader-find-searches-whole-book"), title)
            return
        dialog = wx.TextEntryDialog(self.window, tr("reader-find-text"), title)
        wanted = dialog.GetValue() if dialog.ShowModal() == wx.ID_OK else ""
        dialog.Destroy()
        if not wanted:
            return
        found = self.view.find(wanted, after=self.field.GetInsertionPoint())
        if not found:
            tell(self.window, tr("reader-was-not-found", needle=wanted), title)
            return
        self._put_caret(found[0])
        self.field.SetSelection(*found)

    # Another way to show it.

    def show_as(self, mode: str) -> None:
        if mode != self.mode:
            self.settings["reader_view"] = mode
            app_settings.save(self.settings)
            self._show_as(mode, Place(self.here.page))

    def can_have_labels(self) -> bool:
        return self.book.style != "story"

    def toggle_labels(self) -> None:
        if not self.can_have_labels():
            wx.Bell()
            return
        self.labels = not self.labels
        self.settings["show_panel_labels"] = self.labels
        app_settings.save(self.settings)
        self._show_as(self.mode, self.here)
