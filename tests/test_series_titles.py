import time
from pathlib import Path

import pytest

from core import library
from core.series.titles import (
    index_of_series,
    same_series,
    says_nothing_about_the_series,
    series_name_from_title,
    slug,
    suggested_series_name,
)


@pytest.mark.parametrize(
    "title",
    [
        "Riverside Diary",
        "Riverside Diary v14 (2012)",
        "Riverside Diary #15",
        "Riverside Diary - Chapter 3 [Digital]",
        "Riverside Diary Vol. 2 (Batch 1)",
    ],
)
def test_what_belongs_to_one_book_is_not_in_the_name_of_the_series(title: str) -> None:
    assert series_name_from_title(title) == "Riverside Diary"


def test_a_title_that_is_only_a_marker_stays_as_it_is() -> None:
    assert series_name_from_title(" Vol 1 ") == "Vol 1"


@pytest.mark.parametrize("title", ["Ch001", "Vol01", "Chapter 12", "[Scan] v3", "01", "#4", ""])
def test_a_title_that_only_numbers_the_book_says_nothing(title: str) -> None:
    assert says_nothing_about_the_series(title)


@pytest.mark.parametrize(
    "title", ["Volcano", "Part of Your World", "Booked", "20 Days", "X", "Conan", "Clover", "Cora"]
)
def test_a_title_that_begins_like_a_number_is_still_a_title(title: str) -> None:
    assert not says_nothing_about_the_series(title)


def test_a_bare_c_is_a_chapter_marker_and_an_underscore_separates_it() -> None:
    assert says_nothing_about_the_series("c1121")
    assert series_name_from_title("harbour-lights_c1121") == "harbour-lights"


def test_a_long_number_in_a_name_does_not_hang_the_app() -> None:
    """It took 3 seconds for 24 digits, and twice as long for every one more."""
    started = time.perf_counter()
    assert not says_nothing_about_the_series("2" * 60 + "x")
    assert time.perf_counter() - started < 1


@pytest.mark.parametrize(
    ("title", "source", "suggested"),
    [
        ("Riverside Diary v14", r"C:\Comics\Other\x.cbz", "Riverside Diary"),
        ("Ch001", r"C:\Comics\Riverside Diary v2\Ch001.cbz", "Riverside Diary"),
        ("Ch001", "/comics/Harbour Lights/Ch001.cbz", "Harbour Lights"),
        ("Batch 1", r"C:\Harbour Lights\1.jpg | C:\Elsewhere\2.jpg", "Harbour Lights"),
        ("c1121", r"C:\Comics\Harbour Lights\c1121\001.jpg", "Harbour Lights"),
        (
            "c1121",
            r"C:\Comics\Harbour Lights\c1121\001.jpg|C:\Elsewhere\002.jpg",
            "Harbour Lights",
        ),
        ("Ch001", r"C:\Comics\Harbour Lights\Ch001\001.jpg", "Harbour Lights"),
        ("Ch001", r"C:\Comics\Harbour Lights v2\Ch001\001.jpg", "Harbour Lights"),
        ("Ch001", "/home/sam/Comics/Harbour Lights/Ch001/001.png", "Harbour Lights"),
        ("Ch001", r"C:\Users\sam\Downloads\Manga\Ch001\001.jpg", ""),
        (
            "Ch001",
            r"C:\Users\sam\Downloads\Manga\Harbour Lights\Ch001\001.jpg",
            "Harbour Lights",
        ),
        ("Ch001", r"C:\Users\sam\Downloads\Ch001\001.jpg", ""),
        ("Ch001", r"C:\Ch001\001.jpg", ""),
        ("Vol01", r"C:\Comics\Ch001\Vol01.cbz", ""),
        ("Vol01", r"C:\Vol01.cbz", ""),
        ("Ch002", "", ""),
    ],
)
def test_what_is_offered_as_the_series_of_a_book(title: str, source: str, suggested: str) -> None:
    book = library.Book(Path("nowhere"))
    book.title, book.source = title, source
    assert suggested_series_name(book) == suggested


def test_the_series_a_reader_chose_is_offered_before_any_guess() -> None:
    book = library.Book(Path("nowhere"))
    book.title, book.series = "Riverside Diary v14", " My Own Name "
    assert suggested_series_name(book) == "My Own Name"


def test_spellings_of_one_series_share_a_folder() -> None:
    assert slug("Hârbour  Lights!") == slug("harbour lights") == "harbour-lights"
    assert same_series("Riverside Diary", "riverside diary!")
    assert not same_series("", "")


def test_names_in_another_script_each_have_a_folder_of_their_own() -> None:
    folders = {slug(name) for name in ("アイウエ", "カキクケ", "كونان", "X", "Y", "")}
    assert len(folders) == 6


def test_a_series_is_found_in_a_list_however_it_is_spelled() -> None:
    names = ["Harbour Lights", "Riverside Diary"]
    assert index_of_series(names, "riverside-diary") == 1
    assert index_of_series(names, "Unknown") is None
    assert index_of_series(names, "") is None
