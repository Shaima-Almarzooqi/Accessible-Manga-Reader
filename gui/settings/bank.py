"""The page with every series that has a character bank.

What happens here is done at once. Cancel does not take it back.
"""

import wx

from core import library, series
from core.texts import tr
from gui.character_bank import BooksDialog, CharactersDialog
from gui.fields import button
from gui.messages import ask, ask_text, tell


class BankPage(wx.Panel):
    def __init__(self, notebook: wx.Notebook) -> None:
        super().__init__(notebook)
        sizer = wx.BoxSizer(wx.VERTICAL)
        label = wx.StaticText(self, label=tr("settings-series-with-character-bank"))
        sizer.Add(label, 0, wx.ALL, 6)
        self.list = wx.ListBox(self, size=(-1, 150), style=wx.LB_SINGLE)
        sizer.Add(self.list, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 6)
        for text, press in (
            (tr("settings-characters-selected-series"), lambda: self._open(CharactersDialog)),
            (tr("settings-books-selected-series"), lambda: self._open(BooksDialog)),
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
        self.list.Set(
            [
                tr(
                    "settings-series-line",
                    name=bank["name"],
                    characters=bank["characters"],
                    pictures=bank["pictures"],
                )
                for bank in banks
            ]
        )
        if isinstance(select, str):
            select = [bank["name"] for bank in banks].index(select)
        if banks and select is not None:
            self.list.SetSelection(min(select, len(banks) - 1))

    def _selected(self) -> str | None:
        """The name of the selected series. None, after saying so, without one."""
        place = self.list.GetSelection()
        if place != wx.NOT_FOUND:
            return series.list_series()[place]["name"]
        tell(
            self.TopLevelParent,
            tr("settings-choose-series-from-list"),
            tr("common-character-bank"),
        )
        self.list.SetFocus()
        return None

    def _open(self, window: type[CharactersDialog] | type[BooksDialog]) -> None:
        name = self._selected()
        if name is None:
            return
        place = self.list.GetSelection()
        dialog = window(self.TopLevelParent, name)
        dialog.ShowModal()
        dialog.Destroy()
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
        if name is None:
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
        if name is None:
            return
        question = tr("settings-remove-character-bank-pictures", name=name)
        if ask(self.TopLevelParent, question, tr("settings-remove-series")):
            place = self.list.GetSelection()
            series.delete_series(name)
            self._show(select=place)
        self.list.SetFocus()
