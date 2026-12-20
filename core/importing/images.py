"""The pages in what the reader picked, one image after another."""

import zipfile
from collections.abc import Iterator
from pathlib import Path

from PIL import Image

from core.texts import tr

from .archives import SUFFIXES, Page, from_epub, from_windows, from_zip, in_order

_PACKED = {".cbz", ".zip", ".cbr", ".rar", ".cb7", ".7z"}


def pages_of(files: str | list[str], longest: int) -> Iterator[Page]:
    """In the order of their names. longest is how many pixels are wanted of a PDF, which has
    none of its own."""
    if isinstance(files, list):
        return _from_files([Path(file) for file in files])
    path = Path(files)
    if path.is_dir():
        return _from_files([file for file in path.iterdir() if file.suffix.lower() in SUFFIXES])
    kind = path.suffix.lower()
    if kind in _PACKED:
        # What is in it counts: a CBZ can be a RAR by another name, and a CBR a ZIP.
        return from_zip(path) if zipfile.is_zipfile(path) else from_windows(path)
    if kind == ".epub":
        return from_epub(path)
    if kind == ".pdf":
        return _from_pdf(path, longest)
    raise ValueError(tr("import-unsupported-source-type", source=files))


def _from_files(files: list[Path]) -> Iterator[Page]:
    for file in sorted(files, key=lambda file: in_order(file.name)):
        with Image.open(file) as image:
            yield len(files), image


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
