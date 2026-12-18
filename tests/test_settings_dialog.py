import pytest
import wx

from core import app_settings, series
from gui.settings_dialog import SettingsDialog

from .conftest import Keep, Questions


def shown_keys(settings: dict[str, object]) -> list[str]:
    dialog = SettingsDialog(None, {**app_settings.DEFAULTS, **settings})
    try:
        return list(dialog.api_keys.GetStrings())
    finally:
        dialog.Destroy()


def test_the_key_list_says_when_the_environment_has_the_key(
    app: wx.App, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "secret-1234")
    assert shown_keys({}) == ["From the environment variable GEMINI_API_KEY, ending 1234"]


def test_saved_keys_are_listed_instead(app: wx.App, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "secret-1234")
    assert shown_keys({"gemini_api_keys": ["saved-key-9876"]}) == ["Key 1, ending 9876"]


def test_without_a_key_the_list_is_empty(app: wx.App) -> None:
    assert shown_keys({}) == []


def test_choosing_a_known_address_shows_its_key(
    app: wx.App, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TOGETHER_API_KEY", "secret-1234")
    dialog = SettingsDialog(None, {**app_settings.DEFAULTS, "provider": "custom"})
    try:
        dialog.preset.SetStringSelection("Together")
        dialog.on_preset_chosen(None)
        shown = list(dialog.api_keys.GetStrings())
    finally:
        dialog.Destroy()
    assert shown == ["From the environment variable TOGETHER_API_KEY, ending 1234"]


@pytest.mark.parametrize(
    ("typed", "names", "said"),
    [
        ("Walking Dead", ["Other", "Walking Dead"], []),
        ("other", ["Other", "Walking Deed"], ["other is already here."]),
        ("  ", ["Other", "Walking Deed"], []),
    ],
)
def test_a_series_gets_the_name_that_was_typed_unless_it_is_taken(
    keep: Keep,
    questions: Questions,
    monkeypatch: pytest.MonkeyPatch,
    typed: str,
    names: list[str],
    said: list[str],
) -> None:
    class Typing:
        def __init__(self, *_anything: object) -> None: ...

        def ShowModal(self) -> int:
            return int(wx.ID_OK)

        def GetValue(self) -> str:
            return typed

        def Destroy(self) -> None: ...

    for name in ("Other", "Walking Deed"):
        series.save_series(series.blank_series(name))
    monkeypatch.setattr(wx, "TextEntryDialog", Typing)
    dialog = keep(SettingsDialog(None, app_settings.load()))
    dialog.series_list.SetSelection(1)
    dialog.on_bank_rename(None)
    assert [summary["name"] for summary in series.list_series()] == names
    assert questions.asked == said
