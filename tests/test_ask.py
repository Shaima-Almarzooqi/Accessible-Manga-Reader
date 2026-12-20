"""Asking a model about pages."""

from typing import Any

import pytest

from core import app_settings, ask
from core.services.errors import ApiError

from .conftest import MakeBook
from .internet import Internet, answer, refusal

SETTINGS: app_settings.Settings = {**app_settings.DEFAULTS, "gemini_api_keys": ["key"]}


def images(body: Any) -> int:
    return sum("inline_data" in part for part in body["contents"][0]["parts"])


def test_the_model_gets_the_pages_and_all_that_is_known(
    internet: Internet, make_book: MakeBook
) -> None:
    internet.answers = [answer("gemini", "  The door is Ann's.  ")]
    book = make_book("A Book", pages=3, read=2, character_notes="Ann: short dark hair.")
    history = [("Who is at the door?", "A waitress.")]
    said = ask.ask_question(book, SETTINGS, "Whose door is that?", [2, 1, 2], history)
    assert said == "The door is Ann's."
    ((_url, _headers, body),) = internet.asked
    text = " ".join(part.get("text", "") for part in body["contents"][0]["parts"])
    for known in ("Page 1.", "Page 2.", "short dark hair", "at the door?", "A waitress.", "Whose"):
        assert known in text
    assert text.index("Page 1.") < text.index("Page 2.")


def test_a_whole_book_is_too_much_to_look_at(internet: Internet, make_book: MakeBook) -> None:
    internet.answers = [answer("gemini", "A door.")]
    ask.ask_question(make_book("A Book", pages=29), SETTINGS, "What?", range(1, 30))
    assert images(internet.asked[0][2]) == ask.MAX_ASK_PAGES


def test_somebody_waiting_for_an_answer_hears_sooner_that_it_failed(
    internet: Internet, make_book: MakeBook
) -> None:
    internet.answers = [refusal(503)]
    with pytest.raises(ApiError, match="after 2 attempts"):
        ask.ask_question(make_book("A book"), SETTINGS, "Who is this?", [1])
    assert internet.waits == [0, 4]
