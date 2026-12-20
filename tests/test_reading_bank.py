"""The character bank of a series, filling and being used while a book is read."""

import json
from pathlib import Path
from typing import Any

import pytest
from PIL import Image

from core import app_settings, library, reading, series
from core.reading.bank import Bank
from core.services import connect
from core.services.client import Usage

from .conftest import MakeBook

DIARY = "Riverside Diary"


class Reader:
    """Stands in for the model: names one new person per request and knows where they are."""

    used = Usage()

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
        return reading.process_book(book, settings)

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


def saved_series(*people: str, pictured: tuple[str, ...] = ()) -> None:
    record = series.blank_series(DIARY)
    for name in people:
        series.set_character(record, name, "from volume 1")
    for name in pictured:
        Image.new("RGB", (50, 50)).save(Path(series.pictures_dir(DIARY)) / f"{name}.png")
        series.add_picture(record, name, f"{name}.png", "a hat", "volume 1")
    series.save_series(record)


def test_a_later_volume_starts_with_the_cast_but_does_not_call_it_its_own(
    read: Any, make_book: MakeBook
) -> None:
    saved_series("Ann Vale", "Bob Marsh")
    reader = Reader("Cora Finch")
    book = make_book("Volume 2", pages=1, series=DIARY)
    read(book, reader)
    assert "- Ann Vale: from volume 1" in reader.reading[0]
    assert series.names_in_notes(book.character_notes) == ["Cora Finch"]


def test_the_pictures_of_who_this_book_has_met_go_first(make_book: MakeBook) -> None:
    saved_series("Ann Vale", "Bob Marsh", pictured=("Ann Vale", "Bob Marsh"))
    book = make_book("Volume 2", series=DIARY, character_notes="Bob Marsh: drives")
    assert [name for _path, name, _about in Bank(book).references(1)] == ["Bob Marsh", "Ann Vale"]


def test_with_a_big_cast_whoever_was_just_there_is_sent(make_book: MakeBook) -> None:
    """Of 30 people the first 12 in the bank were sent, whoever the scene was about."""
    cast = [f"Person {letter}" for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"]
    saved_series(*cast, pictured=tuple(cast))
    book = make_book(
        "Volume 2", series=DIARY, character_notes="\n".join(f"{name}: a hat" for name in cast)
    )
    book.scripts = {3: 'Person T: "Hi."', 4: "Person Z waves.", 9: 'Person Y: "Later."'}
    sent = [name for _path, name, _about in Bank(book).references(5)]
    assert len(sent) == 12
    assert sent[:3] == ["Person Z", "Person T", "Person A"]
    assert "Person Y" not in sent  # only on a later page, which may be a reread


@pytest.mark.parametrize("name", ["", "  "])
def test_a_book_without_a_series_gets_no_pictures(
    read: Any, make_book: MakeBook, name: str
) -> None:
    saved_series("Ann Vale", pictured=("Ann Vale",))
    reader = Reader("Ann Vale")
    read(make_book("On its own", pages=2, series=name), reader)
    assert reader.looking == 0
    assert not any("REFERENCE PICTURES" in said for said in reader.reading)


@pytest.mark.parametrize(
    ("attributes", "says"),
    [
        ({}, "not used for this run"),
        ({"series": "  "}, "not used for this run"),
        (
            {"series": DIARY, "use_character_bank": False},
            f"{DIARY} is assigned, but the bank is sw",
        ),
        ({"series": "Never Seen"}, "Never Seen is assigned, but it has no saved characters yet"),
        ({"series": DIARY}, f"using {DIARY} with 2 saved characters and 1 reference picture avail"),
    ],
)
def test_what_the_reader_hears_about_the_bank(
    make_book: MakeBook, attributes: dict[str, Any], says: str
) -> None:
    saved_series("Ann Vale", "Bob Marsh", pictured=("Ann Vale",))
    book: library.Book = make_book("Volume 2", **attributes)
    assert says in Bank(book).status()


@pytest.mark.parametrize(
    ("people", "said"),
    [
        (
            ["Ann Vale: red hair"],
            [
                f"Character bank: added 1 character to {DIARY}.",
                "Character bank: looking for pictures of 1 character.",
                "Character bank: saved 1 new reference picture.",
            ],
        ),
        (
            ["Ann Vale: red hair", "Bob Marsh: bald"],
            [
                f"Character bank: added 2 characters to {DIARY}.",
                "Character bank: looking for pictures of 2 characters.",
                "Character bank: saved 2 new reference pictures.",
            ],
        ),
        (
            ["Cora Finch: tall"],
            [
                f"Character bank: added 1 character to {DIARY}.",
                "Character bank: looking for pictures of 1 character.",
                "Character bank: no new reference pictures were saved.",
            ],
        ),
    ],
)
def test_the_reader_hears_who_was_added(
    make_book: MakeBook, monkeypatch: pytest.MonkeyPatch, people: list[str], said: list[str]
) -> None:
    reader = Reader("\n".join(people))
    heard: list[str] = []
    monkeypatch.setattr(connect, "create_client", lambda _settings: reader)
    reading.process_book(
        make_book("Volume 1", pages=1, series=DIARY),
        app_settings.DEFAULTS,
        on_progress=lambda message, _done, _total: heard.append(message),
    )
    assert [message for message in heard[2:] if message.startswith("Character bank")] == said


def test_a_picture_that_comes_after_the_reader_stopped_leaves_the_bank_alone(
    make_book: MakeBook, monkeypatch: pytest.MonkeyPatch
) -> None:
    """By then the reader can have the bank open. The run would put its own copy back."""
    stopped: list[bool] = []

    class StoppedWhileLooking(Reader):
        def request_scripts(self, system: str, content: list[Any], cancel_check: Any = None) -> str:
            answer = super().request_scripts(system, content, cancel_check)
            if self.looking:
                stopped.append(True)
                record = series.load_series(DIARY)
                record["characters"][0]["description"] = "Typed by the reader."
                series.save_series(record)
            return answer

    monkeypatch.setattr(connect, "create_client", lambda _settings: StoppedWhileLooking("Ann Vale"))
    book = make_book("Volume 1", pages=2, series=DIARY)
    settings = {**app_settings.DEFAULTS, "pages_per_request": 1}
    assert reading.process_book(book, settings, cancel_check=lambda: bool(stopped)).cancelled
    (ann,) = series.load_series(DIARY)["characters"]
    assert (ann["description"], ann["pictures"]) == ("Typed by the reader.", [])
