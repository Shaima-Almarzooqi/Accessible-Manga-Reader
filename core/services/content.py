"""What goes to a model: text and pictures in order, in no service's own format."""

import base64
from collections.abc import Iterable, Sequence
from pathlib import Path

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
    data = Path(path).read_bytes()
    return _KINDS.get(data[:4], "image/jpeg"), base64.standard_b64encode(data).decode("ascii")


def build_content(
    page_numbers: Iterable[int],
    image_paths: Iterable[str],
    user_text: str,
    references: Sequence[tuple[str, str, str]] = (),
) -> list[Block]:
    """The pages, each after its number, and then what to do with them.

    references are (path, name, description) of characters, ahead of the pages.
    Upstream measured on one volume that a model with pictures names the right
    speaker 70% of the time, against 15% to 62% without. They are fenced in with
    text, or the model describes them as if they were pages.
    """
    content: list[Block] = []
    if references:
        content.append(
            _text(
                f"REFERENCE PICTURES. The next {len(references)} images are pictures of individual "
                "characters, not pages. Do not describe them. Use them to recognise who is who on "
                "the pages that follow."
            )
        )
        for path, name, description in references:
            about = f" ({description})" if description else ""
            content += [_text(f"This is {name}{about}:"), _image(path)]
        content.append(
            _text("END OF REFERENCE PICTURES. The images after this are the pages to describe.")
        )
    for number, path in zip(page_numbers, image_paths, strict=True):
        content += [_text(f"Page {number}:"), _image(path)]
    return [*content, _text(user_text)]
