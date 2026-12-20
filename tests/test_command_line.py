"""The app without its windows."""

import signal
import zipfile
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from PIL import Image

import command_line
from core import app_settings, library, running
from core.services import connect
from core.services.client import Usage
from core.services.errors import ApiError
from core.speech import Choice, Saved, kokoro_files

Result = tuple[int, str, str]


class Model:
    """Reads every page, and remembers what it was told."""

    used = Usage()

    def __init__(self) -> None:
        self.settings: list[dict[str, Any]] = []
        self.told: list[str] = []
        self.problem: Exception | None = None

    def create(self, settings: dict[str, Any], patience: Any = None) -> "Model":
        self.settings.append(settings)
        return self

    def request_scripts(self, system: str, content: list[Any], _cancel: Any = None) -> str:
        if self.problem:
            raise self.problem
        self.told.append(system)
        numbers = [block["text"] for block in content if block.get("text", "").startswith("Page ")]
        pages = [int(text.split()[1].strip(":,")) for text in numbers]
        return "\n".join(f"=== PAGE {n} ===\nPanel 1 (top): Scene {n}." for n in pages)


@pytest.fixture
def model(app_data: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Model]:
    stand_in = Model()
    monkeypatch.setattr(connect, "create_client", stand_in.create)
    monkeypatch.setattr(running, "is_open", lambda: False)
    before = signal.getsignal(signal.SIGINT)
    yield stand_in
    signal.signal(signal.SIGINT, before)


@pytest.fixture
def comic(tmp_path: Path) -> Path:
    """Three pages."""
    folder = tmp_path / "Harbour Lights"
    folder.mkdir()
    for page in (1, 2, 3):
        Image.new("RGB", (60, 90), "white").save(folder / f"{page}.png")
    archive = tmp_path / "Harbour Lights.cbz"
    with zipfile.ZipFile(archive, "w") as file:
        for image in sorted(folder.iterdir()):
            file.write(image, image.name)
    return archive


@pytest.fixture
def amr(capsys: pytest.CaptureFixture[str]) -> Callable[..., Result]:
    def command(*arguments: object) -> Result:
        code = command_line.main([str(argument) for argument in arguments])
        said = capsys.readouterr()
        return code, said.out, said.err

    return command


def test_a_comic_becomes_files_and_a_book_in_the_library(
    amr: Callable[..., Result], model: Model, comic: Path, tmp_path: Path
) -> None:
    text, web = tmp_path / "out.txt", tmp_path / "out.HTML"
    code, said, wrong = amr(comic, text, web)
    assert (code, wrong) == (0, "")
    assert said.startswith("Harbour Lights, 3 pages.\n")
    assert f"Saved to {text}" in said
    assert "Scene 3." in text.read_text(encoding="utf-8")
    assert "Scene 1." in web.read_text(encoding="utf-8")
    (book,) = library.list_books()
    assert (book.title, book.is_complete()) == ("Harbour Lights", True)


def test_a_folder_is_a_comic_too_and_what_was_read_is_not_read_again(
    amr: Callable[..., Result], model: Model, comic: Path, tmp_path: Path
) -> None:
    folder = comic.with_suffix("")
    assert amr(folder, "--pages", "1,3-3")[0] == 0
    (book,) = library.list_books()
    assert sorted(book.scripts) == [1, 3]
    assert amr(folder, "--pages", "1-3", tmp_path / "out.txt")[0] == 0
    (book,) = library.list_books()
    assert (len(model.told), book.is_complete()) == (3, True)
    amr(folder, tmp_path / "again.txt")
    assert len(model.told) == 3


def test_pages_that_are_not_named_are_left_out_until_they_are(
    amr: Callable[..., Result], model: Model, comic: Path, tmp_path: Path
) -> None:
    text = tmp_path / "out.txt"
    amr(comic, text, "--pages", "1")
    assert "Page 2" not in text.read_text(encoding="utf-8")
    amr(comic, text)
    assert len(model.told) == 1
    amr(comic, text, "--pages", "3")
    told = text.read_text(encoding="utf-8")
    assert [f"Scene {page}." in told for page in (1, 2, 3)] == [True, False, True]


def test_pages_the_comic_does_not_have_are_refused(
    amr: Callable[..., Result], model: Model, comic: Path
) -> None:
    code, _said, wrong = amr(comic, "--pages", "2-30")
    assert (code, model.told) == (1, [])
    assert wrong.startswith("There are no pages 2-30 in this book. They go from 1 to 3.")


def test_what_the_command_wants_goes_before_the_settings_and_is_not_kept(
    amr: Callable[..., Result], model: Model, comic: Path
) -> None:
    wanted = ("--style", "story", "--language", "Dutch", "--type", "western")
    amr(comic, *wanted, "--service", "openai", "--model", "gpt-x", "--pace", "faster")
    asked = model.settings[0]
    assert asked["pace"] == "faster"
    assert [asked[name] for name in ("provider", "openai_model")] == ["openai", "gpt-x"]
    assert "You are a novelist" in model.told[0]
    assert "IN Dutch" in model.told[0]
    assert app_settings.load()["provider"] == "gemini"


@pytest.mark.parametrize(
    ("arguments", "says"),
    [
        (("{comic}", "out.doc"), "out.doc: this ending is not known."),
        (("{comic}", "no such/out.txt"), "There is no folder"),
        (("nothing.cbz", "out.txt"), "There is no nothing.cbz."),
    ],
)
def test_a_command_that_cannot_be_done_is_refused_before_anything_is_paid_for(
    amr: Callable[..., Result],
    model: Model,
    comic: Path,
    arguments: tuple[str, ...],
    says: str,
) -> None:
    code, _said, wrong = amr(*(argument.format(comic=comic) for argument in arguments))
    assert code == 1
    assert says in wrong
    assert (model.settings, library.list_books()) == ([], [])


def test_while_the_app_is_open_its_books_are_left_alone(
    amr: Callable[..., Result], model: Model, comic: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(running, "is_open", lambda: True)
    code, _said, wrong = amr(comic)
    assert (code, wrong) == (
        1,
        "The app is open, and would work on the same books. Close it first.\n",
    )


def test_pages_that_are_none_are_told(
    amr: Callable[..., Result], model: Model, comic: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit):
        amr(comic, "--pages", "one")
    assert "these are no pages: one" in capsys.readouterr().err


def test_what_goes_wrong_is_told_and_nothing_is_saved(
    amr: Callable[..., Result], model: Model, comic: Path, tmp_path: Path
) -> None:
    model.problem = ApiError("No credit left.")
    code, _said, wrong = amr(comic, tmp_path / "out.txt")
    assert (code, wrong) == (1, "Stopped: No credit left.\n")
    assert not (tmp_path / "out.txt").exists()


def test_ctrl_c_stops_and_keeps_what_was_read(
    amr: Callable[..., Result], model: Model, comic: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    read = model.request_scripts

    def interrupted(*asked: Any) -> str:
        signal.raise_signal(signal.SIGINT)
        return read(*asked)

    monkeypatch.setattr(model, "request_scripts", interrupted)
    code, _said, wrong = amr(comic)
    assert code == 1
    assert wrong.startswith("Stopped. The pages that were read are saved")
    assert len(library.list_books()[0].scripts) == 3


# As sound.


@pytest.fixture
def recorded(monkeypatch: pytest.MonkeyPatch) -> list[Any]:
    calls: list[Any] = []

    def record(lines: list[str], voice: Choice, path: Path, *_rest: Any, **_more: Any) -> Saved:
        calls.append((lines[-1], voice.voice, path.name))
        return Saved(60, path, "No credit left." if voice.voice == "Puck" else "")

    monkeypatch.setattr(command_line, "record", record)
    monkeypatch.setattr(command_line, "chosen_voice", lambda choice, _settings, _wait: choice)
    monkeypatch.setattr(kokoro_files, "are_there", lambda: len(calls) > 0)
    monkeypatch.setattr(kokoro_files, "download", lambda _heard, _stopped: None)
    return calls


def test_a_comic_becomes_sound_in_the_voice_chosen_last(
    amr: Callable[..., Result], model: Model, comic: Path, tmp_path: Path, recorded: list[Any]
) -> None:
    code, said, _wrong = amr(comic, tmp_path / "out.mp3")
    assert (code, recorded) == (0, [("Scene 3.", "af_heart", "out.mp3")])
    assert "Downloading Kokoro model and voice files." in said


def test_sound_that_breaks_off_is_no_success(
    amr: Callable[..., Result], model: Model, comic: Path, tmp_path: Path, recorded: list[Any]
) -> None:
    settings = app_settings.load()
    settings |= {"tts_engine": "gemini", "tts_voice": "Puck"}
    app_settings.save(settings)
    code, said, wrong = amr(comic, tmp_path / "out.mp3")
    assert (code, wrong) == (1, "Stopped: No credit left.\n")
    assert "Saved to" in said


def test_kokoro_does_not_read_what_it_cannot_speak(
    amr: Callable[..., Result], model: Model, comic: Path, tmp_path: Path, recorded: list[Any]
) -> None:
    code, _said, wrong = amr(comic, tmp_path / "out.mp3", "--language", "Arabic")
    assert (code, recorded) == (1, [])
    assert "Kokoro does not speak that" in wrong


def test_the_mark_of_the_app_is_seen_by_another(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(running, "_NAME", "Manga reader tests are open")
    assert not running.is_open()
    running.say_so()
    assert running.is_open()
