"""What the dialogs share, and the windows that show work in the background."""

from collections.abc import Callable
from typing import Any

import wx

from core.texts import tr

from . import appicon, keys


class Dialog(wx.Dialog):
    """Escape presses the button set with SetEscapeId. Enter and Space press the one the
    reader is on, and only Tab moves between controls."""

    closed = False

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

    def EndModal(self, code: int) -> None:
        self.closed = True
        super().EndModal(code)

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
    """Shows what a thread is doing. It can be closed while the thread goes on.

    It belongs to the main window, also when it was started from another: the reader can be
    closed meanwhile, and would take it along.
    """

    closed = False

    def __init__(self, parent: wx.Window | None, **options: Any) -> None:
        while parent and parent.GetParent():
            parent = parent.GetParent()
        super().__init__(parent, **options)

    def question_before_quitting(self) -> str:
        """What the reader loses when the app closes now. Empty when that is nothing."""
        return ""

    def shut(self) -> None:
        self.closed = True
        self.Destroy()


def work_windows(main: wx.Window) -> list[WorkWindow]:
    return [window for window in main.GetChildren() if isinstance(window, WorkWindow)]


def post(window: Dialog | WorkWindow, function: Callable[..., object], *args: object) -> None:
    """Call a function of a window from a thread, unless the window is gone by then. closed
    tells: wxWidgets only takes a window away when it has nothing else to do."""

    def if_still_there() -> None:
        if window and not window.closed:
            function(*args)

    wx.CallAfter(if_still_there)


class LogWindow(WorkWindow):
    """A window with a log, a bar for how far it is, and one button: it stops the work, and
    closes the window once that is over.

    Progress goes to the log, because a label that changes is never read out. The title can say
    it too, which a screen reader reads out with one key.
    """

    def __init__(
        self,
        parent: wx.Window | None,
        title: str,
        log_label: str,
        stop_label: str,
        intro: str = "",
    ) -> None:
        super().__init__(parent, title=title, size=(560, 380), style=wx.DEFAULT_FRAME_STYLE)
        self._finished = False
        panel = wx.Panel(self)
        sizer = wx.BoxSizer(wx.VERTICAL)
        if intro:
            explained = wx.StaticText(panel, label=intro)
            explained.Wrap(510)
            sizer.Add(explained, 0, wx.ALL, 8)
        sizer.Add(wx.StaticText(panel, label=log_label), 0, wx.LEFT | wx.TOP, 8)
        self.log = wx.TextCtrl(panel, style=wx.TE_MULTILINE | wx.TE_READONLY, size=(510, 180))
        sizer.Add(self.log, 1, wx.EXPAND | wx.ALL, 8)
        self.gauge = wx.Gauge(panel, range=100)
        sizer.Add(self.gauge, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)
        self.button = wx.Button(panel, wx.ID_CANCEL, stop_label)
        self.button.Bind(wx.EVT_BUTTON, lambda _event: self.stop_or_close())
        sizer.Add(self.button, 0, wx.ALL | wx.ALIGN_RIGHT, 8)
        panel.SetSizer(sizer)
        outer = wx.BoxSizer(wx.VERTICAL)
        outer.Add(panel, 1, wx.EXPAND)
        self.SetSizer(outer)
        self.log.SetFocus()
        self.Bind(wx.EVT_CHAR_HOOK, self._on_char_hook)
        appicon.apply_to(self)

    def _say(self, message: str) -> None:
        self.log.AppendText(f"{message}\n")

    def _done(self) -> None:
        self._finished = True
        self.button.SetLabel(tr("common-close-button"))
        self.button.SetFocus()

    def stop_or_close(self) -> None:
        if self._finished:
            self.shut()
        else:
            self._stop()

    def _stop(self) -> None:
        """The reader wants it to stop. _done follows when it has."""
        raise NotImplementedError

    def _on_char_hook(self, event: wx.KeyEvent) -> None:
        focus = wx.Window.FindFocus()
        if event.GetKeyCode() == wx.WXK_ESCAPE:
            self.stop_or_close()
        elif not (
            keys.activate_focused_button(event, focus)
            or keys.consume_arrow_navigation(event, focus)
        ):
            event.Skip()
