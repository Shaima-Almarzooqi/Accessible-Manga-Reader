"""Reading lines into an MP3, from the first to the last."""

import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from core.services.errors import ApiError, CancelledError
from core.speech import Sound, SpeechError, Voice, record, recording

Speak = Callable[[str], Sound]


def a_second(_text: str) -> Sound:
    return Sound(b"\x00\x00" * 8000, 8000)


class StandIn(Voice):
    """A piece per line."""

    starting = "Here goes."

    def __init__(self, speak: Speak = a_second, workers: int = 1) -> None:
        self.says = speak
        self.workers = workers

    def split(self, lines: list[str]) -> list[str]:
        return lines

    def speak(self, text: str, stopped: Callable[[], bool]) -> Sound:
        if stopped():
            raise CancelledError
        return self.says(text)

    def sample(self) -> Sound:
        raise NotImplementedError


class Recorder:
    """Records, and stops after as many pieces as the test says."""

    def __init__(self, folder: Path) -> None:
        self.path = folder / "book.mp3"
        self.heard: list[tuple[str, int, int]] = []
        self.stopped = threading.Event()
        self.stop_after = 99

    def one_piece(self, text: str) -> Sound:
        """Says the first, and is busy with the second until it is stopped."""
        if text != "one":
            assert self.stopped.wait(30)
            raise CancelledError
        return a_second(text)

    def record(self, *lines: str, voice: Voice | None = None, keep: bool = False) -> Any:
        def on_progress(message: str, done: int, total: int) -> None:
            self.heard.append((message, done, total))
            if done == self.stop_after:
                self.stopped.set()

        return record(
            list(lines),
            voice or StandIn(),
            self.path,
            on_progress,
            self.stopped.is_set,
            lambda: keep,
        )

    @property
    def files(self) -> list[str]:
        return sorted(file.name for file in self.path.parent.iterdir())


@pytest.fixture
def recorder(tmp_path: Path) -> Recorder:
    return Recorder(tmp_path)


def test_all_of_it_becomes_one_file(recorder: Recorder) -> None:
    assert recorder.record("one", "two") == (pytest.approx(2), recorder.path, "")
    assert recorder.files == ["book.mp3"]
    assert recorder.path.read_bytes()[0] == 0xFF
    assert recorder.heard == [
        ("Here goes.", 0, 2),
        ("50 percent read.", 1, 2),
        ("100 percent read.", 2, 2),
        ("Saving the audio file.", 2, 2),
    ]


def test_pieces_stay_in_order_when_a_later_one_is_ready_first(
    recorder: Recorder, monkeypatch: pytest.MonkeyPatch
) -> None:
    class AsItIs:
        seconds = 1.0

        def __init__(self, _rate: int) -> None:
            pass

        def add(self, sound: Sound) -> bytes:
            return sound.samples

        def end(self) -> bytes:
            return b"."

    monkeypatch.setattr(recording, "Mp3", AsItIs)
    later_is_ready = threading.Event()

    def speak(text: str) -> Sound:
        if text == "one":
            assert later_is_ready.wait(30)
        else:
            later_is_ready.set()
        return Sound(text.encode(), 8000)

    recorder.record("one", "two", voice=StandIn(speak, workers=2))
    assert recorder.path.read_bytes() == b"onetwo."


def test_whoever_stops_can_keep_what_was_finished(recorder: Recorder) -> None:
    recorder.stop_after = 1
    voice = StandIn(recorder.one_piece)
    recorder.path.write_bytes(b"older")
    saved = recorder.record("one", "two", "three", voice=voice, keep=True)
    assert saved == (pytest.approx(1), recorder.path, "")
    assert recorder.files == ["book.mp3"]
    assert recorder.heard[-1] == ("Saving the completed audio.", 1, 3)


def test_whoever_stops_can_leave_everything_as_it_was(recorder: Recorder) -> None:
    recorder.path.write_bytes(b"older")
    recorder.stop_after = 1
    assert recorder.record("one", "two", voice=StandIn(recorder.one_piece)) is None
    assert (recorder.files, recorder.path.read_bytes()) == (["book.mp3"], b"older")


def test_there_is_nothing_to_keep_before_the_first_piece(recorder: Recorder) -> None:
    recorder.stop_after = 0
    assert recorder.record("one", keep=True) is None
    assert recorder.files == []


def test_stopping_keeps_what_is_done_and_waits_for_nothing_else(recorder: Recorder) -> None:
    over = threading.Event()

    def speak(text: str) -> Sound:
        if text == "two":
            recorder.stopped.set()
            assert over.wait(30)
        return a_second(text)

    try:
        saved = recorder.record("one", "two", voice=StandIn(speak), keep=True)
    finally:
        over.set()
    assert saved.seconds == pytest.approx(1)


def fails_at(wrong: str) -> Speak:
    def speak(text: str) -> Sound:
        if text == wrong:
            raise ApiError("No credit left.")
        return a_second(text)

    return speak


def test_a_fault_halfway_keeps_what_was_finished(recorder: Recorder) -> None:
    voice = StandIn(fails_at("three"))
    part = (pytest.approx(2), recorder.path, "No credit left.")
    assert recorder.record("one", "two", "three", voice=voice) == part
    whole = recorder.path.read_bytes()
    saved = recorder.record("one", "three", voice=voice)
    assert saved == (pytest.approx(1), recorder.path.with_name("book (2).mp3"), "No credit left.")
    assert (recorder.files, recorder.path.read_bytes()) == (["book (2).mp3", "book.mp3"], whole)


def test_a_fault_at_the_start_leaves_everything_as_it_was(recorder: Recorder) -> None:
    recorder.path.write_bytes(b"older")
    with pytest.raises(ApiError, match="No credit left"):
        recorder.record("one", "two", voice=StandIn(fails_at("one")))
    assert (recorder.files, recorder.path.read_bytes()) == (["book.mp3"], b"older")


def test_a_file_that_is_open_in_a_player_does_not_spoil_the_recording(recorder: Recorder) -> None:
    for name in ("book.mp3", "book (2).mp3"):
        recorder.path.with_name(name).write_bytes(b"older")
    with recorder.path.open("rb"):
        saved = recorder.record("one")
    assert saved == (pytest.approx(1), recorder.path.with_name("book (3).mp3"), "")
    assert recorder.files == ["book (2).mp3", "book (3).mp3", "book.mp3"]


def test_pages_without_a_text_are_told(recorder: Recorder) -> None:
    with pytest.raises(SpeechError, match="no processed pages in that range"):
        recorder.record()
