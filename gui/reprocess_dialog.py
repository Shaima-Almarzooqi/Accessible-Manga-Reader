"""Having pages read again that were read before."""

from typing import NamedTuple

import wx

from core.app_settings import Settings
from core.library import Book
from core.texts import tr

from . import busy
from .bases import Dialog
from .messages import ask, tell
from .page_choice import PageChoice
from .processing import has_key


class ReprocessDialog(Dialog):
    """Which pages: the one that is open, some, or all."""

    def __init__(self, parent: wx.Window | None, book: Book, current_page: int) -> None:
        super().__init__(parent, title=tr("common-reprocess-pages"))
        self.book = book
        self.pages: list[int] = []
        panel = wx.Panel(self)
        sizer = wx.BoxSizer(wx.VERTICAL)
        intro = wx.StaticText(
            panel,
            label=tr(
                "reprocess-choose-which-pages-send",
                title=book.name,
                page_count=book.page_count,
            ),
        )
        intro.Wrap(460)
        sizer.Add(intro, 0, wx.ALL, 10)
        scopes = {
            "current": tr("reprocess-page-page", current_page=current_page),
            "range": tr("common-page-range"),
            "whole": tr("common-whole-book"),
        }
        label = tr("reprocess-pages-reprocess")
        self.choice = PageChoice(panel, sizer, label, scopes, book, current_page)
        note = wx.StaticText(panel, label=tr("reprocess-pages-you-choose-replaced"))
        note.Wrap(460)
        sizer.Add(note, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        self.lay_out(panel, sizer, self.accept, ok_label=tr("reprocess-reprocess"))
        self.choice.box.SetFocus()

    @property
    def whole(self) -> bool:
        return self.choice.scope == "whole"

    def accept(self) -> None:
        question = tr(
            "reprocess-reprocess-whole-book-replaces", processed_count=self.book.processed_count()
        )
        title = tr("reprocess-reprocess-whole-book")
        if self.whole and not ask(self, question, title, danger=True):
            return
        self.pages = self.choice.pages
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
        pages = book.clear_pages(page for page in book.wanted_pages if page in pages)
        if not pages:
            tell(parent, tr("reprocess-not-read-yet"), title)
            return None
    book.save()
    return Cleared(pages, whole)
