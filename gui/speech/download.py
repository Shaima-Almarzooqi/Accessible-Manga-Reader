"""Fetching what Kokoro speaks with, from the window that chooses a voice."""

import threading
from collections.abc import Callable

import wx

from core import diagnostics
from core.services.errors import CancelledError
from core.speech import kokoro_files
from core.texts import tr
from gui.bases import Dialog, post
from gui.fields import button
from gui.messages import ask, complain


class KokoroDownload:
    """A button for it. What needs the files asks here first, and goes on when they are there."""

    def __init__(
        self,
        window: Dialog,
        panel: wx.Panel,
        say: Callable[[str], None],
        on_busy: Callable[[bool], None],
    ) -> None:
        """on_busy: called with True when it starts, and with False when it is over."""
        self.window, self.say, self.on_busy = window, say, on_busy
        self.button = button(panel, tr("audio-download-kokoro-model-voice"), self._press)
        self._stop: threading.Event | None = None  # while it is busy

    def show(self, needed: bool) -> None:
        there = kokoro_files.are_there()
        self.button.SetLabel(
            tr("audio-kokoro-model-voice-files" if there else "audio-download-kokoro-model-voice")
        )
        self.button.Enable(not there)
        self.button.Show(needed)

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
            self._start(lambda: None)
        elif not self._stop.is_set():
            self.stop()
            self.button.SetLabel(tr("audio-stopping-download"))

    def stop(self) -> None:
        if self._stop:
            self._stop.set()

    def _start(self, work: Callable[[], object]) -> None:
        self._stop = threading.Event()
        self.on_busy(True)
        self.button.SetLabel(tr("audio-cancel-download"))
        self.say(tr("common-kokoro-downloading"))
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
        message = tr("common-kokoro-downloading")
        self.say(tr("audio-percent", message=message, percent=percent))

    def _on_end(self, work: Callable[[], object], problem: str) -> None:
        self._stop = None
        self.on_busy(False)
        if problem:
            self.say(tr("audio-kokoro-model-voice-files-not"))
            complain(self.window, problem, tr("audio-kokoro-model-voice-files-title"))
        elif not kokoro_files.are_there():
            self.say(tr("audio-kokoro-model-voice-download"))
        else:
            self.say(tr("common-kokoro-ready"))
            work()
