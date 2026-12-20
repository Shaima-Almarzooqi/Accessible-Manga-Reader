import json
from pathlib import Path
from typing import Any

import pytest

from core import library, series

from .conftest import MakeBook, books_on_disk

pytestmark = pytest.mark.usefixtures("app_data")


def test_what_is_saved_comes_back_under_any_spelling_of_the_name() -> None:
    record = series.blank_series("Riverside Diary")
    series.set_character(record, "Zoë Vale", "A long pale coat.", chosen_by_reader=True)
    series.add_picture(record, "Vale", "a.png", "pale coat", "volume 1, page 5")
    series.remember_options(record, "story", False, "Skip the ads.")
    series.save_series(record)
    assert series.load_series("riverside diary!") == record
    assert "Zoë" in file_of("Riverside Diary").read_text(encoding="utf-8")


@pytest.mark.parametrize("name", ["Never Saved", ""])
def test_a_series_without_a_bank_has_an_empty_one(name: str) -> None:
    empty: series.Series = {
        "name": name,
        "characters": [],
        "options": {"script_style": "", "use_character_bank": True, "user_instructions": ""},
    }
    assert series.load_series(name) == empty


def file_of(name: str) -> Path:
    return series.pictures_dir(name).parent / "series.json"


@pytest.mark.parametrize("content", ["{ not json", "[]", "{}", '{"name": ""}'])
def test_a_file_that_cannot_be_used_counts_as_none(content: str) -> None:
    file_of("Diary").write_text(content, encoding="utf-8")
    assert series.load_series("Diary") == series.blank_series("Diary")
    assert series.list_series() == []


def test_a_file_of_an_earlier_version_is_made_whole() -> None:
    old: dict[str, Any] = {
        "name": "Diary",
        "characters": [
            {"name": "Vale"},
            {"name": "Mira", "description": None, "pictures": [{"file": "m.png"}, {}, "x"]},
            {"description": "nobody"},
            "not a character",
        ],
        "options": {"script_style": "story"},
    }
    file_of("Diary").write_text(json.dumps(old), encoding="utf-8")
    record = series.load_series("Diary")
    picture = {"file": "m.png", "description": "", "source": ""}
    assert record["characters"] == [
        {"name": "Vale", "description": "", "pictures": []},
        {"name": "Mira", "description": "", "pictures": [picture]},
    ]
    assert record["options"] == {
        "script_style": "story",
        "use_character_bank": True,
        "user_instructions": "",
    }


def test_a_bank_needs_a_name() -> None:
    with pytest.raises(ValueError, match="needs a name"):
        series.save_series(series.blank_series("  "))


def test_the_list_says_how_much_each_bank_holds_and_goes_by_name() -> None:
    for name in ("Riverside", "harbour"):
        record = series.blank_series(name)
        series.add_picture(record, "Vale", "a.png")
        series.set_character(record, "Mira")
        series.save_series(record)
    assert series.list_series() == [
        {"name": "harbour", "characters": 2, "pictures": 1},
        {"name": "Riverside", "characters": 2, "pictures": 1},
    ]


def test_a_deleted_series_is_gone_with_its_pictures() -> None:
    series.save_series(series.blank_series("Diary"))
    folder = series.pictures_dir("Diary")
    (folder / "a.png").write_bytes(b"x")
    series.delete_series("Diary")
    assert not folder.parent.exists()
    series.delete_series("Diary")  # a second time is no problem


def test_a_picture_goes_when_the_bank_is_saved_without_it(app_data: Path) -> None:
    record = series.blank_series("Diary")
    folder = series.pictures_dir("Diary")
    for person, file in (("Ann", "a.png"), ("Ann", "b.png"), ("Bob", "c.png"), ("Cora", "d.png")):
        (folder / file).write_bytes(b"x")
        series.add_picture(record, person, file)
    (folder / "just copied.png").write_bytes(b"x")  # for a bank that is not saved yet
    series.save_series(record)
    series.remove_picture(record, "Ann", "a.png")
    series.remove_character(record, "Bob")
    assert len(list(folder.iterdir())) == 5
    series.save_series(record)
    assert sorted(file.name for file in folder.iterdir()) == ["b.png", "d.png", "just copied.png"]


def test_a_renamed_series_keeps_its_people_its_pictures_and_its_books(make_book: MakeBook) -> None:
    """The pictures were deleted, and the books went on looking for the old name."""
    record = series.blank_series("Walking Deed")
    series.add_picture(record, "Rick", "rick.png", "a hat")
    (series.pictures_dir("Walking Deed") / "rick.png").write_bytes(b"x")
    series.save_series(record)
    make_book("Volume 1", series="walking deed")
    make_book("Something else", series="Other")

    library.rename_series("Walking Deed", "Walking Dead")

    renamed = series.load_series("Walking Dead")
    assert renamed == {**record, "name": "Walking Dead"}
    assert len(series.pictures_for_prompt(renamed)) == 1
    assert [summary["name"] for summary in series.list_series()] == ["Walking Dead"]
    assert {book.title: book.series for book in books_on_disk()} == {
        "Volume 1": "Walking Dead",
        "Something else": "Other",
    }


def test_only_the_spelling_of_a_name_can_change_too() -> None:
    series.save_series(series.blank_series("walking dead"))
    series.rename_series("walking dead", "Walking Dead")
    assert [summary["name"] for summary in series.list_series()] == ["Walking Dead"]


def test_a_series_is_never_renamed_over_another() -> None:
    for name in ("One", "Two"):
        record = series.blank_series(name)
        series.set_character(record, f"Person of {name}")
        series.save_series(record)
    with pytest.raises(FileExistsError):
        series.rename_series("One", "two")
    assert series.load_series("Two")["characters"][0]["name"] == "Person of Two"
    assert series.load_series("One")["characters"][0]["name"] == "Person of One"
