"""The window a book is processed in, from the first page to the last word."""

from collections.abc import Callable, Iterator
from typing import Any

import pytest
import wx

from core import app_settings, jobs, reading
from core.reading import ProcessResult
from gui.processing import window as processing_window

from .conftest import (
    Keep,
    MakeBook,
    Questions,
    Threads,
    click,
    find,
    let_closed_windows_go,
    press_key,
)

LOG = "Progress log:"
PAGES = "Converted pages"


class Job:
    """A book with its window. Does what the test puts in `work`, as a model would."""

    def __init__(self, book: Any, threads: Threads) -> None:
        self.book = book
        self.threads = threads
        self.window: Any = None
        self.ended: list[bool] = []  # whether the reader wants to read the book now
        self.stopped: Callable[[], bool] = lambda: False
        self.say: Callable[[str, int, int], None] = lambda *_: None
        self.asked: Any = None
        self.work: Callable[[], ProcessResult] = ProcessResult
        self.wrong: AssertionError | None = None

    def process(
        self, _book: Any, _settings: Any, on_progress: Any, cancel_check: Any, pages: Any
    ) -> ProcessResult:
        self.say, self.stopped, self.asked = on_progress, cancel_check, pages
        try:
            return self.work()
        except AssertionError as error:
            self.wrong = error  # the window catches whatever goes wrong in a run
            raise

    def read(self, page: int, total: int = 3) -> None:
        self.book.scripts[page] = f"Panel 1 (top): Scene {page}."
        self.say(f"Saved page {page}.", len(self.book.scripts), total)

    def run(self) -> None:
        self.threads.work()
        if self.wrong:
            raise self.wrong

    @property
    def log(self) -> list[str]:
        return str(find(self.window, LOG).GetValue()).strip().split("\n")

    @property
    def page(self) -> str:
        return str(find(self.window, PAGES).GetValue())

    @property
    def label(self) -> str:
        (text,) = [
            control.GetLabel().replace("&", "")
            for control in self.window.GetChildren()[0].GetChildren()
            if isinstance(control, wx.StaticText) and PAGES in control.GetLabel().replace("&", "")
        ]
        return str(text)


OpenJob = Callable[..., Job]


@pytest.fixture
def open_job(
    keep: Keep, make_book: MakeBook, threads: Threads, monkeypatch: pytest.MonkeyPatch
) -> Iterator[OpenJob]:
    def start(read: int = 0, pages: Any = None, **settings: Any) -> Job:
        job = Job(make_book("Harbour Lights", pages=3, read=read), threads)
        monkeypatch.setattr(reading, "process_book", job.process)
        chosen: Any = {**app_settings.load(), **settings}
        jobs.registry.start(job.book)
        job.window = keep(
            processing_window.ProcessingWindow(
                None,
                job.book,
                chosen,
                pages=pages,
                on_closed=job.ended.append,
            )
        )
        return job

    yield start
    jobs.registry.finish()


# While it runs.


def test_progress_is_in_the_log_the_title_and_the_bar(open_job: OpenJob) -> None:
    job = open_job(pages=[1, 2])
    assert job.window.GetTitle() == "Processing Harbour Lights"
    seen: list[tuple[str, int]] = []

    def work() -> ProcessResult:
        for page in (1, 2):
            job.read(page)
            bar = next(c for c in job.window.GetChildren()[0].Children if isinstance(c, wx.Gauge))
            seen.append((job.window.GetTitle(), bar.GetValue()))
        return ProcessResult(pages_done=2)

    job.work = work
    job.run()
    assert job.asked == [1, 2]
    assert seen == [
        ("Processing Harbour Lights - 33 percent", 33),
        ("Processing Harbour Lights - 66 percent", 66),
    ]
    assert job.log[:2] == ["Saved page 1.", "Saved page 2."]


def test_pages_can_be_read_one_by_one_while_the_rest_comes_in(
    open_job: OpenJob, monkeypatch: pytest.MonkeyPatch
) -> None:
    bells: list[int] = []
    monkeypatch.setattr(wx, "Bell", lambda: bells.append(1))
    job = open_job()
    shown: list[tuple[str, str]] = []

    def note() -> None:
        shown.append((job.label, job.page.split("\n")[-1]))

    def work() -> ProcessResult:
        click(job.window, "Next page")
        job.read(2)
        note()
        job.read(3)
        note()  # whoever reads page 2 is left alone
        click(job.window, "Next page")
        note()
        job.read(1)
        note()  # a page that came late does not move it either
        press_key(job.window, monkeypatch, wx.WXK_PAGEUP, focus=find(job.window, PAGES))
        press_key(job.window, monkeypatch, wx.WXK_PAGEUP, focus=find(job.window, PAGES))
        note()
        click(job.window, "Previous page")
        return ProcessResult(pages_done=3)

    job.work = work
    job.run()
    assert shown == [
        ("Converted pages: showing page 2, 1 of 1 converted", "Panel 1 (top): Scene 2."),
        ("Converted pages: showing page 2, 1 of 2 converted", "Panel 1 (top): Scene 2."),
        ("Converted pages: showing page 3, 2 of 2 converted", "Panel 1 (top): Scene 3."),
        ("Converted pages: showing page 3, 3 of 3 converted", "Panel 1 (top): Scene 3."),
        ("Converted pages: showing page 1, 1 of 3 converted", "Panel 1 (top): Scene 1."),
    ]
    assert len(bells) == 2


def test_what_the_check_corrects_is_there_when_a_page_is_shown_again(open_job: OpenJob) -> None:
    job = open_job()
    shown: list[str] = []

    def work() -> ProcessResult:
        job.read(1)
        job.read(2)
        job.book.scripts[1] = "Ann shut the door."
        job.say("The story is checked, and corrected in 1 place.", 2, 2)
        shown.append(job.page.split("\n")[-1])  # not under the hands of who reads it
        click(job.window, "Next page")
        click(job.window, "Previous page")
        shown.append(job.page.split("\n")[-1])
        return ProcessResult(pages_done=2)

    job.work = work
    job.run()
    assert shown == ["Panel 1 (top): Scene 1.", "Ann shut the door."]


def test_all_pages_can_be_in_one_text(open_job: OpenJob) -> None:
    job = open_job(read=1, converted_pages_one_page=False, show_panel_labels=False)

    def work() -> ProcessResult:
        job.read(2)
        return ProcessResult(pages_done=1)

    job.work = work
    job.run()
    assert job.page == 'Page 1 of 3\nA door.\nAnn: "Page 1."\nPage 2 of 3\nScene 2.\n'
    with pytest.raises(AssertionError):
        find(job.window, "Next page")


# At the end.


@pytest.mark.parametrize(
    ("result", "said"),
    [
        (ProcessResult(pages_done=1), ["Finished. 1 page processed."]),
        (
            ProcessResult(pages_done=1, pages_failed=[2]),
            [
                "Finished. 1 page processed.",
                "1 page failed and will be retried if you choose Process again.",
            ],
        ),
        (
            ProcessResult(pages_done=2, cancelled=True),
            ["Cancelled. 2 pages were saved and processing can be resumed at any time."],
        ),
        (ProcessResult(error="No quota left."), ["Stopped: No quota left."]),
    ],
)
def test_it_says_how_it_ended_and_offers_to_read(
    open_job: OpenJob, result: ProcessResult, said: list[str]
) -> None:
    job = open_job(read=1)
    job.work = lambda: result
    job.run()
    assert job.log == [
        "Not converted yet: pages 2, 3. Choose Process again to retry them.",
        *said,
        "Select Read now to start reading, or Close to return to your library.",
    ]
    assert not jobs.registry.busy_reason()
    assert find(job.window, "Read now").IsShown()
    click(job.window, "Read now")
    click(job.window, "Read now")
    assert job.ended == [True]


def test_without_a_page_there_is_nothing_to_read(open_job: OpenJob) -> None:
    job = open_job()
    job.work = lambda: ProcessResult(error="No key.")
    job.run()
    assert not find(job.window, "Read now").IsShown()
    click(job.window, "Close")
    let_closed_windows_go()
    assert (bool(job.window), job.ended) == (False, [False])


def test_a_mistake_of_ours_ends_the_run_too(open_job: OpenJob) -> None:
    job = open_job()

    def work() -> ProcessResult:
        raise RuntimeError("no such thing")

    job.work = work
    job.run()
    assert "Stopped: Unexpected error: no such thing" in job.log
    assert not jobs.registry.busy_reason()


@pytest.mark.parametrize(("read", "label"), [(1, "&Read now"), (0, "&Close")])
def test_at_the_end_the_focus_is_on_what_is_offered(
    open_job: OpenJob, monkeypatch: pytest.MonkeyPatch, read: int, label: str
) -> None:
    job = open_job(read=read)
    focused: list[str] = []
    monkeypatch.setattr(wx.Button, "SetFocus", lambda button: focused.append(button.GetLabel()))
    job.run()
    assert focused == [label]


@pytest.mark.parametrize(("read", "read_now"), [(1, True), (0, False)])
def test_enter_does_what_is_offered(
    open_job: OpenJob, monkeypatch: pytest.MonkeyPatch, read: int, read_now: bool
) -> None:
    job = open_job(read=read)
    assert press_key(job.window, monkeypatch, wx.WXK_RETURN, focus=find(job.window, LOG))
    job.run()
    press_key(job.window, monkeypatch, wx.WXK_RETURN, focus=find(job.window, LOG))
    assert job.ended == [read_now]


# Stopping.


@pytest.mark.parametrize("escape", [True, False])
def test_cancel_first_stops_the_run_and_then_closes(
    open_job: OpenJob, monkeypatch: pytest.MonkeyPatch, escape: bool
) -> None:
    job = open_job()

    def cancel(label: str) -> None:
        if escape:
            press_key(job.window, monkeypatch, wx.WXK_ESCAPE, focus=find(job.window, LOG))
        else:
            click(job.window, label)

    def work() -> ProcessResult:
        assert not job.stopped()
        cancel("Cancel")
        assert job.stopped()
        assert job.log[-1].startswith("Cancelling. Progress so far is saved")
        assert job.ended == []
        cancel("Close now")
        assert job.ended == [False]
        job.say("Too late to hear.", 1, 3)
        return ProcessResult(cancelled=True)

    job.work = work
    job.run()
    assert job.ended == [False]
    assert not jobs.registry.busy_reason()


def test_closing_the_window_while_it_runs_asks_first(
    open_job: OpenJob, questions: Questions
) -> None:
    job = open_job()
    questions.answers = [wx.NO, wx.YES]

    def work() -> ProcessResult:
        job.window.Close()
        assert not job.stopped()
        job.window.Close()
        assert job.stopped()
        return ProcessResult(cancelled=True)

    job.work = work
    job.run()
    assert "'Harbour Lights' is still being processed. Stop it" in questions.asked[0]
    assert (len(questions.asked), job.ended) == (2, [False])


def test_closing_it_afterwards_asks_nothing(open_job: OpenJob) -> None:
    job = open_job()
    job.run()
    job.window.Close()
    assert len(job.ended) == 1


# Starting.


def test_one_book_at_a_time(
    keep: Keep, make_book: MakeBook, questions: Questions, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(wx.TopLevelWindow, "Show", lambda window: bool(keep(window)))
    book, other = make_book("A"), make_book("B")
    settings = app_settings.load()
    try:
        assert processing_window.start_processing(None, book, settings)
        assert jobs.registry.is_processing(book)
        assert not processing_window.start_processing(None, other, settings)
        assert "'A' is still being processed" in questions.asked[0]
    finally:
        jobs.registry.finish()


# Defects.


def test_enter_presses_the_button_the_reader_is_on(
    open_job: OpenJob, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Enter on Close opened the reader, and so did Enter on Previous page."""
    job = open_job(read=2)
    job.run()
    press_key(job.window, monkeypatch, wx.WXK_RETURN, focus=find(job.window, "Next page"))
    assert (job.label.split(",")[0], job.ended) == ("Converted pages: showing page 2", [])
    press_key(job.window, monkeypatch, wx.WXK_RETURN, focus=find(job.window, "Close"))
    assert job.ended == [False]
