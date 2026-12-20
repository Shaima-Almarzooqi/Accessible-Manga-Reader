"""The app without its windows: from a comic to a file with one command.

    python command_line.py "The Comic.cbz" "The Comic.txt"
    python command_line.py "The Comic.cbz" "The Comic.mp3" --style story --language Arabic

In the packaged app this is amr.exe. It uses the settings, keys and library of the app, so the
book is in the library afterwards, and a command that was stopped goes on where it was.
"""

import argparse
import signal
import sys
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from core import app_settings, diagnostics, exporting, reading, running
from core.importing import archive, folder, import_book
from core.library import Book, parse_pages, write_pages
from core.prompts.build import COMIC_TYPES
from core.services import catalog
from core.services.errors import ApiError
from core.speech import (
    SpeechError,
    chosen_voice,
    kokoro_files,
    last_choice,
    lines_to_read,
    record,
    unspoken,
)
from core.texts import tr

Stopped = Callable[[], bool]


class Refusal(Exception):
    """A command that cannot be done as it stands. The message says why."""


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="amr", description=tr("command-what-it-does"))
    add = parser.add_argument
    add("comic", type=Path, help=tr("command-comic"))
    endings = " ".join([*exporting.WRITERS, ".mp3"])
    add("files", type=Path, nargs="*", help=tr("command-files", endings=endings))
    add("--pages", type=_pages, metavar="1-10,15", help=tr("command-pages"))
    add("--style", choices=["panel", "story"], help=tr("command-style"))
    add("--language", help=tr("command-language"))
    add("--type", choices=list(COMIC_TYPES), help=tr("command-type"))
    add("--service", choices=list(catalog.SERVICES), help=tr("command-service"))
    add("--model", help=tr("command-model"))
    add("--pace", choices=["faster", "cheaper"], help=tr("command-pace"))
    return parser


def _pages(text: str) -> list[int]:
    """1-10,15 as the pages it means. argparse tells the reader when it is something else."""
    try:
        return parse_pages(text)
    except ValueError as error:
        raise argparse.ArgumentTypeError(tr("command-pages-wrong", text=text)) from error


def _settings(chosen: argparse.Namespace) -> Any:
    """Those of the app, with what this command wants different. Nothing of it is saved."""
    settings: dict[str, Any] = {**app_settings.load()}
    settings["provider"] = chosen.service or settings["provider"]
    wanted = {
        "script_style": chosen.style,
        "output_language": chosen.language,
        "comic_type": chosen.type,
        f"{settings['provider']}_model": chosen.model,
        "pace": chosen.pace,
    }
    return settings | {name: value for name, value in wanted.items() if value}


def run(chosen: argparse.Namespace, stopped: Stopped) -> None:
    """Everything that can be wrong with the command is told before anything is paid for."""
    for file in chosen.files:
        if file.suffix.lower() not in (*exporting.WRITERS, ".mp3"):
            raise Refusal(tr("command-unknown-ending", file=file.name))
        if not file.absolute().parent.is_dir():
            raise Refusal(tr("command-no-such-folder", folder=file.absolute().parent))
    if not chosen.comic.exists():
        raise Refusal(tr("command-no-such-comic", comic=chosen.comic))
    if running.is_open():
        raise Refusal(tr("command-app-is-open"))
    settings = _settings(chosen)
    diagnostics.start(settings)
    path = str(chosen.comic.resolve())
    book, _there = import_book(folder(path) if chosen.comic.is_dir() else archive(path))
    print(tr("command-book", title=book.name, pages=book.page_count), flush=True)
    if chosen.pages:
        _choose(book, chosen.pages)
    _read(book, settings, stopped)
    for file in chosen.files:
        if file.suffix.lower() == ".mp3":
            _speak(book, file, settings, stopped)
        else:
            target = file.with_suffix(file.suffix.lower())
            language = exporting.language_of(book, settings)
            exporting.save(book, target, settings["show_panel_labels"], language)
            print(tr("export-saved", basename=target), flush=True)


def _say(message: str, _done: int = 0, _total: int = 0) -> None:
    print(message, flush=True)


def _choose(book: Book, pages: list[int]) -> None:
    """These go with what was read before, so that a book can be read in parts."""
    if not set(pages) <= set(book.pages):
        text = write_pages(pages)
        raise Refusal(tr("common-pages-wrong", text=text, page_count=book.page_count))
    read = [page for page in book.wanted_pages if page in book.scripts]
    book.choose_pages([*read, *pages])
    book.save()


def _read(book: Book, settings: Any, stopped: Stopped) -> None:
    result = reading.process_book(book, settings, _say, stopped)
    if result.error:
        raise Refusal(tr("common-stopped", error=result.error))
    if result.cancelled:
        raise Refusal(tr("command-stopped-pages-are-saved"))
    if result.pages_failed:
        _say(tr("processing-pages-failed-will-retried", pages_failed=len(result.pages_failed)))


def _speak(book: Book, file: Path, settings: Any, stopped: Stopped) -> None:
    """In the voice that was chosen last in the app."""
    choice = last_choice(book, settings)
    if choice.engine == "kokoro" and (language := unspoken(book, settings)):
        raise Refusal(tr("command-kokoro-does-not-speak", language=language))
    if choice.engine == "kokoro" and not kokoro_files.are_there():
        _say(tr("audio-kokoro-downloading"))
        kokoro_files.download(lambda _percent: None, stopped)
    lines = lines_to_read(book, settings["show_panel_labels"], page_numbers=choice.page_numbers)
    voice = chosen_voice(choice, settings, lambda seconds: _say(_waiting(seconds)))
    saved = record(lines, voice, file, _say, stopped, keep_a_part=lambda: True)
    if not saved:
        raise Refusal(tr("speech-stopped-no-completed-audio"))
    if saved.problem:
        _say(tr("export-saved", basename=saved.path))
        raise Refusal(tr("common-stopped", error=saved.problem))
    _say(tr("export-saved", basename=saved.path))


def _waiting(seconds: float) -> str:
    return tr("speech-gemini-busy-waiting-seconds", wait=round(seconds))


def main(arguments: list[str] | None = None) -> int:
    """0 when everything that was asked is there."""
    chosen = _parser().parse_args(arguments)
    stop = threading.Event()
    signal.signal(signal.SIGINT, lambda _signal, _frame: stop.set())
    try:
        run(chosen, stop.is_set)
    except (Refusal, ApiError, SpeechError, OSError, ValueError, RuntimeError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
