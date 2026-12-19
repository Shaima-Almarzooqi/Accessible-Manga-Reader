"""What goes to a model: text and pictures in order, in no service's own format."""

import base64
import io
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

from PIL import Image

from core import data
from core.cutting import is_a_strip, pictures

_WORDS: dict[str, str] = data.load("prompts/message")["images"]

# {"type": "text", "text": ...} or {"type": "image", "path": ...}. Of an image, "box" is the
# part to send and "longest" how many pixels its longest side may have.
Block = dict[str, Any]

# A page beside its own pictures only shows how they stand to each other.
_OVERVIEW = 900


def _text(text: str) -> Block:
    return {"type": "text", "text": text}


def _image(path: str) -> Block:
    return {"type": "image", "path": path}


# How a file of each kind begins. Not the name: a reader can add any picture to the bank.
_KINDS = {b"\x89PNG": "image/png", b"GIF8": "image/gif", b"RIFF": "image/webp"}


def read_image(block: Block) -> tuple[str, str]:
    """What kind of picture it is, which Claude checks, and the picture as text."""
    content = Path(block["path"]).read_bytes()
    if "box" in block or "longest" in block:
        content = _part(content, block)
    kind = _KINDS.get(content[:4], "image/jpeg")
    return kind, base64.standard_b64encode(content).decode("ascii")


def _part(content: bytes, block: Block) -> bytes:
    with Image.open(io.BytesIO(content)) as image:
        part = image.crop(block["box"]) if "box" in block else image.copy()
    if "longest" in block:
        part.thumbnail((block["longest"], block["longest"]), Image.Resampling.LANCZOS)
    packed = io.BytesIO()
    part.save(packed, "JPEG", quality=92, subsampling=0)
    return packed.getvalue()


def _cut(number: int, path: str) -> list[Block]:
    """A page, small, and then its pictures as they are. See quality/README.md for what that
    brings over the page alone."""
    with Image.open(path) as page:
        strip = is_a_strip(page)
        boxes = pictures(page)
    if len(boxes) == 1:
        return [_text(_WORDS["page"].format(number=number)), _image(path)]
    pieces: list[Block] = [{**_image(path), "box": box} for box in boxes]
    if strip:
        return [_text(_WORDS["strip"].format(number=number, count=len(pieces))), *pieces]
    return [
        _text(_WORDS["page"].format(number=number)),
        {**_image(path), "longest": _OVERVIEW},
        _text(_WORDS["pictures"].format(number=number)),
        *pieces,
    ]


def build_content(
    page_numbers: Iterable[int],
    image_paths: Iterable[str],
    user_text: str,
    references: Sequence[tuple[str, str, str]] = (),
    cut: bool = False,
) -> list[Block]:
    """The pages, each after its number, and then what to do with them.

    cut sends the pictures of every page beside it. Not every service takes so many images.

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
        if cut:
            content += _cut(number, path)
        else:
            content += [_text(_WORDS["page"].format(number=number)), _image(path)]
    return [*content, _text(user_text)]
