"""Cutting a page into its pictures. Drawn here: a grey picture with a black frame, on paper."""

import itertools

import pytest
from PIL import Image, ImageDraw, ImageOps

from core.cutting import Box, pictures

TWO_ROWS = [(40, 40, 480, 600), (520, 40, 960, 600), (40, 640, 960, 1360)]


def page(
    frames: list[Box], size: tuple[int, int] = (1000, 1400), inside: str = "grey"
) -> Image.Image:
    drawn = Image.new("RGB", size, "white")
    for frame in frames:
        ImageDraw.Draw(drawn).rectangle(frame, fill=inside, outline="black", width=4)
    return drawn


def holds(box: Box, frame: Box) -> bool:
    """But for the line around it: a cut just inside that loses nothing."""
    line = 15
    return (
        box[0] <= frame[0] + line
        and box[1] <= frame[1] + line
        and box[2] >= frame[2] - line
        and box[3] >= frame[3] - line
    )


def check(drawn: Image.Image, frames: list[Box]) -> None:
    """Each picture is whole, in a piece of its own."""
    pieces = pictures(drawn)
    assert len(pieces) == len(frames)
    for piece, frame in zip(pieces, frames, strict=True):
        assert holds(piece, frame), (piece, frame)


def test_every_picture_gets_a_piece_of_its_own() -> None:
    check(page(TWO_ROWS), TWO_ROWS)


def test_pictures_above_each_other_beside_a_tall_one_come_apart() -> None:
    frames = [(40, 40, 480, 1360), (520, 40, 960, 680), (520, 720, 960, 1360)]
    check(page(frames), frames)


def test_a_page_with_black_between_the_pictures_is_cut_too() -> None:
    check(ImageOps.invert(page(TWO_ROWS)), TWO_ROWS)


def test_white_between_the_words_in_a_picture_is_left_alone() -> None:
    """In manga a picture is as white as the paper, and one came apart in thirteen pieces."""
    drawn = page(TWO_ROWS, inside="white")
    for left, top, right, bottom in TWO_ROWS:
        for across in range(left + 5, right - 25, (right - left - 30) // 3):
            for down in range(top + 5, bottom - 15, 40):
                ImageDraw.Draw(drawn).rectangle((across, down, across + 20, down + 15), "black")
    check(drawn, TWO_ROWS)


def test_yellowed_paper_is_still_paper() -> None:
    drawn = page(TWO_ROWS)
    check(
        Image.composite(
            drawn,
            Image.new("RGB", drawn.size, (235, 220, 180)),
            ImageOps.invert(drawn.convert("L")).point([255 if n else 0 for n in range(256)]),
        ),
        TWO_ROWS,
    )


def test_one_picture_stays_whole() -> None:
    assert pictures(page([(0, 0, 999, 1399)])) == [(0, 0, 1000, 1400)]
    assert len(pictures(Image.new("RGB", (800, 1100), "white"))) == 1


def test_a_small_thing_between_two_gaps_is_no_picture() -> None:
    """A title or a page number goes with what is beside it."""
    frames = [(40, 20, 960, 70), (40, 110, 960, 1360)]
    assert len(pictures(page(frames))) == 1


@pytest.mark.parametrize("gaps", [True, False])
def test_a_strip_to_scroll_through_comes_in_pieces_that_can_be_read(gaps: bool) -> None:
    frames = [(0, top, 799, top + 1100) for top in range(60, 11000, 1200)]
    strip = page(frames if gaps else [(0, 0, 799, 11999)], (800, 12000))
    pieces = pictures(strip)
    assert all(bottom - top <= 2 * 800 for _left, top, _right, bottom in pieces)
    assert (pieces[0][1], pieces[-1][3]) == (0, 12000)
    for above, below in itertools.pairwise(pieces):
        assert below[1] <= above[3], "something is left out"
        assert gaps or below[1] < above[3], "a balloon on the cut is in neither piece"
