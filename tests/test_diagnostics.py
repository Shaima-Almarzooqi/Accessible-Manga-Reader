"""The log that a reader turns on when something goes wrong."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from core import app_settings, config, diagnostics
from core.services import connect
from core.services.errors import ApiError

from .internet import Internet, refusal

ReadLog = Callable[[], str]
SECRET = "ExampleKeyMaterial0000"


def start(on: bool) -> None:
    diagnostics.start({"detailed_log": on, "provider": "gemini"})


def logs() -> list[str]:
    return sorted(file.name for file in diagnostics.logs_dir().iterdir())


def broken() -> ValueError:
    try:
        raise ValueError(f"no page for api_key={SECRET}")
    except ValueError as error:
        return error


def test_nothing_is_written_until_the_reader_turns_it_on(app_data: Path) -> None:
    diagnostics.start(app_settings.DEFAULTS)
    diagnostics.write("processing", "batch sent")
    diagnostics.failure("processing", "batch failed", broken())
    assert logs() == []


def test_a_line_says_when_where_and_what(read_log: ReadLog) -> None:
    diagnostics.write("processing", "batch sent", pages="1-4", model="a model", seconds=1.23456)
    started, sent = read_log().splitlines()
    assert started.split("  ", 1)[1].startswith("log        started")
    assert started.endswith("provider=gemini version=" + config.APP_VERSION)
    assert sent[8:] == (
        "  processing batch sent                 model=a model pages=1-4 seconds=1.23"
    )


def test_a_fault_comes_with_its_place_in_the_code(read_log: ReadLog) -> None:
    diagnostics.failure("export", "failed", broken(), format="epub")
    log = read_log()
    assert "failed                     format=epub\nTraceback" in log
    assert "in broken" in log
    assert "ValueError: no page for [key removed]" in log


def test_turned_off_it_stops_at_once_and_turned_on_again_it_goes_on(read_log: ReadLog) -> None:
    start(False)
    diagnostics.write("processing", "unheard")
    start(True)
    start(True)  # every time the settings are saved
    diagnostics.write("processing", "heard")
    everything = "".join(
        file.read_text(encoding="utf-8") for file in diagnostics.logs_dir().iterdir()
    )
    assert "unheard" not in everything
    assert everything.count(" heard") == 1


def test_only_the_newest_logs_are_kept(app_data: Path) -> None:
    for day in range(1, 8):
        (diagnostics.logs_dir() / f"log-2026-01-0{day}-120000.txt").write_text("old")
    (diagnostics.logs_dir() / "mine.txt").write_text("kept")
    start(True)
    start(False)
    *older, newest, mine = logs()
    assert older == [f"log-2026-01-0{day}-120000.txt" for day in (4, 5, 6, 7)]
    assert newest > older[-1]
    assert mine == "mine.txt"


def test_a_full_log_stops(read_log: ReadLog, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(diagnostics, "MAX_BYTES", 200)
    for _ in range(50):
        diagnostics.write("processing", "batch sent")
    assert 200 <= len(read_log()) < 300


def test_a_log_that_cannot_be_written_breaks_nothing(
    read_log: ReadLog, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def full(*_args: Any) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(diagnostics._LogFile, "flush", full)
    diagnostics.write("processing", "batch sent")
    assert "disk full" in capsys.readouterr().err
    start(False)


def test_without_a_place_for_it_the_app_goes_on(app_data: Path) -> None:
    (app_data / "Accessible Manga Reader" / "logs").write_text("in the way")
    start(True)
    diagnostics.write("processing", "batch sent")


# Keys.


@pytest.mark.parametrize(
    "text",
    [
        f"AIza{SECRET}",
        f"sk-{SECRET}",
        f"sk-ant-{SECRET}",
        f"sk-or-v1-{SECRET}",
        f"fw_{SECRET}",
        f"tgp_v1_{SECRET}",
        f"x-goog-api-key: AIza{SECRET}",
        f"Authorization: Bearer sk-{SECRET}",
        f"bearer {SECRET}",
        f"api_key={SECRET}",
    ],
)
def test_what_looks_like_a_key_is_taken_out(text: str) -> None:
    assert diagnostics.redact(f"refused: {text} is wrong") == "refused: [key removed] is wrong"


def test_ordinary_text_stays_as_it_is() -> None:
    text = "page 12 of 40, 3 characters named, The_Walking_Dead_Deluxe_001_2020.cbz"
    assert diagnostics.redact(text) == text


def test_a_key_of_any_shape_is_kept_out_once_it_was_used(
    read_log: ReadLog, internet: Internet, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(diagnostics, "_keys", set())
    for key in ("none", "v1.Of-any-shape"):
        settings = {**app_settings.DEFAULTS, "gemini_api_keys": [key]}
        internet.answers = [refusal(401, f"No such key: {key}, sorry.")]
        with pytest.raises(ApiError, match=key) as refused:
            connect.create_client(settings).request_scripts("", [{"type": "text", "text": "Read."}])
        diagnostics.failure("processing", "batch failed", refused.value)
    assert "No such key: none, sorry." in read_log()
    assert "No such key: [key removed], sorry." in read_log()
    assert "Of-any-shape" not in read_log()


def test_no_log_is_left_open(read_log: ReadLog) -> None:
    start(False)
    for file in diagnostics.logs_dir().iterdir():
        file.unlink()  # Windows refuses that for an open file
