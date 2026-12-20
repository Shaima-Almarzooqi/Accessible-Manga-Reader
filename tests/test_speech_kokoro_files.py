"""Downloading what Kokoro speaks with: all of it, or nothing."""

import hashlib
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import requests

from core.services.errors import CancelledError
from core.speech import SpeechError, kokoro_files
from core.speech.kokoro_files import File

CONTENT = {"https://x/model": b"model bytes", "https://x/voices": b"voice bytes."}


class Answer:
    def __init__(self, url: str) -> None:
        self.content = CONTENT[url]

    def raise_for_status(self) -> None:
        pass

    def iter_content(self, chunk_size: int) -> Iterator[bytes]:
        assert chunk_size > 6
        for start in range(0, len(self.content), 6):
            yield self.content[start : start + 6]

    def __enter__(self) -> "Answer":
        return self

    def __exit__(self, *_args: object) -> None:
        pass


@pytest.fixture
def asked(app_data: Path, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The addresses that were asked for."""
    addresses: list[str] = []

    def get(url: str, **_how: Any) -> Answer:
        addresses.append(url)
        return Answer(url)

    monkeypatch.setattr(requests, "get", get)
    files = [
        File(url.rpartition("/")[2], len(content), hashlib.sha256(content).hexdigest(), url)
        for url, content in CONTENT.items()
    ]
    monkeypatch.setattr(kokoro_files, "FILES", files)
    return addresses


def names() -> list[str]:
    return sorted(file.name for file in kokoro_files.folder().iterdir())


def fetch(stopped: bool = False) -> list[int]:
    heard: list[int] = []
    kokoro_files.download(heard.append, lambda: stopped)
    return heard


def test_it_is_there_once_every_file_was_checked(asked: list[str]) -> None:
    assert not kokoro_files.are_there()
    assert fetch() == [26, 47, 73, 100]
    assert kokoro_files.are_there()
    assert names() == ["manifest.json", "model", "voices"]
    assert fetch() == []
    assert asked == list(CONTENT)


def test_stopping_leaves_nothing(asked: list[str]) -> None:
    with pytest.raises(CancelledError):
        fetch(stopped=True)
    assert (names(), kokoro_files.are_there()) == ([], False)


@pytest.mark.parametrize(
    ("received", "said"), [(b"voice", "was incomplete"), (b"other bytes.", "did not pass")]
)
def test_a_wrong_file_spoils_the_right_one_too(
    asked: list[str], monkeypatch: pytest.MonkeyPatch, received: bytes, said: str
) -> None:
    monkeypatch.setitem(CONTENT, "https://x/voices", received)
    with pytest.raises(SpeechError, match=said):
        fetch()
    assert names() == []


def test_without_a_connection_the_reader_hears_why(
    asked: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*_args: Any, **_how: Any) -> Any:
        raise requests.ConnectionError("no internet")

    monkeypatch.setattr(requests, "get", broken)
    with pytest.raises(SpeechError, match="could not be downloaded: no internet"):
        fetch()


def test_a_file_that_was_changed_since_is_fetched_again(asked: list[str]) -> None:
    fetch()
    (kokoro_files.folder() / "voices").write_bytes(b"half")
    assert not kokoro_files.are_there()
    fetch()
    assert kokoro_files.are_there()
