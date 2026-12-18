"""How to reach the developer."""

import webbrowser

import wx

from core.texts import tr

from .bases import Dialog
from .messages import complain, tell

CONTACT_EMAIL = "sshaima004@gmail.com"


class ContactDialog(Dialog):
    """The address as text that can be selected. The focus starts there, so it is read out."""

    def __init__(self, parent: wx.Window | None) -> None:
        super().__init__(parent, title=tr("library-contact-developer-by-email-title"))
        label = wx.StaticText(self, label=tr("library-email-address"))
        self.address = wx.TextCtrl(self, value=CONTACT_EMAIL, style=wx.TE_READONLY)
        copy_button = wx.Button(self, label=tr("library-copy-email-address"))
        copy_button.Bind(wx.EVT_BUTTON, self._on_copy)
        mail_button = wx.Button(self, label=tr("library-open-email-program"))
        mail_button.Bind(wx.EVT_BUTTON, self._on_mail)
        close_button = wx.Button(self, wx.ID_CANCEL, tr("library-close"))
        self.SetAffirmativeId(wx.ID_CANCEL)
        self.SetEscapeId(wx.ID_CANCEL)

        buttons = wx.BoxSizer(wx.HORIZONTAL)
        buttons.Add(copy_button, 0, wx.RIGHT, 6)
        buttons.Add(mail_button, 0, wx.RIGHT, 6)
        buttons.Add(close_button, 0)
        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.Add(label, 0, wx.LEFT | wx.TOP, 8)
        sizer.Add(self.address, 0, wx.EXPAND | wx.ALL, 8)
        sizer.Add(buttons, 0, wx.ALL, 8)
        self.SetSizerAndFit(sizer)
        self.address.SetFocus()

    def _on_copy(self, _event: wx.CommandEvent) -> None:
        title = tr("library-contact-developer")
        if not wx.TheClipboard.Open():
            complain(self, tr("library-could-not-access-clipboard"), title)
            return
        wx.TheClipboard.SetData(wx.TextDataObject(CONTACT_EMAIL))
        wx.TheClipboard.Close()
        tell(self, tr("library-email-address-copied"), title)

    def _on_mail(self, _event: wx.CommandEvent) -> None:
        webbrowser.open(f"mailto:{CONTACT_EMAIL}")
