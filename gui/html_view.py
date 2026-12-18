"""A window with a document as a web page.

There a screen reader has its keys for the web: H for the next heading, 2 for the next page,
3 for the next panel. Windows always has a web view: the one of Edge, or else its own old one.
"""

from pathlib import Path

import wx
import wx.html2

from core.texts import tr

from . import appicon, keys
from .fields import button
from .file_types import file_type
from .messages import complain, tell


def web_view(parent: wx.Window, name: str) -> wx.html2.WebView:
    """The name is set afterwards: given while making it, the page stayed blank on Windows."""
    view = wx.html2.WebView.New(parent)
    view.SetName(name)
    return view


def show_html_view(parent: wx.Window | None, title: str, html: str, file_name: str) -> None:
    HtmlViewFrame(parent, title, html, file_name).Show()


class HtmlViewFrame(wx.Frame):
    """file_name is what is proposed when the reader saves the page."""

    def __init__(self, parent: wx.Window | None, title: str, html: str, file_name: str) -> None:
        super().__init__(parent, title=title, size=(900, 700))
        self.html = html
        self.file_name = file_name
        panel = wx.Panel(self)
        view = web_view(panel, title)
        buttons = wx.BoxSizer(wx.HORIZONTAL)
        buttons.Add(button(panel, tr("document-save-as-html"), self.save), 0, wx.RIGHT, 6)
        buttons.Add(button(panel, tr("common-close-button"), self.Close), 0)
        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.Add(view, 1, wx.EXPAND)
        sizer.Add(buttons, 0, wx.ALL, 6)
        panel.SetSizer(sizer)
        self.Bind(wx.EVT_CHAR_HOOK, self._on_char_hook)
        view.SetPage(html, "")
        view.SetFocus()
        appicon.apply_to(self)

    def _on_char_hook(self, event: wx.KeyEvent) -> None:
        if event.GetKeyCode() == wx.WXK_ESCAPE:
            self.Close()
        elif not keys.consume_arrow_navigation(event, wx.Window.FindFocus()):
            event.Skip()

    def save(self) -> None:
        title = tr("document-save-as-html-title")
        dialog = wx.FileDialog(
            self,
            tr("document-save-as-html-file"),
            defaultFile=self.file_name,
            wildcard=file_type(tr("common-html-files"), "html"),
            style=wx.FD_SAVE | wx.FD_OVERWRITE_PROMPT,
        )
        target = Path(dialog.GetPath()) if dialog.ShowModal() == wx.ID_OK else None
        dialog.Destroy()
        if not target:
            return
        try:
            target.write_text(self.html, encoding="utf-8")
        except OSError as error:
            complain(self, tr("document-saving-failed", error=error), title)
        else:
            tell(self, tr("document-saved-successfully"), title)
