"""Copying pages into the folder of a book: all of them, or none."""

import shutil
from collections.abc import Callable
from pathlib import Path

from PIL import Image, ImageOps

from core.texts import tr

from .images import pages_of

# The longest side of a page in pixels, which is the most that the sharpest models look at.
# At 1568, Opus 5.5 saw a scroll as a horn in 8 of 8, and at the size it was drawn never
# (19 December 2026, quality/README.md). A service that looks at less shrinks it itself.
LONGEST = 2576
# A strip to scroll through is kept this wide instead, however long it is.
STRIP_WIDTH = 1200
_A_STRIP = 3  # times as high as it is wide
_QUALITY = 92

# Called with how many pages are done, and how many there are.
OnProgress = Callable[[int, int], None]


class NoPagesError(ValueError):
    def __init__(self) -> None:
        super().__init__(tr("import-no-pages"))


def copy_pages(
    files: str | list[str],
    target: Path,
    on_progress: OnProgress | None = None,
    first: int = 1,
) -> int:
    """Put the images in a folder as 0001.jpg and on. Returns how many.

    They are made beside it and moved when all are there. With the first half of a book it
    would look complete, and importing it again would say that it is there already.
    """
    beside = target.with_name(target.name + ".new")
    shutil.rmtree(beside, ignore_errors=True)
    beside.mkdir(parents=True)
    count = 0
    try:
        for count, (total, image) in enumerate(pages_of(files, LONGEST), start=1):
            page = _smaller(_on_white(_upright(image)))
            file = beside / f"{first + count - 1:04d}.jpg"
            # Without subsampling, which keeps half the colours and smears thin lines.
            page.save(file, "JPEG", quality=_QUALITY, subsampling=0)
            if on_progress:
                on_progress(count, total)
        if not count:
            raise NoPagesError
        target.mkdir(exist_ok=True)
        for file in beside.iterdir():
            file.replace(target / file.name)
    finally:
        shutil.rmtree(beside, ignore_errors=True)
    return count


def _upright(image: Image.Image) -> Image.Image:
    """As it was meant to be looked at: a camera only writes down how to turn it. And in the
    256 shades of a JPEG, where a scan with 65,536 would turn white."""
    if image.mode.startswith("I;16"):
        image = image.point(lambda shade: shade / 256).convert("L")
    return ImageOps.exif_transpose(image)


def _on_white(image: Image.Image) -> Image.Image:
    """A JPEG cannot be transparent. Without paper under it a page turns black, and so do the
    black letters on it."""
    if not image.has_transparency_data:
        return image if image.mode in ("RGB", "L") else image.convert("RGB")
    drawn = image.convert("RGBA")
    paper = Image.new("RGB", image.size, "white")
    paper.paste(drawn, mask=drawn)
    return paper


def _smaller(image: Image.Image) -> Image.Image:
    """No larger than a model looks at. More only costs more."""
    if image.height >= _A_STRIP * image.width:
        scale = STRIP_WIDTH / image.width
    else:
        scale = LONGEST / max(image.size)
    if scale >= 1:
        return image
    width, height = (max(1, round(side * scale)) for side in image.size)
    return image.resize((width, height), Image.Resampling.LANCZOS)
