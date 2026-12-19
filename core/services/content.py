"""What goes to a model: text and pictures in order, in no service's own format."""

import base64
import io
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

from PIL import Image

from core import data
from core.cutting import Box, is_a_strip, pictures

_WORDS: dict[str, str] = data.load("prompts/message")["images"]

# {"type": "text", "text": ...} or {"type": "image", "path": ...}. Of an image, "box" is the
# part to send and "longest" how many pixels its longest side may have.
Block = dict[str, Any]

# A page beside its own pictures only shows how they stand to each other.
_OVERVIEW = 900
# So many images any model takes in a request, as far as was tried, and so many of a strip.
_FEW, _FEW_OF_A_STRIP = 10, 8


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


def _page(number: int, path: str, cut: bool) -> list[Block]:
    """The page as it is. With cut it goes small, and then its pictures as they are: see
    quality/README.md for what that brings. A strip always goes in pieces: whole, it would be
    shrunk to a thread."""
    with Image.open(path) as page:
        strip = is_a_strip(page)
        boxes = pictures(page) if cut or strip else []
    if len(boxes) < 2:
        return [_text(_WORDS["page"].format(number=number)), _image(path)]
    if strip and not cut:
        boxes = _joined(boxes)
    pieces: list[Block] = [{**_image(path), "box": box} for box in boxes]
    if strip:
        return [_text(_WORDS["strip"].format(number=number, count=len(pieces))), *pieces]
    return [
        _text(_WORDS["page"].format(number=number)),
        {**_image(path), "longest": _OVERVIEW},
        _text(_WORDS["pictures"].format(number=number)),
        *pieces,
    ]


def _joined(boxes: list[Box]) -> list[Box]:
    """The pieces of a strip with their neighbours, so there are no more than few."""
    size = -(-len(boxes) // _FEW_OF_A_STRIP)
    groups = [boxes[start : start + size] for start in range(0, len(boxes), size)]
    return [(group[0][0], group[0][1], group[0][2], group[-1][3]) for group in groups]


def build_content(
    page_numbers: Iterable[int],
    image_paths: Iterable[str],
    user_text: str,
    references: Sequence[tuple[str, str, str]] = (),
    cut: bool = False,
) -> list[Block]:
    """The pages, each after its number, and then what to do with them.

    cut sends the pictures of every page beside it. Not every service takes so many images:
    without it there are ten at most, and the pages go before the people.

    references are (path, name, description) of characters, ahead of the pages.
    Upstream measured on one volume that a model with pictures names the right
    speaker 70% of the time, against 15% to 62% without.
    """
    pages: list[Block] = []
    for number, path in zip(page_numbers, image_paths, strict=True):
        pages += _page(number, path, cut)
    if not cut:
        taken = sum(block["type"] == "image" for block in pages)
        references = references[: max(0, _FEW - taken)]
    content: list[Block] = []
    if references:
        content.append(_text(_WORDS["references"].format(count=len(references))))
        for path, name, description in references:
            person = _WORDS["person_described" if description else "person"]
            content.append(_text(person.format(name=name, description=description)))
            content.append(_image(path))
        content.append(_text(_WORDS["end_of_references"]))
    return [*content, *pages, _text(user_text)]
