"""The look at a whole text afterwards: which pages, and which changes are made."""

import json
from typing import Any

import pytest

from core.reading import checking
from core.services.errors import ApiError

from .conftest import MakeBook


def answer(*changes: tuple[Any, Any]) -> str:
    return json.dumps([{"page": 1, "old": old, "why": "", "new": new} for old, new in changes])


@pytest.fixture
def book(make_book: MakeBook) -> Any:
    made = make_book("A book", pages=2, script_style="story")
    made.scripts = {1: 'Ann ran. "Stop!" said Bob.', 2: "Ann ran on."}
    return made


def test_words_that_are_there_once_are_replaced(book: Any) -> None:
    changes = answer(("said Bob", "said Ann"), ("ran on", "stood still"))
    assert checking.correct(book, [1, 2], changes) == 2
    assert book.scripts == {1: 'Ann ran. "Stop!" said Ann.', 2: "Ann stood still."}


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("Ann ran", "Ann walked"),  # on both pages
        ("said Carl", "said Ann"),  # nowhere
        ("said Bob.\n\nAnn ran on", "said Ann"),  # over the end of a page
        ("", "Ann"),
        (None, "Ann"),
    ],
)
def test_a_change_without_one_clear_place_is_not_made(book: Any, old: Any, new: str) -> None:
    before = dict(book.scripts)
    assert checking.correct(book, [1, 2], answer((old, new))) == 0
    assert book.scripts == before


def test_a_check_cannot_throw_half_a_page_away(book: Any) -> None:
    book.scripts[2] = long = "It rained on the harbour. " * 20
    assert checking.correct(book, [1, 2], answer((long, "It rained."))) == 0
    assert book.scripts[2] == long


@pytest.mark.parametrize("said", ["[]", '["Ann", 3]'])
def test_an_answer_without_changes_changes_nothing(book: Any, said: str) -> None:
    assert checking.correct(book, [1, 2], said) == 0


def test_an_answer_that_cannot_be_read_is_not_taken_for_a_good_story(book: Any) -> None:
    with pytest.raises(ApiError, match="could not be read"):
        checking.correct(book, [1, 2], '[{"page": 1, "old": "Ann')


def test_a_long_book_is_checked_in_parts_that_are_read_completely(make_book: MakeBook) -> None:
    book = make_book("A book", pages=30, read=23)
    assert checking.finished_parts(book, [21, 22, 23]) == []
    book.scripts |= dict.fromkeys(range(24, 31), "Text.")
    parts = checking.finished_parts(book, [23, 24, 25])
    assert [(part[0], part[-1]) for part in parts] == [(1, 24), (25, 30)]
    assert len(checking.finished_parts(book, [30])) == 1
    book.left_out = [1, 30]
    del book.scripts[30]
    parts = checking.finished_parts(book, [23, 24, 25])
    assert [(part[0], part[-1]) for part in parts] == [(2, 24), (25, 29)]


# What people say stays.


def test_words_that_come_back_nowhere_are_not_taken_away(book: Any) -> None:
    book.scripts = {1: 'A voice spoke. "Nice meeting you, chum!"', 2: "I hit him."}
    changes = answer(
        ('A voice spoke. "Nice meeting you, chum!"', "A hand tapped his shoulder."),
        ("I hit him", "I struck him"),
    )
    assert checking.correct(book, [1, 2], changes) == 1
    assert book.scripts == {1: 'A voice spoke. "Nice meeting you, chum!"', 2: "I struck him."}


def test_words_may_go_to_another_place_or_become_a_thought(book: Any) -> None:
    book.scripts = {1: '"Nice meeting you, chum!" I tapped him.', 2: 'He spun. "Nor have you!"'}
    changes = answer(
        ('"Nice meeting you, chum!" I tapped', "I tapped"),
        ("He spun.", 'He spun. "Nice meeting you," I said, "chum!"'),
        ('"Nor have you!"', "Nor have you, I thought."),
    )
    assert checking.correct(book, [1, 2], changes) == 3


def test_words_that_are_there_twice_may_go_once(book: Any) -> None:
    book.scripts = {1: '"Uh-uh!" I grunted. He called. "Uh-uh!" I said.', 2: ""}
    assert checking.correct(book, [1, 2], answer(('"Uh-uh!" I grunted.', "I lifted him."))) == 1


def test_words_are_not_lost_with_a_change_that_is_not_made(book: Any) -> None:
    """Taken away in one place and given back in another, where the second cannot be made."""
    changes = answer(('"Stop!" said Bob.', "Bob was silent."), ("Carl ran", '"Stop!" Carl ran'))
    assert checking.correct(book, [1, 2], changes) == 0


# Panel by panel only who says a line can change.

SCRIPT = 'Panel 1 (top): Ann and Bob.\nAnn: "Stop!"\nBob (thinking): Why?\nAnn: "No."\nBob: "No."'


@pytest.mark.parametrize(
    ("page", "old", "new", "changed"),
    [
        (1, 'Ann: "Stop!"', 'Bob: "Stop!"', 'Bob: "Stop!"'),
        (1, "Bob (thinking): Why?", "Ann (thinking): Why?", "Ann (thinking): Why?"),
        (1, 'Ann: "Stop!"', 'Bob: "Stop it!"', ""),  # the words are what is printed
        (1, 'Ann: "Stop!"', '"Stop!"', ""),
        (1, 'Ann: "Stop!"', ': "Stop!"', ""),
        (1, '"Stop!"', 'Bob: "Stop!"', ""),  # half a line
        (2, 'Ann: "Stop!"', 'Bob: "Stop!"', ""),  # no such page in this part
        ("1", 'Ann: "Stop!"', 'Bob: "Stop!"', ""),
    ],
)
def test_a_line_goes_to_somebody_else_and_stays_as_it_is(
    make_book: MakeBook, page: Any, old: str, new: str, changed: str
) -> None:
    book = make_book("A book", pages=1, scripts={1: SCRIPT}, script_style="panel")
    asked = json.dumps([{"page": page, "old": old, "new": new, "why": ""}])
    assert checking.correct(book, [1], asked) == bool(changed)
    assert book.scripts[1] == (SCRIPT.replace(old, changed) if changed else SCRIPT)


def test_a_line_that_is_there_twice_is_left_alone(make_book: MakeBook) -> None:
    twice = 'Ann: "No."\nBob: "Yes."\nAnn: "No."'
    book = make_book("A book", pages=1, scripts={1: twice}, script_style="panel")
    asked = json.dumps([{"page": 1, "old": 'Ann: "No."', "new": 'Bob: "No."', "why": ""}])
    assert checking.correct(book, [1], asked) == 0
    assert book.scripts[1] == twice


def test_two_people_who_say_the_same_can_be_exchanged(make_book: MakeBook) -> None:
    book = make_book("A book", pages=1, scripts={1: 'Ann: "Hi"\nBob: "Hi"'}, script_style="panel")
    swap = [("Ann", "Bob"), ("Bob", "Ann")]
    asked = [{"page": 1, "old": f'{a}: "Hi"', "new": f'{b}: "Hi"', "why": ""} for a, b in swap]
    assert checking.correct(book, [1], json.dumps(asked)) == 2
    assert book.scripts[1] == 'Bob: "Hi"\nAnn: "Hi"'
