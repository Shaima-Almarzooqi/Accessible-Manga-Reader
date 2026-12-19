"""What the keys do that every window shares."""

from collections.abc import Callable
from typing import Any

import pytest
import wx

from gui import keys

from .conftest import Keep


def key(code: int, **held: bool) -> wx.KeyEvent:
    event = wx.KeyEvent(wx.wxEVT_CHAR_HOOK)
    event.SetKeyCode(code)
    for name, down in held.items():
        getattr(event, f"Set{name}Down")(down)
    return event


@pytest.fixture
def frame(keep: Keep) -> wx.Frame:
    return keep(wx.Frame(None))  # type: ignore[no-any-return]


# Enter and Space.


@pytest.mark.parametrize(
    ("code", "enabled", "works"),
    [
        (wx.WXK_RETURN, True, True),
        (wx.WXK_NUMPAD_ENTER, True, True),
        (wx.WXK_SPACE, True, True),
        (wx.WXK_TAB, True, False),
        (wx.WXK_RETURN, False, False),
    ],
)
def test_only_these_keys_press_a_button_and_only_an_enabled_one(
    frame: wx.Frame, code: int, enabled: bool, works: bool
) -> None:
    button = wx.Button(frame, label="Go")
    button.Enable(enabled)
    pressed: list[Any] = []
    button.Bind(wx.EVT_BUTTON, pressed.append)
    assert keys.activate_focused_button(key(code), button) is works
    assert len(pressed) == works


def test_a_text_field_keeps_its_own_enter(frame: wx.Frame) -> None:
    assert not keys.activate_focused_button(key(wx.WXK_RETURN), wx.TextCtrl(frame))


# The arrows.


def inside_a_radio_box(frame: wx.Frame) -> wx.Window:
    """Windows makes a button of its own for each choice, and the focus is on that."""
    return wx.Window(wx.RadioBox(frame, label="Pages", choices=["All", "Some"]))


def on_a_tab_page(frame: wx.Frame) -> wx.Window:
    tabs = wx.Notebook(frame)
    page = wx.Panel(tabs)
    tabs.AddPage(page, "General")
    return wx.Button(page, label="Go")


@pytest.mark.parametrize(
    ("focus", "swallowed"),
    [
        (lambda frame: wx.Button(frame, label="Go"), True),
        (on_a_tab_page, True),
        (lambda frame: wx.ListBox(frame), False),
        (lambda frame: wx.RadioBox(frame, label="Pages", choices=["All"]), False),
        (inside_a_radio_box, False),
        # What Windows says while the focus is on a choice of a radio box.
        (lambda _frame: None, False),
    ],
)
def test_arrows_do_not_leave_a_control_and_work_where_they_are_needed(
    frame: wx.Frame, focus: Callable[[wx.Frame], wx.Window | None], swallowed: bool
) -> None:
    for code in keys.ARROW_KEYS:
        assert keys.consume_arrow_navigation(key(code), focus(frame)) is swallowed
    assert not keys.consume_arrow_navigation(key(wx.WXK_TAB), focus(frame))


@pytest.mark.parametrize("held", ["Alt", "Control"])
def test_arrows_with_another_key_are_left_alone(frame: wx.Frame, held: str) -> None:
    event = key(wx.WXK_DOWN, **{held: True})
    assert not keys.consume_arrow_navigation(event, wx.Button(frame, label="Go"))
