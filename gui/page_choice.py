"""Choosing pages of a book: all of them, some, or the one that is open."""

from collections.abc import Callable, Mapping

import wx

from core import library
from core.library import Book
from core.texts import tr


class PageChoice:
    """A choice, with the first and the last page below it.

    The two numbers can always be reached. Windows skips a field that is disabled, and a
    screen reader says nothing of what is in it. So they follow the choice, and typing in one
    chooses the range.
    """

    def __init__(
        self,
        panel: wx.Panel,
        sizer: wx.Sizer,
        label: str,
        scopes: Mapping[str, str],
        book: Book,
        current_page: int,
        on_change: Callable[[], object] = lambda: None,
    ) -> None:
        """scopes: what library.range_for_scope can be asked, each with its label. The first
        one is chosen."""
        self.book = book
        self.current_page = current_page
        self.on_change = on_change
        self._scopes = list(scopes)
        self.box = wx.RadioBox(
            panel,
            label=label,
            choices=list(scopes.values()),
            majorDimension=1,
            style=wx.RA_SPECIFY_COLS,
        )
        self.box.Bind(wx.EVT_RADIOBOX, self._on_scope)
        sizer.Add(self.box, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 10)
        row = wx.BoxSizer(wx.HORIZONTAL)
        self.first = self._add_number(panel, row, tr("common-from-page"), space=16)
        self.last = self._add_number(panel, row, tr("common-to-page"), space=0)
        sizer.Add(row, 0, wx.ALL, 10)
        self._follow()

    def _add_number(self, panel: wx.Panel, row: wx.BoxSizer, label: str, space: int) -> wx.SpinCtrl:
        row.Add(wx.StaticText(panel, label=label), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        number = wx.SpinCtrl(panel, min=1, max=self.book.page_count)
        number.Bind(wx.EVT_TEXT, self._on_number)
        number.Bind(wx.EVT_SPINCTRL, self._on_number)
        row.Add(number, 0, wx.RIGHT, space)
        return number

    @property
    def scope(self) -> str:
        return self._scopes[self.box.GetSelection()]

    @property
    def pages(self) -> list[int]:
        """Typed the wrong way round, it is clear what is meant."""
        first, last = sorted((self.first.GetValue(), self.last.GetValue()))
        return list(range(first, last + 1))

    def _follow(self) -> None:
        first, last = library.range_for_scope(self.scope, self.current_page, self.book.page_count)
        self.first.SetValue(first)
        self.last.SetValue(last)

    def _on_scope(self, event: wx.CommandEvent) -> None:
        self._follow()
        self.on_change()
        event.Skip()

    def _on_number(self, event: wx.CommandEvent) -> None:
        """Only for what is typed: a number that is set from here gives no event."""
        self.box.SetSelection(self._scopes.index("range"))
        self.on_change()
        event.Skip()
