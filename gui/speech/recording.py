"""The window that is there while a book is read aloud into a file."""

import threading
import time
from pathlib import Path

import wx

from core import diagnostics
from core.app_settings import Settings
from core.library import Book
from core.speech import Choice, Saved, chosen_voice, record
from core.texts import tr
from gui.bases import LogWindow, post

from .durations import duration


class RecordingWindow(LogWindow):
    """A frame, so it has its own place in Alt+Tab: a whole volume takes hours, and the app
    stays in use meanwhile. Who stops it can keep what was finished."""

    def __init__(
        self,
        parent: wx.Window | None,
        book: Book,
        settings: Settings,
        choice: Choice,
        lines: list[str],
        path: Path,
    ) -> None:
        self.title = book.title or "book"
        super().__init__(
            parent,
            title=tr("speech-saving-as-audio", title=self.title),
            log_label=tr("common-progress"),
            stop_label=tr("speech-stop"),
            intro=tr(
                "speech-kokoro-generating-audio-on"
                if choice.engine == "kokoro"
                else "speech-gemini-generating-audio-through"
            ),
        )
        self.path = path
        self._stopped = threading.Event()
        self._keep_part = threading.Event()
        self._started = time.monotonic()
        self.Bind(wx.EVT_CLOSE, self._on_close)
        work = (lines, choice, settings)
        threading.Thread(target=self._run, args=work, daemon=True).start()

    # On the thread.

    def _run(self, lines: list[str], choice: Choice, settings: Settings) -> None:
        try:
            voice = chosen_voice(
                choice, settings, on_wait=lambda seconds: post(self, self._on_wait, seconds)
            )
            saved = record(
                lines,
                voice,
                self.path,
                on_progress=lambda *progress: post(self, self._on_progress, *progress),
                stopped=self._stopped.is_set,
                keep_a_part=self._keep_part.is_set,
            )
        except Exception as error:  # noqa: BLE001 the window would wait for this thread for ever
            diagnostics.failure("audio", "not saved", error)
            post(self, self._on_end, tr("common-stopped", error=error))
            return
        post(self, self._on_end, self._result(saved))

    def _result(self, saved: Saved | None) -> str:
        if not saved:
            return tr("speech-stopped-no-completed-audio")
        length, path = duration(saved.seconds), saved.path
        if saved.problem:
            stopped = tr("common-stopped", error=saved.problem)
            return f"{stopped}\n{tr('speech-saved-until-there', length=length, path=path)}"
        if self._stopped.is_set():
            said = tr("speech-stopped-saved-completed-audio", length=length, path=path)
        else:
            said = tr("speech-finished-saved-audio", length=length, path=path)
        if path != self.path:
            said += "\n" + tr("speech-other-name", name=self.path.name)
        return said

    # In the window.

    def _on_wait(self, seconds: float) -> None:
        self._say(tr("speech-gemini-busy-waiting-seconds", wait=round(seconds)))

    def _on_progress(self, message: str, done: int, total: int) -> None:
        """How much longer is what a listener wants to know. Before the first piece is done it
        would be a guess."""
        if 0 < done < total and not self._stopped.is_set():
            left = (time.monotonic() - self._started) / done * (total - done)
            message += "  " + tr("speech-about-left", length=duration(left))
        self._say(message)
        percent = done * 100 // total
        self.gauge.SetValue(percent)
        self.SetTitle(tr("speech-saving-as-audio-percent", title=self.title, percent=percent))

    def _on_end(self, result: str) -> None:
        self._say(result)
        self._done()

    # Stopping.

    def _stop(self) -> None:
        if self._stopped.is_set():
            return
        dialog = wx.MessageDialog(
            self,
            tr("speech-save-audio-parts-have"),
            tr("speech-stop-saving-audio"),
            wx.YES_NO | wx.CANCEL | wx.ICON_QUESTION,
        )
        # A button that says what it does, instead of Yes and No.
        dialog.SetYesNoCancelLabels(
            tr("speech-save-completed-audio"),
            tr("speech-stop-without-saving"),
            tr("speech-keep-generating"),
        )
        answer = dialog.ShowModal()
        dialog.Destroy()
        if answer == wx.ID_CANCEL or self._finished:  # it may be over by now
            return
        if answer == wx.ID_YES:
            self._keep_part.set()
            self._say(tr("speech-stopping-completed-audio-will"))
        else:
            self._say(tr("speech-stopping-without-saving-completed"))
        self._stopped.set()
        self.button.SetLabel(tr("speech-stopping"))

    def question_before_quitting(self) -> str:
        over = self._finished or self._stopped.is_set()
        return "" if over else tr("speech-still-being-saved-quit", title=self.title)

    def _on_close(self, event: wx.CloseEvent) -> None:
        """Once it was told to stop it does so by itself, with or without a window."""
        if not event.CanVeto():  # the app closes
            self._stopped.set()
        if self._finished or self._stopped.is_set():
            self.shut()
        else:
            self._stop()
