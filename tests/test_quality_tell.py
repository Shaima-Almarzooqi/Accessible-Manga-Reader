"""Counting to whom the app gave each line."""

import pytest

from quality.tell import load_story, speakers

STORY = {
    "said": [
        ["the Mayor", "Let the games begin! The vote"],
        ["Ann", "No!"],
        ["Ann", "Not me, Bob."],
    ],
    "people": {"Mayor": "mayor|announcer", "Ann": "ann"},
}


def test_a_line_is_found_by_its_first_words() -> None:
    script = 'Announcer: "LET THE GAMES BEGIN! The vote is by applause."\nBob: "No!"\nAnn: "Me?"'
    right, mistakes = speakers(script, STORY)
    assert right == 1
    assert mistakes == ["wrong: No! <- Bob, is Ann", "missing: Not me, Bob."]


@pytest.mark.parametrize("name", ["crime", "pepper"])
def test_everybody_who_speaks_is_known(name: str) -> None:
    story = load_story(name)
    for who, _words in story["said"]:
        assert any(person.lower() in who.lower() for person in story["people"]), who
