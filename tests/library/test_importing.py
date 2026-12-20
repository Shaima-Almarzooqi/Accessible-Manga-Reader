import shutil
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
import wx
from PIL import Image

from core import config
from gui import reading_options
from gui.library import importing
from gui.library.importing import Result, summary
from tests.conftest import Keep, Questions, answers_with, books_on_disk, choose

from .conftest import OpenApp, only_book, titles


@pytest.fixture
def at_once(keep: Keep, monkeypatch: pytest.MonkeyPatch) -> None:
    """The import works on a thread behind a progress window; here it runs at once, unseen.

    After keep, which stops every thread.
    """
    monkeypatch.setattr(threading.Thread, "start", lambda thread: thread.run())
    monkeypatch.setattr(wx, "ProgressDialog", MagicMock())


@pytest.fixture
def make_folder(tmp_path: Path) -> Callable[..., str]:
    def make(name: str, pages: int = 2) -> str:
        folder = tmp_path / "comics" / name
        folder.mkdir(parents=True)
        for number in range(pages):
            Image.new("RGB", (60, 90), "white").save(folder / f"{number}.png")
        return str(folder)

    return make


@pytest.mark.usefixtures("at_once")
def test_an_import_puts_the_book_in_the_library_and_offers_to_process_it(
    open_app: OpenApp,
    questions: Questions,
    runs: list[Any],
    make_folder: Callable[..., str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(reading_options, "show", lambda *_a, **_k: "panel")
    answers_with(monkeypatch, "DirDialog", wx.ID_OK, GetPaths=[make_folder("Harbour Lights")])
    questions.answers = [wx.YES]
    frame = open_app()
    choose(frame, "Import folder of images...")
    book = only_book()
    assert (book.title, book.page_count, book.source_kind) == ("Harbour Lights", 2, "folder")
    assert questions.asked[0].startswith("Imported 2 pages. Process the book now?")
    assert runs == [("Harbour Lights", None)]
    choose(frame, "Import folder of images...")
    assert "already in your library" in questions.asked[1]


@pytest.mark.usefixtures("at_once")
def test_several_imports_are_reported_once(
    open_app: OpenApp,
    questions: Questions,
    make_folder: Callable[..., str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    archives = [shutil.make_archive(str(tmp_path / n), "zip", make_folder(n)) for n in "123"]
    (tmp_path / "4.cbz").write_bytes(b"not a zip")
    dialog = answers_with(monkeypatch, "FileDialog", wx.ID_OK, GetPaths=archives[:2])
    frame = open_app()
    choose(frame, "Import archive or PDF...")
    dialog.GetPaths.return_value = [*archives[1:], str(tmp_path / "4.cbz")]
    choose(frame, "Import archive or PDF...")
    assert questions.asked[0].startswith("Imported 2 books.")
    assert questions.asked[1].startswith(
        "Imported 1 book.\n1 was already in your library.\n1 could not be imported:\n  4 ("
    )


@pytest.mark.usefixtures("at_once")
def test_archives_and_loose_images_are_named_after_where_they_are_from(
    open_app: OpenApp,
    questions: Questions,
    make_folder: Callable[..., str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    folder = make_folder("Loose pages")
    archive = shutil.make_archive(str(tmp_path / "Volume 1"), "zip", folder)
    frame = open_app()
    dialog = answers_with(monkeypatch, "FileDialog", wx.ID_OK, GetPaths=[archive])
    choose(frame, "Import archive or PDF...")
    dialog.GetPaths.return_value = [str(Path(folder) / "1.png"), str(Path(folder) / "0.png")]
    choose(frame, "Import image files...")
    assert [(book.title, book.source_kind, book.page_count) for book in books_on_disk()] == [
        ("Loose pages", "images", 2),
        ("Volume 1", "book", 2),
    ]
    assert books_on_disk()[0].source.split("|")[0].endswith("0.png")


@pytest.mark.usefixtures("at_once")
def test_an_import_that_fails_says_why(
    open_app: OpenApp,
    questions: Questions,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    (tmp_path / "broken.cbz").write_bytes(b"not a zip")
    answers_with(monkeypatch, "FileDialog", wx.ID_OK, GetPaths=[str(tmp_path / "broken.cbz")])
    choose(open_app(), "Import archive or PDF...")
    assert questions.asked[0].startswith("Import failed: ")


@pytest.mark.parametrize(
    ("label", "dialog"),
    [
        ("Import archive or PDF...", "FileDialog"),
        ("Import image files...", "FileDialog"),
        ("Import folder of images...", "DirDialog"),
    ],
)
def test_deciding_not_to_import(
    open_app: OpenApp,
    questions: Questions,
    monkeypatch: pytest.MonkeyPatch,
    label: str,
    dialog: str,
) -> None:
    answers_with(monkeypatch, dialog, wx.ID_CANCEL, GetPaths=["C:/x.cbz"])
    choose(open_app(), label)
    assert (titles(), questions.asked) == ([], [])


GOOD = Result("1", pages=20)
THERE = Result("2", pages=20, was_there=True)
BROKEN = Result("3", error="no images found")
NEXT = "Select a book and choose Process to start reading it."


@pytest.mark.parametrize(
    ("results", "said"),
    [
        ([GOOD], ["Imported 1 book.", "", NEXT]),
        ([THERE, GOOD, GOOD], ["Imported 2 books.", "1 was already in your library.", "", NEXT]),
        ([THERE, THERE], ["2 were already in your library."]),
        (
            [BROKEN, GOOD],
            ["Imported 1 book.", "1 could not be imported:", "  3 (no images found)", "", NEXT],
        ),
        ([BROKEN], ["1 could not be imported:", "  3 (no images found)"]),
    ],
)
def test_the_counts_come_first_and_only_failures_are_named(
    results: list[Result], said: list[str]
) -> None:
    """Read aloud, twenty names that went well would bury the one that did not."""
    assert summary(results).split("\n") == said


@pytest.mark.usefixtures("at_once")
def test_a_failed_import_leaves_nothing_and_can_be_tried_again(
    open_app: OpenApp,
    questions: Questions,
    make_folder: Callable[..., str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Half a book stayed in the library, and the next try said that it was there already."""
    folder = make_folder("Harbour Lights", pages=3)
    (Path(folder) / "1.png").write_bytes(b"not an image")
    answers_with(monkeypatch, "DirDialog", wx.ID_OK, GetPaths=[folder])
    frame = open_app()
    choose(frame, "Import folder of images...")
    assert questions.asked[0].startswith("Import failed: cannot identify image file")
    assert (titles(), list(config.books_dir().iterdir())) == ([], [])
    Image.new("RGB", (60, 90), "white").save(Path(folder) / "1.png")
    choose(frame, "Import folder of images...")
    assert questions.asked[1].startswith("Imported 3 pages.")
    assert titles() == ["Harbour Lights"]


@pytest.mark.usefixtures("at_once")
def test_a_folder_without_images_is_no_book(
    open_app: OpenApp,
    questions: Questions,
    make_folder: Callable[..., str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    answers_with(monkeypatch, "DirDialog", wx.ID_OK, GetPaths=[make_folder("Empty", pages=0)])
    choose(open_app(), "Import folder of images...")
    assert questions.asked == ["Import failed: There are no images in it that this app can read."]
    assert titles() == []


@pytest.mark.usefixtures("at_once")
def test_an_error_without_words_is_an_error_too(
    open_app: OpenApp,
    questions: Questions,
    make_folder: Callable[..., str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail(*_anything: Any) -> None:
        raise MemoryError

    monkeypatch.setattr(importing, "import_book", fail)
    answers_with(monkeypatch, "DirDialog", wx.ID_OK, GetPaths=[make_folder("Big")])
    choose(open_app(), "Import folder of images...")
    assert questions.asked == ["Import failed: MemoryError"]
