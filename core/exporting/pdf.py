"""A PDF with tags, printed from the web page by Edge, which comes with Windows, or by Chrome.

They turn headings into tags, write Arabic and Japanese as they should and find a font for every
sign, so none of that has to be in the app. A PDF without tags is never saved: a screen reader
finds no heading in it, and EPUB and Word are better than that.
"""

import os
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass
from enum import Enum, auto
from functools import reduce
from pathlib import Path
from typing import Any

from core.library import Book
from core.texts import tr

from . import web

_PLACES = {
    "Microsoft Edge": "Microsoft/Edge/Application/msedge.exe",
    "Google Chrome": "Google/Chrome/Application/chrome.exe",
}
_FOLDERS = ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")

# Tagging is what they do by themselves. The switch is for older ones, and the last try has the
# older way to run without a window too.
_WAYS = (
    ["--headless=new"],
    ["--headless=new", "--export-tagged-pdf"],
    ["--headless", "--export-tagged-pdf"],
)
# Not --generate-pdf-document-outline: a bookmark for each of a thousand panels made a book slow
# to open, and a screen reader goes by the tags.
_ALWAYS = [
    "--disable-gpu",
    "--no-pdf-header-footer",
    "--no-first-run",
    "--no-default-browser-check",
]
_TIMEOUT = 300
_FOLDER = "amr-pdf-"


class Outcome(Enum):
    TAGGED = auto()
    UNTAGGED = auto()
    UNREADABLE = auto()  # there is a PDF, but the app could not look into it
    NOTHING = auto()


@dataclass(frozen=True)
class Attempt:
    browser: str  # its name
    switches: tuple[str, ...]
    outcome: Outcome
    problem: str = ""  # for the reader


def write(book: Book, path: Path, labels: bool, language: str) -> None:
    attempts = print_page(web.build(book, labels, language), path)
    if not attempts:
        raise RuntimeError(tr("export-tagged-pdf-created-using"))
    if attempts[-1].outcome is not Outcome.TAGGED:
        raise RuntimeError(_what_went_wrong(attempts))


def print_page(page: str, path: Path) -> list[Attempt]:
    """Try every browser in every way until there is a PDF with tags. Returns what was tried."""
    attempts: list[Attempt] = []
    for left in Path(tempfile.gettempdir()).glob(f"{_FOLDER}*"):
        shutil.rmtree(left, ignore_errors=True)
    folder = Path(tempfile.mkdtemp(prefix=_FOLDER))
    try:
        source = folder / "book.html"
        source.write_text(page, encoding="utf-8")
        for name, program in browsers():
            for switches in _WAYS:
                # With a profile of its own: a browser can hold on to the one before for a moment.
                profile = folder / f"profile-{len(attempts)}"
                printed = folder / f"{len(attempts)}.pdf"
                command: list[str | Path] = [program, *switches, *_ALWAYS]
                command += [f"--user-data-dir={profile}"]
                command += [f"--print-to-pdf={printed}", source.as_uri()]
                outcome, problem = _run(name, command, printed)
                attempts.append(Attempt(name, tuple(switches), outcome, problem))
                if outcome is Outcome.TAGGED:
                    shutil.copyfile(printed, path)
                    return attempts
        return attempts
    finally:
        _clear(folder)


def _clear(folder: Path) -> None:
    """It has the text of the book. A browser can hold on to a file for a moment after it has
    printed; what is there even then goes at the next export."""
    for wait in (0.5, 1, 2, 0):
        shutil.rmtree(folder, ignore_errors=True)
        if not folder.exists():
            return
        time.sleep(wait)


def browsers() -> list[tuple[str, Path]]:
    """The name and the program of each that is installed, Edge first."""
    found = []
    for name, place in _PLACES.items():
        places = [Path(os.environ[folder]) / place for folder in _FOLDERS if folder in os.environ]
        if on_path := shutil.which(Path(place).stem):
            places.append(Path(on_path))
        found += [(name, program) for program in dict.fromkeys(places) if program.exists()]
    return found


def _run(name: str, command: list[str | Path], printed: Path) -> tuple[Outcome, str]:
    try:
        code = subprocess.run(
            command, timeout=_TIMEOUT, check=False, capture_output=True
        ).returncode
    except (OSError, subprocess.SubprocessError) as error:
        return Outcome.NOTHING, f"{type(error).__name__}: {error}"
    if printed.exists():
        return _look_into(printed)
    if code:
        return Outcome.NOTHING, tr("export-returned-exit-code", last_browser=name, return_code=code)
    return Outcome.NOTHING, tr("export-reported-success-but-produced", last_browser=name)


def _look_into(printed: Path) -> tuple[Outcome, str]:
    """A virus scanner can hold a new file for a moment, so one that cannot be read gets three
    chances."""
    for wait in (0.25, 0.5, 0):
        try:
            return (Outcome.TAGGED if has_tags(printed) else Outcome.UNTAGGED), ""
        except (ImportError, OSError, RuntimeError) as error:  # PdfiumError is a RuntimeError
            problem = f"{type(error).__name__}: {error}"
            time.sleep(wait)
    return Outcome.UNREADABLE, problem


def has_tags(path: Path) -> bool:
    """Whether a page has anything in the tree of tags that a screen reader goes through."""
    import pypdfium2
    from pypdfium2 import raw

    document = pypdfium2.PdfDocument(path)
    try:
        return bool(raw.FPDFCatalog_IsTagged(document)) and any(map(_is_tagged, document))
    finally:
        document.close()


def _is_tagged(page: Any) -> bool:
    from pypdfium2 import raw

    tree = raw.FPDF_StructTree_GetForPage(page)
    if not tree:
        return False
    try:
        return bool(raw.FPDF_StructTree_CountChildren(tree) > 0)
    finally:
        raw.FPDF_StructTree_Close(tree)


def _what_went_wrong(attempts: list[Attempt]) -> str:
    tried = dict.fromkeys(attempt.browser for attempt in attempts)
    names = reduce(lambda some, last: tr("common-and", some=some, last=last), tried)
    if unreadable := [each for each in attempts if each.outcome is Outcome.UNREADABLE]:
        return tr("export-created-pdf-but-app", browser_list=names, reason=unreadable[-1].problem)
    if any(each.outcome is Outcome.UNTAGGED for each in attempts):
        return tr("export-created-pdf-but-did", browser_list=names)
    return tr("export-could-not-create-pdf", browser_list=names, detail=attempts[-1].problem)
