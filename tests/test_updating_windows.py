"""The windows about a new version: what they offer, and downloading it."""

from pathlib import Path
from typing import Any

import pytest
import wx

from core import updating
from core.updating import Asset, Kind, Update
from gui.updating import dialog as offering
from gui.updating.dialog import UpdateDialog
from gui.updating.download import UpdateDownloadWindow

from .conftest import Keep, let_closed_windows_go

ASSET = Asset("app.zip", "https://example.com/app.zip", 3)
UPDATE = Update("9.9.9", "", "https://example.com", [ASSET])


def labels(window: Any) -> list[str]:
    return [control.GetLabel() for control in window.GetChildren() if control.GetLabel()]


@pytest.mark.parametrize(
    ("kind", "refusal", "offered"),
    [
        (Kind.FOLDER, "", ["Install it now?", "&Install now", "Open &download page"]),
        (Kind.INSTALLED, "", ["Windows will ask for permission", "&Install now"]),
        (Kind.SOURCE, "It updates with git.", ["It updates with git. Open the", "&Yes"]),
    ],
)
def test_it_offers_what_this_copy_can_do(
    keep: Keep, monkeypatch: pytest.MonkeyPatch, kind: Kind, refusal: str, offered: list[str]
) -> None:
    monkeypatch.setattr(offering, "kind_of_this_copy", lambda: kind)
    monkeypatch.setattr(offering, "asset_for", lambda _assets, _kind: ASSET)
    monkeypatch.setattr(offering, "why_not_here", lambda _kind: refusal)
    dialog = keep(UpdateDialog(None, UPDATE))
    said = " ".join(labels(dialog))
    assert "Version 9.9.9" in said
    assert all(text in said for text in [*offered, "&Not now"])
    assert dialog.notes.GetValue() == "(No release notes.)"


@pytest.fixture
def download(keep: Keep, monkeypatch: pytest.MonkeyPatch) -> Any:
    """Opens the window and does its work at once. Returns it, with what was applied."""
    applied: list[tuple[Kind, Path]] = []
    monkeypatch.setattr(wx, "CallAfter", lambda function, *rest: function(*rest))
    monkeypatch.setattr(wx, "CallLater", lambda _wait, function, *rest: function(*rest))
    monkeypatch.setattr(updating, "apply", lambda kind, path: applied.append((kind, path)))

    def run(kind: Kind, fetch: Any, parent: Any = None) -> Any:
        monkeypatch.setattr(updating, "download", fetch)
        window = keep(UpdateDownloadWindow(parent, UPDATE, ASSET, kind))
        # The window that hands over is gone right after its last words.
        said: list[str] = []
        monkeypatch.setattr(window, "_say", said.append)
        window._run()
        return said, applied, window

    return run


def test_a_download_is_installed_and_the_app_closes(download: Any, keep: Keep) -> None:
    def fetch(asset: Asset, on_progress: Any, **_rest: Any) -> Path:
        for percent in (0, 5, 10, 10, 11, 100):
            on_progress(percent)
        return Path(asset.name)

    parent = keep(wx.Frame(None))
    closed: list[int] = []
    parent.Bind(wx.EVT_CLOSE, lambda _event: closed.append(1))
    said, applied, _window = download(Kind.INSTALLED, fetch, parent)
    assert applied == [(Kind.INSTALLED, Path("app.zip"))]
    assert said == [
        "10 percent downloaded.",
        "100 percent downloaded.",
        "Download finished. Installing.",
        "Closing so the update can finish. The app will reopen by itself.",
    ]
    assert closed == [1]


def test_stopping_changes_nothing(download: Any) -> None:
    def fetch(*_args: Any, cancelled: Any, **_rest: Any) -> None:
        assert not cancelled()

    said, applied, window = download(Kind.FOLDER, fetch)
    assert (said, applied) == (["Cancelled. Nothing was changed."], [])
    assert window.button.GetLabel() == "&Close"


def test_a_failure_says_that_the_app_still_works(download: Any) -> None:
    def fetch(*_args: Any, **_rest: Any) -> None:
        raise OSError("no internet")

    said, applied, _window = download(Kind.FOLDER, fetch)
    assert applied == []
    assert said == [
        "Could not install the update: no internet",
        "Nothing was changed, so the app still works.",
    ]


def test_cancel_stops_the_download_and_then_closes(download: Any) -> None:
    stopped: list[bool] = []

    def fetch(*_args: Any, cancelled: Any, **_rest: Any) -> None:
        stopped.append(cancelled())

    _said, _applied, window = download(Kind.FOLDER, fetch)
    window._finished = False
    window.button.ProcessEvent(wx.CommandEvent(wx.wxEVT_BUTTON, window.button.GetId()))
    window._run()
    assert stopped == [False, True]
    window.button.ProcessEvent(wx.CommandEvent(wx.wxEVT_BUTTON, window.button.GetId()))
    let_closed_windows_go()
    assert not window
