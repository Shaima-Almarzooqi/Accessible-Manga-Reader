"""The pictures of one character.

Each is listed by what is said about it and where it is from. Somebody who cannot see it has
only that line to notice that it is of the wrong person; a file name would say nothing.
"""

import shutil
from pathlib import Path

import wx

from core import series
from core.series import Picture, Series
from core.texts import tr
from gui.bases import Dialog
from gui.fields import Lines, button
from gui.file_types import file_type
from gui.messages import ask, ask_text, complain


class PicturesDialog(Dialog):
    """Changes the bank it is given. Saving that is for who opened it."""

    def __init__(self, parent: wx.Window | None, record: Series, character_name: str) -> None:
        super().__init__(parent, title=tr("bank-pictures", character_name=character_name))
        self.record = record
        self.character_name = character_name
        panel = wx.Panel(self)
        label = wx.StaticText(
            panel, label=tr("bank-pictures-first-sent-ai", character_name=character_name)
        )
        self.list = Lines(panel, (460, 150), tr("bank-choose-picture-from-list"))
        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.Add(label, 0, wx.ALL, 8)
        sizer.Add(self.list, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)
        for text, press in (
            (tr("bank-add-picture"), self.add),
            (tr("bank-put-in-front"), self.put_in_front),
            (tr("bank-remove-selected-picture"), self.remove),
        ):
            sizer.Add(button(panel, text, press), 0, wx.LEFT | wx.TOP, 8)
        self.lay_out(panel, sizer, lambda: self.EndModal(wx.ID_OK), cancel_label=None)
        self._show(0)

    @property
    def pictures(self) -> list[Picture]:
        character = series.find_character(self.record, self.character_name)
        return character["pictures"] if character else []

    def _show(self, select: int) -> None:
        self.list.show([series.describe_picture(picture) for picture in self.pictures], select)
        self.list.SetFocus()

    def _selected(self) -> int | None:
        return self.list.selected(tr("bank-picture-files"))

    def add(self) -> None:
        if picture := self._choose():
            description = ask_text(
                self, tr("bank-describe-picture-few-words"), tr("bank-add-picture-title")
            )
            if description is not None:
                self._copy(picture, description)
        self.list.SetFocus()

    def _choose(self) -> Path | None:
        dialog = wx.FileDialog(
            self,
            tr("bank-choose-picture"),
            wildcard=file_type(tr("bank-picture-files"), "png", "jpg", "jpeg"),
            style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST,
        )
        chosen = Path(dialog.GetPath()) if dialog.ShowModal() == wx.ID_OK else None
        dialog.Destroy()
        return chosen

    def _copy(self, picture: Path, description: str) -> None:
        folder = series.pictures_dir(self.record["name"])
        target, number = folder / picture.name, 1
        while target.exists():
            target = folder / f"{picture.stem}-{number}{picture.suffix}"
            number += 1
        try:
            shutil.copyfile(picture, target)
        except OSError as error:
            complain(self, tr("bank-could-not-copy-picture", error=error), tr("bank-picture-files"))
            return
        source = tr("bank-own-pictures")
        series.add_picture(self.record, self.character_name, target.name, description, source)
        self._show(len(self.pictures) - 1)

    def put_in_front(self) -> None:
        place = self._selected()
        if place is not None:
            file = self.pictures[place]["file"]
            series.promote_picture(self.record, self.character_name, file)
            self._show(0)

    def remove(self) -> None:
        place = self._selected()
        if place is None:
            return
        picture = self.pictures[place]
        question = tr("bank-remove", describe_picture=series.describe_picture(picture))
        if ask(self, question, tr("bank-remove-picture")):
            series.remove_picture(self.record, self.character_name, picture["file"])
            self._show(place)
        self.list.SetFocus()
