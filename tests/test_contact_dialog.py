import webbrowser
from typing import Any
from unittest.mock import MagicMock

import pytest
import wx

from gui.contact_dialog import CONTACT_EMAIL, ContactDialog

from .conftest import Keep, Questions


@pytest.mark.parametrize(
    ("opens", "copied", "said"),
    [
        (True, [CONTACT_EMAIL], "Email address copied."),
        (False, [], "Could not access the clipboard."),
    ],
)
def test_the_address_is_copied_or_it_says_that_it_is_not(
    keep: Keep,
    questions: Questions,
    monkeypatch: pytest.MonkeyPatch,
    opens: bool,
    copied: list[str],
    said: str,
) -> None:
    put: list[Any] = []
    clipboard = MagicMock()
    clipboard.Open.return_value = opens
    clipboard.SetData = lambda data: put.append(data.GetText())
    monkeypatch.setattr(wx, "TheClipboard", clipboard)
    press(keep(ContactDialog(None)), "&Copy email address")
    assert (put, questions.asked) == (copied, [said])


def test_the_email_program_opens(keep: Keep, monkeypatch: pytest.MonkeyPatch) -> None:
    opened: list[str] = []
    monkeypatch.setattr(webbrowser, "open", opened.append)
    press(keep(ContactDialog(None)), "&Open in email program")
    assert opened == [f"mailto:{CONTACT_EMAIL}"]


def press(dialog: Any, label: str) -> None:
    (button,) = [child for child in dialog.GetChildren() if child.GetLabel() == label]
    button.ProcessEvent(wx.CommandEvent(wx.wxEVT_BUTTON, button.GetId()))
