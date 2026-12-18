"""The windows about a new version: what they offer, and downloading it."""

from pathlib import Path
from typing import Any

import pytest
import wx

from core import install, updates
from gui.update_dialog import UpdateDialog
from gui.update_download import UpdateDownloadWindow

from .conftest import Keep, let_closed_windows_go

ASSET = updates.Asset("app.zip", "https://example.com/app.zip", 3)
UPDATE = updates.Update("9.9.9", "", "https://example.com", [ASSET])


def labels(window: Any) -> list[str]:
    return [control.GetLabel() for control in window.GetChildren() if control.GetLabel()]


@pytest.mark.parametrize(
    ("kind", "refusal", "offered"),
    [
        (install.FOLDER, "", ["Install it now?", "&Install now", "Open &download page"]),
        (install.INSTALLED, "", ["Windows will ask for permission", "&Install now"]),
        (install.SOURCE, "It updates with git.", ["It updates with git. Open the", "&Yes"]),
    ],
)
def test_it_offers_what_this_copy_can_do(
    keep: Keep, monkeypatch: pytest.MonkeyPatch, kind: str, refusal: str, offered: list[str]
) -> None:
    monkeypatch.setattr(install, "install_kind", lambda: kind)
    monkeypatch.setattr(install, "choose_asset", lambda _assets, _kind: ASSET)
    monkeypatch.setattr(install, "can_update_here", lambda _kind: refusal)
    dialog = keep(UpdateDialog(None, UPDATE))
    said = " ".join(labels(dialog))
    assert "Version 9.9.9" in said
    assert all(text in said for text in [*offered, "&Not now"])
    assert dialog.notes.GetValue() == "(No release notes.)"


@pytest.fixture
def download(keep: Keep, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Any:
    """Opens the window and does its work at once. Returns it, with what was applied."""
    applied: list[tuple[str, str]] = []
    monkeypatch.setattr(wx, "CallAfter", lambda function, *rest: function(*rest))
    monkeypatch.setattr(wx, "CallLater", lambda _wait, function, *rest: function(*rest))
    monkeypatch.setattr(install, "staging_dir", lambda: str(tmp_path))
    monkeypatch.setattr(install, "apply_installer", lambda path: applied.append(("setup", path)))
    monkeypatch.setattr(
        install, "apply_folder_update", lambda path: applied.append(("folder", path))
    )

    def run(kind: str, fetch: Any, parent: Any = None) -> Any:
        monkeypatch.setattr(install, "download", fetch)
        window = keep(UpdateDownloadWindow(parent, UPDATE, ASSET, kind))
        # The window that hands over is gone right after its last words.
        said: list[str] = []
        monkeypatch.setattr(window, "_say", said.append)
        window._run()
        return said, [(how, Path(path).name) for how, path in applied], window

    return run


@pytest.mark.parametrize(
    ("kind", "how"), [(install.INSTALLED, "setup"), (install.FOLDER, "folder")]
)
def test_a_download_is_installed_and_the_app_closes(
    download: Any, keep: Keep, kind: str, how: str
) -> None:
    def fetch(_url: str, target: str, expected_size: int, on_progress: Any, **_rest: Any) -> str:
        assert expected_size == 3
        for percent in (0, 5, 10, 100):
            on_progress(percent)
        return target

    parent = keep(wx.Frame(None))
    closed: list[int] = []
    parent.Bind(wx.EVT_CLOSE, lambda _event: closed.append(1))
    said, applied, _window = download(kind, fetch, parent)
    assert applied == [(how, "app.zip")]
    assert said == [
        "10 percent downloaded.",
        "100 percent downloaded.",
        "Download finished. Installing.",
        "Closing so the update can finish. The app will reopen by itself.",
    ]
    assert closed == [1]


def test_stopping_changes_nothing(download: Any) -> None:
    def fetch(*_args: Any, cancel_check: Any, **_rest: Any) -> None:
        assert not cancel_check()

    said, applied, window = download(install.FOLDER, fetch)
    assert (said, applied) == (["Cancelled. Nothing was changed."], [])
    assert window.button.GetLabel() == "&Close"


def test_a_failure_says_that_the_app_still_works(download: Any) -> None:
    def fetch(*_args: Any, **_rest: Any) -> None:
        raise OSError("no internet")

    said, applied, _window = download(install.FOLDER, fetch)
    assert applied == []
    assert said == [
        "Could not install the update: no internet",
        "Nothing was changed, so the app still works.",
    ]


def test_cancel_stops_the_download_and_then_closes(download: Any) -> None:
    stopped: list[bool] = []

    def fetch(*_args: Any, cancel_check: Any, **_rest: Any) -> None:
        stopped.append(cancel_check())

    _said, _applied, window = download(install.FOLDER, fetch)
    window._finished = False
    window.button.ProcessEvent(wx.CommandEvent(wx.wxEVT_BUTTON, window.button.GetId()))
    window._run()
    assert stopped == [False, True]
    window.button.ProcessEvent(wx.CommandEvent(wx.wxEVT_BUTTON, window.button.GetId()))
    let_closed_windows_go()
    assert not window
