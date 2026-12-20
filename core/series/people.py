"""The people in a bank: finding one by any of their names, and their pictures."""

import re
import unicodedata
from collections.abc import Iterable

from core.texts import tr

from .store import Character, Picture, Series, pictures_dir

# Kept per person. The bank may grow with the cast, so there is no limit on people.
MAX_PICTURES_PER_CHARACTER = 6

# Sent with a request, one for each person. Every picture makes it slower and dearer,
# and a busy service refuses a request with too many.
PICTURES_SENT = 12


def _words(name: str) -> frozenset[str]:
    """The words of a name in any script, without capitals and accents.

    An apostrophe is part of a word: the Governor's daughter is not the Governor.
    """
    letters = unicodedata.normalize("NFKD", name.casefold().replace("’", "'"))
    plain = re.sub("[\u0300-\u036f]", "", letters)
    spaced = (letter if _in_a_word(letter) else " " for letter in plain)
    return frozenset(word.strip("'") for word in "".join(spaced).split()) - {""}


def _in_a_word(letter: str) -> bool:
    # Letters, marks and numbers. Many scripts write a vowel as a mark.
    return letter == "'" or unicodedata.category(letter)[0] in "LMN"


def is_proper_name(name: str) -> bool:
    """Whether every word has a capital: "Rick Grimes", and not "the old man" or "Guard 2".

    A script without capitals does not tell, so there it is never sure.
    """
    return bool(name.split()) and all(word[0].isupper() for word in name.split())


def _could_be(one: str, other: str) -> bool:
    """Whether two names are of one person.

    Models shorten a name, so part of one is enough: Rick is Rick Grimes. Not for a
    description, where "the man" and "the old man" are two people.
    """
    first, second = _words(one), _words(other)
    if not (first and second and (first <= second or second <= first)):
        return False
    return first == second or (is_proper_name(one) and is_proper_name(other))


def find_character(record: Series, name: str) -> Character | None:
    """Who a name is about. A model calls one person Mira, Mira Alcott and Alcott.

    When it could be two people, such as a brother and sister for a surname, it is
    nobody: a line filed under the wrong one is worse than a name not recognised.
    """
    similar = [other for other in record["characters"] if _could_be(name, other["name"])]
    for character in similar:
        if _words(character["name"]) == _words(name):
            return character
    return similar[0] if len(similar) == 1 else None


def set_character(
    record: Series, name: str, description: str = "", chosen_by_reader: bool = False
) -> Character:
    """Add somebody, or add to what is known about them.

    The fullest name is kept, and an empty description never replaces one. A name
    the reader typed stays: scripts use the names in the bank, so whoever shortens
    Dorian Vale to Vale decides how every later volume will read.
    """
    name, description = name.strip(), description.strip()
    if not name:
        raise ValueError("A character needs a name.")
    character = find_character(record, name)
    if character is None:
        character = {"name": name, "description": description, "pictures": []}
        record["characters"].append(character)
    elif chosen_by_reader or (
        not character.get("chosen_by_reader") and len(_words(name)) > len(_words(character["name"]))
    ):
        character["name"] = name
    if chosen_by_reader:
        character["chosen_by_reader"] = True
    character["description"] = description or character["description"]
    return character


def remove_character(record: Series, name: str) -> None:
    if character := find_character(record, name):
        record["characters"].remove(character)


def add_picture(
    record: Series, name: str, filename: str, description: str = "", source: str = ""
) -> None:
    """Keep a picture of somebody. Beyond the limit the oldest goes, but not the first: that
    is the one that is sent, and the reader may have chosen it."""
    pictures = set_character(record, name)["pictures"]
    pictures[:] = [picture for picture in pictures if picture["file"] != filename]
    pictures.append(
        {"file": filename, "description": description.strip(), "source": source.strip()}
    )
    del pictures[1 : 1 - MAX_PICTURES_PER_CHARACTER]


def remove_picture(record: Series, name: str, filename: str) -> None:
    if character := find_character(record, name):
        pictures = character["pictures"]
        pictures[:] = [picture for picture in pictures if picture["file"] != filename]


def promote_picture(record: Series, name: str, filename: str) -> None:
    """Put a picture in front, which makes it the one that is sent."""
    if character := find_character(record, name):
        character["pictures"].sort(key=lambda picture: picture["file"] != filename)


def describe_picture(picture: Picture) -> str:
    """What the reader hears for a picture. It is the only way to notice a wrong one."""
    about = picture["description"] or tr("bank-no-description")
    source = picture["source"]
    return tr("bank-picture-from", about=about, source=source) if source else about


def pictures_for_prompt(record: Series, names: Iterable[str] = ()) -> list[tuple[str, str, str]]:
    """The pictures to send, as (path, name, description), in the order of names.

    The others follow, because at the start of a volume the book has named nobody
    and only the bank knows the cast.
    """
    folder = pictures_dir(record["name"])
    named = list(names)

    def place(character: Character) -> int:
        places = (n for n, name in enumerate(named) if _could_be(name, character["name"]))
        return next(places, len(named))

    sent = []
    for character in sorted(record["characters"], key=place):
        for picture in character["pictures"]:
            path = folder / picture["file"]
            if path.exists():
                sent.append((str(path), character["name"], picture["description"]))
                break
    return sent[:PICTURES_SENT]
