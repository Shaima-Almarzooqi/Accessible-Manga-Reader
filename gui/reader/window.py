"""The window itself: the text, a row of buttons, the menus and the keys."""

from typing import TYPE_CHECKING

import wx

from core.app_settings import Settings
from core.library import Book
from core.texts import tr
from gui import appicon, keys
from gui.commands import MenuBar
from gui.fields import button

from .menus import book_menu, navigate_menu, view_menu
from .pages import Pages
from .work import Work

if TYPE_CHECKING:
    from gui.library import MainFrame


class ReaderFrame(wx.Frame):
    """Holds the book that is open. What can be done with it is in the objects beside it."""

    def __init__(self, parent: "MainFrame | None", book: Book, settings: Settings) -> None:
        super().__init__(parent, size=(900, 700))
        self.library = parent
        self.book = book
        self.settings = settings

        panel = wx.Panel(self)
        label = wx.StaticText(panel, label=tr("reader-text"))
        field = wx.TextCtrl(panel, style=wx.TE_MULTILINE | wx.TE_READONLY | wx.TE_RICH2)
        self.pages = Pages(self, field)
        self.work = Work(self)
        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.Add(label, 0, wx.LEFT | wx.TOP, 6)
        sizer.Add(field, 1, wx.EXPAND)
        sizer.Add(self._buttons(panel), 0, wx.ALL, 6)
        panel.SetSizer(sizer)
        self.bar = MenuBar(
            self,
            [
                (tr("reader-navigate"), navigate_menu(self)),
                (tr("reader-view"), view_menu(self)),
                (tr("reader-book"), book_menu(self)),
            ],
        )
        field.Bind(wx.EVT_KEY_DOWN, self._on_key)
        self.Bind(wx.EVT_CHAR_HOOK, self._on_char_hook)
        self.Bind(wx.EVT_CLOSE, self._on_close)
        appicon.apply_to(self)

    def _buttons(self, panel: wx.Panel) -> wx.BoxSizer:
        row = wx.BoxSizer(wx.HORIZONTAL)
        for label, press in (
            (tr("reader-first"), self.pages.first),
            (tr("reader-previous"), self.pages.previous),
            (tr("reader-next"), self.pages.next),
            (tr("reader-last"), self.pages.last),
            (tr("reader-go-page"), self.pages.go_to),
            (tr("reader-export"), self.work.offer_exports),
            (tr("reader-ask"), self.work.ask),
            (tr("reader-html-view"), self.work.show_html),
            (tr("common-close-button"), self.Close),
        ):
            row.Add(button(panel, label, press), 0, wx.RIGHT, 6)
        return row

    @property
    def current_page(self) -> int:
        """For who wants to start at the page that is open."""
        return self.pages.here.page

    def _on_char_hook(self, event: wx.KeyEvent) -> None:
        if not keys.consume_arrow_navigation(event, wx.Window.FindFocus()):
            event.Skip()

    def _on_key(self, event: wx.KeyEvent) -> None:
        code = event.GetKeyCode()
        # In the whole book these two move through the text, as in any text.
        turns = self.pages.mode != "book" and not event.ControlDown()
        if code == wx.WXK_ESCAPE:
            self.Close()
        elif code == wx.WXK_PAGEDOWN and turns:
            self.pages.next()
        elif code == wx.WXK_PAGEUP and turns:
            self.pages.previous()
        else:
            event.Skip()

    def refresh_library(self) -> None:
        """The list has books of its own, which know nothing of what changed here."""
        if self.library:
            self.library.book_list.reload(select=self.book)

    def _on_close(self, event: wx.CloseEvent) -> None:
        self.pages.leave()
        self.book.save()
        self.refresh_library()
        event.Skip()
