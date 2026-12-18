import json
from pathlib import Path
from typing import Any

import pytest

from core import series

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
