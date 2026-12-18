import pytest

from core import series
from core.series.notes import MAX_RESTORED_CHARACTERS


@pytest.mark.parametrize(
    "line",
    [
        "Mira Alcott, short dark hair, the older sister",  # what the prompt asks for
        "- Mira Alcott: short dark hair, the older sister",
        "  * Mira Alcott : short dark hair, the older sister",
        "Mira Alcott: short dark hair, the older sister",
    ],
)
def test_every_way_to_write_somebody_down_is_read(line: str) -> None:
    (person,) = series.notes_from_text(f"LABELS: thinking, narration, sound effect, text\n\n{line}")
    assert person == ("Mira Alcott", "short dark hair, the older sister")


@pytest.mark.parametrize(
    "line",
    [
        "She turns away, and the room goes quiet",
        "After the storm, everybody goes home",
        "The door opens, and Vale walks in",
        "Vale left. Rain, cold and dark, falls",
        "- : nobody",
        "A very long description of things, with a comma",
        "Vale, tall",  # one word says too little to be sure
        "THESE ARE THE NOTES SO FAR: nothing",
        "LABELS: a, b, c, d",
        "Just a line",
    ],
)
def test_a_sentence_is_not_somebody(line: str) -> None:
    assert series.notes_from_text(line) == []


def test_somebody_without_a_description_counts_too() -> None:
    assert series.notes_from_text("- Vale:") == [("Vale", "")]


def test_people_the_model_left_out_are_put_back() -> None:
    before = "- Mira: short hair\n- Vale: pale coat\n- Marlow:"
    fresh = "Vale, a pale coat with a tear\nInes, a red scarf"
    after = series.notes_with_dropped_characters(before, fresh)
    assert after == f"{fresh}\nMira, short hair\nMarlow"


@pytest.mark.parametrize(
    ("before", "fresh", "after"),
    [
        ("", "Mira, short hair", "Mira, short hair"),
        ("Mira, short hair", " ", "Mira, short hair"),
        ("MIRA: short hair", "mira, long hair now", "mira, long hair now"),
    ],
)
def test_notes_stay_as_they_are_when_nobody_is_missing(before: str, fresh: str, after: str) -> None:
    assert series.notes_with_dropped_characters(before, fresh) == after


def test_somebody_whose_name_comes_out_is_not_kept_under_the_old_description() -> None:
    before = "Ann: red hair\nThe man in the hat: tall, brown hat"
    after = series.notes_with_dropped_characters(before, "Rick: tall, brown hat, a driver")
    assert after == "Rick: tall, brown hat, a driver\nAnn, red hair"


def test_somebody_without_a_name_is_kept_while_no_name_came_out() -> None:
    before = "Ann: red hair\nThe man in the hat: tall, brown hat"
    fresh = "Ann: red hair\nThe waiter: a white jacket"
    after = series.notes_with_dropped_characters(before, fresh)
    assert after == f"{fresh}\nThe man in the hat, tall, brown hat"


def test_the_notes_do_not_grow_without_end() -> None:
    before = "\n".join(f"- Person{number}: a hat" for number in range(100))
    after = series.notes_with_dropped_characters(before, "Mira, short dark hair")
    assert len(series.names_in_notes(after)) == 1 + MAX_RESTORED_CHARACTERS


def test_a_bank_takes_over_the_notes_and_says_who_is_new() -> None:
    record = series.blank_series("Diary")
    assert series.merge_notes(record, "- Mira: short hair\n- Vale: pale coat") == ["Mira", "Vale"]
    assert series.merge_notes(record, "- Vale:\n- Ines: red scarf") == ["Ines"]
    assert series.notes_text(record) == "- Mira: short hair\n- Vale: pale coat\n- Ines: red scarf"


def test_a_book_is_read_with_the_whole_cast_and_its_own_news_about_them() -> None:
    record = series.blank_series("Diary")
    series.merge_notes(record, "- Mira: short hair\n- Vale: pale coat")
    sent = series.notes_for_book(record, "Vale, a torn coat\nInes, a red scarf")
    assert sent == "- Mira: short hair\n- Vale: a torn coat\n- Ines: a red scarf"
    assert series.notes_text(record) == "- Mira: short hair\n- Vale: pale coat"
