"""The page with every series that has a character bank.

What happens here is done at once. Cancel does not take it back.
"""

from collections.abc import Callable

import wx

from core import library, series
from core.texts import tr
from gui import busy
from gui.bank import choose_books, edit_characters
from gui.fields import Lines, button
from gui.messages import ask, ask_text, tell


class BankPage(wx.Panel):
    def __init__(self, notebook: wx.Notebook) -> None:
        super().__init__(notebook)
        sizer = wx.BoxSizer(wx.VERTICAL)
        label = wx.StaticText(self, label=tr("settings-series-with-character-bank"))
        sizer.Add(label, 0, wx.ALL, 6)
        self.list = Lines(self, (-1, 150), tr("settings-choose-series-from-list"))
        sizer.Add(self.list, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 6)
        for text, press in (
            (tr("settings-characters-selected-series"), lambda: self._open(edit_characters)),
            (tr("settings-books-selected-series"), lambda: self._open(choose_books)),
            (tr("settings-add-series"), self.add),
            (tr("settings-rename-selected-series"), self.rename),
            (tr("settings-remove-selected-series"), self.remove),
        ):
            sizer.Add(button(self, text, press), 0, wx.LEFT | wx.TOP, 6)
        self.SetSizer(sizer)
        self._show()

    def _show(self, select: str | int | None = None) -> None:
        """Read the banks again, and select one by its name or place."""
        banks = series.list_series()
        if isinstance(select, str):
            select = [bank["name"] for bank in banks].index(select)
        self.list.show(
            [
                tr(
                    "settings-series-line",
                    name=bank["name"],
                    characters=bank["characters"],
                    pictures=bank["pictures"],
                )
                for bank in banks
            ],
            select,
        )

    def _selected(self) -> str | None:
        place = self.list.selected(tr("common-character-bank"))
        return None if place is None else series.list_series()[place]["name"]

    def _open(self, window: Callable[[wx.Window, str], None]) -> None:
        name = self._selected()
        if name is None:
            return
        place = self.list.GetSelection()
        window(self.TopLevelParent, name)
        self._show(select=place)
        self.list.SetFocus()

    def add(self) -> None:
        name = ask_text(
            self.TopLevelParent, tr("settings-series-name"), tr("settings-add-series-title")
        )
        if name:
            if series.slug(name) in [series.slug(bank["name"]) for bank in series.list_series()]:
                self._say_there_is(name)
            else:
                series.save_series(series.blank_series(name))
                self._show(select=name)
        self.list.SetFocus()

    def rename(self) -> None:
        name = self._selected()
        if name is None or busy.this_series(self.TopLevelParent, name):
            return
        new_name = ask_text(
            self.TopLevelParent, tr("settings-series-name"), tr("settings-rename-series"), name
        )
        if new_name and new_name != name:
            try:
                library.rename_series(name, new_name)
            except FileExistsError:
                self._say_there_is(new_name)
            else:
                self._show(select=new_name)
        self.list.SetFocus()

    def _say_there_is(self, name: str) -> None:
        tell(
            self.TopLevelParent, tr("settings-already-here", name=name), tr("common-character-bank")
        )

    def remove(self) -> None:
        name = self._selected()
        if name is None or busy.this_series(self.TopLevelParent, name):
            return
        question = tr("settings-remove-character-bank-pictures", name=name)
        if ask(self.TopLevelParent, question, tr("settings-remove-series")):
            place = self.list.GetSelection()
            series.delete_series(name)
            self._show(select=place)
        self.list.SetFocus()
