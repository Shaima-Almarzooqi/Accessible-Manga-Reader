from typing import Any

import pytest
import wx

from gui import keys

from .conftest import Keep


def press(code: int, focus: Any) -> bool:
    event = wx.KeyEvent(wx.wxEVT_CHAR_HOOK)
    event.SetKeyCode(code)
    return bool(keys.activate_focused_button(event, focus))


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
    keep: Keep, code: int, enabled: bool, works: bool
) -> None:
    button = wx.Button(keep(wx.Frame(None)), label="Go")
    button.Enable(enabled)
    pressed: list[Any] = []
    button.Bind(wx.EVT_BUTTON, pressed.append)
    assert press(code, button) is works
    assert len(pressed) == works


def test_a_text_field_keeps_its_own_enter(keep: Keep) -> None:
    assert not press(wx.WXK_RETURN, wx.TextCtrl(keep(wx.Frame(None))))
