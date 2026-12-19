import threading
from collections.abc import Callable
from typing import Any
from unittest.mock import MagicMock

import pytest
import wx

from core import app_settings, jobs, updating
from core.updating import Asset, Update
from gui.updating import offer as offering
from tests.conftest import Questions

from .conftest import OpenApp

UPDATE = Update("9.9.9", "Better.", "https://example.com/new", [Asset("app.zip", "", 1)])


@pytest.fixture
def offer(open_app: OpenApp, monkeypatch: pytest.MonkeyPatch) -> Callable[..., Any]:
    """Starts the app while there is an update, and answers the window about it."""

    def start(answer: int, dismissed: bool = False, **settings: Any) -> Any:
        app_settings.save({**app_settings.load(), "check_updates_on_start": True, **settings})  # type: ignore[typeddict-item]
        window = MagicMock()
        window.ShowModal.return_value = answer
        window.dismissed.return_value = dismissed
        monkeypatch.setattr(offering, "UpdateDialog", MagicMock(return_value=window))
        monkeypatch.setattr(offering, "UpdateDownloadWindow", MagicMock())
        monkeypatch.setattr(updating, "look_for_update", lambda _v, include_betas: UPDATE)
        monkeypatch.setattr(threading.Thread, "start", lambda thread: thread.run())
        monkeypatch.setattr(wx, "CallAfter", lambda function, *rest: function(*rest))
        return open_app()

    return start


def test_an_update_can_be_looked_at_installed_or_put_off(
    offer: Callable[..., Any], pages_on_the_web: list[str]
) -> None:
    offer(wx.ID_NO)
    assert offering.UpdateDialog.call_count == 1  # type: ignore[attr-defined]
    assert pages_on_the_web == []
    offer(wx.ID_YES)
    assert pages_on_the_web == ["https://example.com/new"]
    assert offering.UpdateDownloadWindow.call_count == 0  # type: ignore[attr-defined]
    offer(wx.ID_OK)
    assert offering.UpdateDownloadWindow.call_count == 1  # type: ignore[attr-defined]


def test_a_version_the_reader_does_not_want_is_not_offered_again(
    offer: Callable[..., Any],
) -> None:
    offer(wx.ID_NO, dismissed=True)
    assert app_settings.load()["dismissed_update_version"] == "9.9.9"
    offer(wx.ID_NO)
    assert offering.UpdateDialog.call_count == 0  # type: ignore[attr-defined]


def test_an_update_waits_for_the_book_that_is_read(
    offer: Callable[..., Any], questions: Questions, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(jobs.registry, "is_busy", lambda: True)
    offer(wx.ID_OK)
    assert offering.UpdateDownloadWindow.call_count == 0  # type: ignore[attr-defined]
    assert "let it finish first" in questions.asked[0]
