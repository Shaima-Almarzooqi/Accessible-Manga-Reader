"""The window itself: the run on its thread, the log, and how it ends."""

import threading
from collections.abc import Callable

import wx

from core import diagnostics, jobs, reading
from core.app_settings import Settings
from core.library import Book
from core.reading import ProcessResult
from core.services import api_keys
from core.texts import tr
from gui import appicon, busy, keys
from gui.bases import WorkWindow, post
from gui.fields import button
from gui.messages import ask, tell

from .pages import ConvertedPages

# Called when the window closes, with whether the reader wants to read the book now.
OnClosed = Callable[[bool], None]


class ProcessingWindow(WorkWindow):
    """A frame, so it has its own place in Alt+Tab: another book can be read meanwhile.

    How far it is goes to the title too, which a screen reader reads out with one key.
    """

    def __init__(
        self,
        parent: wx.Window | None,
        book: Book,
        settings: Settings,
        pages: list[int] | None = None,
        on_closed: OnClosed = lambda _read_now: None,
    ) -> None:
        """pages: only these, and not every page without a script."""
        super().__init__(
            parent,
            title=tr("processing-window", title=book.title or tr("common-book")),
            size=(640, 620),
            style=wx.DEFAULT_FRAME_STYLE,
        )
        self.book = book
        self.on_closed = on_closed
        self._stop = threading.Event()
        self._over = False

        panel = wx.Panel(self)
        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.Add(wx.StaticText(panel, label=tr("processing-progress-log")), 0, wx.LEFT | wx.TOP, 8)
        self.log = wx.TextCtrl(
            panel, style=wx.TE_MULTILINE | wx.TE_READONLY | wx.TE_DONTWRAP, size=(560, 140)
        )
        sizer.Add(self.log, 1, wx.EXPAND | wx.ALL, 8)
        self.pages = ConvertedPages(panel, sizer, book, settings)
        self.gauge = wx.Gauge(panel, range=100)
        sizer.Add(self.gauge, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)
        buttons = wx.BoxSizer(wx.HORIZONTAL)
        self.read_button = button(panel, tr("processing-read-now"), lambda: self._shut(True))
        self.read_button.Hide()
        buttons.Add(self.read_button, 0, wx.RIGHT, 8)
        self.cancel_button = wx.Button(panel, wx.ID_CANCEL, tr("common-cancel-button"))
        self.cancel_button.Bind(wx.EVT_BUTTON, lambda _event: self.cancel())
        buttons.Add(self.cancel_button, 0)
        self.offered = self.cancel_button  # what Enter presses at the end
        sizer.Add(buttons, 0, wx.ALL | wx.ALIGN_RIGHT, 8)
        panel.SetSizer(sizer)
        outer = wx.BoxSizer(wx.VERTICAL)
        outer.Add(panel, 1, wx.EXPAND)
        self.SetSizer(outer)
        self.log.SetFocus()

        self.Bind(wx.EVT_CLOSE, self._on_close)
        self.Bind(wx.EVT_CHAR_HOOK, self._on_char_hook)
        threading.Thread(target=self._run, args=(settings, pages), daemon=True).start()
        appicon.apply_to(self)

    # On the thread.

    def _run(self, settings: Settings, pages: list[int] | None) -> None:
        try:
            result = reading.process_book(
                self.book,
                settings,
                on_progress=lambda *progress: post(self, self._on_progress, *progress),
                cancel_check=self._stop.is_set,
                pages=pages,
            )
        except Exception as error:  # noqa: BLE001 the window would wait for this thread for ever
            diagnostics.failure("processing", "run ended", error)
            result = ProcessResult(error=tr("common-unexpected-error", error=error))
        post(self, self._on_end, result)

    # In the window.

    def _say(self, message: str) -> None:
        self.log.AppendText(f"{message}\n")

    def _on_progress(self, message: str, done: int, total: int) -> None:
        self._say(message)
        self.pages.take_in()
        if total:
            percent = 100 * done // total
            self.gauge.SetValue(percent)
            title = self.book.title or "book"
            self.SetTitle(tr("processing-processing-percent", title=title, percent=percent))

    def _on_end(self, result: ProcessResult) -> None:
        # At once: another book can start while this window is still open to read in.
        jobs.registry.finish(self.book)
        self._over = True
        self.pages.take_in()
        for line in self._report(result):
            self._say(line)
        self.cancel_button.SetLabel(tr("common-close-button"))
        # Also after a cancel or a fault: what was saved can be read.
        can_read = self.book.can_be_read()
        if can_read:
            self._say(tr("processing-select-read-now-start"))
            self.read_button.Show()
            self.Layout()
        self.offered = self.read_button if can_read else self.cancel_button
        self.offered.SetDefault()
        self.offered.SetFocus()

    def _report(self, result: ProcessResult) -> list[str]:
        lines = []
        # Named, or a page that did not come back looks like a fault of this window.
        if missing := self.book.unprocessed_pages():
            pages = ", ".join(map(str, missing))
            lines.append(
                tr("processing-not-converted-yet-choose", missing=len(missing), join=pages)
            )
        if result.error:
            lines.append(tr("common-stopped", error=result.error))
        elif result.cancelled:
            lines.append(tr("processing-cancelled-pages-were-saved", pages_done=result.pages_done))
        else:
            lines.append(tr("processing-finished-pages-processed", pages_done=result.pages_done))
            if failed := len(result.pages_failed):
                lines.append(tr("processing-pages-failed-will-retried", pages_failed=failed))
        return lines

    # Closing.

    def cancel(self) -> None:
        """First stop, then close. A request that is out is not waited for: what comes back
        is saved, and nothing more is asked."""
        if self._over or self._stop.is_set():
            self._shut(False)
            return
        self._stop.set()
        self._say(tr("processing-cancelling-progress-so-far"))
        self.cancel_button.SetLabel(tr("processing-close-now"))

    def _shut(self, read_now: bool) -> None:
        if self.closed:
            return
        self.closed = True
        self._stop.set()
        jobs.registry.finish(self.book)
        self.on_closed(read_now)
        self.Destroy()

    def question_before_quitting(self) -> str:
        title = self.book.title or tr("library-a-book")
        return "" if self._over else tr("library-still-being-processed-quit", title=title)

    def _on_close(self, event: wx.CloseEvent) -> None:
        title = self.book.title or "This book"
        question = tr("processing-still-being-processed-stop", title=title)
        wanted = self._over or not event.CanVeto()
        if wanted or ask(self, question, tr("processing-stop-processing")):
            self._shut(False)

    def _on_char_hook(self, event: wx.KeyEvent) -> None:
        code, focus = event.GetKeyCode(), wx.Window.FindFocus()
        turns = self.pages.one_by_one and focus is self.pages.field
        if code == wx.WXK_ESCAPE:
            self.cancel()
        elif keys.activate_focused_button(event, focus):
            return
        elif code in keys.ENTER_KEYS and self._over:
            self._shut(self.offered is self.read_button)
        elif code == wx.WXK_PAGEDOWN and turns:
            self.pages.next()
        elif code == wx.WXK_PAGEUP and turns:
            self.pages.previous()
        elif not keys.consume_arrow_navigation(event, focus):
            event.Skip()


def has_key(parent: wx.Window | None, settings: Settings) -> bool:
    """Whether there is a key for the chosen service. Without one the reader hears where it goes."""
    if api_keys.for_service(settings, settings["provider"]):
        return True
    tell(parent, tr("library-enter-api-key-settings"), tr("library-api-key-required"))
    return False


def start_processing(
    parent: wx.Window | None,
    book: Book,
    settings: Settings,
    pages: list[int] | None = None,
    on_closed: OnClosed = lambda _read_now: None,
) -> bool:
    """Open the window. False, after saying why, while another book is being read."""
    if busy.any_book(parent):
        return False
    jobs.registry.start(book)
    ProcessingWindow(parent, book, settings, pages, on_closed).Show()
    return True
