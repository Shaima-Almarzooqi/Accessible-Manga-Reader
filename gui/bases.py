"""What the dialogs share, and the windows that show work in the background."""

from collections.abc import Callable
from typing import Any

import wx

from . import keys


class Dialog(wx.Dialog):
    """Escape presses the button set with SetEscapeId. Enter and Space press the one the
    reader is on, and only Tab moves between controls."""

    def __init__(self, parent: wx.Window | None, **options: Any) -> None:
        super().__init__(parent, **options)
        self.Bind(wx.EVT_CHAR_HOOK, self.on_char_hook)

    def on_char_hook(self, event: wx.KeyEvent) -> None:
        focus = wx.Window.FindFocus()
        if event.GetKeyCode() == wx.WXK_ESCAPE:
            self.EndModal(self.GetEscapeId())
        elif not (
            keys.activate_focused_button(event, focus)
            or keys.consume_arrow_navigation(event, focus)
        ):
            event.Skip()


class WorkWindow(wx.Frame):
    """Shows what a thread is doing. It can be closed while the thread goes on."""

    _closed = False

    def _post(self, function: Callable[..., object], *args: object) -> None:
        """Call a function of the window from the thread, unless it is gone by then."""

        def if_still_there() -> None:
            if self and not self._closed:
                function(*args)

        wx.CallAfter(if_still_there)
