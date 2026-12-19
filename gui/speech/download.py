"""Fetching what Kokoro speaks with, from the window that chooses a voice."""

import threading
from collections.abc import Callable

import wx

from core import diagnostics
from core.services.errors import CancelledError
from core.speech import kokoro_files
from core.texts import tr
from gui.bases import Dialog, post
from gui.fields import button, labelled
from gui.messages import ask, complain, tell


class KokoroDownload:
    """A button for it, and a log while it goes on. What needs the files asks here first, and
    goes on when they are there."""

    def __init__(
        self, window: Dialog, panel: wx.Panel, sizer: wx.Sizer, on_busy: Callable[[bool], None]
    ) -> None:
        """on_busy: called with True when it starts, and with False when it is over."""
        self.window, self.sizer, self.on_busy = window, sizer, on_busy
        self.button = button(panel, tr("audio-download-kokoro-model-voice"), self._press)
        sizer.Add(self.button, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        self.log = labelled(
            panel,
            sizer,
            tr("audio-download-progress"),
            lambda parent: wx.TextCtrl(
                parent, style=wx.TE_MULTILINE | wx.TE_READONLY, size=(-1, 60)
            ),
        )
        self._stop: threading.Event | None = None  # while it is busy
        self._percent = 0

    def show(self, needed: bool) -> None:
        busy, there = self._stop is not None, kokoro_files.are_there()
        if busy:
            label = "audio-cancel-download"
        elif there:
            label = "audio-kokoro-model-voice-files"
        else:
            label = "audio-download-kokoro-model-voice"
        self.button.SetLabel(tr(label))
        self.button.Enable(busy or not there)
        self.button.Show(needed)
        self.sizer.Show(self.log.GetContainingSizer(), busy)

    def before(self, work: Callable[[], object]) -> None:
        """Do this work, if need be after a download that the reader agrees to."""
        if kokoro_files.are_there():
            work()
            return
        size = round(kokoro_files.download_size() / (1024 * 1024))
        question = tr("audio-kokoro-model-voice-files-required", size_mb=size)
        if ask(self.window, question, tr("audio-kokoro-model-voice-files-title")):
            self._start(work)

    def _press(self) -> None:
        if not self._stop:
            self._start(self._tell)
        elif not self._stop.is_set():
            self.stop()
            self.button.SetLabel(tr("audio-stopping-download"))

    def _tell(self) -> None:
        text, title = tr("audio-kokoro-ready"), tr("audio-kokoro-model-voice-files-title")
        tell(self.window, text, title)

    def stop(self) -> None:
        if self._stop:
            self._stop.set()

    def _start(self, work: Callable[[], object]) -> None:
        self._stop, self._percent = threading.Event(), 0
        self.log.SetValue(tr("audio-kokoro-downloading") + "\n")
        self.on_busy(True)
        self.log.SetFocus()
        threading.Thread(target=self._fetch, args=(work, self._stop), daemon=True).start()

    def _fetch(self, work: Callable[[], object], stop: threading.Event) -> None:
        """On the thread."""
        problem = ""
        try:
            kokoro_files.download(
                lambda percent: post(self.window, self._on_progress, percent), stop.is_set
            )
        except CancelledError:
            pass
        except Exception as error:  # noqa: BLE001 whatever it was, the reader has to hear it
            diagnostics.failure("audio", "Kokoro not downloaded", error)
            problem = str(error)
        post(self.window, self._on_end, work, problem)

    def _on_progress(self, percent: int) -> None:
        """Every tenth, as when an update is downloaded."""
        if percent > self._percent and percent % 10 == 0:
            self.log.AppendText(tr("common-percent-downloaded", percent=percent) + "\n")
        self._percent = percent

    def _on_end(self, work: Callable[[], object], problem: str) -> None:
        self._stop = None
        self.on_busy(False)
        if problem:
            complain(self.window, problem, tr("audio-kokoro-model-voice-files-title"))
        elif kokoro_files.are_there():
            work()
