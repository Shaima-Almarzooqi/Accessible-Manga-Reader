"""Telling the reader something in a window of its own, and asking for an answer."""

import wx

from core import config
from core.texts import tr


def tell(parent: wx.Window | None, text: str, title: str = config.APP_NAME) -> None:
    wx.MessageBox(text, title, wx.OK | wx.ICON_INFORMATION, parent)


def complain(parent: wx.Window | None, text: str, title: str = config.APP_NAME) -> None:
    """Something went wrong. Windows gives it another sound."""
    wx.MessageBox(text, title, wx.OK | wx.ICON_ERROR, parent)


def ask(
    parent: wx.Window | None, text: str, title: str = config.APP_NAME, danger: bool = False
) -> bool:
    """Yes or no. danger: what follows on a yes cannot be undone."""
    icon = wx.ICON_WARNING if danger else wx.ICON_QUESTION
    return bool(wx.MessageBox(text, title, wx.YES_NO | icon, parent) == wx.YES)


def ask_text(parent: wx.Window | None, question: str, title: str, text: str = "") -> str | None:
    """What the reader types, without the spaces around it. None when cancelled."""
    dialog = wx.TextEntryDialog(parent, question, title, text)
    typed = dialog.GetValue().strip() if dialog.ShowModal() == wx.ID_OK else None
    dialog.Destroy()
    return typed


def copy_text(parent: wx.Window | None, text: str, said: str, title: str) -> None:
    """Put a text on the clipboard and say so: nobody hears it otherwise."""
    if not wx.TheClipboard.Open():
        complain(parent, tr("common-no-clipboard"), title)
        return
    wx.TheClipboard.SetData(wx.TextDataObject(text))
    wx.TheClipboard.Close()
    tell(parent, said, title)
