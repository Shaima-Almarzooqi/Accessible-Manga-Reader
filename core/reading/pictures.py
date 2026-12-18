"""Reference pictures of characters, cut out of the reader's own pages.

A reader who cannot see the book cannot choose them, and pictures from the
internet could be of the wrong person or give the plot away. So the model points
out who it sees, and the app cuts those parts from the page. The model's words
about a person are kept with the picture, so a reader can check it by ear.
"""

import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from core import diagnostics, series
from core.texts import tr

# For one request. The next batch brings another chance for the rest.
_MOST_AT_ONCE = 6
# In pixels; a smaller picture shows nothing useful.
_SMALLEST_SIDE = 40
# Room around a box, as a part of its size.
_MARGIN = 0.06


@dataclass(frozen=True)
class Sighting:
    """Where the model saw somebody: top, left, bottom, right in thousandths of the page."""

    name: str
    description: str
    page: int
    box: tuple[float, float, float, float]


def read_sightings(answer: str) -> list[Sighting]:
    """The people in a model's answer. JSON often comes wrapped in talk, which is ignored."""
    if fenced := re.search(r"```(?:json)?\s*(.+?)```", answer, re.DOTALL):
        answer = fenced[1]
    start, end = answer.find("["), answer.rfind("]")
    try:
        entries = json.loads(answer[start : end + 1])
    except ValueError:
        return []
    return [sighting for entry in entries if (sighting := _sighting(entry))]


def _sighting(entry: Any) -> Sighting | None:
    """One entry, or None for one that cannot be used. Whatever a model writes can be in it."""
    try:
        top, left, bottom, right = (float(side) for side in entry["box"])
        name = str(entry["name"]).strip()
        page = int(entry["page"])
    except (KeyError, TypeError, ValueError):
        return None
    if not (name and top < bottom and left < right):  # also no when one of them is NaN
        return None
    description = str(entry.get("description", "")).strip()
    return Sighting(name, description, page, (top, left, bottom, right))


def cut_out(page: str, box: tuple[float, float, float, float], target: Path) -> bool:
    """Save a part of a page as a picture. False when there is nothing worth saving."""
    from PIL import Image

    top, left, bottom, right = box
    extra_height, extra_width = (bottom - top) * _MARGIN, (right - left) * _MARGIN
    try:
        with Image.open(page) as image:
            width, height = image.size
            area = (
                int(max(0.0, left - extra_width) / 1000 * width),
                int(max(0.0, top - extra_height) / 1000 * height),
                int(min(1000.0, right + extra_width) / 1000 * width),
                int(min(1000.0, bottom + extra_height) / 1000 * height),
            )
            if min(area[2] - area[0], area[3] - area[1]) < _SMALLEST_SIDE:
                return False
            image.convert("RGB").crop(area).save(target, "PNG")
    except OSError:
        return False
    return True


def people_without_one(record: series.Series, names: Iterable[str]) -> list[str]:
    return [name for name in names if not _has_one(record, name)]


def _has_one(record: series.Series, name: str) -> bool:
    character = series.find_character(record, name)
    return bool(character and character["pictures"])


def add_pictures(
    record: series.Series,
    book_title: str,
    sightings: Iterable[Sighting],
    pages: Mapping[int, str],
) -> list[str]:
    """Give people their first picture. Returns the names of who got one.

    Whoever has a picture keeps it: the reader may have chosen it.
    """
    folder = series.pictures_dir(record["name"])
    added: list[str] = []
    for seen in sightings:
        if len(added) == _MOST_AT_ONCE:
            break
        if _has_one(record, seen.name) or seen.page not in pages:
            continue
        filename = f"{series.slug(seen.name)}-{seen.page}.png"
        if not cut_out(pages[seen.page], seen.box, folder / filename):
            continue
        source = tr(
            "reading-page", book_title=book_title or tr("reading-this-book"), page=seen.page
        )
        series.add_picture(record, seen.name, filename, seen.description, source)
        diagnostics.write(
            "bank",
            "picture saved",
            character=seen.name,
            page=seen.page,
            box=",".join(str(int(side)) for side in seen.box),
            described=bool(seen.description),
        )
        added.append(seen.name)
    return added
