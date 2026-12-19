"""The settings window, used as a reader does: through its fields, lists and buttons."""

import os
from collections.abc import Callable
from typing import Any

import pytest
import wx

from core import app_settings, diagnostics, jobs, series
from core.services import sight
from core.services.errors import ApiError
from gui import bank as bank_windows
from gui.settings import SettingsDialog

from .conftest import Keep, MakeBook, Questions, Threads, answers_with, books_on_disk, click, find
from .internet import TOGETHER, Internet, refusal, reply

OpenSettings = Callable[..., Any]

SERVICE = "AI service:"
MODEL = "Model:"
KEYS = "API keys for this service."
ADDRESS = "Endpoint URL"
PAGES = "Pages per request:"
DELAY = "Delay between requests"
COMIC = "Comic type:"
INSTRUCTIONS = "Custom instructions"
SERIES = "Series with a character bank."

GEMINI = "Gemini by Google (free tier available)"
CLAUDE = "Claude by Anthropic"
CUSTOM = "Other OpenAI-compatible service"
MANGA = "Manga (Japanese, right to left)"
WEBTOON = "Webtoon (vertical scroll)"


@pytest.fixture
def open_settings(keep: Keep) -> OpenSettings:
    """The window, with these settings on top of what was saved."""

    def start(**settings: Any) -> Any:
        chosen: Any = {**app_settings.load(), **settings}
        return keep(SettingsDialog(None, chosen))

    return start


def pick(dialog: Any, label: str, choice: str) -> None:
    control = find(dialog, label)
    assert control.SetStringSelection(choice)
    control.ProcessEvent(wx.CommandEvent(wx.wxEVT_CHOICE, control.GetId()))


def keys(dialog: Any) -> list[str]:
    return list(find(dialog, KEYS).GetStrings())


# Saving.

CHANGED = {
    "provider": "custom",
    "gemini_api_keys": ["gemini-key-1234"],
    "gemini_model": "gemini-of-tomorrow",
    "custom_api_keys": ["one-key-1111", "two-key-2222"],
    "custom_model": "some/model",
    "custom_base_url": TOGETHER,
    "pages_per_request": 7,
    "request_delay_seconds": 2.5,
    "pace": "cheaper",
    "output_language": "Frisian",
    "verbosity": "extensive",
    "script_style": "story",
    "comic_type": "webtoon",
    "custom_prompts": {"manga": "", "manhwa": "", "webtoon": "Name the sounds.", "western": "Hm"},
    "reader_view": "panel",
    "show_panel_labels": False,
    "show_reading_options": False,
    "converted_pages_one_page": False,
    "detailed_log": True,
    "check_updates_on_start": False,
    "include_beta_updates": False,
}


@pytest.mark.parametrize("settings", [{}, CHANGED])
def test_ok_without_changing_anything_changes_nothing(
    open_settings: OpenSettings, settings: dict[str, Any]
) -> None:
    dialog = open_settings(**settings)
    before = dict(dialog.settings)
    click(dialog, "OK")
    assert dialog.settings == before


def test_what_is_chosen_is_in_the_settings(open_settings: OpenSettings) -> None:
    dialog = open_settings()
    find(dialog, MODEL).SetValue(" my-own-model ")
    find(dialog, PAGES).SetValue(" 7 ")
    find(dialog, DELAY).SetValue("2.5")
    find(dialog, "Output language").SetValue(" ")
    find(dialog, INSTRUCTIONS).SetValue("Keep the honorifics.")
    pick(dialog, "Verbosity:", "Extensive (maximum detail)")
    pick(dialog, "New books are told:", "As a story: one flowing whole, like a novel")
    pick(dialog, "Reader displays:", "One panel at a time")
    pick(dialog, "Faster or cheaper:", "Slower answers, for less money (Gemini)")
    boxes = {
        "Show panel numbers": "show_panel_labels",
        "Show reading options": "show_reading_options",
        "Show one page at a time": "converted_pages_one_page",
        "Save a detailed log": "detailed_log",
        "Check for updates": "check_updates_on_start",
        "Include beta versions": "include_beta_updates",
    }
    before = dict(dialog.settings)
    for label in boxes:
        box = find(dialog, label)
        box.SetValue(not box.GetValue())
    click(dialog, "OK")
    assert {
        "gemini_model": "my-own-model",
        "pages_per_request": 7,
        "request_delay_seconds": 2.5,
        "pace": "cheaper",
        "output_language": "English",
        "custom_prompts": {
            "manga": "Keep the honorifics.",
            "manhwa": "",
            "webtoon": "",
            "western": "",
        },
        "verbosity": "extensive",
        "script_style": "story",
        "reader_view": "panel",
    }.items() <= dialog.settings.items()
    for setting in boxes.values():
        assert dialog.settings[setting] is not before[setting], setting


def test_the_settings_in_use_are_left_alone(keep: Keep) -> None:
    """Who opened the window takes over what was chosen, or not after Cancel."""
    in_use = app_settings.load()
    dialog = keep(SettingsDialog(None, in_use))
    find(dialog, PAGES).SetValue("7")
    click(dialog, "OK")
    assert (in_use["pages_per_request"], dialog.settings["pages_per_request"]) == (4, 7)


def test_every_comic_type_keeps_its_own_instructions(open_settings: OpenSettings) -> None:
    dialog = open_settings()
    find(dialog, INSTRUCTIONS).SetValue(" Keep the honorifics. ")
    pick(dialog, COMIC, WEBTOON)
    assert find(dialog, INSTRUCTIONS).GetValue() == ""
    find(dialog, INSTRUCTIONS).SetValue("Name the sounds.")
    pick(dialog, COMIC, MANGA)
    assert find(dialog, INSTRUCTIONS).GetValue() == "Keep the honorifics."
    pick(dialog, COMIC, WEBTOON)
    click(dialog, "OK")
    assert dialog.settings["comic_type"] == "webtoon"
    assert dialog.settings["custom_prompts"] == {
        "manga": "Keep the honorifics.",
        "manhwa": "",
        "webtoon": "Name the sounds.",
        "western": "",
    }


def test_a_model_that_has_a_newer_one_is_replaced_and_told(
    open_settings: OpenSettings, questions: Questions
) -> None:
    dialog = open_settings()
    find(dialog, MODEL).SetValue("gemini-3.8-flash")
    click(dialog, "OK")
    assert dialog.settings["gemini_model"] == "gemini-4-hydrogen"
    assert questions.asked == [
        "gemini-3.8-flash has a newer model that does not cost more. "
        "From now on that is used: gemini-4-hydrogen."
    ]


def test_a_model_of_another_service_is_replaced_and_told_too(
    open_settings: OpenSettings, questions: Questions
) -> None:
    dialog = open_settings()
    pick(dialog, SERVICE, CLAUDE)
    find(dialog, MODEL).SetValue("claude-opus-5")
    pick(dialog, SERVICE, GEMINI)
    click(dialog, "OK")
    assert dialog.settings["anthropic_model"] == "claude-opus-5-5"
    assert len(questions.asked) == 1


def test_every_service_keeps_its_own_model_and_keys(open_settings: OpenSettings) -> None:
    dialog = open_settings(anthropic_api_keys=["claude-key-9999"])
    find(dialog, MODEL).SetValue("my-own-gemini")
    pick(dialog, SERVICE, CLAUDE)
    assert keys(dialog) == ["Key 1, ending 9999"]
    find(dialog, MODEL).SetValue("my-own-claude")
    pick(dialog, SERVICE, GEMINI)
    assert (find(dialog, MODEL).GetValue(), keys(dialog)) == ("my-own-gemini", ["Key 1"])
    pick(dialog, SERVICE, CLAUDE)
    click(dialog, "OK")
    saved = dialog.settings
    assert (saved["provider"], saved["gemini_model"]) == ("anthropic", "my-own-gemini")
    assert saved["anthropic_model"] == "my-own-claude"


def test_an_address_is_only_for_a_service_that_has_none(open_settings: OpenSettings) -> None:
    dialog = open_settings()
    fields = [find(dialog, ADDRESS), find(dialog, "Endpoint preset:")]
    assert [field.IsEnabled() for field in fields] == [False, False]
    pick(dialog, SERVICE, CUSTOM)
    assert [field.IsEnabled() for field in fields] == [True, True]
    pick(dialog, "Endpoint preset:", "Together")
    assert find(dialog, MODEL).GetValue() == "moonshotai/Kimi-K3.1-Pro (the best open model)"
    click(dialog, "OK")
    assert dialog.settings["custom_base_url"] == TOGETHER
    assert dialog.settings["custom_model"] == "moonshotai/Kimi-K3.1-Pro"


@pytest.mark.parametrize(
    ("label", "typed", "said"),
    [
        (PAGES, "0", "Pages per request must be a number between 1 and 20."),
        (PAGES, "2.5", "Pages per request must be a number between 1 and 20."),
        (DELAY, "often", "Delay between requests must be a number between 0 and 120."),
        (DELAY, "121", "Delay between requests must be a number between 0 and 120."),
    ],
)
def test_a_number_that_cannot_be_is_refused(
    open_settings: OpenSettings, questions: Questions, label: str, typed: str, said: str
) -> None:
    dialog = open_settings()
    before = dict(dialog.settings)
    find(dialog, label).SetValue(typed)
    click(dialog, "OK")
    assert (questions.asked, dialog.settings) == ([said], before)


def test_a_key_without_an_address_is_refused(
    open_settings: OpenSettings, questions: Questions
) -> None:
    dialog = open_settings(provider="custom", custom_api_keys=["some-key-1234"])
    click(dialog, "OK")
    assert "needs an endpoint URL" in questions.asked[0]
    find(dialog, ADDRESS).SetValue(TOGETHER)
    click(dialog, "OK")
    assert len(questions.asked) == 1
    assert dialog.settings["custom_base_url"] == TOGETHER


# The keys of a service.


@pytest.mark.parametrize(
    ("settings", "shown"),
    [
        ({}, ["From the environment variable GEMINI_API_KEY, ending 1234"]),
        ({"gemini_api_keys": ["saved-key-9876"]}, ["Key 1, ending 9876"]),
    ],
)
def test_a_key_in_the_environment_counts_until_one_is_saved(
    open_settings: OpenSettings,
    monkeypatch: pytest.MonkeyPatch,
    settings: dict[str, Any],
    shown: list[str],
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "secret-1234")
    assert keys(open_settings(**{"gemini_api_keys": [], **settings})) == shown


def test_choosing_a_known_address_shows_its_key(
    open_settings: OpenSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TOGETHER_API_KEY", "secret-1234")
    dialog = open_settings(provider="custom")
    assert keys(dialog) == []
    pick(dialog, "Endpoint preset:", "Together")
    assert keys(dialog) == ["From the environment variable TOGETHER_API_KEY, ending 1234"]


@pytest.mark.parametrize(
    ("typed", "result", "kept", "said"),
    [
        (" new-key-3333 ", wx.ID_OK, ["1111", "2222", "3333"], []),
        ("two-key-2222", wx.ID_OK, ["1111", "2222"], ["already Key 2, ending 2222 in the list"]),
        ("  ", wx.ID_OK, ["1111", "2222"], []),
        ("new-key-3333", wx.ID_CANCEL, ["1111", "2222"], []),
    ],
)
def test_adding_a_key(
    open_settings: OpenSettings,
    questions: Questions,
    monkeypatch: pytest.MonkeyPatch,
    typed: str,
    result: int,
    kept: list[str],
    said: list[str],
) -> None:
    dialog = open_settings(gemini_api_keys=["one-key-1111", "two-key-2222"])
    answers_with(monkeypatch, "TextEntryDialog", result, GetValue=typed)
    click(dialog, "Add a key")
    assert keys(dialog) == [f"Key {n}, ending {end}" for n, end in enumerate(kept, 1)]
    assert len(questions.asked) == len(said)
    assert all(words in asked for words, asked in zip(said, questions.asked, strict=True))


@pytest.mark.parametrize(
    ("typed", "result", "kept", "said"),
    [
        ("new-key-3333", wx.ID_OK, ["1111", "3333"], []),
        ("two-key-2222", wx.ID_OK, ["1111", "2222"], []),
        ("one-key-1111", wx.ID_OK, ["1111", "2222"], ["already Key 1, ending 1111 in the list"]),
        ("  ", wx.ID_OK, ["1111", "2222"], ["A key cannot be empty."]),
        ("new-key-3333", wx.ID_CANCEL, ["1111", "2222"], []),
    ],
)
def test_editing_a_key(
    open_settings: OpenSettings,
    questions: Questions,
    monkeypatch: pytest.MonkeyPatch,
    typed: str,
    result: int,
    kept: list[str],
    said: list[str],
) -> None:
    dialog = open_settings(gemini_api_keys=["one-key-1111", "two-key-2222"])
    find(dialog, KEYS).SetSelection(1)
    answers_with(monkeypatch, "TextEntryDialog", result, GetValue=typed)
    click(dialog, "Edit the selected key")
    assert keys(dialog) == [f"Key {n}, ending {end}" for n, end in enumerate(kept, 1)]
    assert len(questions.asked) == len(said)
    assert all(words in asked for words, asked in zip(said, questions.asked, strict=True))


def test_removing_a_key_asks_first_and_lands_on_the_next(
    open_settings: OpenSettings, questions: Questions
) -> None:
    dialog = open_settings(gemini_api_keys=["one-key-1111", "two-key-2222", "new-key-3333"])
    find(dialog, KEYS).SetSelection(1)
    questions.answers = [wx.NO, wx.YES]
    click(dialog, "Remove the selected key")
    assert len(keys(dialog)) == 3
    click(dialog, "Remove the selected key")
    assert questions.asked == ["Remove Key 2, ending 2222?"] * 2
    assert find(dialog, KEYS).GetStringSelection() == "Key 2, ending 3333"
    click(dialog, "OK")
    assert dialog.settings["gemini_api_keys"] == ["one-key-1111", "new-key-3333"]


@pytest.mark.parametrize("label", ["Edit the selected key", "Remove the selected key"])
def test_without_a_selected_key_it_says_so(
    open_settings: OpenSettings, questions: Questions, label: str
) -> None:
    click(open_settings(gemini_api_keys=[]), label)
    assert questions.asked == ["Choose a key from the list first."]


def test_a_key_from_the_environment_cannot_be_removed_here(
    open_settings: OpenSettings, questions: Questions, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "secret-1234")
    dialog = open_settings(gemini_api_keys=[])
    find(dialog, KEYS).SetSelection(0)
    click(dialog, "Remove the selected key")
    assert questions.asked == ["Choose a key from the list first."]


def test_the_number_of_keys_names_every_service_and_the_environment(
    open_settings: OpenSettings, questions: Questions, monkeypatch: pytest.MonkeyPatch
) -> None:
    click(open_settings(gemini_api_keys=[]), "How many keys are saved")
    monkeypatch.setenv("OPENAI_API_KEY", "secret-1234")
    dialog = open_settings(gemini_api_keys=["a", "b"], anthropic_api_keys=["c"])
    click(dialog, "How many keys are saved")
    assert questions.asked == [
        "Keys saved: none",
        "Keys saved: Gemini 2, Claude 1. Found in the environment: OPENAI_API_KEY",
    ]


def test_the_keys_can_be_tried(
    open_settings: OpenSettings, questions: Questions, internet: Internet
) -> None:
    internet.answers = [reply(body={"models": []}), refusal(403)]
    click(open_settings(gemini_api_keys=["one-key-1111", "two-key-2222"]), "Test these keys")
    assert len(internet.asked) >= 2
    assert "Key 1" in questions.asked[0]
    assert "Key 2" in questions.asked[0]


def test_the_models_come_from_the_service(
    open_settings: OpenSettings, questions: Questions, internet: Internet
) -> None:
    internet.answers = [reply(body={"data": [{"id": "new/model"}, {"id": "other/model"}]})]
    dialog = open_settings(
        provider="custom", custom_api_keys=["some-key-1234"], custom_base_url=TOGETHER
    )
    click(dialog, "Refresh model list")
    assert internet.asked[0][0].startswith(TOGETHER)
    assert list(find(dialog, MODEL).GetStrings()) == ["new/model", "other/model"]
    assert find(dialog, MODEL).GetValue() == "new/model"
    assert questions.asked[0].startswith("Found 2 models for this service.")


def test_without_a_key_there_are_no_models_to_ask_for(
    open_settings: OpenSettings, questions: Questions, internet: Internet
) -> None:
    dialog = open_settings(gemini_api_keys=[])
    model = find(dialog, MODEL).GetValue()
    click(dialog, "Refresh model list")
    assert (len(questions.asked), internet.asked) == (1, [])
    assert find(dialog, MODEL).GetValue() == model


SEE, ASKING = "Check that this model can see", "Asking the model"


@pytest.mark.parametrize(
    ("model", "outcome", "said"),
    [
        ("gemini-4-hydrogen", True, "gemini-4-hydrogen can see: it read a number from a picture."),
        (
            "gemini-9",
            True,
            "gemini-9 can see: it read a number from a picture. "
            "How well it tells a story was never tried.",
        ),
        ("gemini-9", False, "gemini-9 did not read the number in a picture"),
        ("gemini-9", ApiError("No quota."), "gemini-9 did not answer, so it is not known"),
    ],
)
def test_the_model_can_be_tried(
    open_settings: OpenSettings,
    questions: Questions,
    threads: Threads,
    monkeypatch: pytest.MonkeyPatch,
    model: str,
    outcome: bool | Exception,
    said: str,
) -> None:
    """With what is in the window now, before it is saved."""
    asked: list[Any] = []

    def can_see(settings: dict[str, Any]) -> bool:
        asked.append((settings["gemini_model"], settings["gemini_api_keys"]))
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(sight, "can_see", can_see)
    dialog = open_settings(gemini_api_keys=["one-key-1111"])
    find(dialog, MODEL).SetValue(model)
    click(dialog, SEE)
    click(dialog, ASKING)  # pressed again it goes on waiting
    assert (len(threads.alive), questions.asked) == (1, [])
    threads.work()
    assert asked == [(model, ["one-key-1111"])]
    assert questions.asked[0].startswith(said)
    assert find(dialog, SEE)


def test_who_closes_the_window_hears_nothing_of_the_test(
    open_settings: OpenSettings,
    questions: Questions,
    threads: Threads,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(sight, "can_see", lambda _settings: True)
    dialog = open_settings(gemini_api_keys=["one-key-1111"])
    click(dialog, SEE)
    dialog.closed = True
    threads.work()
    assert questions.asked == []


# The character bank.


def saved_series() -> list[str]:
    return [summary["name"] for summary in series.list_series()]


@pytest.fixture
def two_series(app_data: object) -> None:
    for name in ("Other", "Walking Deed"):
        series.save_series(series.blank_series(name))


@pytest.mark.usefixtures("two_series")
@pytest.mark.parametrize(
    ("typed", "names", "said"),
    [
        (" Walking Dead ", ["Other", "Walking Dead"], []),
        ("other", ["Other", "Walking Deed"], ["other is already here."]),
        ("  ", ["Other", "Walking Deed"], []),
    ],
)
def test_renaming_a_series(
    open_settings: OpenSettings,
    questions: Questions,
    monkeypatch: pytest.MonkeyPatch,
    typed: str,
    names: list[str],
    said: list[str],
) -> None:
    dialog = open_settings()
    find(dialog, SERIES).SetSelection(1)
    answers_with(monkeypatch, "TextEntryDialog", wx.ID_OK, GetValue=typed)
    click(dialog, "Rename the selected series")
    assert (saved_series(), questions.asked) == (names, said)


@pytest.mark.usefixtures("two_series")
@pytest.mark.parametrize(
    ("typed", "result", "names", "said"),
    [
        (" Riverside ", wx.ID_OK, ["Other", "Riverside", "Walking Deed"], []),
        ("OTHER", wx.ID_OK, ["Other", "Walking Deed"], ["OTHER is already here."]),
        ("Riverside", wx.ID_CANCEL, ["Other", "Walking Deed"], []),
    ],
)
def test_adding_a_series(
    open_settings: OpenSettings,
    questions: Questions,
    monkeypatch: pytest.MonkeyPatch,
    typed: str,
    result: int,
    names: list[str],
    said: list[str],
) -> None:
    dialog = open_settings()
    answers_with(monkeypatch, "TextEntryDialog", result, GetValue=typed)
    click(dialog, "Add a series")
    assert (saved_series(), questions.asked) == (names, said)
    if len(names) == 3:
        selected = find(dialog, SERIES).GetStringSelection()
        assert selected == "Riverside, 0 characters, 0 pictures"


@pytest.mark.usefixtures("two_series")
def test_removing_a_series_asks_first(open_settings: OpenSettings, questions: Questions) -> None:
    dialog = open_settings()
    find(dialog, SERIES).SetSelection(1)
    questions.answers = [wx.NO, wx.YES]
    click(dialog, "Remove the selected series")
    assert saved_series() == ["Other", "Walking Deed"]
    click(dialog, "Remove the selected series")
    assert saved_series() == ["Other"]
    assert "Remove the character bank for Walking Deed?" in questions.asked[0]


@pytest.mark.usefixtures("two_series")
def test_the_characters_and_books_of_a_series_open(
    open_settings: OpenSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    opened: list[tuple[str, str]] = []

    def characters(dialog: Any) -> int:
        opened.append(("characters", dialog.record["name"]))
        record = series.load_series("Other")
        series.set_character(record, "Ann", "Red hair.")
        series.save_series(record)
        return int(wx.ID_OK)

    def books(dialog: Any) -> int:
        opened.append(("books", dialog.series_name))
        return int(wx.ID_OK)

    monkeypatch.setattr(bank_windows.CharactersDialog, "ShowModal", characters)
    monkeypatch.setattr(bank_windows.BooksDialog, "ShowModal", books)
    dialog = open_settings()
    find(dialog, SERIES).SetSelection(0)
    click(dialog, "Characters in the selected series")
    assert find(dialog, SERIES).GetStringSelection() == "Other, 1 character, 0 pictures"
    click(dialog, "Books in the selected series")
    assert opened == [("characters", "Other"), ("books", "Other")]


@pytest.mark.parametrize(
    "label",
    ["Characters in", "Books in", "Rename the selected series", "Remove the selected series"],
)
def test_without_a_selected_series_it_says_so(
    open_settings: OpenSettings, questions: Questions, label: str
) -> None:
    click(open_settings(), label)
    assert questions.asked == ["Choose a series from the list first."]


def test_renaming_a_series_takes_its_books_along(
    open_settings: OpenSettings, make_book: MakeBook, monkeypatch: pytest.MonkeyPatch
) -> None:
    series.save_series(series.blank_series("Old"))
    make_book("A", series="Old")
    dialog = open_settings()
    find(dialog, SERIES).SetSelection(0)
    answers_with(monkeypatch, "TextEntryDialog", wx.ID_OK, GetValue="New")
    click(dialog, "Rename the selected series")
    assert [book.series for book in books_on_disk()] == ["New"]


# The log.


def test_the_folder_with_the_logs_opens_or_is_named(
    open_settings: OpenSettings, questions: Questions, monkeypatch: pytest.MonkeyPatch
) -> None:
    opened: list[str] = []
    monkeypatch.setattr(os, "startfile", lambda folder: opened.append(str(folder)))
    click(open_settings(), "Open the log folder")
    assert (opened, questions.asked) == ([str(diagnostics.logs_dir())], [])

    def refuse(_folder: str) -> None:
        raise OSError("no Explorer")

    monkeypatch.setattr(os, "startfile", refuse)
    click(open_settings(), "Open the log folder")
    assert questions.asked == [f"The logs are in {diagnostics.logs_dir()}"]


def test_what_has_to_change_comes_to_the_front(
    open_settings: OpenSettings, questions: Questions
) -> None:
    """The focus went to a field on a page that was not shown, where typing does nothing."""
    dialog = open_settings()
    tabs = find(dialog, PAGES).GetParent().GetParent()
    tabs.SetSelection(1)
    find(dialog, PAGES).SetValue("0")
    click(dialog, "OK")
    assert tabs.GetSelection() == 0


@pytest.mark.usefixtures("two_series")
@pytest.mark.parametrize("label", ["Rename the selected", "Remove the selected series"])
def test_a_series_that_is_read_is_left_alone(
    open_settings: OpenSettings, make_book: MakeBook, questions: Questions, label: str
) -> None:
    """The run would make the old one again."""
    jobs.registry.start(make_book("A", series="Other"))
    try:
        dialog = open_settings()
        find(dialog, SERIES).SetSelection(0)
        click(dialog, label)
    finally:
        jobs.registry.finish()
    assert saved_series() == ["Other", "Walking Deed"]
    assert questions.asked[0].startswith("'A' is being processed right now and adds to")
