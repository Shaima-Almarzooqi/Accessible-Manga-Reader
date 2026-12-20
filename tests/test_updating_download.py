"""Fetching an update: all of it, or nothing."""

import hashlib
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from core import config, updating
from core.updating import Asset


class Answer:
    def __init__(self, content: bytes) -> None:
        self.content = content
        self.headers = {"Content-Length": str(len(content))}

    def raise_for_status(self) -> None:
        pass

    def iter_content(self, chunk_size: int) -> Iterator[bytes]:
        assert chunk_size > 4
        for start in range(0, len(self.content), 4):
            yield self.content[start : start + 4]

    def __enter__(self) -> "Answer":
        return self

    def __exit__(self, *_args: object) -> None:
        pass


@pytest.fixture
def folder(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    monkeypatch.setattr(config, "data_dir", lambda: tmp_path)
    monkeypatch.setattr("requests.get", lambda _url, **_rest: Answer(b"new version"))
    return tmp_path / "updates"


def fetch(size: int, cancelled: bool = False, sha256: str = "") -> tuple[Path | None, list[int]]:
    heard: list[int] = []
    asset = Asset("app.zip", "https://example.com/app.zip", size, sha256)
    return updating.download(asset, heard.append, lambda: cancelled), heard


def names(folder: Path) -> list[str]:
    return [file.name for file in folder.iterdir()]


def test_all_of_it_gets_its_own_name(folder: Path) -> None:
    path, heard = fetch(len(b"new version"))
    assert path == folder / "app.zip"
    assert path.read_bytes() == b"new version"
    assert (names(folder), heard) == (["app.zip"], [36, 72, 100])


def test_a_part_of_it_is_thrown_away(folder: Path) -> None:
    with pytest.raises(OSError, match="did not arrive in one piece"):
        fetch(999)
    assert names(folder) == []


def test_another_file_than_was_published_is_thrown_away(folder: Path) -> None:
    """An installer runs with administrator rights."""
    published = hashlib.sha256(b"new version").hexdigest()
    assert fetch(11, sha256=published)[0] == folder / "app.zip"
    (folder / "app.zip").unlink()
    with pytest.raises(OSError, match="not the file that was published"):
        fetch(11, sha256=hashlib.sha256(b"old version").hexdigest())
    assert names(folder) == []


def test_nothing_is_left_when_the_reader_stops(folder: Path) -> None:
    assert fetch(11, cancelled=True) == (None, [])
    assert names(folder) == []


def test_nothing_is_left_when_the_connection_breaks(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(self: Any, chunk_size: int) -> Iterator[bytes]:
        yield b"new"
        raise ConnectionError("gone")

    monkeypatch.setattr(Answer, "iter_content", broken)
    with pytest.raises(ConnectionError):
        fetch(11)
    assert names(folder) == []
