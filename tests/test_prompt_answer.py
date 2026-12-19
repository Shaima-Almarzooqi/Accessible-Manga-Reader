"""Reading a model's answer, and the panels in a script."""

import time

import pytest

from core import prompts

ANSWER = """=== PAGE 12 ===
Panel 1 (top right): Two students at the school gate.
Aiko: "You're late again!"
Sound effect: zaaa -- wind through the trees

=== PAGE 13 ===
Panel 1 (full page): Silent. Kenta stares at the ground.

=== CHARACTER NOTES ===
LABELS: thinking, narration, sound effect, text
Aiko: short dark hair, class representative."""

SCRIPT = """Panel 1 (top right): A boy runs down the street.
Aiko: "Wait for me!"
Panel 2: Silent. She stops.
The sign says Panel 3 is next."""


def test_an_answer_becomes_a_script_per_page_and_the_notes() -> None:
    scripts, notes = prompts.parse_response(ANSWER)
    assert list(scripts) == [12, 13]
    assert scripts[12].startswith("Panel 1 (top right): Two students")
    assert scripts[12].endswith("wind through the trees")
    assert scripts[13] == "Panel 1 (full page): Silent. Kenta stares at the ground."
    assert notes.startswith("LABELS: thinking")
    assert notes.endswith("class representative.")


def test_notes_may_be_missing() -> None:
    assert prompts.parse_response("=== PAGE 1 ===\nA cover.") == ({1: "A cover."}, "")


def test_an_answer_without_pages_is_an_error() -> None:
    with pytest.raises(prompts.NoScriptError) as caught:
        prompts.parse_response("Sorry,\nI see  no image.")
    assert caught.value.start == "Sorry, I see no image."


def test_of_a_long_answer_only_the_start_is_for_the_reader() -> None:
    start = prompts.NoScriptError("word " * 100).start
    assert len(start) <= 203
    assert start.endswith("word...")


def test_names_in_place_of_words_are_not_kept_in_the_notes() -> None:
    names = "LABELS: <THINKING>, <NARRATION>, <SFX>, <TEXT>\nConan: a boy"
    _, notes = prompts.parse_response(f"=== PAGE 1 ===\nA room.\n=== CHARACTER NOTES ===\n{names}")
    assert notes == "Conan: a boy"


@pytest.mark.parametrize(
    ("reported", "before", "label"),
    [
        ("LABELS: denkt, verteller, geluid, tekst", "LABELS: a, b, c, d", "geluid"),
        ("Conan: a boy", "LABELS: a, b, c, d", "c"),
        ("Conan: a boy", "", "Sound effect"),
    ],
)
def test_a_label_is_the_word_of_this_answer_then_of_the_book_then_english(
    reported: str, before: str, label: str
) -> None:
    answer = f"=== PAGE 7 ===\n<SFX>: click\n=== CHARACTER NOTES ===\n{reported}"
    scripts, _ = prompts.parse_response(answer, previous_notes=before)
    assert scripts[7] == f"{label}: click"


def test_what_is_said_gets_a_line_of_its_own() -> None:
    """A model can put a whole panel in one line. A listener then cannot go from line to line."""
    page = (
        'Panel 1 (top): Ann waits. Text: "BAR" -- on the door. Old Bob: "Come in!" '
        "Ann Vale (thinking): Why? Narration: “It rained.”\nPanel 2 (bottom): Nobody is there."
    )
    scripts, _notes = prompts.parse_response(f"=== PAGE 1 ===\n{page}")
    assert scripts[1].split("\n") == [
        "Panel 1 (top): Ann waits.",
        'Text: "BAR" -- on the door.',
        'Old Bob: "Come in!"',
        "Ann Vale (Thought): Why?",
        "Narration: “It rained.”",
        "Panel 2 (bottom): Nobody is there.",
    ]


@pytest.mark.parametrize(
    ("said", "lines"),
    [
        ('Two men meet. Mr. Smith: "Hello."', ['Mr. Smith: "Hello."']),
        ("It rains. Dr. Strange (thinking): Why?", ["Dr. Strange (Thought): Why?"]),
        (
            'He turns. St. John: "No." J. J. Jameson: "Yes!"',
            ['St. John: "No."', 'J. J. Jameson: "Yes!"'],
        ),
        ('A bar. He sees Ann. Bob: "Hi."', ['Bob: "Hi."']),
        ('He runs! Old Bob Jr.: "Wait!"', ['Old Bob Jr.: "Wait!"']),
        ('Dr. Strange: "Hello."', []),  # there is nothing in front of it
        ('A ship. Monkey D. Luffy: "Go!"', ['Monkey D. Luffy: "Go!"']),
        (
            'A bar. Old Mr. Smith: "No." Detective Sgt. Miller: "Why?"',
            ['Old Mr. Smith: "No."', 'Detective Sgt. Miller: "Why?"'],
        ),
        ('He says to Mrs. Jones: "Wait."', []),
        ('Night. Rain. Ann: "Hi."', ['Ann: "Hi."']),
        ('The door slams. BAM. Ann: "What?"', ['Ann: "What?"']),
        ("A hall. Mme. Blanc: « Oui. »", ["Mme. Blanc: « Oui. »"]),
    ],
)
def test_a_title_stays_with_its_name(said: str, lines: list[str]) -> None:
    scripts, _notes = prompts.parse_response(f"=== PAGE 1 ===\nPanel 1 (top): {said}")
    assert scripts[1].split("\n")[1:] == lines


def test_an_answer_that_went_off_the_rails_takes_no_time() -> None:
    """A model can repeat itself until its tokens are gone. Looked at from every letter to the
    end, this took a minute."""
    started = time.process_time()
    prompts.parse_response("=== PAGE 1 ===\nPanel 1 (top): " + "a" * 60_000 + " " + "b.c" * 20_000)
    assert time.process_time() - started < 10


def test_a_page_with_lines_of_its_own_is_left_alone() -> None:
    page = 'Panel 1 (top): Ann reads. The sign says: "BAR"\nAnn: "A bar. He said: \'Go!\'"'
    scripts, _notes = prompts.parse_response(f"=== PAGE 1 ===\n{page}")
    assert scripts[1] == page


def test_a_script_is_split_into_panels_with_their_dialogue() -> None:
    assert prompts.split_panels(SCRIPT) == [
        'Panel 1 (top right): A boy runs down the street.\nAiko: "Wait for me!"',
        "Panel 2: Silent. She stops.\nThe sign says Panel 3 is next.",
    ]


def test_text_before_the_first_panel_is_not_lost() -> None:
    panels = prompts.split_panels(f"Cover of volume two.\n\n{SCRIPT}")
    assert len(panels) == 2
    assert panels[0].startswith("Cover of volume two.\nPanel 1 (top right):")


def test_a_script_without_panels_is_one_piece() -> None:
    assert prompts.split_panels(" A title page. ") == ["A title page."]
    assert prompts.split_panels("   ") == []


@pytest.mark.parametrize(
    ("panel", "place"),
    [
        ("Panel 1 (top right): A gate.", "top right"),
        ("\nPanel 3 ( bottom half ): A street.", "bottom half"),
        ("Panel 1: A script from before places were given.", ""),
        ("A cover.\nPanel 1 (center): A title.", ""),
    ],
)
def test_the_place_of_a_panel(panel: str, place: str) -> None:
    assert prompts.panel_position(panel) == place


def test_a_story_reads_on_without_panel_numbers() -> None:
    assert prompts.strip_panel_labels(f"Page 2 of 9\n{SCRIPT}") == (
        "Page 2 of 9\n"
        "A boy runs down the street.\n"
        'Aiko: "Wait for me!"\n'
        "Silent. She stops.\n"
        "The sign says Panel 3 is next."
    )


@pytest.mark.parametrize(
    ("answer", "found"),
    [
        ('["a"]', ["a"]),
        ('See [the notes].\n```json\n["a"]\n```\n[End]', ["a"]),
        ("[]", []),
        # A draft, thinking aloud, and then what it meant.
        ('```json\n["draft"]\n```\nWait, let us verify.```json\n["a"]\n```', ["a"]),
        ('["draft"]\nOn second thought: []', []),
        ('["cut off', None),
        ("I see no pictures.", None),
    ],
)
def test_the_last_list_in_an_answer_is_what_is_meant(answer: str, found: list[str] | None) -> None:
    assert prompts.read_list(answer) == found
