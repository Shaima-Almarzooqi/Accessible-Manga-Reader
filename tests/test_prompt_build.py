"""Building a request. The exact texts are held by test_golden; here are the rules they keep."""

import itertools
import string
from pathlib import Path

import pytest

from core import data, languages, prompts
from core.prompts import labels
from core.prompts.build import COMIC_TYPES

STYLES = ("panel", "story")
VERBOSITIES = ("concise", "detailed", "extensive")


def system_prompt(
    comic_type: str = "manga",
    verbosity: str = "detailed",
    language: str = "English",
    custom_prompt: str = "",
    style: str = "panel",
) -> str:
    return prompts.build_system_prompt(comic_type, verbosity, language, custom_prompt, style)


EVERY_CHOICE = list(itertools.product(COMIC_TYPES, VERBOSITIES, STYLES))


@pytest.mark.parametrize(("comic_type", "verbosity", "style"), EVERY_CHOICE)
def test_every_choice_gives_a_prompt_of_its_own(
    comic_type: str, verbosity: str, style: str
) -> None:
    prompt = system_prompt(comic_type, verbosity, style=style)
    others = [choice for choice in EVERY_CHOICE if choice != (comic_type, verbosity, style)]
    assert prompt not in [system_prompt(kind, how, style=other) for kind, how, other in others]


@pytest.mark.parametrize("style", STYLES)
def test_the_model_is_told_the_markers_the_answer_is_read_by(style: str) -> None:
    prompt = system_prompt(style=style)
    assert "\n=== PAGE <number> ===\n" in prompt
    assert "\n=== CHARACTER NOTES ===\n" in prompt
    # A marker for every panel made a list of panels of a story.
    assert ("\nPanel <n> (<position>):" in prompt) is (style == "panel")


def test_a_panel_script_names_every_label_the_app_replaces() -> None:
    assert all(f"<{name}>" in system_prompt() for name in labels.SLOTS)


@pytest.mark.parametrize("comic_type", COMIC_TYPES)
def test_labels_are_named_only_where_they_are_explained(comic_type: str) -> None:
    story = system_prompt(comic_type, style="story")
    answer = prompts.build_ask_system_prompt(comic_type, "English")
    assert "<THINKING> form" in system_prompt(comic_type)
    assert not any(f"<{name}>" in story + answer for name in labels.SLOTS)


@pytest.mark.parametrize("style", STYLES)
def test_a_language_the_reader_typed_is_used(style: str) -> None:
    assert "IN Swahili" in system_prompt(language="Swahili", style=style)


@pytest.mark.parametrize("style", STYLES)
def test_the_comics_own_language_is_described_since_it_has_no_name(style: str) -> None:
    prompt = system_prompt(language=languages.ORIGINAL, style=style)
    assert languages.ORIGINAL not in prompt
    assert "the language the comic's dialogue is printed in" in prompt
    assert "the the " not in prompt


@pytest.mark.parametrize("style", STYLES)
def test_the_readers_own_rules_are_passed_on_as_typed(style: str) -> None:
    prompt = system_prompt(custom_prompt="  Name {all} the weather, 100%.\n", style=style)
    assert (
        "\nADDITIONAL INSTRUCTIONS FOR THIS COMIC TYPE\nName {all} the weather, 100%.\n" in prompt
    )
    assert "ADDITIONAL INSTRUCTIONS" not in system_prompt(custom_prompt="   ", style=style)


def test_a_question_is_answered_in_the_readers_language_by_the_rules_of_the_comic() -> None:
    prompt = prompts.build_ask_system_prompt("western", "Dutch")
    assert "Answer in Dutch." in prompt
    assert COMIC_TYPES["western"]["speakers"].split("\n")[1] in prompt


@pytest.mark.parametrize("name", ["panel", "story", "ask", "pictures"])
def test_comments_in_a_prompt_are_not_sent(name: str) -> None:
    assert not any(line.startswith("#") for line in data.text(f"prompts/{name}").splitlines())


def test_only_a_line_that_starts_with_a_hash_is_a_comment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "some.txt").write_text("# why\nTake #1.\n\n - # no\n", encoding="utf-8")
    monkeypatch.setattr(data, "FOLDER", tmp_path)
    assert data.text("some") == "Take #1.\n\n - # no"


@pytest.mark.parametrize("name", ["panel", "story", "ask"])
def test_a_prompt_asks_only_for_what_the_app_fills_in(name: str) -> None:
    asked = {field for _, field, _, _ in string.Formatter().parse(data.text(f"prompts/{name}"))}
    known = {
        "layout",
        "reading_order",
        "speakers",
        "verbosity",
        "language",
        "language_rule",
        "extra",
    }
    assert asked - {None} <= known


def test_the_text_beside_the_pages_names_the_pages_and_the_people() -> None:
    text = prompts.build_user_text([3, 4], "Aiko: short hair", "Vol 1")
    assert "Book: Vol 1" in text
    assert "pages 3, 4" in text
    assert "CHARACTER NOTES so far:\nAiko: short hair" in text


def test_the_start_of_a_book_says_that_nobody_is_known_yet() -> None:
    assert "none yet" in prompts.build_user_text([1, 2], "")


def test_the_readers_instructions_come_before_the_people() -> None:
    text = prompts.build_user_text([1], "", user_instructions=" Skip the {ads}. ")
    assert "READER'S INSTRUCTIONS" in text
    assert text.index("Skip the {ads}.\n") < text.index("CHARACTER NOTES")
    assert "READER'S INSTRUCTIONS" not in prompts.build_user_text([1], "", user_instructions="  ")


@pytest.mark.parametrize(
    ("style", "asked"), [("panel", "It shows who is there"), ("story", "Continue naturally")]
)
def test_the_end_of_the_page_before_goes_along(style: str, asked: str) -> None:
    """A story reads on from it. A script learns who is there, and who can be talking."""
    ending = "A figure closes the door."
    text = prompts.build_user_text([5], "", script_style=style, previous_ending=ending)
    assert asked in text
    assert ending in text
    assert asked not in prompts.build_user_text([5], "", script_style=style)


def test_notes_saved_with_the_names_for_labels_are_cleaned_before_they_are_sent() -> None:
    notes = "LABELS: <THINKING>, <NARRATION>, <SFX>, <TEXT>\nConan: a boy"
    text = prompts.build_user_text([12], notes)
    assert "LABELS" not in text
    assert "Conan: a boy" in text
