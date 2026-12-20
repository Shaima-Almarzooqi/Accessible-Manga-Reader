"""Downloads a newer version of the app, and makes room for it."""

import threading

import wx

from core import diagnostics, updating
from core.texts import tr
from core.updating import Asset, Kind, Update
from gui.bases import LogWindow, post


class UpdateDownloadWindow(LogWindow):
    """A frame, so it has its own place in Alt+Tab while a large file comes in."""

    def __init__(self, parent: wx.Window | None, update: Update, asset: Asset, kind: Kind) -> None:
        super().__init__(
            parent,
            title=tr("update-downloading-version", version=update.version),
            log_label=tr("common-progress"),
            stop_label=tr("common-cancel-button"),
        )
        self.asset = asset
        self.kind = kind
        self._cancel = threading.Event()
        self.Bind(wx.EVT_CLOSE, self._on_close)
        self._say(tr("update-downloading", name=asset.name))
        threading.Thread(target=self._run, daemon=True).start()

    # On the thread.

    def _run(self) -> None:
        try:
            path = updating.download(
                self.asset,
                on_progress=lambda percent: post(self, self._progress, percent),
                cancelled=self._cancel.is_set,
            )
            if path is None:
                post(self, self._say, tr("update-cancelled-nothing-was-changed"))
                post(self, self._done)
                return
            post(self, self._say, tr("update-download-finished-installing"))
            updating.apply(self.kind, path)
        except Exception as error:  # noqa: BLE001 whatever it was, the reader has to hear it
            diagnostics.failure("updates", "not installed", error)
            post(self, self._say, tr("update-could-not-install-update", error=error))
            post(self, self._say, tr("update-nothing-was-changed-so"))
            post(self, self._done)
            return
        post(self, self._hand_over)

    # In the window.

    def _progress(self, percent: int) -> None:
        """Every tenth, so a screen reader is not talking all the time."""
        if percent > self.gauge.GetValue() and percent % 10 == 0:
            self._say(tr("common-percent-downloaded", percent=percent))
        self.gauge.SetValue(percent)

    def _hand_over(self) -> None:
        """Close the app: the update replaces its files. The wait is to hear why."""
        self._say(tr("update-closing-so-update-can"))
        self._finished = True
        wx.CallLater(1500, self._quit)

    def _quit(self) -> None:
        app_window = self.GetParent()
        self.shut()
        if app_window:
            app_window.Close(True)

    def _stop(self) -> None:
        self._cancel.set()
        self._say(tr("update-stopping"))

    def _on_close(self, _event: wx.CloseEvent) -> None:
        self._cancel.set()
        self.shut()
