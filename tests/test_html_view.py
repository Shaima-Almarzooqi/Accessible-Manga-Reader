"""The window that shows a document as a web page."""

from pathlib import Path
from typing import Any

import pytest
import wx

from gui.html_view import HtmlViewFrame

from .conftest import (
    Keep,
    Questions,
    WebViewStandIn,
    answers_with,
    click,
    inside,
    let_closed_windows_go,
    press_key,
)

PAGE = "<p>Een strip: \u6f2b\u753b</p>"


@pytest.fixture
def window(keep: Keep) -> Any:
    return keep(HtmlViewFrame(None, "A Book", PAGE, "book.html"))


def test_it_shows_the_page_and_closes_with_escape_or_the_button(
    window: Any, keep: Keep, monkeypatch: pytest.MonkeyPatch
) -> None:
    (view,) = [control for control in inside(window) if isinstance(control, WebViewStandIn)]
    assert view.html == PAGE
    assert press_key(window, monkeypatch, wx.WXK_DOWN, focus=None)
    press_key(window, monkeypatch, wx.WXK_ESCAPE, focus=view)
    other = keep(HtmlViewFrame(None, "A Book", PAGE, "book.html"))
    click(other, "Close")
    let_closed_windows_go()
    assert (bool(window), bool(other)) == (False, False)


def test_it_can_be_saved(
    window: Any, questions: Questions, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    target = tmp_path / "book.html"
    dialog = answers_with(monkeypatch, "FileDialog", wx.ID_CANCEL, GetPath=str(target))
    click(window, "Save as HTML")
    assert not target.exists()
    dialog.ShowModal.return_value = wx.ID_OK
    click(window, "Save as HTML")
    assert target.read_text(encoding="utf-8") == PAGE
    dialog.GetPath.return_value = str(tmp_path / "nowhere" / "book.html")
    click(window, "Save as HTML")
    assert questions.asked[0] == "Saved successfully."
    assert questions.asked[1].startswith("Saving failed: ")
