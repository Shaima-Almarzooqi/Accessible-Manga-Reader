"""The pages that are done, to read while the rest comes in."""

import wx

from core import prompts
from core.app_settings import Settings
from core.library import Book
from core.texts import tr
from gui.fields import button


class ConvertedPages:
    """One page at a time, or all in one text when the reader chose that.

    One at a time, because adding to a text moves the caret away from under who reads it.
    For the same reason a page that comes in only changes the label, and what the check of a
    story corrects is there the next time a page is shown.
    """

    def __init__(self, panel: wx.Panel, sizer: wx.Sizer, book: Book, settings: Settings) -> None:
        self.book = book
        self.settings = settings
        self.one_by_one = settings["converted_pages_one_page"]
        self._known: set[int] = set()
        self._shown: int | None = None
        self.label = wx.StaticText(panel, label=tr("processing-converted-pages"))
        sizer.Add(self.label, 0, wx.LEFT, 8)
        self.field = wx.TextCtrl(panel, style=wx.TE_MULTILINE | wx.TE_READONLY, size=(560, 200))
        sizer.Add(self.field, 2, wx.EXPAND | wx.ALL, 8)
        if self.one_by_one:
            row = wx.BoxSizer(wx.HORIZONTAL)
            row.Add(button(panel, tr("processing-previous-page"), self.previous), 0, wx.RIGHT, 6)
            row.Add(button(panel, tr("processing-next-page"), self.next), 0)
            sizer.Add(row, 0, wx.LEFT | wx.BOTTOM, 8)
        self.take_in()

    def take_in(self) -> None:
        """Add the pages that were read since the last time."""
        done = [page for page in self.book.wanted_pages if page in self.book.scripts]
        new = [page for page in done if page not in self._known]
        self._known.update(new)
        if not new:
            return
        if not self.one_by_one:
            self.field.AppendText("".join(f"{self._text(page)}\n" for page in new))
        elif self._shown is None:
            self._show(min(self._known))
        else:
            self._update_label(self._shown)

    def _text(self, page: int) -> str:
        script = self.book.scripts[page]
        if not self.book.shows_labels(self.settings["show_panel_labels"]):
            script = prompts.strip_panel_labels(script)
        return tr("processing-page", number=page, page_count=self.book.page_count, script=script)

    def _show(self, page: int) -> None:
        self._shown = page
        self.field.SetValue(self._text(page))
        self.field.SetInsertionPoint(0)
        self._update_label(page)

    def _update_label(self, page: int) -> None:
        place = sorted(self._known).index(page) + 1
        self.label.SetLabel(
            tr(
                "processing-converted-pages-showing-page",
                showing=page,
                position=place,
                order=len(self._known),
            )
        )

    def next(self) -> None:
        self._move(1)

    def previous(self) -> None:
        self._move(-1)

    def _move(self, step: int) -> None:
        pages = sorted(self._known)
        place = pages.index(self._shown) + step if self._shown is not None else -1
        if not 0 <= place < len(pages):
            wx.Bell()
            return
        self._show(pages[place])
        self.field.SetFocus()
