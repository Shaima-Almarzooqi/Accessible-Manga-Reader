"""Downloads a newer version of the app, and makes room for it."""

import threading
from pathlib import Path

import wx

from core import install
from core.texts import tr
from core.updates import Asset, Update

from . import appicon
from .bases import WorkWindow


class UpdateDownloadWindow(WorkWindow):
    """A frame, so it has its own place in Alt+Tab while a large file comes in.

    Progress goes to a log: a label that changes is never read out.
    """

    def __init__(self, parent: wx.Window | None, update: Update, asset: Asset, kind: str) -> None:
        super().__init__(
            parent,
            title=tr("library-downloading-version", version=update.version),
            size=(520, 300),
            style=wx.DEFAULT_FRAME_STYLE,
        )
        self.asset = asset
        self.kind = kind
        self._cancel = threading.Event()
        self._finished = False

        panel = wx.Panel(self)
        label = wx.StaticText(panel, label=tr("library-progress"))
        self.log = wx.TextCtrl(panel, style=wx.TE_MULTILINE | wx.TE_READONLY, size=(480, 160))
        self.gauge = wx.Gauge(panel, range=100)
        self.button = wx.Button(panel, wx.ID_CANCEL, tr("common-cancel-button"))
        self.button.Bind(wx.EVT_BUTTON, self._on_cancel)

        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.Add(label, 0, wx.ALL, 8)
        sizer.Add(self.log, 1, wx.EXPAND | wx.ALL, 8)
        sizer.Add(self.gauge, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)
        sizer.Add(self.button, 0, wx.ALL | wx.ALIGN_RIGHT, 8)
        panel.SetSizer(sizer)
        outer = wx.BoxSizer(wx.VERTICAL)
        outer.Add(panel, 1, wx.EXPAND)
        self.SetSizer(outer)
        self.log.SetFocus()

        self.Bind(wx.EVT_CLOSE, self._on_close)
        self._say(tr("library-downloading", name=asset.name))
        threading.Thread(target=self._run, daemon=True).start()
        appicon.apply_to(self)

    # On the thread.

    def _run(self) -> None:
        try:
            path = install.download(
                self.asset.url,
                str(Path(install.staging_dir()) / self.asset.name),
                expected_size=self.asset.size,
                on_progress=lambda percent: self._post(self._progress, percent),
                cancel_check=self._cancel.is_set,
            )
            if path is None:
                self._post(self._say, tr("library-cancelled-nothing-was-changed"))
                self._post(self._done)
                return
            self._post(self._say, tr("library-download-finished-installing"))
            if self.kind == install.INSTALLED:
                install.apply_installer(path)
            else:
                install.apply_folder_update(path)
        except Exception as error:  # noqa: BLE001 whatever it was, the reader has to hear it
            self._post(self._say, tr("library-could-not-install-update", error=error))
            self._post(self._say, tr("library-nothing-was-changed-so"))
            self._post(self._done)
            return
        self._post(self._hand_over)

    # In the window.

    def _progress(self, percent: int) -> None:
        self.gauge.SetValue(percent)
        # Every tenth, so a screen reader is not talking all the time.
        if percent and percent % 10 == 0:
            self._say(tr("library-percent-downloaded", percent=percent))

    def _say(self, message: str) -> None:
        self.log.AppendText(message + "\n")

    def _done(self) -> None:
        self._finished = True
        self.button.SetLabel(tr("common-close-button"))
        self.button.SetFocus()

    def _hand_over(self) -> None:
        """Close the app: the update replaces its files. The wait is to hear why."""
        self._say(tr("library-closing-so-update-can"))
        self._finished = True
        wx.CallLater(1500, self._quit)

    def _quit(self) -> None:
        app_window = self.GetParent()
        self._shut()
        if app_window:
            app_window.Close(True)

    def _on_cancel(self, _event: wx.CommandEvent) -> None:
        if self._finished:
            self._shut()
            return
        self._cancel.set()
        self._say(tr("update-stopping"))

    def _on_close(self, _event: wx.CloseEvent) -> None:
        self._cancel.set()
        self._shut()

    def _shut(self) -> None:
        self._closed = True
        self.Destroy()
