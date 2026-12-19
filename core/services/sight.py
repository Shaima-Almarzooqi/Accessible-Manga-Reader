"""Whether a model can see. A service can list models that cannot without saying so, and one that
gets a page it cannot see may make up a story."""

import random
import re
import tempfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from core import data

from . import connect
from .client import Patience

_WORDS: dict[str, str] = data.load("prompts/message")["seeing"]

# Somebody is waiting for it.
_PATIENCE = Patience(attempts=2, first_wait=4.0)


def can_see(settings: Mapping[str, Any]) -> bool:
    """Have the model of these settings read a number from a picture. Nobody guesses four digits.

    Raises ApiError when the service gives no answer; some refuse a picture that way.
    """
    number = str(random.randint(1000, 9999))
    with tempfile.TemporaryDirectory() as folder:
        picture = Path(folder) / "number.png"
        draw(number).save(picture)
        content = [
            {"type": "text", "text": _WORDS["question"]},
            {"type": "image", "path": str(picture)},
        ]
        client = connect.create_client({**settings, "max_tokens": 500}, patience=_PATIENCE)
        answer = client.request_scripts(_WORDS["role"], content)
    return number in re.sub(r"\D", "", answer)


def draw(number: str) -> Image.Image:
    """Large and black on white, so that it is about seeing and not about how well."""
    picture = Image.new("RGB", (640, 360), "white")
    font = ImageFont.load_default(size=200)
    ImageDraw.Draw(picture).text((320, 180), number, fill="black", font=font, anchor="mm")
    return picture
