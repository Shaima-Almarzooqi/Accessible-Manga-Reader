"""The words a script uses for thinking, narration, sound effects and other text."""

import pytest

from core.prompts.labels import SLOTS, apply_labels, clean_character_notes, labels_from_notes

WORDS = dict(zip(SLOTS, ("Thought", "Narration", "Sound Effect", "Text"), strict=True))

ECHOES = [
    "LABELS: <THINKING>, <NARRATION>, <SFX>, <TEXT>",
    "LABELS: THINKING, NARRATION, SFX, TEXT",
    "LABELS: <THINKING>, narration, sound effect, text",
    "LABELS : thinking, narration, sfx, text",
]

# "Text" is the German word, and in English the words are two of the names themselves.
REAL_WORDS = [
    "LABELS: thinking, narration, sound effect, text",
    "LABELS: Gedanken, Erzaehlung, Geraeusch, Text",
    "LABELS: تفكير, سرد, مؤثر صوتي, نص",
    "LABELS: أفكار، السرد، مؤثر صوتي، نص",  # as Claude Haiku 5.5 writes it
    "LABELS: 思考, ナレーション, 効果音, テキスト",
]


@pytest.mark.parametrize("line", ECHOES)
def test_names_in_place_of_words_are_dropped_and_the_people_stay(line: str) -> None:
    notes = f"{line}\nConan: a boy\nRan: long dark hair"
    assert clean_character_notes(notes) == "Conan: a boy\nRan: long dark hair"
    assert labels_from_notes(notes) == {}


@pytest.mark.parametrize("line", REAL_WORDS)
def test_real_words_are_kept_so_they_stay_the_same_through_a_book(line: str) -> None:
    notes = f"{line}\nConan: a boy"
    assert clean_character_notes(notes) == notes
    assert list(labels_from_notes(notes)) == list(SLOTS)


def test_the_words_belong_to_the_names_in_order() -> None:
    assert labels_from_notes("LABELS: Thought, Narration, Sound Effect, Text") == WORDS


@pytest.mark.parametrize("notes", ["", "Conan: a boy", "LABELS: a, b"])
def test_without_four_words_there_are_none(notes: str) -> None:
    assert labels_from_notes(notes) == {}
    assert clean_character_notes(notes) == notes


@pytest.mark.parametrize(
    ("line", "becomes"),
    [
        ('<TEXT>: "KenScans" -- top banner', 'Text: "KenScans" -- top banner'),
        ("< sfx >: zaaa", "Sound Effect: zaaa"),
        ("SFX: zaaa -- wind", "Sound Effect: zaaa -- wind"),
        ("Conan (<THINKING>): I knew it", "Conan (Thought): I knew it"),
        ("Conan (THINKING): I knew it", "Conan (Thought): I knew it"),
    ],
)
def test_a_name_left_in_a_script_becomes_the_word(line: str, becomes: str) -> None:
    assert apply_labels(line, WORDS) == becomes


@pytest.mark.parametrize(
    "line",
    [
        'Text: "KenScans" -- top banner',
        "text: written as it was asked",
        'Woman: "I AM THE VICTIM HERE"',
        "Panel 2 (middle): The TEXT: on a sign",
    ],
)
def test_other_lines_stay_as_they_are(line: str) -> None:
    assert apply_labels(line, WORDS) == line


def test_without_words_a_script_stays_as_it_is() -> None:
    assert apply_labels("<TEXT>: untouched", {}) == "<TEXT>: untouched"
