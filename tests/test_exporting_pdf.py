"""The PDF a browser prints: only one with tags is saved, and otherwise the reader hears why."""

import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from core.exporting import pdf
from core.library import Book

EDGE = ("Microsoft Edge", Path("msedge.exe"))
CHROME = ("Google Chrome", Path("chrome.exe"))


@pytest.fixture
def book(tmp_path: Path) -> Book:
    return Book(tmp_path, title="A", page_count=1, scripts={1: "A door."})


class Printing:
    """Stands in for the browsers. work says what each run does with the place for its PDF."""

    def __init__(self) -> None:
        self.commands: list[list[str]] = []
        self.work: Callable[[str, Path], int] = lambda _program, target: (
            target.write_bytes(b"%PDF") * 0
        )

    def run(self, command: list[Any], **_rest: Any) -> Any:
        self.commands.append([str(part) for part in command])
        target = self.option("--print-to-pdf")
        code = self.work(self.commands[-1][0], Path(target))
        return subprocess.CompletedProcess(command, code)

    def option(self, name: str, run: int = -1) -> str:
        (value,) = [
            part.split("=", 1)[1] for part in self.commands[run] if part.startswith(f"{name}=")
        ]
        return value


@pytest.fixture
def printing(monkeypatch: pytest.MonkeyPatch) -> Printing:
    stand_in = Printing()
    monkeypatch.setattr(subprocess, "run", stand_in.run)
    monkeypatch.setattr(pdf, "browsers", lambda: [EDGE, CHROME])
    monkeypatch.setattr(pdf, "has_tags", lambda _path: True)
    monkeypatch.setattr("time.sleep", lambda _seconds: None)
    return stand_in


def why_not(book: Book) -> str:
    target = book.workspace / "book.pdf"
    with pytest.raises(RuntimeError) as caught:
        pdf.write(book, target, True, "English")
    assert not target.exists()
    return str(caught.value)


def test_the_first_pdf_with_tags_is_saved(book: Book, printing: Printing) -> None:
    target = book.workspace / "book.pdf"
    pdf.write(book, target, True, "English")
    assert target.read_bytes() == b"%PDF"
    assert len(printing.commands) == 1
    assert printing.option("--headless") == "new"
    assert "--no-pdf-header-footer" in printing.commands[0]
    # A bookmark for every panel made a book slow to open.
    assert "--generate-pdf-document-outline" not in printing.commands[0]


def test_every_way_is_tried_with_edge_and_then_with_chrome(
    book: Book, printing: Printing, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pdf, "has_tags", lambda _path: printing.commands[-1][0] == "chrome.exe")
    pdf.write(book, book.workspace / "book.pdf", True, "English")
    assert [command[0] for command in printing.commands] == ["msedge.exe"] * 3 + ["chrome.exe"]
    assert ["--export-tagged-pdf" in command for command in printing.commands[:3]] == [
        False,
        True,
        True,
    ]
    profiles = {printing.option("--user-data-dir", run) for run in range(4)}
    assert len(profiles) == 4


def test_without_a_browser_the_reader_hears_what_does_work(
    book: Book, printing: Printing, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pdf, "browsers", list)
    reason = why_not(book)
    assert "Edge or Chrome could not be found" in reason
    assert "EPUB" in reason


def test_a_pdf_without_tags_is_not_saved(
    book: Book, printing: Printing, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pdf, "has_tags", lambda _path: False)
    reason = why_not(book)
    assert reason.startswith(
        "Microsoft Edge and Google Chrome created a PDF, but it did not contain"
    )
    assert "EPUB" in reason


def test_a_pdf_the_app_cannot_look_into_is_not_saved(
    book: Book, printing: Printing, monkeypatch: pytest.MonkeyPatch
) -> None:
    looked: list[Path] = []

    def missing(path: Path) -> bool:
        looked.append(path)
        raise ImportError("missing pdfium")

    monkeypatch.setattr(pdf, "has_tags", missing)
    reason = why_not(book)
    assert "could not verify its heading structure (ImportError: missing pdfium)" in reason
    assert len(looked) == 3 * len(printing.commands)  # a virus scanner can hold it for a moment


@pytest.mark.parametrize(
    ("code", "detail"),
    [
        (0, "Google Chrome reported success but produced no PDF"),
        (21, "Google Chrome returned exit code 21"),
    ],
)
def test_a_browser_that_prints_nothing_is_named(
    book: Book, printing: Printing, code: int, detail: str
) -> None:
    printing.work = lambda _program, _target: code
    assert f"could not create the PDF ({detail})" in why_not(book)


def test_a_browser_that_does_not_answer_is_not_the_end(book: Book, printing: Printing) -> None:
    def work(program: str, target: Path) -> int:
        if program == "msedge.exe":
            raise subprocess.TimeoutExpired(program, 300)
        target.write_bytes(b"%PDF")
        return 0

    printing.work = work
    pdf.write(book, book.workspace / "book.pdf", True, "English")
    assert (book.workspace / "book.pdf").exists()


def test_the_text_of_a_book_does_not_stay_behind(
    book: Book, printing: Printing, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Edge can hold on to a file for a moment. What was left the last time goes as well."""
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    left = tmp_path / "amr-pdf-last-time"
    left.mkdir()
    (left / "book.html").write_text("The last book.")
    held = []

    def work(_program: str, target: Path) -> int:
        target.write_bytes(b"%PDF")
        held.append((target.parent / "book.html").open())
        return 0

    printing.work = work
    monkeypatch.setattr("time.sleep", lambda _seconds: held[0].close())
    pdf.write(book, book.workspace / "book.pdf", True, "English")
    assert list(tmp_path.glob("amr-pdf-*")) == []


def test_a_file_that_is_no_pdf_cannot_be_looked_into(tmp_path: Path) -> None:
    path = tmp_path / "not-a.pdf"
    path.write_bytes(b"not a pdf at all")
    with pytest.raises(RuntimeError):
        pdf.has_tags(path)
