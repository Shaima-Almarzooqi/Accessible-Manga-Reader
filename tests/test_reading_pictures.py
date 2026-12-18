"""Cutting reference pictures of characters out of the reader's pages."""

from pathlib import Path
from typing import Any

import pytest
from PIL import Image

from core import series
from core.reading.pictures import (
    Sighting,
    add_pictures,
    cut_out,
    people_without_one,
    read_sightings,
)

VALE = '{"name": " Vale ", "page": "3", "description": "pale coat", "box": [100, 200, 600, 500]}'


@pytest.mark.parametrize(
    "answer",
    [
        f"[{VALE}]",
        f"Here you go:\n```json\n[{VALE}]\n```\nHope that helps.",
        f"I see [{VALE}].",
        f"Names are as in [the notes].\n```\n[{VALE}]\n```\n[End]",
    ],
)
def test_who_the_model_saw_is_read_whatever_it_says_around_it(answer: str) -> None:
    assert read_sightings(answer) == [Sighting("Vale", "pale coat", 3, (100, 200, 600, 500))]


@pytest.mark.parametrize(
    "answer",
    ["I could not see anyone.", "", "[]", "{}", "[not JSON]", "] [", "[1, null, [2]]"],
)
def test_an_answer_without_anybody_is_no_problem(answer: str) -> None:
    assert read_sightings(answer) == []


@pytest.mark.parametrize(
    "broken",
    [
        {"name": ""},
        {"page": None},
        {"page": "cover"},
        {"box": None},
        {"box": [1, 2, 3]},
        {"box": ["top", 0, 100, 100]},
        {"box": [500, 0, 100, 900]},  # upside down
        {"box": [0, 500, 900, 100]},
        {"box": [float("nan"), 0, 900, 900]},
    ],
)
def test_an_entry_that_cannot_be_used_is_left_out(broken: dict[str, Any]) -> None:
    import json

    good = {"name": "Vale", "page": 1, "box": [0, 0, 900, 900]}
    found = read_sightings(json.dumps([good | broken, good]))
    assert [seen.name for seen in found] == ["Vale"]


@pytest.fixture
def page(tmp_path: Path) -> str:
    """White, with a red square from 200 to 400 in a page of 1000 by 2000."""
    image = Image.new("RGB", (1000, 2000), "white")
    image.paste("red", (200, 400, 400, 800))
    image.save(tmp_path / "page.png")
    return str(tmp_path / "page.png")


def test_the_picture_is_the_part_that_was_pointed_at_with_a_small_margin(
    page: str, tmp_path: Path
) -> None:
    assert cut_out(page, (200, 200, 400, 400), tmp_path / "out.png")
    with Image.open(tmp_path / "out.png") as picture:
        assert picture.size == (224, 448)
        assert picture.getpixel((5, 5)) == (255, 255, 255)
        assert picture.getpixel((112, 224)) == (255, 0, 0)


def test_the_margin_stops_at_the_edge_of_the_page(page: str, tmp_path: Path) -> None:
    assert cut_out(page, (0, 0, 1000, 1000), tmp_path / "out.png")
    with Image.open(tmp_path / "out.png") as picture:
        assert picture.size == (1000, 2000)


def test_a_part_too_small_to_show_anything_is_not_kept(page: str, tmp_path: Path) -> None:
    assert not cut_out(page, (0, 0, 10, 500), tmp_path / "out.png")
    assert not (tmp_path / "out.png").exists()


def test_a_page_that_is_gone_gives_no_picture(tmp_path: Path) -> None:
    assert not cut_out(str(tmp_path / "gone.jpg"), (0, 0, 500, 500), tmp_path / "out.png")


def seen(name: str, on: int = 1) -> Sighting:
    return Sighting(name, "pale coat", on, (0, 0, 900, 900))


def test_somebody_gets_a_first_picture_and_keeps_it(page: str, app_data: Path) -> None:
    record = series.blank_series("Riverside Diary")
    first = add_pictures(record, "Volume 1", [seen("Vale"), seen("Vale")], {1: page})
    later = add_pictures(record, "Volume 2", [seen("Vale")], {1: page})
    assert (first, later) == (["Vale"], [])
    (picture,) = series.find_character(record, "Vale")["pictures"]
    assert (picture["description"], picture["source"]) == ("pale coat", "Volume 1, page 1")
    assert (Path(series.pictures_dir("Riverside Diary")) / picture["file"]).exists()


def test_only_pages_that_were_sent_are_cut_and_no_more_than_six(page: str, app_data: Path) -> None:
    record = series.blank_series("Riverside Diary")
    crowd = [seen("Elsewhere", on=9), *(seen(f"Person {letter}") for letter in "ABCDEFGH")]
    assert add_pictures(record, "", crowd, {1: page}) == [f"Person {x}" for x in "ABCDEF"]


def test_who_has_no_picture_yet() -> None:
    record = series.blank_series("Riverside Diary")
    series.set_character(record, "Vale", "")
    series.set_character(record, "Alcott", "")
    record["characters"][0]["pictures"] = [{"file": "a.png"}]
    assert people_without_one(record, ["Vale", "Alcott", "Nobody Yet"]) == ["Alcott", "Nobody Yet"]
