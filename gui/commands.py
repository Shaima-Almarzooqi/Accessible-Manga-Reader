"""Commands, and the menus made of them."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass

import wx


@dataclass(frozen=True)
class Command:
    """Something the reader can do, as an item of a menu."""

    label: str
    run: Callable[[], object]
    keys: str = ""
    explained: str = ""
    id: int = wx.ID_ANY
    # An item with a tick, of which a screen reader says whether it is checked: wx.ITEM_CHECK,
    # or wx.ITEM_RADIO for one of several.
    kind: int = wx.ITEM_NORMAL
    ticked: Callable[[], bool] | None = None
    enabled: Callable[[], bool] | None = None


@dataclass(frozen=True)
class Submenu:
    label: str
    build: Callable[[], wx.Menu]
    explained: str = ""


LINE = None
Entry = Command | Submenu | None


def append(menu: wx.Menu, entry: Entry, window: wx.Window) -> wx.MenuItem:
    """Add an item that does its work in this window."""
    if entry is None:
        return menu.AppendSeparator()
    if isinstance(entry, Submenu):
        return menu.AppendSubMenu(entry.build(), entry.label, entry.explained)
    label = f"{entry.label}\t{entry.keys}" if entry.keys else entry.label
    item = menu.Append(entry.id, label, entry.explained, entry.kind)
    _show_state(item, entry)
    window.Bind(wx.EVT_MENU, lambda _event: entry.run(), item)
    return item


def _show_state(item: wx.MenuItem, command: Command) -> None:
    if command.ticked:
        item.Check(command.ticked())
    if command.enabled:
        item.Enable(command.enabled())


class MenuBar(wx.MenuBar):
    """The menu bar of a window.

    What is ticked or enabled changes without the menu knowing, so it is asked for when a
    menu opens. Call refresh for a change that decides whether a shortcut works.
    """

    def __init__(self, window: wx.Frame, menus: Iterable[tuple[str, Iterable[Entry]]]) -> None:
        super().__init__()
        self._items: list[tuple[wx.MenuItem, Command]] = []
        for label, entries in menus:
            menu = wx.Menu()
            for entry in entries:
                item = append(menu, entry, window)
                if isinstance(entry, Command):
                    self._items.append((item, entry))
            self.Append(menu, label)
        window.SetMenuBar(self)
        window.Bind(wx.EVT_MENU_OPEN, self._on_open)

    def refresh(self) -> None:
        for item, command in self._items:
            _show_state(item, command)

    def _on_open(self, event: wx.MenuEvent) -> None:
        self.refresh()
        event.Skip()
