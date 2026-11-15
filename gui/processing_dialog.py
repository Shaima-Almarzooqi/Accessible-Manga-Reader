"""Processing dialog.

Runs processor.process_book on a worker thread and shows progress in a
read-only log control plus a gauge (which feeds NVDA's progress bar
output) and a live percentage in the window title (so NVDA+T always
answers "how far along?").

This is a wx.Frame, not a dialog, and that matters: a dialog is owned
by its parent, so it floats above the main window and gets no taskbar
or Alt+Tab entry. As a frame it is a genuinely separate window -- the
library and any open readers stay reachable while a book is processed,
so you can Alt+Tab away and read one book while another is converted.
core.jobs tracks the single job in flight so the rest of the app can
refuse actions that would disturb it.

A second read-only control shows the pages converted so far, so a book
can be read as it is produced instead of waiting for the whole run.

Cancelling: the first press of Cancel tells the processor to stop and
immediately relabels the button "Close now" -- the window can be closed
right away without waiting for the in-flight network request, whose
result is simply discarded when it arrives. All completed batches are
already saved to disk, so nothing is ever lost.
"""

import threading

import wx

from core import jobs, library, processor, prompts

from . import appicon
from . import keys as keyhelp


STYLE_NAMES = {
    "panel": "panel-by-panel description",
    "story": "continuous story narration",
}


def prepare_script_style(parent, book, settings):
    """The settings one run uses, with this book's own style in them.

    The style belongs to the book, so there is nothing to reconcile
    with a global preference here; the reading options window settles
    it, and converts a book that is already partly read. This keeps
    every caller on one path to the resolved settings.
    """
    return library.processing_settings(book, settings), False


def start_processing(parent, book, settings, pages=None, on_finished=None):
    """Begin processing `book` in a modeless window.

    Returns True when a run was started. Returns False, after saying
    why, when another book is already being processed: only one job runs
    at a time, which keeps API quota predictable and stops two runs
    writing to the same book at once.

    on_finished(result, read_now) is called on the UI thread when the
    window closes, with read_now True if the user asked to start
    reading. It is called exactly once.
    """
    reason = jobs.registry.busy_reason()
    if reason:
        wx.MessageBox(reason, "Already processing",
                      wx.OK | wx.ICON_INFORMATION, parent)
        return False
    if not jobs.registry.start(book):
        return False
    window = ProcessingWindow(parent, book, settings, pages=pages,
                              on_finished=on_finished)
    window.Show()
    return True


class ProcessingWindow(wx.Frame):
    def __init__(self, parent, book, settings, pages=None, on_finished=None):
        """pages: explicit 1-based page numbers to process, or None for
        every page that is still unprocessed. Used when reprocessing a
        range, where the caller has already cleared those pages."""
        super().__init__(parent,
                         title="Processing " + (book.title or "book"),
                         size=(640, 620),
                         style=wx.DEFAULT_FRAME_STYLE)
        self.book = book
        self.settings = settings
        self.pages = pages
        self.on_finished = on_finished
        self._cancel = threading.Event()
        self._closed = False
        self._finished_flag = False
        self._notified = False
        self.result = None
        # Converted pages, and how they are presented. One page at a
        # time is the default: a single growing wall of text cannot be
        # navigated, and appending to it moves the caret out from under
        # someone who is reading.
        self.one_page = bool(settings.get("converted_pages_one_page", True))
        self._converted = {}   # page number -> display text
        self._order = []       # converted page numbers, ascending
        self._showing = None   # page number on display, or None

        panel = wx.Panel(self)
        sizer = wx.BoxSizer(wx.VERTICAL)

        log_label = wx.StaticText(panel, label="Progress &log:")
        sizer.Add(log_label, 0, wx.LEFT | wx.TOP, 8)
        self.log = wx.TextCtrl(
            panel, style=wx.TE_MULTILINE | wx.TE_READONLY | wx.TE_DONTWRAP,
            size=(560, 140))
        sizer.Add(self.log, 1, wx.EXPAND | wx.ALL, 8)

        # Pages land here as they are converted, so the book can be read
        # while the rest is still being processed.
        self.pages_label = wx.StaticText(panel, label="Converted &pages:")
        sizer.Add(self.pages_label, 0, wx.LEFT, 8)
        self.pages_view = wx.TextCtrl(
            panel, style=wx.TE_MULTILINE | wx.TE_READONLY,
            size=(560, 200))
        sizer.Add(self.pages_view, 2, wx.EXPAND | wx.ALL, 8)

        if self.one_page:
            # These also supply the Alt+P and Alt+N shortcuts, and give
            # laptops without Page Up and Page Down a way to move.
            page_nav = wx.BoxSizer(wx.HORIZONTAL)
            self.prev_page_button = wx.Button(panel, label="&Previous page")
            self.prev_page_button.Bind(wx.EVT_BUTTON,
                                       self.on_previous_converted)
            page_nav.Add(self.prev_page_button, 0, wx.RIGHT, 6)
            self.next_page_button = wx.Button(panel, label="&Next page")
            self.next_page_button.Bind(wx.EVT_BUTTON, self.on_next_converted)
            page_nav.Add(self.next_page_button, 0)
            sizer.Add(page_nav, 0, wx.LEFT | wx.BOTTOM, 8)

        self.gauge = wx.Gauge(panel, range=100)
        sizer.Add(self.gauge, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)

        buttons = wx.BoxSizer(wx.HORIZONTAL)
        # Offered only once pages have actually been processed, so the
        # button never appears when there is nothing to read. Placed
        # before Close so Tab reaches it first at the moment it matters.
        self.read_button = wx.Button(panel, wx.ID_ANY, "&Read now")
        self.read_button.Bind(wx.EVT_BUTTON, self.on_read_now)
        self.read_button.Hide()
        buttons.Add(self.read_button, 0, wx.RIGHT, 8)
        self.cancel_button = wx.Button(panel, wx.ID_CANCEL, "&Cancel")
        self.cancel_button.Bind(wx.EVT_BUTTON, self.on_cancel)
        buttons.Add(self.cancel_button, 0)
        sizer.Add(buttons, 0, wx.ALL | wx.ALIGN_RIGHT, 8)

        panel.SetSizer(sizer)
        outer = wx.BoxSizer(wx.VERTICAL)
        outer.Add(panel, 1, wx.EXPAND)
        self.SetSizer(outer)
        self.log.SetFocus()

        # Show anything already converted before this run started.
        self._show_new_pages()

        self.Bind(wx.EVT_CLOSE, self.on_close)
        self.Bind(wx.EVT_CHAR_HOOK, self._on_char_hook)
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        appicon.apply_to(self)

    # ----- worker thread --------------------------------------------------

    def _run(self):
        def on_progress(message, done, total):
            self._post(self._append, message, done, total)

        try:
            result = processor.process_book(
                self.book, self.settings,
                on_progress=on_progress,
                cancel_check=self._cancel.is_set,
                pages=self.pages)
        except Exception as error:
            # The dialog must always be told the run is over, or it
            # would wait for a worker that is no longer running.
            result = processor.ProcessResult()
            result.error = "Unexpected error: %s" % error
        self._post(self._finished, result)

    def _post(self, fn, *args):
        """Marshal a callback to the UI thread, silently dropping it if
        the dialog has already been closed (the worker may outlive it
        when the user chooses Close now)."""
        def safe():
            if self._closed:
                return
            try:
                fn(*args)
            except RuntimeError:
                pass  # underlying window already destroyed
        wx.CallAfter(safe)

    # ----- UI thread ---------------------------------------------------------

    def _show_new_pages(self):
        """Take in any pages converted since this was last called."""
        numbers = sorted(n for n in self.book.scripts
                         if 1 <= n <= self.book.page_count
                         and n not in self._converted)
        if not numbers:
            return
        for number in numbers:
            script = self.book.scripts.get(number, "")
            if not library.show_panel_labels_for(
                    self.book,
                    self.settings.get("show_panel_labels", True)):
                script = prompts.strip_panel_labels(script)
            self._converted[number] = "Page %d of %d\n%s" % (
                number, self.book.page_count, script)
        self._order = sorted(self._converted)
        if not self.one_page:
            self.pages_view.AppendText(
                "\n".join(self._converted[n] for n in numbers) + "\n")
            return
        if self._showing is None:
            self._display_page(self._order[0])
        else:
            # Someone may be reading: leave the text alone and let the
            # label report that more pages are available. The page on
            # display is tracked by its number, not its position, so a
            # page recovered out of order cannot shift it.
            self._update_pages_label()

    def _display_page(self, number):
        if number not in self._converted:
            wx.Bell()
            return
        self._showing = number
        self.pages_view.SetValue(self._converted[number])
        self.pages_view.SetInsertionPoint(0)
        self._update_pages_label()

    def _update_pages_label(self):
        if not self.one_page:
            return
        if self._showing is None or not self._order:
            self.pages_label.SetLabel("Converted &pages: none yet")
            return
        position = self._order.index(self._showing) + 1
        self.pages_label.SetLabel(
            "Converted &pages: showing page %d, %d of %d converted"
            % (self._showing, position, len(self._order)))

    def _step_converted(self, delta):
        if self._showing is None or not self._order:
            wx.Bell()
            return
        index = self._order.index(self._showing) + delta
        if not 0 <= index < len(self._order):
            wx.Bell()
            return
        self._display_page(self._order[index])
        self.pages_view.SetFocus()

    def on_next_converted(self, event):
        self._step_converted(1)

    def on_previous_converted(self, event):
        self._step_converted(-1)

    def _append(self, message, done, total):
        self.log.AppendText(message + "\n")
        self._show_new_pages()
        if total:
            percent = int(done * 100 / total)
            self.gauge.SetValue(percent)
            self.SetTitle("Processing %s - %d percent"
                          % (self.book.title or "book", percent))

    def _finished(self, result):
        self.result = result
        self._finished_flag = True
        self._show_new_pages()
        # A page the model did not return leaves a gap in the list
        # above, which looks like a display fault unless it is named.
        missing = [n for n in range(1, self.book.page_count + 1)
                   if n not in self.book.scripts]
        if missing:
            self.log.AppendText(
                "Not converted yet: page%s %s. Choose Process again "
                "to retry %s.\n"
                % ("" if len(missing) == 1 else "s",
                   ", ".join(str(n) for n in missing),
                   "it" if len(missing) == 1 else "them"))
        # The job slot is freed as soon as the work stops, so another
        # book can be started even if this window is left open to read.
        jobs.registry.finish(self.book)
        if result.error:
            self.log.AppendText("Stopped: %s\n" % result.error)
        elif result.cancelled:
            self.log.AppendText(
                "Cancelled. %d pages were saved and processing can be "
                "resumed at any time.\n" % result.pages_done)
        else:
            self.log.AppendText(
                "Finished. %d pages processed.\n" % result.pages_done)
            if result.pages_failed:
                self.log.AppendText(
                    "%d pages failed and will be retried if you choose "
                    "Process again.\n" % len(result.pages_failed))
        self.cancel_button.SetLabel("&Close")
        # Anything already saved is readable, including after a cancel or
        # an error partway through, so the offer depends on the book
        # rather than on how the run ended.
        if self.book.processed_count() > 0:
            self.log.AppendText(
                "Select Read now to start reading, or Close to return to "
                "your library.\n")
            self.read_button.Show()
            self.read_button.SetDefault()
            self.Layout()
            self.read_button.SetFocus()
        else:
            self.cancel_button.SetDefault()
            self.cancel_button.SetFocus()

    # ----- cancel / close ------------------------------------------------------

    def _shut(self, read_now):
        """Release the job slot, tell the caller once, and go away."""
        self._closed = True
        jobs.registry.finish(self.book)
        if not self._notified:
            self._notified = True
            if self.on_finished:
                self.on_finished(self.result, read_now)
        self.Destroy()

    def _close_now(self):
        self._shut(False)

    def on_read_now(self, event):
        """Close the window asking the caller to open the reader.

        The reader is opened by the library window rather than here, so
        this window can be destroyed first and the reader is never
        parented to a window that is about to disappear.
        """
        self._shut(True)

    def on_cancel(self, event):
        if self._finished_flag or not self._thread.is_alive():
            self._close_now()
            return
        if not self._cancel.is_set():
            self._cancel.set()
            self.log.AppendText(
                "Cancelling. Progress so far is saved; the request "
                "currently in flight will be discarded. You can close "
                "this window now.\n")
            self.cancel_button.SetLabel("&Close now")
            return
        self._close_now()

    def on_close(self, event):
        """The window frame's close button."""
        if self._finished_flag or not self._thread.is_alive():
            self._close_now()
            return
        # Still running: closing stops the run, so say so rather than
        # abandoning it silently.
        answer = wx.MessageBox(
            "'%s' is still being processed. Stop it and close this "
            "window? Pages already converted are saved, and you can "
            "carry on later with Process again."
            % (self.book.title or "This book"),
            "Stop processing", wx.YES_NO | wx.ICON_QUESTION, self)
        if answer != wx.YES:
            return
        self._cancel.set()
        self._close_now()

    def _on_char_hook(self, event):
        code = event.GetKeyCode()
        if code == wx.WXK_ESCAPE:
            self.on_cancel(event)
        elif (code in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER)
              and self._finished_flag):
            # Enter follows whichever button is offered as the default:
            # Read now when there is something to read, otherwise Close.
            if self.read_button.IsShown():
                self.on_read_now(event)
            else:
                self._close_now()
        elif (self.one_page and code == wx.WXK_PAGEDOWN
              and wx.Window.FindFocus() is self.pages_view):
            self._step_converted(1)
        elif (self.one_page and code == wx.WXK_PAGEUP
              and wx.Window.FindFocus() is self.pages_view):
            self._step_converted(-1)
        elif keyhelp.consume_arrow_navigation(event, wx.Window.FindFocus()):
            return
        else:
            event.Skip()
