"""The characters of one series."""

import wx

from core import series
from core.series import Character
from core.texts import tr
from gui import busy
from gui.bases import Dialog
from gui.fields import Lines, button
from gui.messages import ask, ask_text, complain, tell

from .pictures import PicturesDialog


def _line(character: Character) -> str:
    key = "bank-character-described" if character["description"].strip() else "bank-character"
    return tr(key, name=character["name"], pictures=len(character["pictures"]))


class CharactersDialog(Dialog):
    """Works on a copy of the bank, which OK saves."""

    def __init__(self, parent: wx.Window | None, series_name: str) -> None:
        super().__init__(parent, title=tr("bank-character-bank", series_name=series_name))
        self.record = series.load_series(series_name)
        panel = wx.Panel(self)
        label = wx.StaticText(
            panel, label=tr("bank-characters-these-sent-ai", series_name=series_name)
        )
        self.list = Lines(panel, (460, 170), tr("bank-choose-character-from-list"))
        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.Add(label, 0, wx.ALL, 8)
        sizer.Add(self.list, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)
        for text, press in (
            (tr("bank-add-character"), self.add),
            (tr("bank-edit-selected-character"), self.edit),
            (tr("bank-pictures-selected-character"), self.open_pictures),
            (tr("bank-remove-selected-character"), self.remove),
        ):
            sizer.Add(button(panel, text, press), 0, wx.LEFT | wx.TOP, 8)
        self.lay_out(panel, sizer, self.save)
        self._show(0)

    def _show(self, select: int) -> None:
        self.list.show([_line(character) for character in self.record["characters"]], select)
        self.list.SetFocus()

    def _selected(self) -> tuple[int, Character] | None:
        place = self.list.selected(tr("common-character-bank"))
        return None if place is None else (place, self.record["characters"][place])

    def _ask(self, title: str, name: str = "", description: str = "") -> tuple[str, str] | None:
        """A name, and a description that can be empty. None when the reader thinks better of it."""
        new_name = ask_text(self, tr("bank-name"), title, name)
        if not new_name:
            return None
        question = tr("bank-describe-few-words-optional", got_name=new_name)
        new_description = ask_text(self, question, title, description)
        return None if new_description is None else (new_name, new_description)

    def _is_somebody_else(self, name: str, than: Character | None = None) -> bool:
        """True, after saying so, when the series has this person. Of two with one name, the
        pictures of the one would open for the other."""
        found = series.find_character(self.record, name)
        if found is None or found is than:
            return False
        tell(self, tr("bank-already-series", name=name), tr("common-character-bank"))
        return True

    def add(self) -> None:
        typed = self._ask(tr("bank-add-character-title"))
        if typed and not self._is_somebody_else(typed[0]):
            series.set_character(self.record, *typed, chosen_by_reader=True)
            self._show(len(self.record["characters"]) - 1)
        self.list.SetFocus()

    def edit(self) -> None:
        if not (selected := self._selected()):
            return
        place, character = selected
        typed = self._ask(tr("bank-edit-character"), character["name"], character["description"])
        if typed and not self._is_somebody_else(typed[0], than=character):
            character["name"], character["description"] = typed
            # How every later volume will read. A fuller name in one of those must not undo it.
            character["chosen_by_reader"] = True
            self._show(place)
        self.list.SetFocus()

    def open_pictures(self) -> None:
        if not (selected := self._selected()):
            return
        place, character = selected
        dialog = PicturesDialog(self, self.record, character["name"])
        dialog.ShowModal()
        dialog.Destroy()
        self._show(place)

    def remove(self) -> None:
        if not (selected := self._selected()):
            return
        place, character = selected
        question = tr("bank-remove-from-series", name=character["name"])
        if ask(self, question, tr("bank-remove-character")):
            self.record["characters"].remove(character)
            self._show(place)
        self.list.SetFocus()

    def save(self) -> None:
        try:
            series.save_series(self.record)
        except OSError as error:
            complain(self, tr("common-could-not-save", error=error), tr("common-character-bank"))
            return
        self.EndModal(wx.ID_OK)


def edit_characters(parent: wx.Window | None, series_name: str) -> None:
    """Open the window, unless a run has this bank open."""
    if busy.this_series(parent, series_name):
        return
    dialog = CharactersDialog(parent, series_name)
    dialog.ShowModal()
    dialog.Destroy()
