"""Saving a book as audio: the window that asks how, and the one that shows how far it is."""

import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import wx
import wx.adv

from core import app_settings, languages
from core.services.errors import CancelledError
from core.speech import Choice, Saved, SpeechError, kokoro, kokoro_files, sample_file
from gui.speech import options, recording, sample, save_as_audio
from gui.speech.durations import duration
from gui.speech.options import AudioOptionsDialog
from gui.speech.recording import RecordingWindow

from .conftest import (
    Keep,
    MakeBook,
    Questions,
    Threads,
    answers_with,
    click,
    find,
    inside,
    let_closed_windows_go,
)

SAVE, PLAY, STOP = "Save as audio", "Play sample", "Stop"
THERE = "Kokoro model and voice files are ready"
FETCH = "Download Kokoro model and voice files"
ENGINES = KOKORO, GEMINI = range(2)
WHOLE, RANGE = range(2)


def pick(dialog: Any, name: str, place: int) -> None:
    field = find(dialog, name)
    field.SetSelection(place)
    kind = wx.wxEVT_CHOICE if isinstance(field, wx.Choice) else wx.wxEVT_RADIOBOX
    field.ProcessEvent(wx.CommandEvent(kind, field.GetId()))


def type_in(dialog: Any, name: str, number: int) -> None:
    field = find(dialog, name)
    field.SetValue(number)
    field.ProcessEvent(wx.SpinEvent(wx.wxEVT_SPINCTRL, field.GetId()))


def shown(dialog: Any) -> str:
    return "\n".join(control.GetLabel() for control in inside(dialog) if control.IsShown())


class Files:
    """Stands in for the files of Kokoro."""

    def __init__(self) -> None:
        self.there = True
        self.fetch: Callable[[Any, Any], None] = lambda _heard, _stopped: None

    def download(self, on_progress: Any, stopped: Any) -> None:
        self.fetch(on_progress, stopped)
        if stopped():
            raise CancelledError
        self.there = True


@pytest.fixture
def files(monkeypatch: pytest.MonkeyPatch) -> Files:
    stand_in = Files()
    monkeypatch.setattr(kokoro_files, "are_there", lambda: stand_in.there)
    monkeypatch.setattr(kokoro_files, "download", stand_in.download)
    return stand_in


OpenDialog = Callable[..., Any]


@pytest.fixture
def open_dialog(keep: Keep, make_book: MakeBook, files: Files, threads: Threads) -> OpenDialog:
    """A book of nine pages, of which five are read, left at page four."""

    def start(**settings: Any) -> Any:
        book = make_book("Harbour Lights", pages=9, read=5, last_page=4)
        chosen: Any = {**app_settings.load(), **settings}
        return keep(AudioOptionsDialog(None, book, chosen))

    return start


# What is read.


def test_the_whole_book_is_proposed(open_dialog: OpenDialog) -> None:
    dialog = open_dialog()
    numbers = [find(dialog, name).GetValue() for name in ("From page:", "To page:")]
    assert (numbers, dialog.file_name) == ([1, 9], "Harbour Lights.mp3")
    assert sum("Page" in line for line in dialog.lines) == 5


def test_some_pages_are_in_the_name_of_the_file(open_dialog: OpenDialog) -> None:
    dialog = open_dialog()
    pick(dialog, "Pages to read", RANGE)
    assert dialog.file_name == "Harbour Lights pages 4-9.mp3"
    type_in(dialog, "To page:", 4)
    assert dialog.file_name == "Harbour Lights page 4.mp3"
    assert [line for line in dialog.lines if "Page" in line] == ['Ann: "Page 4."']


def test_it_says_how_long_the_recording_becomes(open_dialog: OpenDialog) -> None:
    dialog = open_dialog()
    dialog.book.scripts[1] = "word " * 2000
    pick(dialog, "Pages to read", WHOLE)
    assert "That is about 10 minutes of audio. Kokoro generates it" in shown(dialog)
    pick(dialog, "Read with", GEMINI)
    assert "That is about 10 minutes of audio. Gemini generates it" in shown(dialog)
    type_in(dialog, "From page:", 8)
    assert "Nothing processed in that range yet." in shown(dialog)


@pytest.mark.parametrize(
    ("seconds", "said"),
    [
        (0.2, "1 second"),
        (40, "40 seconds"),
        (80, "1 minute"),
        (600, "10 minutes"),
        (9000, "2.5 hours"),
    ],
)
def test_a_duration_is_rounded_as_a_person_would(seconds: float, said: str) -> None:
    assert duration(seconds) == said


def test_what_is_missing_is_told_while_there_is_still_a_choice(
    open_dialog: OpenDialog, questions: Questions, ended: list[int]
) -> None:
    dialog = open_dialog(tts_engine="gemini", gemini_api_keys=[])
    click(dialog, SAVE)
    type_in(dialog, "From page:", 8)
    click(dialog, SAVE)
    assert questions.asked == [
        "Gemini requires a Gemini API key in Settings before it can generate audio.",
        "There are no processed pages in that range to read.",
    ]
    assert ended == []


# In which voice.


def test_the_window_explains_both_engines_without_ranking_them(open_dialog: OpenDialog) -> None:
    said = shown(open_dialog()).replace("\n", " ").lower()
    assert "one-time model and voice download" in said
    assert "eight language and locale choices" in said
    assert len(kokoro.LANGUAGES) == 8
    assert "supports 78 documented languages" in said
    for judgement in ("better but", "free and much faster", "more expressive", "any language"):
        assert judgement not in said


def test_what_the_engine_does_not_need_is_not_there(open_dialog: OpenDialog) -> None:
    dialog = open_dialog()
    for engine, here in ((KOKORO, True), (GEMINI, False), (KOKORO, True)):
        pick(dialog, "Read with", engine)
        fields = [find(dialog, name).IsShown() for name in ("Language:", THERE, "Voice model:")]
        assert fields == [here, here, not here]


def test_a_voice_is_remembered_for_every_language(open_dialog: OpenDialog) -> None:
    dialog = open_dialog(kokoro_voice_by_language={"zh": "zm_yunxi"})
    assert dialog.choice == Choice("kokoro", "en-us", "af_heart", "gemini-3.8-flash-tts", False)
    for place, voice in ((1, "bf_emma"), (2, "zm_yunxi")):
        pick(dialog, "Language:", place)
        assert dialog.choice.voice == voice
    assert find(dialog, "Voice:").GetStringSelection() == "Yunxi — male"


def test_gemini_starts_at_the_voice_and_model_of_last_time(open_dialog: OpenDialog) -> None:
    last = {"tts_engine": "gemini", "tts_voice": "Puck", "tts_model": "gemini-3.8-flash-lite-tts"}
    dialog = open_dialog(**last, say_page_numbers=True)
    assert dialog.choice == Choice("gemini", "en-us", "Puck", "gemini-3.8-flash-lite-tts", True)
    assert find(dialog, "Voice:").GetStringSelection() == "Puck, Upbeat"
    assert "Page 2 of 9." in dialog.lines


@pytest.mark.parametrize(
    ("read_in", "asked"), [("Arabic", 1), ("French", 0), (languages.ORIGINAL, 0)]
)
def test_kokoro_is_not_let_loose_on_a_language_it_does_not_speak(
    open_dialog: OpenDialog, questions: Questions, ended: list[int], read_in: str, asked: int
) -> None:
    dialog = open_dialog(output_language=read_in)
    questions.answers = [wx.NO]
    click(dialog, SAVE)
    assert [question[:60] for question in questions.asked] == [
        "This book is in Arabic, and Kokoro does not speak that. Gemi"
    ] * asked
    assert len(ended) == 1 - asked
    pick(dialog, "Read with", GEMINI)
    click(dialog, SAVE)
    assert (len(questions.asked), len(ended)) == (asked, 2 - asked)


# Kokoro's files.


def test_the_files_are_asked_for_when_they_are_needed(
    open_dialog: OpenDialog,
    files: Files,
    threads: Threads,
    questions: Questions,
    ended: list[int],
) -> None:
    files.there = False
    dialog = open_dialog()
    questions.answers = [wx.NO, wx.YES]
    click(dialog, SAVE)
    assert (ended, threads.alive) == ([], [])
    click(dialog, SAVE)
    assert "about 196 MB. Download it now?" in questions.asked[1]
    usable: list[str] = []
    said: list[str] = []

    def fetch(on_progress: Any, _stopped: Any) -> None:
        for percent in (39, 40, 40, 41):
            on_progress(percent)
        assert wx.Window.FindFocus() is find(dialog, "Download progress:")
        said.append(find(dialog, "Download progress:").GetValue())
        usable.extend(
            control.GetLabel()
            for control in inside(dialog)
            if isinstance(control, wx.Button | wx.RadioBox | wx.ListBox) and control.IsEnabled()
        )

    files.fetch = fetch
    threads.work()
    assert said == ["Downloading Kokoro model and voice files.\n40 percent downloaded.\n"]
    assert usable == ["&Cancel download", "Cancel"]
    assert ended == [wx.ID_OK]


def test_a_download_can_be_stopped(
    open_dialog: OpenDialog,
    files: Files,
    threads: Threads,
    questions: Questions,
    ended: list[int],
) -> None:
    files.there = False
    dialog = open_dialog()
    click(dialog, FETCH)
    click(dialog, "Cancel download")
    click(dialog, "Stopping download...")
    threads.work()
    assert find(dialog, FETCH).IsEnabled()
    assert not find(dialog, "Download progress:").IsShown()
    assert wx.Window.FindFocus() is find(dialog, "Voice:")
    assert find(dialog, SAVE).IsEnabled()
    click(dialog, FETCH)
    threads.work()
    assert not find(dialog, THERE).IsEnabled()
    assert (questions.asked, ended) == (["Kokoro model and voice files are ready."], [])


def test_a_download_that_fails_is_told(
    open_dialog: OpenDialog,
    files: Files,
    threads: Threads,
    questions: Questions,
    ended: list[int],
) -> None:
    def fetch(_on_progress: Any, _stopped: Any) -> None:
        raise SpeechError("No internet.")

    files.there, files.fetch = False, fetch
    dialog = open_dialog()
    questions.answers = [wx.YES]
    click(dialog, SAVE)
    threads.work()
    assert questions.asked[1:] == ["No internet."]
    assert find(dialog, FETCH).IsEnabled()
    assert ended == []


def test_closing_the_window_stops_the_download(
    open_dialog: OpenDialog, files: Files, threads: Threads, ended: list[int]
) -> None:
    files.there = False
    dialog = open_dialog()
    click(dialog, FETCH)
    dialog.EndModal(wx.ID_CANCEL)
    threads.work()
    assert (files.there, ended) == (False, [wx.ID_CANCEL])


# A sample.


class Sounds:
    """Stands in for the loudspeaker, and for the voices."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.played: list[str] = []
        self.made: list[str] = []
        self.usable = True
        self.problem = ""
        monkeypatch.setattr(wx.adv, "Sound", self._load)
        monkeypatch.setattr(sample, "make_sample", self._make)

    def _load(self, file: str) -> "Sounds":
        self.file = Path(file).name
        return self

    def _make(self, choice: Choice, _settings: Any) -> None:
        if self.problem:
            raise SpeechError(self.problem)
        self.made.append(choice.voice)
        sample_file(choice).write_bytes(b"sound")

    def IsOk(self) -> bool:
        return self.usable

    def Play(self, how: int) -> None:
        assert how == wx.adv.SOUND_ASYNC
        self.played.append(self.file)


@pytest.fixture
def sounds(monkeypatch: pytest.MonkeyPatch) -> Sounds:
    return Sounds(monkeypatch)


@pytest.mark.parametrize("engine", ENGINES)
def test_a_voice_is_made_once_and_heard_at_every_press(
    open_dialog: OpenDialog, threads: Threads, sounds: Sounds, engine: int
) -> None:
    dialog = open_dialog()
    pick(dialog, "Read with", engine)
    click(dialog, PLAY)
    assert not find(dialog, "Generating sample...").IsEnabled()
    threads.work()
    click(dialog, PLAY)
    assert len(sounds.made) == 1
    assert len(sounds.played) == 2


def test_after_a_sample_another_voice_is_one_arrow_away(
    open_dialog: OpenDialog, threads: Threads, sounds: Sounds
) -> None:
    dialog = open_dialog()
    find(dialog, PLAY).SetFocus()
    click(dialog, PLAY)
    assert wx.Window.FindFocus() is find(dialog, "Voice:")


def test_kokoro_gets_its_files_before_the_sample(
    open_dialog: OpenDialog, files: Files, threads: Threads, questions: Questions, sounds: Sounds
) -> None:
    files.there = False
    dialog = open_dialog()
    questions.answers = [wx.YES]
    click(dialog, PLAY)
    threads.alive.pop(0).run()
    threads.work()
    assert sounds.played == ["kokoro-1.0-en-us-af_heart.wav"]


def test_a_sample_that_fails_is_told(
    open_dialog: OpenDialog, threads: Threads, questions: Questions, sounds: Sounds
) -> None:
    dialog = open_dialog(tts_engine="gemini")
    sounds.problem = "No credit left."
    click(dialog, PLAY)
    threads.work()
    sounds.problem, sounds.usable = "", False
    click(dialog, PLAY)
    threads.work()
    assert questions.asked == [
        "Gemini could not generate that sample: No credit left.",
        "That sample could not be played on this computer.",
    ]
    assert find(dialog, PLAY).IsEnabled()


# From the menu.


@pytest.fixture
def recorded(monkeypatch: pytest.MonkeyPatch) -> list[Any]:
    """What the windows that record were opened with."""
    opened: list[Any] = []

    class StandIn:
        def __init__(self, _parent: Any, book: Any, _settings: Any, *rest: Any) -> None:
            opened.append((book.title, *rest))

        def Show(self) -> None:
            pass

    monkeypatch.setattr(options, "RecordingWindow", StandIn)
    return opened


def test_what_was_chosen_is_recorded_and_remembered(
    make_book: MakeBook,
    keep: Keep,
    files: Files,
    recorded: list[Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def choose(dialog: Any) -> int:
        pick(dialog, "Pages to read", RANGE)
        pick(dialog, "Language:", 2)
        return int(wx.ID_OK)

    monkeypatch.setattr(AudioOptionsDialog, "ShowModal", choose)
    answers_with(monkeypatch, "FileDialog", wx.ID_OK, GetPath="C:/audio/mine")
    settings = app_settings.load()
    save_as_audio(keep(wx.Frame(None)), make_book("A", read=2, last_page=2), settings)
    ((title, choice, lines, path),) = recorded
    assert (title, choice.voice, path) == ("A", "zf_xiaobei", Path("C:/audio/mine.mp3"))
    assert lines[-1] == 'Ann: "Page 2."'
    assert app_settings.load()["kokoro_voice_by_language"] == {"zh": "zf_xiaobei"}


def test_nothing_is_recorded_without_a_text_or_an_answer(
    make_book: MakeBook,
    keep: Keep,
    files: Files,
    recorded: list[Any],
    questions: Questions,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    parent = keep(wx.Frame(None))
    save_as_audio(parent, make_book("New"), app_settings.load())
    assert "nothing to read aloud" in questions.asked[0]
    monkeypatch.setattr(AudioOptionsDialog, "ShowModal", lambda _dialog: wx.ID_CANCEL)
    book = make_book("A", read=2)
    save_as_audio(parent, book, app_settings.load())
    monkeypatch.setattr(AudioOptionsDialog, "ShowModal", lambda _dialog: wx.ID_OK)
    answers_with(monkeypatch, "FileDialog", wx.ID_CANCEL)
    save_as_audio(parent, book, app_settings.load())
    assert recorded == []


# While it is recorded.


class Recording:
    """A window with its work, which is what the test says."""

    def __init__(self) -> None:
        self.window: Any = None
        self.now = 0.0
        self.work: Callable[[], Saved | None] = lambda: None
        self.wait: Callable[[float], None] = lambda _seconds: None
        self.wrong: AssertionError | None = None

    def record(
        self, lines: Any, voice: Any, path: Any, on_progress: Any, stopped: Any, keep_a_part: Any
    ) -> Saved | None:
        self.asked = (lines, voice, path)
        self.say, self.stopped, self.keep_a_part = on_progress, stopped, keep_a_part
        try:
            return self.work()
        except AssertionError as error:
            self.wrong = error  # the window catches whatever goes wrong
            raise

    @property
    def log(self) -> list[str]:
        return str(find(self.window, "Progress:").GetValue()).strip().split("\n")


@pytest.fixture
def job(
    keep: Keep, make_book: MakeBook, threads: Threads, monkeypatch: pytest.MonkeyPatch
) -> Recording:
    job = Recording()

    def chosen_voice(choice: Choice, _settings: Any, on_wait: Any) -> str:
        job.wait = on_wait
        return choice.voice

    monkeypatch.setattr(recording, "record", job.record)
    monkeypatch.setattr(recording, "chosen_voice", chosen_voice)
    monkeypatch.setattr(time, "monotonic", lambda: job.now)
    book, settings = make_book("Harbour Lights", read=2), app_settings.load()
    choice = Choice("kokoro", "en-us", "af_heart", "", False)
    job.window = keep(RecordingWindow(None, book, settings, choice, ["A."], Path("a.mp3")))
    return job


def run(job: Recording, threads: Threads) -> None:
    threads.work()
    if job.wrong:
        raise job.wrong


def test_it_says_how_far_it_is_and_how_much_longer(job: Recording, threads: Threads) -> None:
    seen: list[tuple[str, int]] = []

    def work() -> Saved:
        job.say("Starting to read.", 0, 4)
        job.now += 600
        job.say("25 percent read.", 1, 4)
        job.wait(37.4)
        bar = next(control for control in inside(job.window) if isinstance(control, wx.Gauge))
        seen.append((job.window.GetTitle(), bar.GetValue()))
        job.say("100 percent read.", 4, 4)
        job.say("Saving the audio file.", 4, 4)
        return Saved(300, Path("a.mp3"))

    job.work = work
    assert job.window.GetTitle() == "Saving Harbour Lights as audio"
    run(job, threads)
    assert job.asked == (["A."], "af_heart", Path("a.mp3"))
    assert seen == [("Saving Harbour Lights as audio - 25 percent", 25)]
    assert job.log == [
        "Starting to read.",
        "25 percent read.  About 30 minutes left.",
        "Gemini is busy. Waiting 37 seconds, then carrying on.",
        "100 percent read.",
        "Saving the audio file.",
        "Finished. Saved about 5 minutes of audio to a.mp3",
    ]
    click(job.window, "Close")
    let_closed_windows_go()
    assert not job.window


def test_a_fault_is_in_the_log(job: Recording, threads: Threads) -> None:
    def work() -> Saved:
        raise SpeechError("No credit left.")

    job.work = work
    run(job, threads)
    assert job.log == ["Stopped: No credit left."]
    assert find(job.window, "Close").IsEnabled()


@pytest.mark.parametrize(
    ("problem", "said"),
    [
        (
            "No credit left.",
            [
                "Stopped: No credit left.",
                "What was finished is saved: about 5 minutes of audio in a (2).mp3",
            ],
        ),
        (
            "",
            [
                "Finished. Saved about 5 minutes of audio to a (2).mp3",
                "It has another name, because a.mp3 is open in another program.",
            ],
        ),
    ],
)
def test_it_says_where_a_recording_went_instead(
    job: Recording, threads: Threads, problem: str, said: list[str]
) -> None:
    job.work = lambda: Saved(300, Path("a (2).mp3"), problem)
    run(job, threads)
    assert job.log == said


@pytest.mark.parametrize(
    ("answer", "seconds", "said"),
    [
        (wx.ID_YES, 60, "Stopped. Saved about 1 minute of completed audio to a.mp3"),
        (wx.ID_NO, None, "Stopped. No completed audio was saved."),
    ],
)
def test_whoever_stops_is_asked_what_to_do_with_the_rest(
    job: Recording,
    threads: Threads,
    monkeypatch: pytest.MonkeyPatch,
    answer: int,
    seconds: float | None,
    said: str,
) -> None:
    def work() -> Saved | None:
        answers_with(monkeypatch, "MessageDialog", wx.ID_CANCEL)
        click(job.window, STOP)
        assert not job.stopped()
        answers_with(monkeypatch, "MessageDialog", answer)
        click(job.window, STOP)
        assert (job.stopped(), job.keep_a_part()) == (True, answer == wx.ID_YES)
        click(job.window, "Stopping...")  # once is enough
        job.say("Saving the completed audio.", 1, 3)
        return Saved(seconds, Path("a.mp3")) if seconds else None

    job.work = work
    run(job, threads)
    assert job.log[-2:] == ["Saving the completed audio.", said]


def test_a_window_that_is_closed_asks_the_same(
    job: Recording, threads: Threads, monkeypatch: pytest.MonkeyPatch
) -> None:
    def work() -> None:
        asked = answers_with(monkeypatch, "MessageDialog", wx.ID_NO)
        job.window.Close()
        assert asked.ShowModal.call_count == 1
        assert job.stopped()
        job.window.Close()
        assert job.window.closed

    job.work = work
    run(job, threads)
