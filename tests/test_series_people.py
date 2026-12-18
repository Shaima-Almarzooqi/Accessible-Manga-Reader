from pathlib import Path

import pytest

from core import series
from core.series.people import MAX_PICTURES_PER_CHARACTER, PICTURES_SENT


def bank(*names: str) -> series.Series:
    record = series.blank_series("Riverside Diary")
    for name in names:
        series.set_character(record, name, f"about {name}")
    return record


def names_in(record: series.Series) -> list[str]:
    return [character["name"] for character in record["characters"]]


def found(record: series.Series, name: str) -> str | None:
    character = series.find_character(record, name)
    return character["name"] if character else None


@pytest.mark.parametrize(
    "name", ["Dorian Vale", "dorian vale", "VALE", "Dorian", "Dr. Dorian Vale"]
)
def test_somebody_is_found_by_any_part_of_the_name(name: str) -> None:
    assert found(bank("Mira Alcott", "Dorian Vale"), name) == "Dorian Vale"


@pytest.mark.parametrize("name", ["Marlow", "", "?", "'", "Dorian Gray"])
def test_a_name_that_fits_nobody_is_nobody(name: str) -> None:
    assert found(bank("Dorian Vale"), name) is None


@pytest.mark.parametrize(
    ("one", "other"),
    [
        ("كونان", "كونان"),
        ("コナン", "コナン"),
        ("मीरा", "मीरा"),
        ("Žižek", "zizek"),
        ("Ólafur Einarsson", "Olafur"),
        ("Иван Петров", "Иван"),
        ("D’Artagnan", "D'Artagnan"),
        ("the old man", "The old man"),
    ],
)
def test_one_person_in_any_script(one: str, other: str) -> None:
    """Names without Latin letters were new every time, and so were asked for a picture."""
    record = bank(one)
    assert found(record, other) == one
    assert series.merge_notes(record, f"{other}: a hat") == []


@pytest.mark.parametrize(
    ("one", "other"),
    [
        ("The man", "The old man"),
        ("The Governor", "The Governor's daughter"),
        ("The Governor", "The Governor’s Daughter"),
        ("Guard with a scar", "Guard"),
        ("Guard", "Guard 2"),
        ("Man met hoed", "Man met hoed en baard"),
        ("الرجل ذو القبعة", "الرجل ذو القبعة الحمراء"),  # the man with the hat, the red hat
        ("ガ", "カ"),
        ("मीरा", "मीरु"),
        ("René", "Ren"),
    ],
)
def test_two_people_who_share_a_word(one: str, other: str) -> None:
    record = bank(one, other)
    assert names_in(record) == [one, other]
    assert found(record, other) == other


def test_a_surname_of_two_people_is_left_open() -> None:
    record = bank("Mira Alcott", "Jonas Alcott")
    assert found(record, "Alcott") is None
    series.set_character(record, "Alcott")  # then it is somebody else
    assert found(record, "Alcott") == "Alcott"
    assert found(record, "Jonas Alcott") == "Jonas Alcott"


def test_the_fuller_name_replaces_the_shorter_one() -> None:
    record = bank("Vale", "Dorian Vale", "Dorian")
    assert names_in(record) == ["Dorian Vale"]


def test_a_name_the_reader_typed_stays_while_the_rest_is_kept_up_to_date() -> None:
    record = bank("Dorian Vale")
    series.set_character(record, "Vale", chosen_by_reader=True)
    series.set_character(record, "Dorian Vale", "a new coat")
    assert names_in(record) == ["Vale"]
    assert record["characters"][0]["description"] == "a new coat"


def test_nothing_to_say_does_not_wipe_what_is_known() -> None:
    record = bank("Vale")
    series.set_character(record, "Vale", "  ")
    assert record["characters"][0]["description"] == "about Vale"


def test_a_character_needs_a_name() -> None:
    with pytest.raises(ValueError, match="needs a name"):
        series.set_character(bank(), " ")


def test_somebody_can_be_removed() -> None:
    record = bank("Mira", "Vale")
    series.remove_character(record, "Mira")
    series.remove_character(record, "Nobody")
    assert names_in(record) == ["Vale"]


def files(record: series.Series, name: str) -> list[str]:
    character = series.find_character(record, name)
    assert character
    return [picture["file"] for picture in character["pictures"]]


def test_the_oldest_picture_goes_when_there_are_too_many() -> None:
    record = bank("Vale")
    for number in range(MAX_PICTURES_PER_CHARACTER + 2):
        series.add_picture(record, "Vale", f"{number}.png")
    kept = [0, *range(3, MAX_PICTURES_PER_CHARACTER + 2)]
    assert files(record, "Vale") == [f"{n}.png" for n in kept]


def test_a_file_is_kept_once_with_what_was_said_last() -> None:
    record = bank("Vale")
    series.add_picture(record, "Vale", "a.png", "first")
    series.add_picture(record, "Vale", "a.png", " second ", " page 1 ")
    (picture,) = record["characters"][0]["pictures"]
    assert picture == {"file": "a.png", "description": "second", "source": "page 1"}


def test_pictures_can_be_put_in_front_and_removed() -> None:
    record = bank("Vale")
    for name in ("a.png", "b.png", "c.png"):
        series.add_picture(record, "Vale", name)
    series.promote_picture(record, "Vale", "c.png")
    assert files(record, "Vale") == ["c.png", "a.png", "b.png"]
    series.promote_picture(record, "Vale", "unknown.png")
    series.remove_picture(record, "Vale", "a.png")
    assert files(record, "Vale") == ["c.png", "b.png"]


@pytest.mark.parametrize(
    ("description", "source", "line"),
    [
        ("short hair", "volume 1, page 5", "short hair, from volume 1, page 5"),
        ("short hair", "", "short hair"),
        ("", "volume 1, page 5", "No description, from volume 1, page 5"),
        ("", "", "No description"),
    ],
)
def test_a_picture_reads_out_as_what_it_shows_and_where_it_is_from(
    description: str, source: str, line: str
) -> None:
    picture: series.Picture = {"file": "a.png", "description": description, "source": source}
    assert series.describe_picture(picture) == line


def pictured(*names: str) -> series.Series:
    record = bank(*names)
    for name in names:
        for number in (1, 2):
            (series.pictures_dir("Riverside Diary") / f"{name}{number}.png").write_bytes(b"x")
            series.add_picture(record, name, f"{name}{number}.png", "a hat")
    return record


def test_everybody_is_sent_with_one_picture_those_the_book_named_first(app_data: Path) -> None:
    record = pictured("Ann", "Bob", "Cora")
    sent = series.pictures_for_prompt(record, ["Cora", "Unknown"])
    assert [(Path(path).name, name, about) for path, name, about in sent] == [
        ("Cora1.png", "Cora", "a hat"),
        ("Ann1.png", "Ann", "a hat"),
        ("Bob1.png", "Bob", "a hat"),
    ]


def test_pictures_go_in_the_order_of_the_names(app_data: Path) -> None:
    record = pictured("Ann", "Bob", "Cora")
    sent = series.pictures_for_prompt(record, ["Cora", "Ann", "Cora"])
    assert [name for _path, name, _about in sent] == ["Cora", "Ann", "Bob"]


def test_a_picture_that_is_gone_makes_way_for_the_next(app_data: Path) -> None:
    record = pictured("Ann", "Bob")
    (series.pictures_dir("Riverside Diary") / "Ann1.png").unlink()
    sent = [Path(path).name for path, _name, _about in series.pictures_for_prompt(record)]
    assert sent == ["Ann2.png", "Bob1.png"]


def test_a_big_cast_does_not_make_a_request_without_end(app_data: Path) -> None:
    people = [f"Person{letter}" for letter in "ABCDEFGHIJKLMNOPQRST"]
    sent = [
        name for _path, name, _about in series.pictures_for_prompt(pictured(*people), ["PersonT"])
    ]
    assert sent == ["PersonT", *people[: PICTURES_SENT - 1]]


def test_the_picture_that_is_sent_never_makes_way_for_another() -> None:
    record = bank("Ann")
    for number in range(MAX_PICTURES_PER_CHARACTER):
        series.add_picture(record, "Ann", f"{number}.jpg")
    series.promote_picture(record, "Ann", "3.jpg")
    series.add_picture(record, "Ann", "new.jpg")
    assert files(record, "Ann") == ["3.jpg", "1.jpg", "2.jpg", "4.jpg", "5.jpg", "new.jpg"]
