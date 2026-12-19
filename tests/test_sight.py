"""Whether a model can see."""

import base64
import io
import random
import re

import pytest
from PIL import Image

from core import app_settings
from core.services import sight
from core.services.errors import ApiError

from .internet import Internet, answer, refusal

SETTINGS = {**app_settings.DEFAULTS, "gemini_api_keys": ["key"]}


@pytest.fixture
def number(monkeypatch: pytest.MonkeyPatch) -> str:
    monkeypatch.setattr(random, "randint", lambda _low, _high: 7042)
    return "7042"


@pytest.mark.parametrize(
    ("said", "sees"),
    [
        ("7042", True),
        ("The number is 7 0 4 2.", True),
        ("no picture.", False),
        ("1234", False),
    ],
)
def test_a_model_sees_when_it_reads_the_number(
    internet: Internet, number: str, said: str, sees: bool
) -> None:
    internet.answers = [answer("gemini", said)]
    assert sight.can_see(SETTINGS) is sees
    ((_url, _headers, body),) = internet.asked
    question, picture = body["contents"][0]["parts"]
    assert number not in question["text"]  # or else a blind one could say it too
    (data,) = re.findall(r"'data': '([^']+)'", str(picture))
    with Image.open(io.BytesIO(base64.b64decode(data))) as image:
        assert image.size == (640, 360)
        assert image.convert("L").getextrema() == (0, 255)


def test_a_service_that_refuses_the_picture_is_heard(internet: Internet) -> None:
    internet.answers = [refusal(400, "This model does not support images.")]
    with pytest.raises(ApiError, match="does not support images"):
        sight.can_see(SETTINGS)


def test_every_number_is_another_one(internet: Internet, monkeypatch: pytest.MonkeyPatch) -> None:
    """A model, or a service that keeps answers, could give the one of last time."""
    drawn = []
    real = sight.draw

    def draw(number: str) -> Image.Image:
        drawn.append(number)
        return real(number)

    monkeypatch.setattr(sight, "draw", draw)
    internet.answers = [answer("gemini", "no")]
    for _ in range(5):
        sight.can_see(SETTINGS)
    assert len(set(drawn)) > 1
