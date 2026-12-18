"""Saving a book as audio.

Speaking a whole volume can take a while, so this is nothing like the
other exports: it runs on a worker thread in its own window, reports
where it has got to, and can be cancelled at any point. The window is
a frame rather than a dialog for the same reason the processing window
is -- so it has its own Alt+Tab entry and the rest of the app stays
usable.

Completed consecutive pieces can be saved when the user stops. Ordinary
failures and a stop-without-saving leave the destination untouched.
"""

import threading
import time

import wx

from core import tts
from core.texts import tr

from . import appicon
from . import keys as keyhelp


def _describe(seconds):
    """A rough duration a person can act on, not a stopwatch."""
    if seconds < 90:
        return tr("speech-minute")
    minutes = int(round(seconds / 60.0))
    if minutes < 60:
        return tr("speech-minutes", minutes=minutes)
    hours = minutes / 60.0
    return tr("speech-hours", hours="%.1f" % hours)


def start_audio_export(parent, book, settings, path, pages=None):
    """Begin speaking `book` into `path`, in its own window.

    `pages` limits it to a range, which is how the cost of a long
    book is kept down."""
    window = AudioExportWindow(parent, book, settings, path, pages)
    window.Show()
    return True


class AudioExportWindow(wx.Frame):
    def __init__(self, parent, book, settings, path, pages=None):
        super().__init__(
            parent,
            title=tr("speech-saving-as-audio", title=book.title or "book"),
            size=(560, 380),
            style=wx.DEFAULT_FRAME_STYLE,
        )
        self.book = book
        self.settings = settings
        self.path = path
        self.pages = pages
        self._cancel = threading.Event()
        self._save_partial = threading.Event()
        self._closed = False
        self._finished = False
        self._started = time.time()

        panel = wx.Panel(self)
        sizer = wx.BoxSizer(wx.VERTICAL)

        if settings.get("tts_engine") == tts.ENGINE_KOKORO:
            intro_text = tr("speech-kokoro-generating-audio-on")
        else:
            intro_text = tr("speech-gemini-generating-audio-through")
        intro = wx.StaticText(panel, label=intro_text)
        intro.Wrap(510)
        sizer.Add(intro, 0, wx.ALL, 8)

        log_label = wx.StaticText(panel, label=tr("speech-progress"))
        sizer.Add(log_label, 0, wx.LEFT, 8)
        self.log = wx.TextCtrl(panel, style=wx.TE_MULTILINE | wx.TE_READONLY, size=(510, 180))
        sizer.Add(self.log, 1, wx.EXPAND | wx.ALL, 8)

        self.gauge = wx.Gauge(panel, range=100)
        sizer.Add(self.gauge, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)

        self.cancel_button = wx.Button(panel, wx.ID_CANCEL, tr("speech-stop"))
        self.cancel_button.Bind(wx.EVT_BUTTON, self.on_cancel)
        sizer.Add(self.cancel_button, 0, wx.ALL | wx.ALIGN_RIGHT, 8)

        panel.SetSizer(sizer)
        outer = wx.BoxSizer(wx.VERTICAL)
        outer.Add(panel, 1, wx.EXPAND)
        self.SetSizer(outer)
        self.log.SetFocus()

        self.Bind(wx.EVT_CLOSE, self.on_close)
        self.Bind(wx.EVT_CHAR_HOOK, self._on_char_hook)
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        appicon.apply_to(self)

    # ----- worker ---------------------------------------------------------

    def _run(self):
        def on_progress(message, done, total):
            self._post(self._append, message, done, total)

        try:
            seconds = tts.write_mp3(
                self.book,
                self.path,
                self.settings,
                on_progress=on_progress,
                cancel_check=self._cancel.is_set,
                pages=self.pages,
                save_partial_check=self._save_partial.is_set,
            )
        except Exception as error:
            self._post(self._done, None, str(error))
            return
        self._post(self._done, seconds, None)

    def _post(self, fn, *args):
        def safe():
            if self._closed:
                return
            try:
                fn(*args)
            except RuntimeError:
                pass

        wx.CallAfter(safe)

    # ----- UI thread ------------------------------------------------------

    def _append(self, message, done, total):
        # Reading a book aloud is slow enough that "how much
        # longer?" is the real question, and a percentage alone
        # does not answer it. The estimate goes on the end of the
        # progress line rather than into a label of its own: a
        # label that changes quietly is never read out, so it
        # would not exist for the people this is written for.
        # Only once a part has finished, since an estimate from
        # nothing is a guess.
        if total and 0 < done < total:
            elapsed = time.time() - self._started
            message += "  " + tr(
                "speech-about-left", describe=_describe(elapsed / done * (total - done))
            )
        self.log.AppendText(message + "\n")
        if not total:
            return
        percent = int(done * 100 / total)
        self.gauge.SetValue(percent)
        self.SetTitle(
            tr("speech-saving-as-audio-percent", title=self.book.title or "book", percent=percent)
        )

    def _done(self, seconds, error):
        self._finished = True
        if error:
            self.log.AppendText(tr("common-stopped", error=error) + "\n")
        elif seconds is None:
            self.log.AppendText(tr("speech-stopped-no-completed-audio") + "\n")
        elif self._cancel.is_set():
            self.log.AppendText(
                tr(
                    "speech-stopped-saved-completed-audio",
                    duration_label=self._duration_label(seconds),
                    path=self.path,
                )
                + "\n"
            )
        else:
            self.log.AppendText(
                tr(
                    "speech-finished-saved-audio",
                    duration_label=self._duration_label(seconds),
                    path=self.path,
                )
                + "\n"
            )
        self.cancel_button.SetLabel(tr("common-close-button"))
        self.cancel_button.Enable(True)
        self.cancel_button.SetDefault()
        self.cancel_button.SetFocus()

    @staticmethod
    def _duration_label(seconds):
        if seconds < 60:
            rounded = max(1, int(round(seconds)))
            return tr("speech-about-seconds", rounded=rounded)
        minutes = max(1, int(round(seconds / 60.0)))
        return tr("speech-about-minutes", minutes=minutes)

    # ----- closing --------------------------------------------------------

    def on_cancel(self, event):
        if self._finished or not self._thread.is_alive():
            self._shut()
            return
        if self._cancel.is_set():
            return
        self._ask_to_stop()

    def _ask_to_stop(self):
        dialog = wx.MessageDialog(
            self,
            tr("speech-save-audio-parts-have"),
            tr("speech-stop-saving-audio"),
            wx.YES_NO | wx.CANCEL | wx.ICON_QUESTION,
        )
        set_labels = getattr(dialog, "SetYesNoCancelLabels", None)
        if set_labels:
            set_labels(
                tr("speech-save-completed-audio"),
                tr("speech-stop-without-saving"),
                tr("speech-keep-generating"),
            )
        answer = dialog.ShowModal()
        dialog.Destroy()
        if answer == wx.ID_CANCEL:
            return False
        if answer == wx.ID_YES:
            self._save_partial.set()
            self.log.AppendText(tr("speech-stopping-completed-audio-will") + "\n")
        else:
            self.log.AppendText(tr("speech-stopping-without-saving-completed") + "\n")
        self._cancel.set()
        self.cancel_button.SetLabel(tr("speech-stopping"))
        self.cancel_button.Enable(False)
        return True

    def on_close(self, event):
        if self._finished or not self._thread.is_alive():
            self._shut()
            return
        if self._cancel.is_set():
            answer = wx.MessageBox(
                tr("speech-audio-still-being-stopped"),
                tr("speech-close-audio-progress"),
                wx.YES_NO | wx.ICON_QUESTION,
                self,
            )
            if answer == wx.YES:
                self._shut()
            return
        self._ask_to_stop()

    def _shut(self):
        self._closed = True
        self.Destroy()

    def _on_char_hook(self, event):
        if event.GetKeyCode() == wx.WXK_ESCAPE:
            self.on_cancel(event)
        elif keyhelp.consume_arrow_navigation(event, wx.Window.FindFocus()):
            return
        else:
            event.Skip()
