"""Which books belong to one series."""

import wx

from core import library, series
from core.library import Book
from core.texts import tr
from gui import busy
from gui.bases import Dialog


class BooksDialog(Dialog):
    """The whole library to tick off, so a series can be put together in one go."""

    def __init__(self, parent: wx.Window | None, series_name: str) -> None:
        super().__init__(parent, title=tr("bank-books", series_name=series_name))
        self.series_name = series_name
        self.books: list[Book] = library.list_books()
        panel = wx.Panel(self)
        label = wx.StaticText(panel, label=tr("bank-books-button", series_name=series_name))
        self.list = wx.CheckListBox(
            panel, size=(420, 220), choices=[self._line(book) for book in self.books]
        )
        self.list.SetCheckedItems(
            [place for place, book in enumerate(self.books) if self._is_in(book)]
        )
        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.Add(label, 0, wx.ALL, 8)
        sizer.Add(self.list, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)
        self.lay_out(panel, sizer, self.save)
        self.list.SetFocus()

    def _is_in(self, book: Book) -> bool:
        return series.same_series(book.series, self.series_name)

    def _line(self, book: Book) -> str:
        """Says it when a book is in another series: ticking it takes it out of there."""
        title = str(book.title or tr("common-untitled"))
        if book.series and not self._is_in(book):
            return tr("bank-book-in-series", title=title, current=book.series)
        return title

    def save(self) -> None:
        changed = []
        for place, book in enumerate(self.books):
            if self.list.IsChecked(place):
                if book.series != self.series_name:
                    changed.append((book, self.series_name))
            elif self._is_in(book):
                changed.append((book, ""))
        if any(busy.this_book(self, book) for book, _name in changed):
            return
        for book, name in changed:
            book.series = name
            book.save()
        self.EndModal(wx.ID_OK)


def choose_books(parent: wx.Window | None, series_name: str) -> None:
    dialog = BooksDialog(parent, series_name)
    dialog.ShowModal()
    dialog.Destroy()
