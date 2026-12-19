"""Checks the packaged app from the inside: AccessibleMangaReader.exe --self-test=report.json

Tests on the source cannot show that the package misses a library or a data file.
The build runs this, and so can a reader whose copy misbehaves: the report says
what failed. It needs no screen, key, download or internet.
"""

import json
import tempfile
import traceback
from collections.abc import Callable
from pathlib import Path


def _start() -> str:
    """Everything the main window needs is there, and the settings can be read."""
    from core import app_settings
    from gui.library import MainFrame

    return f"{MainFrame.__name__}, service {app_settings.load()['provider']}"


def _pdf() -> str:
    """A book of several pages in Arabic and English, since one page hides most failures."""
    from core.exporting import pdf, web
    from core.library import Book

    with tempfile.TemporaryDirectory() as folder:
        book = Book(Path(folder), title="كتاب الاختبار", page_count=12)
        for page in book.pages:
            book.store(
                page,
                "\n".join(
                    f"Panel {panel} (top right): مرحبا بالعالم. "
                    f"هذه الصفحة {page} ولوحتها {panel}. English 123."
                    for panel in range(1, 7)
                ),
            )
        target = Path(folder) / "book.pdf"
        tried = pdf.print_page(web.build(book, labels=True, language="Arabic"), target)
        if not target.exists():
            raise RuntimeError(f"no PDF; the browsers found: {pdf.browsers()}, tried: {tried}")
        return f"{target.stat().st_size} bytes, {tried}"


def _kokoro() -> str:
    """The speech library with its language files, without the model itself."""
    from core.speech import kokoro

    return str(kokoro.self_test())


def _picture() -> str:
    """The picture that Settings tests a model with needs the letters that Pillow brings."""
    from core.services import sight

    dark = sight.draw("1234").convert("L").histogram()[:128]
    if not any(dark):
        raise RuntimeError("there is no number in the picture")
    return f"{sum(dark)} dark pixels"


def _archive() -> str:
    """Windows itself unpacks a CBR. On another processor its library has to answer as well."""
    import io
    import tarfile

    from PIL import Image

    from core.importing.archives import from_windows

    with tempfile.TemporaryDirectory() as folder:
        page = io.BytesIO()
        Image.new("RGB", (7, 9), "white").save(page, "PNG")
        told = tarfile.TarInfo("漫画/1.png")
        told.size = len(page.getvalue())
        with tarfile.open(Path(folder) / "comic.cbr", "w") as packed:
            packed.addfile(told, io.BytesIO(page.getvalue()))
        (size,) = [image.size for _total, image in from_windows(Path(folder) / "comic.cbr")]
        if size != (7, 9):
            raise RuntimeError(f"a page of {size}")
        return f"a page of {size}"


CHECKS: dict[str, Callable[[], str]] = {
    "start": _start,
    "pdf": _pdf,
    "kokoro": _kokoro,
    "picture": _picture,
    "archive": _archive,
}


def run(report: Path) -> int:
    """Does every check, writes the report, and returns the number that failed."""
    results: dict[str, str] = {}
    failed = 0
    for name, check in CHECKS.items():
        try:
            results[name] = f"ok: {check()}"
        except Exception:  # noqa: BLE001 it is in the report, and the others go on
            results[name] = f"FAILED: {traceback.format_exc()}"
            failed += 1
    report.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    return failed
