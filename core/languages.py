"""The languages a script can be written in. The list is data/languages.toml."""

from . import data

_DATA = data.load("languages")
_CODES: dict[str, str] = {**_DATA["offered"], **_DATA["known"]}
_RTL_LANGUAGES = frozenset(_DATA["right_to_left"]["languages"])
_RTL_SCRIPTS = frozenset(_DATA["right_to_left"]["scripts"])

# Chosen instead of a language when the comic should stay as it is.
ORIGINAL = "Original (same as the comic)"

# First, because leaving a comic in its own language is a real choice: a reader
# who reads Japanese should not have to know to go looking for it.
OFFERED = [ORIGINAL, *_DATA["offered"]]


def code(name: str) -> str:
    """The BCP 47 tag for a language name.

    A tag typed by hand is passed through. The original language gives nothing:
    we cannot know it, and claiming English would make a screen reader read a
    Japanese book in an English voice. Any other unknown name becomes English
    rather than an invalid document.
    """
    if name == ORIGINAL:
        return ""
    if name in _CODES:
        return _CODES[name]
    tag = (name or "").strip()
    first, *rest = tag.split("-")
    # A language subtag has two or three letters, which "Klingon" has not.
    if len(first) in (2, 3) and first.isalpha() and all(part.isalnum() for part in rest):
        return tag
    return "en"


def is_rtl(tag: str) -> bool:
    """Whether text with this tag reads from right to left."""
    first, *rest = tag.lower().replace("_", "-").split("-")
    for part in rest:
        if len(part) == 4 and part.isalpha():  # a script, such as Arab or Latn
            return part in _RTL_SCRIPTS
    return first in _RTL_LANGUAGES
