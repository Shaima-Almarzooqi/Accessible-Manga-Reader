"""Which series a book belongs to."""

import wx

from core import series
from core.library import Book
from core.texts import tr
from gui import keys
from gui.bases import Dialog
from gui.messages import tell


class ChooseSeriesDialog(Dialog):
    """One that is saved already, or a new one.

    Who types the name for every book soon has two banks for one series. So the saved ones
    come first, and a suggestion that is one of those, however it is spelled, selects it.
    """

    def __init__(self, parent: wx.Window | None, suggested: str = "") -> None:
        super().__init__(parent, title=tr("common-character-bank"))
        self.series_name = ""
        names = [bank["name"] for bank in series.list_series()]
        panel = wx.Panel(self)
        list_label = wx.StaticText(panel, label=tr("bank-series-book-belongs"))
        self.list = wx.ListBox(panel, size=(360, 150), style=wx.LB_SINGLE, choices=names)
        field_label = wx.StaticText(panel, label=tr("bank-or-type-new-series"))
        self.typed = wx.TextCtrl(panel, size=(360, -1))
        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.Add(list_label, 0, wx.ALL, 8)
        sizer.Add(self.list, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)
        sizer.Add(field_label, 0, wx.LEFT | wx.TOP, 8)
        sizer.Add(self.typed, 0, wx.EXPAND | wx.ALL, 8)
        self.lay_out(panel, sizer, self.accept)

        place = series.index_of_series(names, suggested)
        if place is None:
            self.typed.SetValue(suggested)
            self.typed.SetFocus()
        else:
            self.list.SetSelection(place)
            self.list.SetFocus()

    def accept(self) -> None:
        self.series_name = self.typed.GetValue().strip() or self.list.GetStringSelection()
        if self.series_name:
            self.EndModal(wx.ID_OK)
            return
        tell(self, tr("bank-choose-series-or-type"), tr("common-character-bank"))
        self.list.SetFocus()

    def on_char_hook(self, event: wx.KeyEvent) -> None:
        """Enter in the list or the field accepts: neither has a use of its own for it."""
        on_a_button = isinstance(wx.Window.FindFocus(), wx.Button)
        if event.GetKeyCode() in keys.ENTER_KEYS and not on_a_button:
            self.accept()
        else:
            super().on_char_hook(event)


def choose_series(parent: wx.Window | None, book: Book) -> str:
    """The name of the series, or "" when cancelled."""
    dialog = ChooseSeriesDialog(parent, series.suggested_series_name(book))
    name = dialog.series_name if dialog.ShowModal() == wx.ID_OK else ""
    dialog.Destroy()
    return name
