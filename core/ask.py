"""Asking a model about pages. It looks at their pictures again, so it can say what the script
does not. The script and the character notes go along, for the names and what came before."""

from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import Any

from . import prompts
from .library import Book
from .services import catalog, connect
from .services.client import Patience
from .services.content import Block, build_content

# Every page is a picture, so a whole book would use up what a model may read at once.
MAX_ASK_PAGES = 10

# Somebody is waiting for it.
_PATIENCE = Patience(attempts=2, first_wait=4.0)

Exchange = tuple[str, str]  # a question, and the answer


def build_ask_content(
    book: Book,
    pages: Sequence[int],
    question: str,
    history: Iterable[Exchange] = (),
    cut: bool = False,
) -> list[Block]:
    """The pages, and then the question about them. cut: with each picture by itself too."""
    scripts = {page: book.text_of(page) for page in pages}
    text = prompts.build_question(pages, question, book.character_notes, scripts, history)
    return build_content(pages, [book.page_image_path(page) for page in pages], text, cut=cut)


def ask_question(
    book: Book,
    settings: Mapping[str, Any],
    question: str,
    pages: Iterable[int],
    history: Iterable[Exchange] = (),
    cancel_check: Callable[[], bool] | None = None,
) -> str:
    """The answer to one question. Raises ApiError when there is none to be had."""
    client = connect.create_client(settings, patience=_PATIENCE)
    service = settings["provider"]
    cut = catalog.takes_pictures(service, settings[f"{service}_model"])
    looked_at = sorted(set(pages))[:MAX_ASK_PAGES]
    content = build_ask_content(book, looked_at, question, history, cut)
    system = prompts.build_ask_system_prompt(settings["comic_type"], settings["output_language"])
    return client.request_scripts(system, content, cancel_check).strip()
