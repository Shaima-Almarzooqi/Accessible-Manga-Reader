"""Having pages read again that were read before."""

from typing import NamedTuple

import wx

from core import library
from core.app_settings import Settings
from core.library import Book
from core.texts import tr

from . import busy
from .bases import Dialog
from .messages import ask, tell
from .processing import has_key

THIS_PAGE, A_RANGE, THE_WHOLE_BOOK = range(3)
# What library.range_for_scope calls them.
_SCOPES = {THIS_PAGE: "current", A_RANGE: "range", THE_WHOLE_BOOK: "whole"}


class ReprocessDialog(Dialog):
    """Which pages: the one that is open, some, or all.

    The two numbers can always be reached. Windows skips a field that is disabled, and a
    screen reader says nothing of what is in it. So they follow the choice, and typing in one
    chooses the range.
    """

    def __init__(self, parent: wx.Window | None, book: Book, current_page: int) -> None:
        super().__init__(parent, title=tr("common-reprocess-pages"))
        self.book = book
        self.current_page = current_page
        self.pages: list[int] = []
        self._following = False
        panel = wx.Panel(self)
        intro = wx.StaticText(
            panel,
            label=tr(
                "reprocess-choose-which-pages-send",
                title=book.title or "book",
                page_count=book.page_count,
            ),
        )
        intro.Wrap(460)
        self.scope = wx.RadioBox(
            panel,
            label=tr("reprocess-pages-reprocess"),
            choices=[
                tr("reprocess-page-page", current_page=current_page),
                tr("common-page-range"),
                tr("common-whole-book"),
            ],
            majorDimension=1,
            style=wx.RA_SPECIFY_COLS,
        )
        self.scope.Bind(wx.EVT_RADIOBOX, self._on_scope)
        row = wx.BoxSizer(wx.HORIZONTAL)
        self.first = self._add_number(panel, row, tr("common-from-page"), space=16)
        self.last = self._add_number(panel, row, tr("common-to-page"), space=0)
        note = wx.StaticText(panel, label=tr("reprocess-pages-you-choose-replaced"))
        note.Wrap(460)
        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.Add(intro, 0, wx.ALL, 10)
        sizer.Add(self.scope, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 10)
        sizer.Add(row, 0, wx.ALL, 10)
        sizer.Add(note, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        self.lay_out(panel, sizer, self.accept, ok_label=tr("reprocess-reprocess"))
        self.scope.SetFocus()

    def _add_number(self, panel: wx.Panel, row: wx.BoxSizer, label: str, space: int) -> wx.SpinCtrl:
        row.Add(wx.StaticText(panel, label=label), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        number = wx.SpinCtrl(panel, min=1, max=self.book.page_count, initial=self.current_page)
        number.Bind(wx.EVT_TEXT, self._on_number)
        number.Bind(wx.EVT_SPINCTRL, self._on_number)
        row.Add(number, 0, wx.RIGHT, space)
        return number

    @property
    def whole(self) -> bool:
        return bool(self.scope.GetSelection() == THE_WHOLE_BOOK)

    def _on_scope(self, event: wx.CommandEvent) -> None:
        scope = _SCOPES[self.scope.GetSelection()]
        first, last = library.range_for_scope(scope, self.current_page, self.book.page_count)
        self._following = True
        self.first.SetValue(first)
        self.last.SetValue(last)
        self._following = False
        event.Skip()

    def _on_number(self, event: wx.CommandEvent) -> None:
        if not self._following:
            self.scope.SetSelection(A_RANGE)
        event.Skip()

    def accept(self) -> None:
        question = tr(
            "reprocess-reprocess-whole-book-replaces", processed_count=self.book.processed_count()
        )
        title = tr("reprocess-reprocess-whole-book")
        if self.whole and not ask(self, question, title, danger=True):
            return
        # Typed the wrong way round, it is clear what is meant.
        first, last = sorted((self.first.GetValue(), self.last.GetValue()))
        self.pages = list(range(first, last + 1))
        self.EndModal(wx.ID_OK)


class Cleared(NamedTuple):
    pages: list[int]
    whole: bool


def clear_pages(
    parent: wx.Window, book: Book, settings: Settings, current_page: int
) -> Cleared | None:
    """Ask which pages to read again, and forget what they said. None when nothing changed.

    The character notes stay when it is only some pages: in the middle of a book a model has
    to know the cast.
    """
    title = tr("common-reprocess-pages")
    if busy.this_book(parent, book) or busy.any_book(parent) or not has_key(parent, settings):
        return None
    if not book.has_page_images():
        tell(parent, tr("reprocess-needs-images", title=book.title), title)
        return None
    dialog = ReprocessDialog(parent, book, current_page)
    chosen = dialog.ShowModal() == wx.ID_OK
    pages, whole = dialog.pages, dialog.whole
    dialog.Destroy()
    if not chosen:
        return None
    if whole:
        book.start_over()
    else:
        pages = book.clear_pages(pages)
        if not pages:
            tell(parent, tr("reprocess-not-read-yet"), title)
            return None
    book.save()
    return Cleared(pages, whole)
