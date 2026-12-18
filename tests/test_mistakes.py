import sys
from pathlib import Path
from typing import Any

import pytest
import wx

from core import diagnostics
from gui import mistakes

from .conftest import Keep, Questions


@pytest.fixture
def broken_button(keep: Keep, monkeypatch: pytest.MonkeyPatch) -> wx.Button:
    """As in the app, where main.py puts the hook there."""
    monkeypatch.setattr(sys, "excepthook", mistakes.tell)
    button = wx.Button(keep(wx.Frame(None)), label="Go")

    def handler(_event: Any) -> None:
        raise RuntimeError("no such thing")

    button.Bind(wx.EVT_BUTTON, handler)
    return button


def press(button: wx.Button) -> None:
    button.ProcessEvent(wx.CommandEvent(wx.wxEVT_BUTTON, button.GetId()))


def test_the_reader_hears_about_it(broken_button: wx.Button, questions: Questions) -> None:
    press(broken_button)
    press(broken_button)
    assert len(questions.asked) == 2
    assert questions.asked[0].startswith("Something went wrong in the app")
    assert questions.asked[0].endswith("RuntimeError: no such thing")


def test_another_one_meanwhile_opens_no_second_window(
    broken_button: wx.Button, monkeypatch: pytest.MonkeyPatch
) -> None:
    opened: list[str] = []

    def message_box(text: str, *_rest: Any) -> int:
        opened.append(text)
        press(broken_button)
        return int(wx.OK)

    monkeypatch.setattr(wx, "MessageBox", message_box)
    press(broken_button)
    assert len(opened) == 1


def test_the_log_says_where_it_went_wrong(broken_button: wx.Button, questions: Questions) -> None:
    diagnostics.start({"detailed_log": True})
    path = diagnostics.current_path()
    try:
        press(broken_button)
    finally:
        diagnostics.start({})
    log = Path(path).read_text(encoding="utf-8")
    assert 'raise RuntimeError("no such thing")' in log
