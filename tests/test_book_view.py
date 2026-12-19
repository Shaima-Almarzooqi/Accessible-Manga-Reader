from pathlib import Path
from typing import Any

import pytest

from core.book_view import PageAtATime, PanelAtATime, Place, View, WholeBook
from core.library import Book


@pytest.fixture
def book() -> Any:
    book: Any = Book(Path("nowhere"))
    book.title, book.page_count = "Harbour Lights", 3
    book.scripts = {
        1: "Panel 1 (top): A door.\n\nPanel 2 (left): It opens.",
        3: "Before it starts.\nPanel 1: Rain.",
    }
    return book


def test_the_whole_book_is_one_text_that_knows_its_pages(book: Any) -> None:
    view = WholeBook(book, labels=True)
    text = view.text(Place(1))
    assert text == (
        "Harbour Lights\n"
        "\n"
        "Page 1 of 3\nPanel 1 (top): A door.\n\nPanel 2 (left): It opens.\n"
        "\n"
        "Page 2 of 3\n(This page has not been processed yet.)\n"
        "\n"
        "Page 3 of 3\nBefore it starts.\nPanel 1: Rain.\n"
    )
    assert [text[start:].split("\n")[0] for start in view.starts.values()] == [
        "Page 1 of 3",
        "Page 2 of 3",
        "Page 3 of 3",
    ]
    third = view.starts[3]
    assert [view.page_at(offset) for offset in (0, third - 1, third, len(text))] == [1, 2, 3, 3]


@pytest.mark.parametrize("labels", [True, False])
def test_pages_are_found_by_where_they_are_and_not_by_what_they_say(
    book: Any, labels: bool
) -> None:
    book.scripts[1] = "A sign: \nPage 3 of 3\nPanel 1: Nobody reads it."
    view = WholeBook(book, labels)
    assert view.text(Place(1))[view.starts[3] :].startswith("Page 3 of 3\nBefore it starts.")


def test_a_book_without_a_title_starts_with_its_first_page(book: Any) -> None:
    book.title = ""
    assert WholeBook(book, labels=True).starts[1] == 0


def walk(view: View, forward: bool) -> list[str]:
    place: Place | None = Place(1) if forward else Place(3)
    seen = []
    while place:
        seen.append(view.header(place))
        place = view.after(place) if forward else view.before(place)
    return seen


def test_going_through_by_page(book: Any) -> None:
    view = PageAtATime(book, labels=False)
    pages = ["Page 1 of 3", "Page 2 of 3", "Page 3 of 3"]
    assert (walk(view, forward=True), walk(view, forward=False)) == (pages, pages[::-1])
    assert view.text(Place(1)) == "Page 1 of 3\n\nA door.\nIt opens."


def test_going_through_by_panel(book: Any) -> None:
    view = PanelAtATime(book, labels=True)
    panels = [
        "Page 1 of 3, panel 1 of 2, top",
        "Page 1 of 3, panel 2 of 2, left",
        "Page 2 of 3, panel 1 of 1",
        "Page 3 of 3, panel 1 of 1",
    ]
    assert (walk(view, forward=True), walk(view, forward=False)) == (panels, panels[::-1])
    assert view.text(Place(3)).endswith("\n\nBefore it starts.\nPanel 1: Rain.")


def test_a_view_does_not_change_while_pages_are_read_again(book: Any) -> None:
    view = PageAtATime(book, labels=True)
    book.scripts.clear()
    assert "A door." in view.text(Place(1))


def test_finding_counts_as_a_window_does(book: Any) -> None:
    book.title, book.scripts = "", {1: "\U0001f3b5 A door. A DOOR.", 3: "Door?"}
    view = WholeBook(book, labels=True)
    first = view.starts[1] + len("Page 1 of 3\n") + 2 + len(" A ")
    assert view.find("door", after=0) == (first, first + 4)
    assert view.find("door", after=first) == (first + 8, first + 12)
    last = view.starts[3] + len("Page 3 of 3\n")
    assert view.find("door?", after=0) == (last, last + 5)
    assert view.find("door", after=last) == (first, first + 4)
    assert view.find("window", after=0) is None


def test_a_page_is_only_the_same_when_it_reads_the_same(book: Any) -> None:
    before = WholeBook(book, labels=True)
    book.scripts[3] = "Panel 1: Snow."
    after = WholeBook(book, labels=True)
    assert (after.same_page(before, 1), after.same_page(before, 3)) == (True, False)
    assert not WholeBook(book, labels=False).same_page(before, 1)


def test_old_text_says_that_it_is_old(book: Any) -> None:
    book.clear_pages([1])
    view = PanelAtATime(book, labels=True)
    assert view.text(Place(1)).split("\n")[2:] == [
        "(This page is still to be processed again. This is its old text.)",
        "Panel 1 (top): A door.",
    ]
    assert view.after(Place(1)) == Place(1, 1)


def test_a_story_is_not_interrupted_by_its_pages(book: Any) -> None:
    book.script_style = "story"
    book.scripts = {1: "He ran.", 3: "Rain fell."}
    view = WholeBook(book, labels=False)
    assert view.text(Place(1)) == (
        "Harbour Lights\n\nHe ran.\n\n"
        "Page 2 of 3\n(This page has not been processed yet.)\n\nRain fell.\n"
    )
    assert view.text(Place(1))[view.starts[3] :] == "Rain fell.\n"
    assert PageAtATime(book, labels=False).text(Place(3)) == "Page 3 of 3\n\nRain fell."


def test_a_story_without_panels_says_only_the_page(book: Any) -> None:
    book.script_style = "story"
    book.scripts[1] = "He ran."
    assert walk(PanelAtATime(book, labels=False), forward=True)[0] == "Page 1 of 3"


@pytest.mark.parametrize("kind", [PageAtATime, PanelAtATime, WholeBook])
def test_going_through_passes_over_pages_that_are_left_out(book: Any, kind: type[View]) -> None:
    book.page_count, book.left_out = 5, [1, 4]
    view = kind(book, labels=True)
    assert view.nearest(Place(1)).page == 2
    assert view.nearest(Place(4)).page == 3
    place, seen = view.nearest(Place(1)), []
    while place := view.after(place):  # type: ignore[assignment]
        seen.append(place.page)
    assert sorted(set(seen)) == [3, 5]
    assert view.before(Place(2)) is None
    assert view.before(Place(5)).page == 3  # type: ignore[union-attr]


def test_the_title_belongs_to_the_first_page_that_is_wanted(book: Any) -> None:
    book.left_out = [1]
    view = WholeBook(book, labels=True)
    assert (view.page_at(0), list(view.starts)) == (2, [2, 3])
    assert "A door." not in view.text(Place(2))
