"""Cutting a page into its pictures, along the paper between them.

A model that gets the pictures beside the page sees who speaks and what people hold, also
when they are drawn very small. See quality/README.md for what that brings.

Paper between two pictures has the edge of a picture beside it. White between the words in a
picture has not, so it is left alone. Pictures that run into each other stay one piece.
"""

from statistics import median

from PIL import Image, ImageOps, ImageStat

Box = tuple[int, int, int, int]

# Looked at this wide, because paper has grain and frames are never quite straight.
_WIDTH = 700
# Paper is this much darker than the lightest of the page at most, of 255.
_SHADE = 45
# So much of a line has to be paper to cut there, of 255: a balloon or a hair may cross it.
_PAPER = 247
# The edge of a picture: at least half of a line is not paper, so close to the gap.
_EDGE, _NEAR = 128, 4
# A piece is at least this part of the page high and wide. Less is a line of text.
_HIGH, _WIDE = 0.13, 0.15
# A piece at most so many times as high as the page is wide, or it is shrunk when it is sent.
_TALL = 1.6
# Where nothing shows where to cut: so much is in both pieces, for a balloon on the cut.
_TWICE = 0.1
# Rows, the pictures in a row, and pictures above each other beside a tall one.
_DEEPEST = 4


def is_a_strip(page: Image.Image) -> bool:
    """Made to scroll through: what matters is how wide it is."""
    return page.height >= 3 * page.width


def pictures(page: Image.Image) -> list[Box]:
    """Where the pictures of a page are, from the top and from the left."""
    scale = _WIDTH / page.width
    small = page.convert("L").resize(
        (_WIDTH, max(1, round(page.height * scale))), Image.Resampling.BOX
    )
    if _is_dark(small):
        small = ImageOps.invert(small)
    lightest = _nearly_lightest(small)
    paper = small.point([255 if shade > lightest - _SHADE else 0 for shade in range(256)])
    # Of a strip, a picture is a small part.
    height = min(small.height, 2 * small.width)
    least = (round(height * _HIGH), round(small.width * _WIDE))
    return [
        (round(left / scale), round(top / scale), round(right / scale), round(bottom / scale))
        for box in _cut(paper, (0, 0, *small.size), least)
        for left, top, right, bottom in _shorter(box)
    ]


def _is_dark(page: Image.Image) -> bool:
    """Whether the paper is black, which the edges of the page show."""
    width, height = page.size
    edges = ((0, 0, width, 3), (0, height - 3, width, height), (0, 0, 3, height))
    return median(ImageStat.Stat(page.crop(edge)).mean[0] for edge in edges) < 80


def _nearly_lightest(page: Image.Image) -> int:
    """The shade that one in twenty points is lighter than."""
    left = page.width * page.height // 20
    for shade, count in reversed(list(enumerate(page.histogram()))):
        left -= count
        if left <= 0:
            return shade
    return 0


def _shorter(box: Box) -> list[Box]:
    """A long piece in several, each with a bit of the one before."""
    left, top, right, bottom = box
    count = -(-(bottom - top) // round(_WIDTH * _TALL))
    if count == 1:
        return [box]
    step = (bottom - top) / count
    more = step * _TWICE
    return [
        (left, max(top, round(top + n * step - more)), right, round(top + (n + 1) * step))
        for n in range(count)
    ]


def _cut(paper: Image.Image, box: Box, least: tuple[int, int], depth: int = 0) -> list[Box]:
    left, top, right, bottom = box
    if depth < _DEEPEST:
        part = paper.crop(box)
        # A line of points, each as light as the whole row or column it stands for.
        rows = list(part.resize((1, part.height), Image.Resampling.BOX).tobytes())
        if len(pieces := _between_gaps(rows, least[0])) > 1:
            boxes = [(left, top + start, right, top + end) for start, end in pieces]
            return [each for inner in boxes for each in _cut(paper, inner, least, depth + 1)]
        columns = list(part.resize((part.width, 1), Image.Resampling.BOX).tobytes())
        if len(pieces := _between_gaps(columns, least[1])) > 1:
            boxes = [(left + start, top, left + end, bottom) for start, end in pieces]
            return [each for inner in boxes for each in _cut(paper, inner, least, depth + 1)]
    return [box]


def _between_gaps(lines: list[int], least: int) -> list[tuple[int, int]]:
    """The stretches between one gap and the next, none shorter than least."""
    pieces = []
    begin, end = 0, len(lines)
    for middle in _gaps(lines):
        if middle - begin >= least and end - middle >= least:
            pieces.append((begin, middle))
            begin = middle
    return [*pieces, (begin, end)]


def _gaps(lines: list[int]) -> list[int]:
    """The middle of each stretch of paper that has the edge of a picture beside it."""
    middles = []
    start = None
    for position, shade in enumerate([*lines, 0]):
        if shade > _PAPER and start is None:
            start = position
        elif shade <= _PAPER and start is not None:
            beside = lines[max(0, start - _NEAR) : start] + lines[position : position + _NEAR]
            if position - start > 1 and min(beside, default=_PAPER) < _EDGE:
                middles.append((start + position) // 2)
            start = None
    return middles
