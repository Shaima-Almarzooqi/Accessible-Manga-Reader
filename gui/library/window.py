"""The window the app opens with: the list of books, two buttons, the menus and the keys."""

from collections.abc import Callable

import wx

from core import app_settings, config, diagnostics, jobs
from core.services import api_keys
from core.texts import tr
from gui import appicon, keys
from gui.commands import MenuBar
from gui.fields import button
from gui.messages import ask, tell
from gui.settings import SettingsDialog

from . import updating
from .book_list import BookList
from .importing import Importing
from .menus import book_menu, file_menu, help_menu, menu_for
from .reading import Reading
from .shelf import Shelf


class MainFrame(wx.Frame):
    """Holds the settings and the list. What can be done with a book is in the objects beside it."""

    def __init__(self) -> None:
        super().__init__(None, title=config.APP_NAME, size=(760, 520))
        self.settings = app_settings.load()
        diagnostics.start(self.settings)

        panel = wx.Panel(self)
        label = wx.StaticText(panel, label=tr("library-library"))
        self.book_list = BookList(panel)
        self.reading = Reading(self)
        self.shelf = Shelf(self)
        self.importing = Importing(self)
        self._lay_out(panel, label)
        MenuBar(
            self,
            [
                (tr("library-file"), file_menu(self)),
                (tr("library-book"), book_menu(self)),
                (tr("library-help"), help_menu(self)),
            ],
        )
        self._bind_keys()

        self.book_list.reload()
        self.book_list.SetFocus()
        if not api_keys.for_service(self.settings, self.settings["provider"]):
            wx.CallAfter(
                tell, self, tr("library-welcome-accessible-manga-reader"), tr("library-welcome")
            )
        if self.settings["check_updates_on_start"]:
            updating.look(self)
        self.Bind(wx.EVT_CLOSE, self._on_close)
        appicon.apply_to(self)

    def _lay_out(self, panel: wx.Panel, label: wx.StaticText) -> None:
        buttons = wx.BoxSizer(wx.HORIZONTAL)
        buttons.Add(button(panel, tr("library-read"), self.reading.read), 0, wx.RIGHT, 6)
        buttons.Add(button(panel, tr("library-process"), self.reading.process), 0, wx.RIGHT, 6)
        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.Add(label, 0, wx.LEFT | wx.TOP, 8)
        sizer.Add(self.book_list, 1, wx.EXPAND | wx.ALL, 8)
        sizer.Add(buttons, 0, wx.LEFT | wx.BOTTOM, 8)
        panel.SetSizer(sizer)

    # Keys.

    def _bind_keys(self) -> None:
        # Wherever the focus is in this window, not only on the button with the Alt letter.
        self._window_keys: dict[tuple[int, int], Callable[[], None]] = {
            (wx.MOD_ALT, ord("R")): self.reading.read,
            (wx.MOD_ALT, ord("P")): self.reading.process,
            (wx.MOD_CONTROL, ord("P")): self.reading.process,
        }
        self.Bind(wx.EVT_CHAR_HOOK, self._on_char_hook)
        self.book_list.Bind(wx.EVT_KEY_DOWN, self._on_list_key)
        self.book_list.Bind(wx.EVT_LISTBOX_DCLICK, lambda _event: self.reading.read())
        self.book_list.Bind(wx.EVT_CONTEXT_MENU, self._on_context_menu)

    def _on_char_hook(self, event: wx.KeyEvent) -> None:
        focus = wx.Window.FindFocus()
        code = event.GetKeyCode()
        in_list = focus is self.book_list
        # The keys of the reader and the dialogs pass here too. There Alt+P is something else.
        if wx.GetTopLevelParent(focus) is not self:
            event.Skip()
        elif run := self._window_keys.get((event.GetModifiers(), code)):
            run()
        elif in_list and code in keys.ENTER_KEYS and self.book_list.GetSelections():
            # Here, because a list does not always get its Enter.
            self.reading.read()
        elif not (
            keys.consume_list_arrow(event, self.book_list)
            if in_list
            else keys.consume_arrow_navigation(event, focus)
        ):
            event.Skip()

    def _on_list_key(self, event: wx.KeyEvent) -> None:
        code = event.GetKeyCode()
        if code == ord("A") and event.ControlDown():
            self.book_list.select_all()
        elif code == wx.WXK_DELETE:
            self.shelf.delete()
        elif code == wx.WXK_F2:
            self.shelf.rename()
        else:
            event.Skip()

    def _on_context_menu(self, _event: wx.ContextMenuEvent) -> None:
        if menu := menu_for(self, self.book_list.selected()):
            self.book_list.PopupMenu(menu)
            menu.Destroy()

    # The window itself.

    def open_settings(self) -> None:
        dialog = SettingsDialog(self, self.settings)
        if dialog.ShowModal() == wx.ID_OK:
            # In the same object: open readers have it too, and save it.
            self.settings.update(dialog.settings)
            app_settings.save(self.settings)
            # At once: a log is turned on for something that is happening now.
            diagnostics.start(self.settings)
        dialog.Destroy()
        # Settings can move books to another series. The books held here would undo that.
        selected = self.book_list.selected()
        self.book_list.reload(select=selected[0] if selected else None)

    def _on_close(self, event: wx.CloseEvent) -> None:
        """Pages that are read are safe, but the run would end here."""
        if jobs.registry.is_busy():
            title = jobs.registry.current_title() or tr("library-a-book")
            question = tr("library-still-being-processed-quit", current_title=title)
            if not ask(self, question, tr("library-still-processing")):
                return
        event.Skip()
