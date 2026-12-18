"""A run over a book: pauses, cancelling, and answers that are not what was asked."""

import time
from collections.abc import Callable
from typing import Any

import pytest

from core import app_settings, library, processor
from core.services import connect
from core.services.errors import ApiError, CancelledError

from .conftest import MakeBook


class Model:
    """Gives its answers in order. One that is an exception is raised."""

    def __init__(self, *answers: str | Exception) -> None:
        self.answers = list(answers)
        self.asked: list[str] = []

    def request_scripts(self, _system: str, content: list[Any], cancel_check: Any = None) -> str:
        self.asked.append("\n".join(block.get("text", "") for block in content))
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def pages(*numbers: int) -> str:
    return "\n".join(f"=== PAGE {n} ===\nPanel 1 (top): Page {n} as read." for n in numbers)


class Run:
    """One run over a book, with what the reader was told and how long was paused."""

    def __init__(self) -> None:
        self.said: list[str] = []
        self.paused = 0.0

    def __call__(
        self, book: Any, model: Model, cancel: Callable[[], bool] | None = None, **settings: Any
    ) -> Any:
        self.model = model
        return processor.process_book(
            book,
            {**app_settings.DEFAULTS, "request_delay_seconds": 0, **settings},
            on_progress=lambda message, _done, _total: self.said.append(message),
            cancel_check=cancel,
        )


@pytest.fixture
def run(monkeypatch: pytest.MonkeyPatch) -> Run:
    current = Run()

    def sleep(seconds: float) -> None:
        current.paused += seconds

    monkeypatch.setattr(connect, "create_client", lambda _settings: current.model)
    monkeypatch.setattr(time, "sleep", sleep)
    return current


def test_it_pauses_between_requests_but_not_after_the_last(run: Run, make_book: MakeBook) -> None:
    book = make_book("A book", pages=3)
    run(book, Model(pages(1), pages(2), pages(3)), pages_per_request=1, request_delay_seconds=4)
    assert run.paused == 8


def test_it_pauses_after_an_answer_it_could_not_read_too(run: Run, make_book: MakeBook) -> None:
    """The service counts that request as well."""
    book = make_book("A book", pages=2)
    result = run(
        book, Model("I see no image.", pages(2)), pages_per_request=1, request_delay_seconds=4
    )
    assert run.paused == 4
    assert (result.pages_done, result.pages_failed) == (1, [1])


def test_a_reader_who_stops_gets_no_error(run: Run, make_book: MakeBook) -> None:
    book = make_book("A book", pages=2)
    result = run(book, Model(pages(1), CancelledError()), pages_per_request=1)
    assert result.cancelled
    assert (result.error, result.pages_failed) == ("", [])
    assert library.Book.load(book.workspace).scripts.keys() == {1}


def test_a_service_that_says_cancelled_is_not_the_reader(run: Run, make_book: MakeBook) -> None:
    failed = ApiError("Gemini request failed: HTTP 499. The operation was Cancelled.")
    result = run(make_book("A book", pages=1), Model(failed))
    assert not result.cancelled
    assert "HTTP 499" in result.error
    assert result.pages_failed == [1]
