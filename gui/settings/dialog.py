"""The window itself. Each page puts its own part in the settings when the reader presses OK."""

from typing import Any, cast

import wx

from core.app_settings import Settings
from core.texts import tr
from gui.bases import Dialog

from .bank import BankPage
from .general import GeneralPage
from .service import ServicePage


class SettingsDialog(Dialog):
    """What was chosen is in `settings`, a copy, once it closed with OK."""

    def __init__(self, parent: wx.Window | None, settings: Settings) -> None:
        super().__init__(parent, title=tr("settings-settings"))
        self.settings = settings.copy()
        # The settings of a service are found by its name, which a TypedDict does not allow.
        self._values = cast(dict[str, Any], self.settings)

        notebook = wx.Notebook(self)
        self.service_page = ServicePage(notebook, self._values)
        self.general_page = GeneralPage(notebook, self._values)
        notebook.AddPage(self.service_page, tr("settings-ai-engine"))
        notebook.AddPage(self.general_page, tr("settings-general"))
        notebook.AddPage(BankPage(notebook), tr("common-character-bank"))

        ok_button = wx.Button(self, wx.ID_OK, tr("settings-ok"))
        ok_button.SetDefault()
        cancel_button = wx.Button(self, wx.ID_CANCEL, tr("common-cancel"))
        self.SetAffirmativeId(wx.ID_OK)
        self.SetEscapeId(wx.ID_CANCEL)
        self.Bind(wx.EVT_BUTTON, self._on_ok, id=wx.ID_OK)

        buttons = wx.BoxSizer(wx.HORIZONTAL)
        buttons.AddStretchSpacer()
        buttons.Add(ok_button, 0, wx.RIGHT, 6)
        buttons.Add(cancel_button, 0)
        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.Add(notebook, 1, wx.EXPAND | wx.ALL, 8)
        sizer.Add(buttons, 0, wx.EXPAND | wx.ALL, 8)
        self.SetSizerAndFit(sizer)
        self.SetMinSize((560, -1))
        self.service_page.service.SetFocus()

    def _on_ok(self, event: wx.CommandEvent) -> None:
        if self.service_page.save(self._values):
            self.general_page.save(self._values)
            event.Skip()  # what closes the window
