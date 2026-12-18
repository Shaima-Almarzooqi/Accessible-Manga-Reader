"""What goes to a model: text and pictures in order, in no service's own format."""

import base64
from collections.abc import Iterable, Sequence
from pathlib import Path

from core import data

_WORDS: dict[str, str] = data.load("prompts/message")["images"]

# {"type": "text", "text": ...} or {"type": "image", "path": ...}
Block = dict[str, str]


def _text(text: str) -> Block:
    return {"type": "text", "text": text}


def _image(path: str) -> Block:
    return {"type": "image", "path": path}


# How a file of each kind begins. Not the name: a reader can add any picture to the bank.
_KINDS = {b"\x89PNG": "image/png", b"GIF8": "image/gif", b"RIFF": "image/webp"}


def read_image(path: str) -> tuple[str, str]:
    """What kind of picture it is, which Claude checks, and the picture as text."""
    content = Path(path).read_bytes()
    kind = _KINDS.get(content[:4], "image/jpeg")
    return kind, base64.standard_b64encode(content).decode("ascii")


def build_content(
    page_numbers: Iterable[int],
    image_paths: Iterable[str],
    user_text: str,
    references: Sequence[tuple[str, str, str]] = (),
) -> list[Block]:
    """The pages, each after its number, and then what to do with them.

    references are (path, name, description) of characters, ahead of the pages.
    Upstream measured on one volume that a model with pictures names the right
    speaker 70% of the time, against 15% to 62% without.
    """
    content: list[Block] = []
    if references:
        content.append(_text(_WORDS["references"].format(count=len(references))))
        for path, name, description in references:
            person = _WORDS["person_described" if description else "person"]
            content.append(_text(person.format(name=name, description=description)))
            content.append(_image(path))
        content.append(_text(_WORDS["end_of_references"]))
    for number, path in zip(page_numbers, image_paths, strict=True):
        content += [_text(_WORDS["page"].format(number=number)), _image(path)]
    return [*content, _text(user_text)]
