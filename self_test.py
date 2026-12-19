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
from typing import Any


def _start() -> str:
    """Everything the main window needs is there, and the settings can be read."""
    from core import app_settings
    from gui.library import MainFrame

    return f"{MainFrame.__name__}, service {app_settings.load()['provider']}"


def _pdf() -> str:
    """A book of several pages in Arabic and English, since one page hides most failures."""
    from core import export
    from core.library import Book

    details: dict[str, Any] = {}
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
        try:
            export.write_pdf(
                book, str(target), show_panel_labels=True, language="Arabic", diagnostics=details
            )
        except Exception as error:
            raise RuntimeError(f"the steps so far: {details}") from error
        return f"{target.stat().st_size} bytes, {details}"


def _kokoro() -> str:
    """The speech library with its language files, without the model itself."""
    from core import kokoro

    return str(kokoro.runtime_self_test())


CHECKS: dict[str, Callable[[], str]] = {"start": _start, "pdf": _pdf, "kokoro": _kokoro}


def run(report: Path) -> int:
    """Does every check, writes the report, and returns the number that failed."""
    results: dict[str, str] = {}
    failed = 0
    for name, check in CHECKS.items():
        try:
            results[name] = f"ok: {check()}"
        except Exception:
            results[name] = f"FAILED: {traceback.format_exc()}"
            failed += 1
    report.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    return failed
