import pytest

from core import languages


def test_leaving_the_comic_in_its_own_language_is_offered_first() -> None:
    assert languages.OFFERED[0] == languages.ORIGINAL


@pytest.mark.parametrize(
    ("name", "tag"),
    [
        ("Arabic", "ar"),
        ("Chinese (Simplified)", "zh-Hans"),
        ("Hebrew", "he"),  # known, though not offered
        ("pt-BR", "pt-BR"),  # a tag typed by hand
        ("Klingon", "en"),  # an invalid tag would make an invalid document
        ("", "en"),
        # We cannot know it, and a guess would pick the wrong voice.
        (languages.ORIGINAL, ""),
    ],
)
def test_a_language_gets_the_tag_a_screen_reader_picks_its_voice_by(name: str, tag: str) -> None:
    assert languages.code(name) == tag


@pytest.mark.parametrize(
    ("tag", "rtl"),
    [("ar", True), ("fa", True), ("en-Arab", True), ("ar-Latn", False), ("en", False), ("", False)],
)
def test_the_script_decides_the_direction_before_the_language(tag: str, rtl: bool) -> None:
    assert languages.is_rtl(tag) is rtl


def test_every_offered_language_has_its_own_tag() -> None:
    tags = [languages.code(name) for name in languages.OFFERED[1:]]
    assert len(set(tags)) == len(tags)
