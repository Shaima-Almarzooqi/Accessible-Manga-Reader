"""The pages in what the reader picked, one image after another."""

import re
import zipfile
from collections.abc import Iterator
from pathlib import Path, PurePosixPath

from PIL import Image

from core.texts import tr

SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".tif", ".tiff"}

# How many there are in all, and the next one.
Page = tuple[int, Image.Image]


def pages_of(files: str | list[str], longest: int) -> Iterator[Page]:
    """In the order of their names. longest is how many pixels are wanted of a PDF, which has
    none of its own."""
    if isinstance(files, list):
        return _from_files([Path(file) for file in files])
    path = Path(files)
    if path.is_dir():
        return _from_files([file for file in path.iterdir() if file.suffix.lower() in SUFFIXES])
    if path.suffix.lower() in (".cbz", ".zip"):
        return _from_archive(path)
    if path.suffix.lower() == ".pdf":
        return _from_pdf(path, longest)
    raise ValueError(tr("import-unsupported-source-type", source=files))


def in_order(name: str) -> list[str | int]:
    """Sorts page 2 before page 10."""
    parts = re.split(r"(\d+)", name.lower())
    return [int(part) if part.isdecimal() else part for part in parts]


def _from_files(files: list[Path]) -> Iterator[Page]:
    for file in sorted(files, key=lambda file: in_order(file.name)):
        with Image.open(file) as image:
            yield len(files), image


def _from_archive(path: Path) -> Iterator[Page]:
    with zipfile.ZipFile(path) as archive:
        names = [PurePosixPath(name) for name in archive.namelist() if not name.endswith("/")]
        # A name with a dot in front is of macOS, and no image.
        pages = [n for n in names if n.suffix.lower() in SUFFIXES and not n.name.startswith(".")]
        for name in sorted(pages, key=lambda page: in_order(str(page))):
            with archive.open(str(name)) as file, Image.open(file) as image:
                yield len(pages), image


def _from_pdf(path: Path, longest: int) -> Iterator[Page]:
    """Drawn, not taken out: a page can be made of several images, or of lines and letters."""
    import pypdfium2  # only now: it takes long to load, and most books are no PDF

    document = pypdfium2.PdfDocument(path)
    try:
        for page in document:
            # The size is in points. Beyond these scales nothing is gained, or nothing left.
            scale = max(0.5, min(longest / max(page.get_size()), 4.0))
            yield len(document), page.render(scale=scale).to_pil()
    finally:
        document.close()
