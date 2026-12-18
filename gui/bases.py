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

    def lay_out(
        self,
        panel: wx.Panel,
        sizer: wx.Sizer,
        ok: Callable[[], None],
        ok_label: str = "",
        cancel_label: str | None = "",
    ) -> None:
        """Put OK and Cancel below the rest and fit the window around it.

        They belong to the panel, as the rest does. Buttons of the dialog itself look the
        same there, but never get a key. An empty label is the usual one. With None there is
        no Cancel, and Escape presses OK.
        """
        buttons = wx.StdDialogButtonSizer()
        ok_button = wx.Button(panel, wx.ID_OK, ok_label)
        ok_button.Bind(wx.EVT_BUTTON, lambda _event: ok())
        ok_button.SetDefault()
        buttons.AddButton(ok_button)
        if cancel_label is not None:
            cancel_button = wx.Button(panel, wx.ID_CANCEL, cancel_label)
            cancel_button.Bind(wx.EVT_BUTTON, lambda _event: self.EndModal(wx.ID_CANCEL))
            buttons.AddButton(cancel_button)
        buttons.Realize()
        sizer.Add(buttons, 0, wx.ALL | wx.ALIGN_RIGHT, 10)
        panel.SetSizer(sizer)
        sizer.SetSizeHints(self)
        self.SetAffirmativeId(wx.ID_OK)
        self.SetEscapeId(wx.ID_OK if cancel_label is None else wx.ID_CANCEL)


class WorkWindow(wx.Frame):
    """Shows what a thread is doing. It can be closed while the thread goes on."""

    _closed = False

    def _post(self, function: Callable[..., object], *args: object) -> None:
        """Call a function of the window from the thread, unless it is gone by then."""

        def if_still_there() -> None:
            if self and not self._closed:
                function(*args)

        wx.CallAfter(if_still_there)
