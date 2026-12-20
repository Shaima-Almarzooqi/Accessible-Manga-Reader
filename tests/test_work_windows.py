"""Windows that show work, and the windows they were started from."""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import wx

from core import app_settings, jobs
from core.speech import Choice
from core.updating import Asset, Kind, Update
from gui.bases import work_windows
from gui.library import MainFrame
from gui.processing import ProcessingWindow, start_processing
from gui.reader import ReaderFrame
from gui.speech.recording import RecordingWindow
from gui.updating import offer
from gui.updating.download import UpdateDownloadWindow

from .conftest import Keep, MakeBook, Questions, Threads, let_closed_windows_go

UPDATE = Update("9.9.9", "", "https://example.com", [])


@pytest.fixture
def main(keep: Keep, threads: Threads, monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    monkeypatch.setattr(wx.TopLevelWindow, "Show", lambda _window: True)
    yield keep(MainFrame())
    jobs.registry.finish()


def record(parent: Any, book: Any) -> Any:
    choice = Choice("kokoro", "en-us", "af_heart", "", False)
    return RecordingWindow(parent, book, app_settings.load(), choice, ["A."], Path("a.mp3"))


def test_work_goes_on_when_the_reader_it_was_started_from_closes(
    main: Any, make_book: MakeBook
) -> None:
    book = make_book("Harbour Lights", read=1)
    reader = ReaderFrame(main, book, main.settings)
    recording = record(reader, book)
    reader.work._start([2])
    (processing,) = [
        window
        for window in wx.GetTopLevelWindows()
        if isinstance(window, ProcessingWindow) and window.book is book
    ]
    reader.Close()
    let_closed_windows_go()
    assert not reader
    assert recording
    assert processing
    processing.cancel()
    processing.cancel()
    let_closed_windows_go()
    assert not processing
    assert not jobs.registry.busy_reason()


def test_the_app_asks_before_it_breaks_off_work(
    main: Any, make_book: MakeBook, questions: Questions
) -> None:
    book = make_book("Harbour Lights", read=1)
    recording = record(main, book)
    start_processing(main, book, main.settings)
    questions.answers = [wx.YES, wx.NO, wx.YES, wx.YES]
    main.Close()
    let_closed_windows_go()
    assert main
    assert not recording._stopped.is_set()
    main.Close()
    let_closed_windows_go()
    assert not main
    assert recording._stopped.is_set()
    first, second = questions.asked[:2]
    assert "'Harbour Lights' is still being saved as audio. Quit anyway?" in first
    assert "'Harbour Lights' is still being processed. Quit anyway?" in second


def test_an_update_waits_for_work(main: Any, make_book: MakeBook, questions: Questions) -> None:
    recording = record(main, make_book("Harbour Lights", read=1))
    asset = Asset("app.zip", "x", 1)
    offer._install(main, UPDATE, asset, Kind.FOLDER)
    assert questions.asked[0].startswith("Still busy: Saving Harbour Lights as audio. The update")
    assert work_windows(main) == [recording]
    recording._on_end("Finished.")
    offer._install(main, UPDATE, asset, Kind.FOLDER)
    assert len(work_windows(main)) == 2


def test_what_is_over_is_not_asked_about(main: Any, make_book: MakeBook) -> None:
    recording = record(main, make_book("Harbour Lights", read=1))
    recording._on_end("Finished.")
    UpdateDownloadWindow(main, UPDATE, Asset("app.zip", "x", 1), Kind.FOLDER)
    main.Close()
    let_closed_windows_go()
    assert not main
