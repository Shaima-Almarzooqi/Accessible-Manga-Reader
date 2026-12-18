"""The character bank of a series, filling and being used while a book is read."""

import json
from typing import Any

import pytest

from core import app_settings, processor, series
from core.services import connect

from .conftest import MakeBook

DIARY = "Riverside Diary"


class Reader:
    """Stands in for the model: names one new person per request and knows where they are."""

    def __init__(self, *people: str) -> None:
        self.people = list(people)
        self.reading: list[str] = []  # what came with the pages, per request
        self.looking = 0  # how often it was asked to point people out

    def request_scripts(self, _system: str, content: list[Any], cancel_check: Any = None) -> str:
        said = "\n".join(block.get("text", "") for block in content)
        if "Answer with JSON only" in said:
            self.looking += 1
            names = [name for name in ("Ann Vale", "Bob Marsh") if name in said]
            page = int(said.split("Page ")[1].split(":")[0])
            box = [100, 100, 900, 900]
            return json.dumps(
                [{"name": n, "page": page, "description": "a hat", "box": box} for n in names]
            )
        self.reading.append(said)
        pages = [line[5:-1] for line in said.splitlines() if line.startswith("Page ")]
        scripts = [f"=== PAGE {page} ===\nPanel 1 (top): A door." for page in pages]
        new = [f"{self.people.pop(0)}, red hair and a hat"] if self.people else []
        return "\n\n".join([*scripts, "=== CHARACTER NOTES ===", *new])


@pytest.fixture
def read(monkeypatch: pytest.MonkeyPatch) -> Any:
    def run(book: Any, reader: Reader) -> Any:
        monkeypatch.setattr(connect, "create_client", lambda _settings: reader)
        settings = {**app_settings.DEFAULTS, "pages_per_request": 1, "request_delay_seconds": 0}
        return processor.process_book(book, settings)

    return run


def test_the_first_volume_uses_the_bank_it_is_filling(read: Any, make_book: MakeBook) -> None:
    reader = Reader("Ann Vale")
    read(make_book("Volume 1", pages=2, series=DIARY), reader)
    assert "Ann Vale" not in reader.reading[0]
    assert "This is Ann Vale" in reader.reading[1]
    assert [c["name"] for c in series.load_series(DIARY)["characters"]] == ["Ann Vale"]


def test_somebody_who_appears_later_gets_a_picture_too(read: Any, make_book: MakeBook) -> None:
    reader = Reader("Ann Vale", "Bob Marsh")
    read(make_book("Volume 1", pages=3, series=DIARY), reader)
    pictured = {c["name"]: len(c["pictures"]) for c in series.load_series(DIARY)["characters"]}
    assert pictured == {"Ann Vale": 1, "Bob Marsh": 1}
    # Asked once per newcomer, and not again while everybody has one.
    assert reader.looking == 2


def test_the_cast_survives_notes_that_leave_people_out(read: Any, make_book: MakeBook) -> None:
    book = make_book("Volume 1", pages=3)
    read(book, Reader("Ann Vale", "Bob Marsh"))
    assert set(series.names_in_notes(book.character_notes)) == {"Ann Vale", "Bob Marsh"}


def test_a_book_can_leave_the_bank_alone(read: Any, make_book: MakeBook) -> None:
    reader = Reader("Ann Vale")
    read(make_book("Volume 1", pages=2, series=DIARY, use_character_bank=False), reader)
    assert reader.looking == 0
    assert series.load_series(DIARY)["characters"] == []


def test_a_bank_that_cannot_be_saved_does_not_stop_the_reading(
    read: Any, make_book: MakeBook, monkeypatch: pytest.MonkeyPatch
) -> None:
    def full_disk(_record: Any) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(series, "save_series", full_disk)
    result = read(make_book("Volume 1", pages=2, series=DIARY), Reader("Ann Vale"))
    assert (result.pages_done, result.error) == (2, "")


def test_somebody_without_a_picture_is_remembered_too(read: Any, make_book: MakeBook) -> None:
    """The stand-in cannot point Cora out, so only the notes bring her into the bank."""
    read(make_book("Volume 1", pages=1, series=DIARY), Reader("Cora Finch"))
    (cora,) = series.load_series(DIARY)["characters"]
    assert (cora["name"], cora["description"]) == ("Cora Finch", "red hair and a hat")
    assert cora["pictures"] == []
