from typing import Any

import pytest
import wx

from tests.conftest import MakeBook, items_in_the_bar

from .conftest import OpenApp


def context_menu(frame: Any, monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, bool]]:
    """What the context menu offers, and whether it can be chosen."""
    shown: list[tuple[str, bool]] = []

    def pop_up(_list: Any, menu: Any) -> None:
        shown.extend(
            (item.GetItemLabelText(), item.IsEnabled())
            for item in menu.GetMenuItems()
            if not item.IsSeparator()
        )

    monkeypatch.setattr(wx.ListBox, "PopupMenu", pop_up)
    frame.book_list.ProcessEvent(wx.ContextMenuEvent(wx.wxEVT_CONTEXT_MENU))
    return shown


def test_the_context_menu_fits_what_is_selected(
    open_app: OpenApp, make_book: MakeBook, monkeypatch: pytest.MonkeyPatch
) -> None:
    make_book("Done", pages=1, read=1)
    make_book("Half", pages=2, read=1)
    make_book("New")
    rest = [
        "Reading options...",
        "Character bank for this series...",
        "Reprocess pages...",
        "Export",
        "Move up",
        "Move down",
        "Mark as finished reading",
        "Rename...",
        "Delete...",
    ]
    done = context_menu(open_app("Done"), monkeypatch)
    assert [label for label, _ in done] == ["Read", *rest]
    half = context_menu(open_app("Half"), monkeypatch)
    assert [label for label, _ in half] == ["Read", "Resume processing", *rest]
    new = context_menu(open_app("New"), monkeypatch)
    assert new[:2] == [("Read", False), ("Process", True)]
    several = context_menu(open_app("Done", "New"), monkeypatch)
    assert several == [("Delete these 2 items...", True)]
    assert context_menu(open_app(), monkeypatch) == []


def test_the_menu_of_a_book_shows_no_shortcuts(
    open_app: OpenApp, make_book: MakeBook, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Read out after every item there, they would only be in the way."""
    make_book("A")
    labels: list[str] = []
    monkeypatch.setattr(
        wx.ListBox,
        "PopupMenu",
        lambda _list, menu: labels.extend(item.GetItemLabel() for item in menu.GetMenuItems()),
    )
    open_app("A").book_list.ProcessEvent(wx.ContextMenuEvent(wx.wxEVT_CONTEXT_MENU))
    assert "Re&name..." in labels
    assert not any("\t" in label for label in labels)


def test_windows_understands_every_shortcut(open_app: OpenApp) -> None:
    """One it does not know is shown in the menu and does nothing."""
    shortcuts = [item for item in items_in_the_bar(open_app()) if "\t" in item.GetItemLabel()]
    assert shortcuts
    for item in shortcuts:
        assert item.GetAccel(), item.GetItemLabel()


def test_no_shortcut_is_for_two_things(open_app: OpenApp) -> None:
    labels = [item.GetItemLabel() for item in items_in_the_bar(open_app())]
    shortcuts = [label.split("\t")[1] for label in labels if "\t" in label]
    assert len(shortcuts) == len(set(shortcuts))
