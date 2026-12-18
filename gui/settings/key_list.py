"""The API keys of the service that is chosen.

A list with buttons instead of a text field: ten keys in one field cannot be told apart
by ear, and whoever deletes one there easily damages the next. A line gives the place of
a key and its last four characters, as messages about a key do.
"""

from typing import TYPE_CHECKING

import wx

from core.services import api_keys, catalog, connect
from core.texts import tr
from gui.fields import button, labelled
from gui.messages import ask, ask_text, tell

if TYPE_CHECKING:
    from .service import ServicePage


class KeyList:
    """Each change lands on a line of the list, so the reader hears what came of it."""

    def __init__(self, page: "ServicePage", sizer: wx.Sizer) -> None:
        self.page = page
        self.list = labelled(
            page,
            sizer,
            tr("settings-api-keys-service-when"),
            lambda parent: wx.ListBox(parent, size=(-1, 90), style=wx.LB_SINGLE),
        )
        self.add_button = button(page, tr("settings-add-key"), self.add)
        edit_button = button(page, tr("settings-edit-selected-key"), self.edit)
        remove_button = button(page, tr("settings-remove-selected-key"), self.remove)
        self.count_button = button(page, tr("settings-how-many-keys-saved"), self.count)
        self.test_button = button(page, tr("settings-test-these-keys"), self.test)
        for each in (
            self.add_button,
            edit_button,
            remove_button,
            self.count_button,
            self.test_button,
        ):
            sizer.Add(each, 0, wx.LEFT | wx.BOTTOM, 6)

    @property
    def keys(self) -> list[str]:
        return self.page.current.keys

    def show(self, select: int | None = None) -> None:
        lines = [api_keys.describe(place, key) for place, key in enumerate(self.keys, 1)]
        self.list.Set(lines or self._from_environment())
        if self.keys and select is not None:
            self.list.SetSelection(min(select, len(self.keys) - 1))

    def _from_environment(self) -> list[str]:
        """The line for a key that is not saved here but was found in the environment."""
        name, address = self.page.name, self.page.current.address
        key = api_keys.from_environment(name, address)
        if not key:
            return []
        ending = tr("settings-ending", end=key[-4:]) if len(key) >= 8 else ""
        variable = catalog.key_variable(name, address)
        return [tr("settings-from-environment-variable", key_variable=variable, ending=ending)]

    def add(self) -> None:
        title = tr("settings-add-key-title")
        key = ask_text(self.page.TopLevelParent, tr("settings-paste-key"), title)
        if not key:
            self.add_button.SetFocus()
            return
        if not self._is_there(key, title):
            self.keys.append(key)
            self.show(select=len(self.keys) - 1)
        self.list.SetFocus()

    def edit(self) -> None:
        title = tr("settings-edit-key")
        place = self._selected(title)
        if place is None:
            return
        window = self.page.TopLevelParent
        key = ask_text(window, tr("settings-edit-key-label"), title, self.keys[place])
        if key == "":
            tell(window, tr("settings-key-cannot-empty-use"), title)
        elif key and key != self.keys[place] and not self._is_there(key, title):
            self.keys[place] = key
            self.show(select=place)
        self.list.SetFocus()

    def remove(self) -> None:
        title = tr("settings-remove-key")
        place = self._selected(title)
        if place is None:
            return
        described = api_keys.describe(place + 1, self.keys[place])
        if ask(self.page.TopLevelParent, tr("settings-remove", described=described), title):
            del self.keys[place]
            self.show(select=place)
        self.list.SetFocus()

    def _selected(self, title: str) -> int | None:
        """The place of the selected key. None, after saying so, without one."""
        place = int(self.list.GetSelection())
        if 0 <= place < len(self.keys):  # a line about the environment is no key
            return place
        tell(self.page.TopLevelParent, tr("settings-choose-key-from-list"), title)
        self.list.SetFocus()
        return None

    def _is_there(self, key: str, title: str) -> bool:
        """True, after saying where, when the list has this key already."""
        if key not in self.keys:
            return False
        described = api_keys.describe(self.keys.index(key) + 1, key)
        said = tr("settings-key-already-list", describe=described)
        tell(self.page.TopLevelParent, said, title)
        return True

    def count(self) -> None:
        """Say how many keys each service has, here and in the environment."""
        saved, outside = [], []
        for name, filled_in in self.page.filled_in.items():
            if filled_in.keys:
                saved.append(f"{catalog.SERVICES[name].label.split()[0]} {len(filled_in.keys)}")
            if api_keys.from_environment(name, filled_in.address):
                outside.append(catalog.key_variable(name, filled_in.address))
        text = ", ".join(saved) or tr("settings-none")
        if outside:
            text = tr("settings-found-environment", saved=text, join=", ".join(outside))
        tell(
            self.page.TopLevelParent,
            tr("settings-keys-saved", counts_text=text),
            tr("settings-keys-saved-title"),
        )
        self.count_button.SetFocus()

    def test(self) -> None:
        """Try every key by asking for the list of models, which costs nothing."""
        self.page.keep()
        name, address = self.page.name, self.page.current.address
        with wx.BusyCursor():
            results = connect.check_keys(name, api_keys.usable(name, self.keys, address), address)
        tell(
            self.page.TopLevelParent,
            connect.describe_key_check(results),
            tr("settings-test-these-keys-title"),
        )
        self.test_button.SetFocus()
