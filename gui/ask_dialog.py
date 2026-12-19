"""Asking a model about the page that is open.

It looks at the pictures of the pages again, with their script and the character notes beside
them. The questions before go along, so the next one can follow on them. Nothing is saved.
"""

import threading

import wx

from core import ask, conversation, diagnostics
from core.app_settings import Settings
from core.library import Book
from core.services.errors import ApiError
from core.texts import tr

from .bases import Dialog
from .fields import button
from .html_view import web_view
from .messages import complain, copy_text, tell

THIS_PAGE, WITH_ITS_NEIGHBOURS, A_RANGE = range(3)


class AskDialog(Dialog):
    """The conversation is a web page with a heading for each question, so H goes through it."""

    def __init__(
        self, parent: wx.Window | None, book: Book, settings: Settings, current_page: int
    ) -> None:
        super().__init__(
            parent,
            title=tr("ask-ask-about-page", title=book.title or "Book"),
            size=(640, 560),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        self.book = book
        self.settings = settings
        self.current_page = current_page
        self.history: list[tuple[str, str]] = []
        # The question that is out, and the sign to stop it. Each has a sign of its own, so an
        # answer that comes after that is recognised.
        self.waiting: threading.Event | None = None
        self.asked = ""

        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.Add(wx.StaticText(self, label=tr("ask-question")), 0, wx.ALL, 6)
        self.question = wx.TextCtrl(self, style=wx.TE_MULTILINE, size=(-1, 70))
        sizer.Add(self.question, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 6)
        self._add_scope(sizer)
        self.ask_button = button(self, tr("ask-ask"), self.ask_or_stop)
        self.ask_button.SetDefault()
        sizer.Add(self.ask_button, 0, wx.LEFT | wx.BOTTOM, 6)
        self.answers = web_view(self, tr("ask-answers"))
        sizer.Add(self.answers, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 6)
        buttons = wx.BoxSizer(wx.HORIZONTAL)
        buttons.Add(button(self, tr("ask-copy-answer"), self.copy), 0, wx.RIGHT, 6)
        buttons.Add(wx.Button(self, wx.ID_CANCEL, tr("ask-close")), 0)
        sizer.Add(buttons, 0, wx.ALL, 6)
        self.SetSizer(sizer)

        self.Bind(wx.EVT_BUTTON, lambda _event: self.EndModal(wx.ID_CANCEL), id=wx.ID_CANCEL)
        self.SetAffirmativeId(wx.ID_OK)
        self.SetEscapeId(wx.ID_CANCEL)
        self.question.SetFocus()
        wx.CallAfter(self._show)

    def _add_scope(self, sizer: wx.Sizer) -> None:
        self.scope = wx.RadioBox(
            self,
            label=tr("ask-pages-look-at"),
            choices=[
                tr("ask-page-page", current_page=self.current_page),
                tr("ask-page-plus-previous-next"),
                tr("ask-page-range-at-most", max_ask_pages=ask.MAX_ASK_PAGES),
            ],
            majorDimension=1,
            style=wx.RA_SPECIFY_COLS,
        )
        self.scope.Bind(wx.EVT_RADIOBOX, self._on_scope)
        sizer.Add(self.scope, 0, wx.EXPAND | wx.ALL, 6)
        row = wx.BoxSizer(wx.HORIZONTAL)
        self.first = self._add_page_number(row, tr("common-from-page"), space=10)
        self.last = self._add_page_number(row, tr("ask-page"), space=0)
        sizer.Add(row, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)

    def _add_page_number(self, row: wx.BoxSizer, label: str, space: int) -> wx.SpinCtrl:
        row.Add(wx.StaticText(self, label=label), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)
        number = wx.SpinCtrl(self, min=1, max=self.book.page_count, initial=self.current_page)
        number.Enable(False)
        row.Add(number, 0, wx.RIGHT, space)
        return number

    def _on_scope(self, _event: wx.CommandEvent) -> None:
        for number in (self.first, self.last):
            number.Enable(self.scope.GetSelection() == A_RANGE)

    def _pages(self) -> list[int]:
        here, scope = self.current_page, self.scope.GetSelection()
        if scope == A_RANGE:
            first, last = sorted((self.first.GetValue(), self.last.GetValue()))
        elif scope == WITH_ITS_NEIGHBOURS:
            first, last = max(1, here - 1), min(here + 1, self.book.page_count)
        else:
            first = last = here
        return list(range(first, last + 1))

    def _show(self, question: str = "", status: str = "") -> None:
        """The conversation, with a question that has no answer yet and how it is doing."""
        if self:
            title = self.book.title or tr("common-book")
            pending = (question, status) if question else None
            language = self.settings["output_language"]
            html = conversation.page(title, self.history, language, pending)
            self.answers.SetPage(html, "")

    # Asking.

    def ask_or_stop(self) -> None:
        if self.waiting:
            self.stop()
        elif question := self.question.GetValue().strip():
            self._ask(question)
        else:
            self.question.SetFocus()

    def _ask(self, question: str) -> None:
        self.waiting = threading.Event()
        self.asked = question
        self._show(question, tr("ask-waiting-answer-usually-takes"))
        self.ask_button.SetLabel(tr("ask-stop"))
        work = (question, self._pages(), self.history, self.waiting)
        threading.Thread(target=self._work, args=work, daemon=True).start()

    def _work(
        self, question: str, pages: list[int], history: list[tuple[str, str]], stop: threading.Event
    ) -> None:
        """On the thread."""
        answer = error = ""
        try:
            answer = ask.ask_question(
                self.book,
                self.settings,
                question,
                pages,
                history=history,
                cancel_check=stop.is_set,
            )
        except ApiError as problem:
            error = str(problem)
        except Exception as problem:  # noqa: BLE001 whatever it was, the reader is waiting
            diagnostics.failure("ask", "no answer", problem)
            error = tr("common-unexpected-error", error=problem)
        wx.CallAfter(self._finish, stop, question, answer, error)

    def _finish(self, stop: threading.Event, question: str, answer: str, error: str) -> None:
        if not self or stop is not self.waiting:
            return
        self._wait_no_more()
        if error:
            self._show(question, tr("ask-question-could-not-answered", error=error))
            complain(self, error, tr("common-ask-about-page"))
            return
        self.history.append((question, answer))
        if self.question.GetValue().strip() == question:
            self.question.SetValue("")  # and not the next one, typed while waiting
        self._show()

    def _wait_no_more(self) -> None:
        if self.waiting:
            self.waiting.set()
        self.waiting = None
        self.ask_button.SetLabel(tr("ask-ask"))

    def stop(self) -> None:
        self._wait_no_more()
        self._show(self.asked, tr("ask-stopped-before-ai-answered"))
        self.question.SetFocus()

    def EndModal(self, code: int) -> None:
        self._wait_no_more()
        super().EndModal(code)

    def copy(self) -> None:
        """The last answer, to the clipboard."""
        title = tr("common-ask-about-page")
        if self.history:
            copy_text(self, self.history[-1][1], tr("ask-copied"), title)
        else:
            tell(self, tr("ask-nothing-to-copy"), title)
