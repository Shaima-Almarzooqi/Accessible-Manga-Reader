"""What is sent of a page: whole, or small with its pictures beside it."""

import base64
import io
from pathlib import Path
from typing import Any

import pytest
from PIL import Image, ImageDraw

from core.services import catalog
from core.services.content import build_content, read_image


def saved(path: Path, rows: int, size: tuple[int, int] = (1000, 1500), shade: str = "grey") -> str:
    """A page of framed pictures above each other."""
    page = Image.new("RGB", size, "white")
    high = size[1] // rows
    for row in range(rows):
        frame = (30, row * high + 30, size[0] - 30, (row + 1) * high - 30)
        ImageDraw.Draw(page).rectangle(frame, fill=shade, outline="black", width=5)
    page.save(path)
    return str(path)


def parts(content: list[Any]) -> list[Any]:
    """The texts, and the size of each image as a model gets it."""
    found = []
    for block in content:
        if block["type"] == "text":
            found.append(block["text"])
        else:
            kind, data = read_image(block)
            image = Image.open(io.BytesIO(base64.b64decode(data)))
            assert kind == f"image/{(image.format or '').lower()}"
            found.append(image.size)
    return found


def test_a_page_goes_small_with_its_pictures_as_large_as_they_are(tmp_path: Path) -> None:
    sent = parts(build_content([4], [saved(tmp_path / "4.png", 3)], "Read.", cut=True))
    assert sent[0] == "Page 4:"
    assert sent[1] == (600, 900)
    assert "Page 4 once more, cut into its pictures" in sent[2]
    assert sent[3:] == [(1000, 500)] * 3 + ["Read."]


def test_a_page_of_one_picture_goes_as_it_is(tmp_path: Path) -> None:
    path = saved(tmp_path / "1.png", 1)
    content = build_content([1], [path], "Read.", cut=True)
    assert parts(content) == ["Page 1:", (1000, 1500), "Read."]
    assert base64.b64decode(read_image(content[1])[1]) == Path(path).read_bytes()


@pytest.mark.parametrize(
    ("cut", "pieces"), [(True, [(800, 1200)] * 10), (False, [(800, 2400)] * 5)]
)
def test_a_strip_goes_in_pieces(tmp_path: Path, cut: bool, pieces: list[Any]) -> None:
    """Whole, it would be a thread. Ten is too many where only few images are taken."""
    strip = saved(tmp_path / "1.png", 10, (800, 12000))
    sent = parts(build_content([1], [strip], "Read.", cut=cut))
    assert sent[0].startswith(f"Page 1, in {len(pieces)} pieces from top to bottom")
    assert sent[1:-1] == pieces


@pytest.mark.parametrize(("cut", "people"), [(True, 12), (False, 8)])
def test_where_few_images_are_taken_the_pages_go_before_the_people(
    tmp_path: Path, cut: bool, people: int
) -> None:
    pages = [saved(tmp_path / f"{number}.png", 1) for number in (1, 2)]
    cast = [(pages[0], f"Person {number}", "") for number in range(12)]
    content = build_content([1, 2], pages, "Read.", cast, cut=cut)
    assert f"next {people} images" in content[0]["text"]
    assert sum(block["type"] == "image" for block in content) == people + 2


def test_a_service_that_takes_few_images_gets_whole_pages(tmp_path: Path) -> None:
    content = build_content([1], [saved(tmp_path / "1.png", 3)], "Read.")
    assert parts(content) == ["Page 1:", (1000, 1500), "Read."]


def test_which_services_get_the_pictures() -> None:
    """Qwen3.5 9B refused every request with more than ten images."""
    assert catalog.takes_pictures("anthropic", "any-claude")
    assert catalog.takes_pictures("custom", "zai-org/GLM-5.3-Flash")
    assert not catalog.takes_pictures("custom", "Qwen/Qwen3.5-9B")
    assert not catalog.takes_pictures("custom", "a-model-of-ones-own")
