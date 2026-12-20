"""Which book a command is about."""

import pytest

from tests.conftest import MakeBook, Questions, choose

from .conftest import OpenApp

ONE_BOOK = ["Read", "Process or resume", "Rename...", "Reprocess pages...", "Move up"]


@pytest.mark.parametrize("label", [*ONE_BOOK, "Reading options for this book...", "Text file..."])
def test_a_command_for_a_book_asks_to_select_one(
    open_app: OpenApp, make_book: MakeBook, questions: Questions, label: str
) -> None:
    make_book("A")
    make_book("B")
    choose(open_app(), label)
    choose(open_app("A", "B"), label)
    assert questions.asked == [
        "Select a book in the library first.",
        "Several items are selected. Select a single one for this action.",
    ]
