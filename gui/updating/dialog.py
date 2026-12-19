"""Says that there is a newer version of the app."""

import wx

from core import config
from core.texts import tr
from core.updating import Kind, Update, asset_for, kind_of_this_copy, why_not_here
from gui.bases import Dialog


class UpdateDialog(Dialog):
    """Shows what changed and offers what this copy can do: install it, or open the page.

    A single file cannot replace itself, and a copy in a folder it may not write to
    cannot be updated there.
    """

    def __init__(self, parent: wx.Window | None, update: Update) -> None:
        super().__init__(
            parent,
            title=tr("update-available"),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        self.kind = kind_of_this_copy()
        self.asset = asset_for(update.assets, self.kind)
        self.refusal = why_not_here(self.kind)
        self.can_install = bool(self.asset) and not self.refusal

        intro = self._text(
            tr(
                "update-version-available-you-using",
                version=update.version,
                app_name=config.APP_NAME,
                app_version=config.APP_VERSION,
            )
        )
        notes_label = wx.StaticText(self, label=tr("update-what-changed"))
        self.notes = wx.TextCtrl(
            self,
            value=update.notes or tr("update-no-release-notes"),
            style=wx.TE_MULTILINE | wx.TE_READONLY,
            size=(540, 200),
        )
        question = self._text(self._question())
        self.dismiss_box = wx.CheckBox(self, label=tr("update-do-not-remind-me"))

        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.Add(intro, 0, wx.ALL, 8)
        sizer.Add(notes_label, 0, wx.LEFT, 8)
        sizer.Add(self.notes, 1, wx.EXPAND | wx.ALL, 8)
        sizer.Add(question, 0, wx.LEFT | wx.BOTTOM, 8)
        sizer.Add(self.dismiss_box, 0, wx.LEFT | wx.BOTTOM, 8)
        sizer.Add(self._buttons(), 0, wx.EXPAND | wx.ALL, 8)
        self.SetSizerAndFit(sizer)
        self.notes.SetFocus()

    def _text(self, words: str) -> wx.StaticText:
        text = wx.StaticText(self, label=words)
        text.Wrap(520)
        return text

    def _question(self) -> str:
        if self.refusal:
            return f"{self.refusal} {tr('update-open-download-page-instead')}"
        if not self.can_install:
            return tr("update-open-download-page-your")
        if self.kind is Kind.INSTALLED:
            return f"{tr('update-install-now-app-will')} {tr('update-windows-will-ask-permission')}"
        return tr("update-install-now-app-will")

    def _buttons(self) -> wx.BoxSizer:
        offered = [(wx.ID_YES, tr("update-yes")), (wx.ID_NO, tr("update-not-now"))]
        if self.can_install:
            offered[0] = (wx.ID_YES, tr("update-open-download-page"))
            offered.insert(0, (wx.ID_OK, tr("update-install-now")))
        buttons = [wx.Button(self, answer, label) for answer, label in offered]
        buttons[0].SetDefault()
        row = wx.BoxSizer(wx.HORIZONTAL)
        row.AddStretchSpacer()
        for button in buttons:
            button.Bind(wx.EVT_BUTTON, lambda event: self.EndModal(event.GetId()))
            row.Add(button, 0, 0 if button is buttons[-1] else wx.RIGHT, 6)
        self.SetAffirmativeId(wx.ID_OK)
        self.SetEscapeId(wx.ID_NO)
        return row

    def dismissed(self) -> bool:
        return bool(self.dismiss_box.GetValue())
