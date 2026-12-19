"""The window that asks a model about a page."""

from collections.abc import Callable, Iterator
from typing import Any
from unittest.mock import MagicMock

import pytest
import wx

from core import app_settings, ask
from core.services.errors import ApiError
from gui.ask_dialog import AskDialog

from .conftest import (
    Keep,
    MakeBook,
    Questions,
    Threads,
    WebViewStandIn,
    click,
    find,
    inside,
    press_key,
)

QUESTION = "Question:"
WHERE = "Pages to look at"


class Model:
    """Answers what the test tells it to, and remembers what it was asked."""

    def __init__(self) -> None:
        self.asked: list[tuple[str, list[int], list[tuple[str, str]]]] = []
        self.answer: Callable[[], str] = lambda: "It is a door."
        self.stopped: Callable[[], bool] = lambda: False
        self.wrong: AssertionError | None = None

    def ask(
        self, _book: Any, _settings: Any, question: str, pages: Any, history: Any, cancel_check: Any
    ) -> str:
        self.asked.append((question, list(pages), list(history)))
        self.stopped = cancel_check
        try:
            return self.answer()
        except AssertionError as error:
            self.wrong = error  # the window catches whatever goes wrong
            raise


@pytest.fixture
def model(monkeypatch: pytest.MonkeyPatch) -> Iterator[Model]:
    stand_in = Model()
    monkeypatch.setattr(ask, "ask_question", stand_in.ask)
    yield stand_in
    if stand_in.wrong:
        raise stand_in.wrong


@pytest.fixture
def open_dialog(keep: Keep, make_book: MakeBook, threads: Threads, model: Model) -> Any:
    def start(page: int = 2, pages: int = 3) -> Any:
        book = make_book("Harbour Lights", pages=pages, read=1)
        return keep(AskDialog(None, book, app_settings.load(), page))

    return start


def shown(dialog: Any) -> str:
    (view,) = [control for control in inside(dialog) if isinstance(control, WebViewStandIn)]
    return view.html


def put(dialog: Any, question: str) -> None:
    find(dialog, QUESTION).SetValue(question)
    click(dialog, "Ask")


def pick(dialog: Any, place: int) -> None:
    box = find(dialog, WHERE)
    box.SetSelection(place)
    box.ProcessEvent(wx.CommandEvent(wx.wxEVT_RADIOBOX, box.GetId()))


def test_questions_and_answers_stay_and_go_along_with_the_next(
    open_dialog: Any, model: Model, threads: Threads
) -> None:
    dialog = open_dialog()
    assert "No questions yet." in shown(dialog)
    put(dialog, " What is this? ")
    assert "Question 1: What is this?" in shown(dialog)
    assert "Waiting for the answer." in shown(dialog)
    threads.work()
    assert "<p>It is a door.</p>" in shown(dialog)
    assert find(dialog, QUESTION).GetValue() == ""
    model.answer = lambda: "Ann's."
    put(dialog, "Whose?")
    threads.work()
    assert "It is a door." in shown(dialog)
    assert model.asked == [
        ("What is this?", [2], []),
        ("Whose?", [2], [("What is this?", "It is a door.")]),
    ]


def test_without_a_question_nothing_is_asked(
    open_dialog: Any, model: Model, threads: Threads
) -> None:
    put(open_dialog(), "  ")
    assert threads.alive == []


@pytest.mark.parametrize(
    ("page", "place", "span", "pages"),
    [
        (1, 1, None, [1, 2]),
        (2, 1, None, [1, 2, 3]),
        (14, 1, None, [13, 14]),
        (2, 2, (4, 6), [4, 5, 6]),
        (2, 2, (6, 4), [4, 5, 6]),
        (2, 2, (1, 14), list(range(1, 15))),
    ],
)
def test_which_pages_it_looks_at(
    open_dialog: Any,
    model: Model,
    threads: Threads,
    page: int,
    place: int,
    span: tuple[int, int] | None,
    pages: list[int],
) -> None:
    dialog = open_dialog(page, pages=14)
    ends = [find(dialog, label) for label in ("From page:", "To page:")]
    assert [end.IsEnabled() for end in ends] == [False, False]
    pick(dialog, place)
    assert [end.IsEnabled() for end in ends] == [place == 2] * 2
    for end, number in zip(ends, span or (), strict=bool(span)):
        end.SetValue(number)
    put(dialog, "What?")
    threads.work()
    assert model.asked[0][1] == pages


def test_a_neighbour_that_was_left_out_is_not_looked_at(
    open_dialog: Any, model: Model, threads: Threads
) -> None:
    dialog = open_dialog(page=2, pages=3)
    dialog.book.left_out = [3]
    pick(dialog, 1)
    put(dialog, "What?")
    threads.work()
    assert model.asked[0][1] == [1, 2]


@pytest.mark.parametrize(
    ("error", "said"),
    [
        (ApiError("No quota left."), "No quota left."),
        (RuntimeError("no such thing"), "Unexpected error: no such thing"),
    ],
)
def test_a_question_that_fails_can_be_asked_again(
    open_dialog: Any,
    model: Model,
    threads: Threads,
    questions: Questions,
    error: Exception,
    said: str,
) -> None:
    def fail() -> str:
        raise error

    model.answer = fail
    dialog = open_dialog()
    put(dialog, "What?")
    threads.work()
    assert questions.asked == [said]
    assert "This question could not be answered." in shown(dialog)
    assert find(dialog, QUESTION).GetValue() == "What?"
    model.answer = lambda: "A door."
    click(dialog, "Ask")
    threads.work()
    assert model.asked[1] == ("What?", [2], [])


def test_stopping_leaves_the_question_there(
    open_dialog: Any, model: Model, threads: Threads
) -> None:
    dialog = open_dialog()
    put(dialog, "What?")

    def answer() -> str:
        click(dialog, "Stop")
        assert model.stopped()
        return "Too late."

    model.answer = answer
    threads.work()
    assert "Stopped before the AI answered." in shown(dialog)
    assert "Too late." not in shown(dialog)
    assert find(dialog, QUESTION).GetValue() == "What?"
    assert find(dialog, "Ask").IsEnabled()


@pytest.mark.parametrize("escape", [True, False])
def test_closing_stops_the_question(
    open_dialog: Any,
    model: Model,
    threads: Threads,
    ended: list[int],
    monkeypatch: pytest.MonkeyPatch,
    escape: bool,
) -> None:
    dialog = open_dialog()
    put(dialog, "What?")

    def answer() -> str:
        if escape:
            press_key(dialog, monkeypatch, wx.WXK_ESCAPE, focus=find(dialog, QUESTION))
        else:
            click(dialog, "Close")
        assert model.stopped()
        return "Too late."

    model.answer = answer
    threads.work()
    assert ended == [wx.ID_CANCEL]


def test_the_last_answer_can_be_copied(
    open_dialog: Any,
    model: Model,
    threads: Threads,
    questions: Questions,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    copied: list[str] = []
    clipboard = MagicMock()
    clipboard.SetData = lambda data: copied.append(data.GetText())
    monkeypatch.setattr(wx, "TheClipboard", clipboard)
    dialog = open_dialog()
    click(dialog, "Copy answer")
    assert copied == []
    put(dialog, "What?")
    threads.work()
    click(dialog, "Copy answer")
    assert copied == ["It is a door."]


def test_what_is_typed_while_waiting_stays(
    open_dialog: Any, model: Model, threads: Threads
) -> None:
    dialog = open_dialog()
    put(dialog, "What?")
    find(dialog, QUESTION).SetValue("And whose is it?")
    threads.work()
    assert find(dialog, QUESTION).GetValue() == "And whose is it?"


def test_copying_says_what_came_of_it(
    open_dialog: Any,
    threads: Threads,
    model: Model,
    questions: Questions,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clipboard = MagicMock()
    monkeypatch.setattr(wx, "TheClipboard", clipboard)
    dialog = open_dialog()
    click(dialog, "Copy answer")
    put(dialog, "What?")
    threads.work()
    click(dialog, "Copy answer")
    clipboard.Open.return_value = False
    click(dialog, "Copy answer")
    assert questions.asked == [
        "There is no answer to copy yet.",
        "Answer copied.",
        "Could not access the clipboard.",
    ]
    assert clipboard.Close.call_count == 1  # or no other program can copy any more
