"""A run over a book: pauses, cancelling, and answers that are not what was asked."""

import json
import time
from collections.abc import Callable
from typing import Any

import pytest
from PIL import Image

from core import app_settings, library, reading
from core.services import connect
from core.services.client import Usage
from core.services.errors import ApiError, CancelledError

from .conftest import MakeBook, books_on_disk


class Model:
    """Gives its answers in order. One that is an exception is raised."""

    def __init__(self, *answers: str | Exception) -> None:
        self.answers = list(answers)
        self.asked: list[str] = []
        self.told = ""
        self.used = Usage()

    def request_scripts(self, system: str, content: list[Any], cancel_check: Any = None) -> str:
        self.told = system
        self.asked.append("\n".join(block.get("text", "") for block in content))
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def pages(*numbers: int) -> str:
    return "\n".join(f"=== PAGE {n} ===\nPanel 1 (top): Page {n} as read." for n in numbers)


class Run:
    """One run over a book, with what the reader was told and how long was paused."""

    def __init__(self) -> None:
        self.said: list[str] = []
        self.paused = 0.0
        self.max_tokens = 0

    def __call__(
        self, book: Any, model: Model, cancel: Callable[[], bool] | None = None, **settings: Any
    ) -> Any:
        self.model = model
        return reading.process_book(
            book,
            {**app_settings.DEFAULTS, "request_delay_seconds": 0, **settings},
            on_progress=lambda message, _done, _total: self.said.append(message),
            cancel_check=cancel,
        )


@pytest.fixture
def run(monkeypatch: pytest.MonkeyPatch) -> Run:
    current = Run()

    def sleep(seconds: float) -> None:
        current.paused += seconds

    def create_client(settings: dict[str, Any]) -> Model:
        current.max_tokens = settings["max_tokens"]
        return current.model

    monkeypatch.setattr(connect, "create_client", create_client)
    monkeypatch.setattr(time, "sleep", sleep)
    return current


def test_it_pauses_between_requests_but_not_after_the_last(run: Run, make_book: MakeBook) -> None:
    book = make_book("A book", pages=3)
    run(book, Model(pages(1), pages(2), pages(3)), pages_per_request=1, request_delay_seconds=2.5)
    assert run.paused == 5


def test_it_pauses_after_an_answer_it_could_not_read_too(run: Run, make_book: MakeBook) -> None:
    """The service counts that request as well."""
    book = make_book("A book", pages=2)
    result = run(
        book, Model("I see no image.", pages(2)), pages_per_request=1, request_delay_seconds=4
    )
    assert run.paused == 4
    assert (result.pages_done, result.pages_failed) == (1, [1])
    assert any(said.endswith("The model said: I see no image.") for said in run.said)


@pytest.mark.parametrize("last", [pages(2), CancelledError(), ApiError("No quota left.")])
def test_what_it_took_is_told_however_it_ends(
    run: Run, make_book: MakeBook, last: str | Exception
) -> None:
    model = Model(pages(1), last)
    model.used = Usage(read=171_000, written=20_500)
    run(make_book("A book", pages=2), model, pages_per_request=1)
    assert run.said[-1].startswith("The model read 171,000 tokens and wrote 20,500.")


def test_a_reader_who_stops_gets_no_error(run: Run, make_book: MakeBook) -> None:
    book = make_book("A book", pages=2)
    result = run(book, Model(pages(1), CancelledError()), pages_per_request=1)
    assert result.cancelled
    assert (result.error, result.pages_failed) == ("", [])
    assert library.Book.load(book.workspace).scripts.keys() == {1}


def test_a_service_that_says_cancelled_is_not_the_reader(run: Run, make_book: MakeBook) -> None:
    failed = ApiError("Gemini request failed: HTTP 499. The operation was Cancelled.")
    result = run(make_book("A book", pages=1), Model(failed))
    assert not result.cancelled
    assert "HTTP 499" in result.error
    assert result.pages_failed == [1]


NOTES = "\n=== CHARACTER NOTES ===\nAnn: red hair"


def test_what_was_read_is_in_the_book_on_disk(run: Run, make_book: MakeBook) -> None:
    book = make_book("A book", pages=3)
    result = run(
        book,
        Model(pages(1, 2) + NOTES, pages(3)),
        pages_per_request=2,
        script_style="story",
        check_texts=False,
        output_language="Dutch",
    )
    saved = library.Book.load(book.workspace)
    assert saved.scripts == {n: f"Panel 1 (top): Page {n} as read." for n in (1, 2, 3)}
    assert saved.character_notes == "Ann: red hair"
    assert (saved.script_style, saved.output_language) == ("story", "Dutch")
    assert (result.pages_done, result.pages_failed, result.error) == (3, [], "")


def test_the_reader_hears_how_far_it_is(run: Run, make_book: MakeBook) -> None:
    run(make_book("A book", pages=3), Model(pages(1, 2), pages(3)), pages_per_request=2)
    assert run.said[0].startswith("Starting: 3 pages to process in 2 batches.")
    assert run.said[1].startswith("Character bank: not used")
    assert run.said[2:] == [
        "Processing pages 1 to 2 (batch 1 of 2)...",
        "Saved pages 1 to 2. 2 of 3 pages done, 67 percent.",
        "Processing pages 3 to 3 (batch 2 of 2)...",
        "Saved pages 3 to 3. 3 of 3 pages done, 100 percent.",
    ]


def test_a_book_that_is_partly_read_keeps_its_style(run: Run, make_book: MakeBook) -> None:
    book = make_book("A book", pages=2, read=1, script_style="panel")
    run(book, Model(pages(2)), script_style="story")
    assert library.Book.load(book.workspace).script_style == "panel"


def test_a_story_goes_on_from_the_page_before(run: Run, make_book: MakeBook) -> None:
    book = make_book("A book", pages=2, read=1, script_style="story")
    model = Model(pages(2))
    run(book, model, check_texts=False)
    assert "You are a novelist" in model.told
    assert "PREVIOUS ENDING FOR CONTINUITY ONLY" in model.asked[0]
    assert 'A door.\nAnn: "Page 1."' in model.asked[0]


def test_the_rules_for_the_kind_of_comic_are_the_ones_sent(run: Run, make_book: MakeBook) -> None:
    model = Model(pages(1))
    custom = {"manga": "Name the weather.", "western": "Name the cars."}
    run(make_book("A book", pages=1), model, comic_type="western", custom_prompts=custom)
    assert "Name the cars." in model.told
    assert "Name the weather." not in model.told


@pytest.mark.parametrize(
    ("chosen", "verbosity", "allowed"),
    [(8000, "extensive", 13800), (8000, "concise", 8000), (20000, "extensive", 20000)],
)
def test_long_scripts_get_room_for_every_page(
    run: Run, make_book: MakeBook, chosen: int, verbosity: str, allowed: int
) -> None:
    book = make_book("A book", pages=1)
    run(book, Model(pages(1)), pages_per_request=4, max_tokens=chosen, verbosity=verbosity)
    assert run.max_tokens == allowed


@pytest.mark.parametrize(
    ("asked", "sent"),
    [(None, [2, 4]), ([4], [4]), ([1, 2], [2]), ([9, 4, 0], [4]), ([], []), ([1], [])],
)
def test_only_pages_without_a_script_are_read(
    run: Run, make_book: MakeBook, asked: list[int] | None, sent: list[int]
) -> None:
    book = make_book("A book", pages=4)
    book.scripts = {1: "read", 3: "read"}
    run.model = Model(*(pages(page) for page in sent))
    result = reading.process_book(
        book, {**app_settings.DEFAULTS, "request_delay_seconds": 0}, pages=asked
    )
    assert result.pages_done == len(sent)
    assert len(run.model.asked) == len(sent)


def test_with_nothing_to_read_nothing_is_said(run: Run, make_book: MakeBook) -> None:
    result = run(make_book("A book", pages=2, read=2), Model())
    assert (result.pages_done, result.error, run.said) == (0, "", [])


def test_a_page_that_came_back_merged_is_asked_for_alone(run: Run, make_book: MakeBook) -> None:
    book = make_book("A book", pages=2)
    model = Model("=== PAGE 1 ===\nBoth pages.", pages(1))
    result = run(book, model, pages_per_request=2)
    assert "Page 2:" in model.asked[1]
    assert "Page 1:" not in model.asked[1]
    assert book.scripts[2] == "Panel 1 (top): Page 1 as read."  # numbered from one again
    assert (result.pages_done, result.pages_failed) == (2, [])
    assert any(said.startswith("Page 2 came back combined") for said in run.said)


@pytest.mark.parametrize("second", ["No pages here.", ApiError("too busy"), OSError("gone")])
def test_a_page_that_stays_away_is_left_for_the_next_run(
    run: Run, make_book: MakeBook, second: str | Exception
) -> None:
    book = make_book("A book", pages=2)
    result = run(book, Model(pages(1), second), pages_per_request=2)
    assert (result.pages_done, result.pages_failed, result.error) == (1, [2], "")
    assert library.Book.load(book.workspace).unprocessed_pages() == [2]


@pytest.mark.parametrize(
    ("trouble", "says"),
    [
        (ApiError("Out of credit."), "Out of credit."),
        (OSError("page is gone"), "Unexpected error on pages 2 to 2: page is gone"),
        (RuntimeError("what?"), "Unexpected error on pages 2 to 2: what?"),
    ],
)
def test_trouble_ends_the_run_and_keeps_what_was_read(
    run: Run, make_book: MakeBook, trouble: Exception, says: str
) -> None:
    book = make_book("A book", pages=3)
    result = run(book, Model(pages(1), trouble), pages_per_request=1)
    assert (result.error, result.pages_failed, result.pages_done) == (says, [2], 1)
    assert library.Book.load(book.workspace).scripts.keys() == {1}


def test_a_service_that_is_not_set_up_is_said_and_nothing_else(
    run: Run, make_book: MakeBook, monkeypatch: pytest.MonkeyPatch
) -> None:
    def no_key(_settings: Any) -> None:
        raise ApiError("No key is set.")

    monkeypatch.setattr(connect, "create_client", no_key)
    result = run(make_book("A book", pages=1), Model())
    assert (result.error, run.said) == ("No key is set.", [])


class StoppedWhileAsking(Model):
    """The reader stops after the request went out; somebody else may save a page by then."""

    stopped = False
    meanwhile: Callable[[], None] | None = None

    def request_scripts(self, system: str, content: list[Any], cancel_check: Any = None) -> str:
        self.stopped = True
        if self.meanwhile:
            self.meanwhile()
        return super().request_scripts(system, content, cancel_check)


def test_pages_that_come_back_after_the_reader_stopped_are_kept(
    run: Run, make_book: MakeBook
) -> None:
    book = make_book("A book", pages=2)
    model = StoppedWhileAsking(pages(1, 2) + NOTES)

    def newer_run() -> None:
        book.scripts[1] = "newer"

    model.meanwhile = newer_run
    result = run(book, model, cancel=lambda: model.stopped, pages_per_request=2)
    saved = library.Book.load(book.workspace)
    assert result.cancelled
    assert result.pages_done == 1
    assert saved.scripts == {1: "newer", 2: "Panel 1 (top): Page 2 as read."}
    assert saved.character_notes == "Ann: red hair"
    assert run.said[-1] == "Pages 2 came back as you cancelled and were saved."


def test_the_reader_can_stop_during_a_pause(run: Run, make_book: MakeBook) -> None:
    book = make_book("A book", pages=2)
    result = run(
        book,
        Model(pages(1)),
        cancel=lambda: run.paused >= 3,
        pages_per_request=1,
        request_delay_seconds=60,
    )
    assert result.cancelled
    assert run.paused == 3


def test_a_strip_goes_alone_where_few_images_are_taken(run: Run, make_book: MakeBook) -> None:
    book = make_book("A", pages=2)
    for page in (1, 2):
        Image.new("RGB", (80, 1200), "white").save(book.page_image_path(page))
    model = Model(pages(1), pages(2))
    run(book, model, provider="custom", custom_model="nobody-tried-it", pages_per_request=4)
    assert len(model.asked) == 2


def test_the_readers_instructions_go_with_every_request(run: Run, make_book: MakeBook) -> None:
    book = make_book("A book", pages=2, user_instructions="Call the dog Rex.")
    model = Model(pages(1), pages(2))
    run(book, model, pages_per_request=1)
    assert all("Call the dog Rex." in asked for asked in model.asked)


def test_the_labels_of_a_book_stay_the_same(run: Run, make_book: MakeBook) -> None:
    labels = "LABELS: gedachte, verteller, geluid, tekst"
    first = f"=== PAGE 1 ===\nA door.\n=== CHARACTER NOTES ===\n{labels}\nAnn: red hair"
    book = make_book("A book", pages=2)
    run(book, Model(first, "=== PAGE 2 ===\n<SFX>: boom"), pages_per_request=1)
    assert book.scripts[2] == "geluid: boom"


def test_an_answer_without_notes_leaves_the_notes_alone(run: Run, make_book: MakeBook) -> None:
    notes = "- Ann: red hair\nSomething else."
    book = make_book("A book", pages=1, character_notes=notes)
    run(book, Model(pages(1)))
    assert book.character_notes == notes


def test_a_single_page_is_not_asked_for_twice(run: Run, make_book: MakeBook) -> None:
    result = run(make_book("A book", pages=1), Model(pages(7, 8)))
    assert (result.pages_done, result.pages_failed) == (0, [1])


def test_the_reader_hears_that_another_key_is_used(run: Run, make_book: MakeBook) -> None:
    class Switching(Model):
        on_key_switch: Callable[[int, int, str], None]

        def request_scripts(self, system: str, content: list[Any], cancel_check: Any = None) -> str:
            self.on_key_switch(2, 3, "used up")
            return super().request_scripts(system, content, cancel_check)

    run(make_book("A book", pages=1), Switching(pages(1)))
    assert "Switching to API key 2 of 3. Previous key: used up" in run.said


def test_pages_that_are_left_out_are_never_sent(run: Run, make_book: MakeBook) -> None:
    """What came before is then the last page that is wanted. The check does without them too."""
    book = make_book("A book", pages=4, left_out=[1, 3])
    model = Model(pages(2), pages(4), "[]")
    result = run(book, model, pages_per_request=1, script_style="story")
    assert (result.pages_done, book.is_complete()) == (2, True)
    assert "Page 2 as read." in model.asked[1]
    assert [f"Page {page}:" in model.asked[2] for page in (1, 2, 3, 4)] == [
        False,
        True,
        False,
        True,
    ]
    assert sorted(library.Book.load(book.workspace).scripts) == [2, 4]


def test_pages_are_safe_before_anything_else_is_asked(run: Run, make_book: MakeBook) -> None:
    """Whether the reader stops while a missing page is asked for, or something breaks."""
    book = make_book("A book", pages=3)
    model = Model(pages(1, 2), pages(3))
    result = run(book, model, cancel=lambda: len(model.asked) == 1 and bool(book.scripts))
    assert result.cancelled
    assert (result.pages_done, result.pages_failed) == (2, [])
    assert library.Book.load(book.workspace).scripts.keys() == {1, 2}

    with pytest.raises(RuntimeError):
        run(make_book("Another", pages=2), Model(pages(1), RuntimeError("what?")))
    (another,) = [book for book in books_on_disk() if book.title == "Another"]
    assert another.scripts.keys() == {1}


def test_text_is_not_lost_when_reading_again_fails(run: Run, make_book: MakeBook) -> None:
    """A used up key halfway left a book with nothing in it, paid for and gone."""
    book = make_book("A book", pages=3, read=3)
    book.start_over()
    book.save()
    result = run(book, Model(pages(1), ApiError("No quota left.")), pages_per_request=1)
    assert result.error == "No quota left."
    saved = library.Book.load(book.workspace)
    assert saved.text_of(1) == "Panel 1 (top): Page 1 as read."
    assert 'Ann: "Page 3."' in saved.text_of(3)
    assert saved.unprocessed_pages() == [2, 3]
    run(book, Model(pages(2), pages(3)), pages_per_request=1)
    assert (book.is_complete(), book.old_scripts) == (True, {})


@pytest.mark.parametrize(
    ("settings", "images"),
    [
        ({"provider": "anthropic"}, 4),
        ({"provider": "openrouter", "openrouter_model": "google/gemini-4-hydrogen"}, 4),
        ({"provider": "openrouter", "openrouter_model": "somebody/some-model"}, 1),
    ],
)
def test_the_pictures_of_a_page_go_along_where_they_are_taken(
    run: Run, make_book: MakeBook, settings: dict[str, Any], images: int
) -> None:
    book = make_book("A book", pages=1)
    page = Image.new("RGB", (900, 1200), "white")
    for top in (20, 420, 820):
        page.paste("black", (20, top, 880, top + 360))
    page.save(book.page_image_path(1), "JPEG")
    sent: list[Any] = []

    class Looking(Model):
        def request_scripts(self, system: str, content: list[Any], cancel_check: Any = None) -> str:
            sent.extend(block for block in content if block["type"] == "image")
            return super().request_scripts(system, content, cancel_check)

    run(book, Looking(pages(1)), **settings)
    assert len(sent) == images


TOLD = "=== PAGE {n} ===\nAnn opened door {n}."
EDITOR: dict[str, Any] = {
    "provider": "anthropic",
    "anthropic_model": "claude-opus-5-5",
    "script_style": "story",
}


def told(*numbers: int) -> str:
    return "\n".join(TOLD.format(n=n) for n in numbers)


def change(old: str, new: str) -> str:
    return json.dumps([{"page": 1, "kind": 1, "old": old, "new": new, "why": ""}])


def test_a_story_is_checked_as_a_whole_when_it_is_told(run: Run, make_book: MakeBook) -> None:
    book = make_book("A book", pages=3)
    model = Model(told(1, 2), told(3), change("door 2", "a window"))
    result = run(book, model, pages_per_request=2, request_delay_seconds=1, **EDITOR)
    assert "You are the editor of a novel" in model.told
    assert "Ann opened door 1.\n\nAnn opened door 2.\n\nAnn opened door 3." in model.asked[2]
    assert all(f"Page {n}:" in model.asked[2] for n in (1, 2, 3))
    assert library.Book.load(book.workspace).scripts[2] == "Ann opened a window."
    assert run.said[-2:] == [
        "Checking the text of pages 1 to 3 beside all the pictures. This can take a few minutes.",
        "The text is checked, and corrected in 1 place.",
    ]
    assert run.paused == 2  # the service counts this request as well
    assert (result.pages_done, result.error) == (3, "")


@pytest.mark.parametrize(
    "chosen",
    [
        {"script_style": "panel"},  # Opus is only known to do so for a story
        {"check_texts": False},
        {"anthropic_model": "claude-haiku-5-5"},  # did not make stories better
    ],
)
def test_a_text_is_only_checked_by_a_model_that_can(
    run: Run, make_book: MakeBook, chosen: dict[str, Any]
) -> None:
    run(make_book("A book", pages=1), Model(told(1)), **{**EDITOR, **chosen})
    assert run.said[-1].startswith("Saved pages 1 to 1.")


def test_who_speaks_is_checked_when_a_book_is_read_by_panel(run: Run, make_book: MakeBook) -> None:
    book = make_book("A book", pages=2)
    said = 'Panel 1 (top): A door.\nAnn: "Who is there?"'
    read = "\n".join(f"=== PAGE {n} ===\n{said}" for n in (1, 2))
    right = {"page": 2, "old": 'Ann: "Who is there?"', "new": 'Bob: "Who is there?"', "why": ""}
    kimi: dict[str, Any] = {"provider": "custom", "custom_model": "moonshotai/Kimi-K3.1-Pro"}
    model = Model(read, json.dumps([right]))
    run(book, model, script_style="panel", **kimi)
    assert "is every line with the person who says it?" in model.told
    assert library.Book.load(book.workspace).scripts == {1: said, 2: said.replace("Ann", "Bob")}
    assert "The text is checked, and corrected in 1 place." in run.said


def test_a_check_that_fails_leaves_the_story_as_it_was(run: Run, make_book: MakeBook) -> None:
    book = make_book("A book", pages=1)
    model = Model(told(1), ApiError("Anthropic is overloaded."))
    result = run(book, model, **EDITOR)
    assert run.said[-1] == (
        "The text could not be checked, and stays as it was. Anthropic is overloaded."
    )
    assert (result.error, book.scripts) == ("", {1: "Ann opened door 1."})


def test_who_stops_during_the_check_keeps_the_story(run: Run, make_book: MakeBook) -> None:
    book = make_book("A book", pages=1)
    result = run(book, Model(told(1), CancelledError()), **EDITOR)
    assert result.cancelled
    assert library.Book.load(book.workspace).scripts == {1: "Ann opened door 1."}
