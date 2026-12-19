"""The page about the AI service: which one, with which model and keys, and how fast."""

from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from typing import Any

import wx

from core.services import api_keys, catalog, connect
from core.services.errors import ApiError
from core.texts import tr
from gui.fields import OneOf, button, labelled
from gui.messages import complain, tell

from .key_list import KeyList
from .model_test import ModelTest


@dataclass
class FilledIn:
    """What is filled in for one service. Each keeps its own, so switching loses nothing."""

    keys: list[str]
    model: str
    models: list[str]
    address: str


class ServicePage(wx.Panel):
    def __init__(self, notebook: wx.Notebook, settings: dict[str, Any]) -> None:
        super().__init__(notebook)
        self.notebook = notebook
        self.filled_in = {
            name: FilledIn(
                keys=list(settings[f"{name}_api_keys"]),
                model=settings[f"{name}_model"],
                models=catalog.suggested(name, settings.get(f"{name}_base_url", "")),
                address=settings.get(f"{name}_base_url", ""),
            )
            for name, service in catalog.SERVICES.items()
        }
        sizer = wx.BoxSizer(wx.VERTICAL)
        labels = {name: service.label for name, service in catalog.SERVICES.items()}
        self.service = labelled(
            self,
            sizer,
            tr("settings-ai-service"),
            lambda page: OneOf(page, labels, settings["provider"]),
        )
        self.service.Bind(wx.EVT_CHOICE, self._on_service)
        self.name = self.service.value

        self.address = labelled(
            self, sizer, tr("settings-endpoint-url-only-openai"), lambda page: wx.TextCtrl(page)
        )
        known = {"": tr("settings-choose-fill-url")}
        known |= {place.url: place.name for place in catalog.SERVICES["custom"].addresses}
        self.known_address = labelled(
            self, sizer, tr("settings-endpoint-preset"), lambda page: OneOf(page, known, "")
        )
        self.known_address.Bind(wx.EVT_CHOICE, self._on_known_address)

        self.model = labelled(
            self,
            sizer,
            tr("settings-model"),
            lambda page: wx.ComboBox(page, style=wx.CB_DROPDOWN),
        )
        refresh = button(self, tr("settings-refresh-model-list-from"), self.refresh_models)
        sizer.Add(refresh, 0, wx.LEFT | wx.BOTTOM, 6)
        self.settings = settings
        sizer.Add(ModelTest(self, self._as_they_stand).button, 0, wx.LEFT | wx.BOTTOM, 6)
        self.key_list = KeyList(self, sizer)
        self.pages = labelled(
            self,
            sizer,
            tr("settings-pages-per-request"),
            lambda page: wx.TextCtrl(page, value=str(settings["pages_per_request"])),
        )
        self.delay = labelled(
            self,
            sizer,
            tr("settings-delay-between-requests-seconds"),
            lambda page: wx.TextCtrl(page, value=str(settings["request_delay_seconds"])),
        )
        paces = {
            "": tr("settings-pace-usual"),
            "faster": tr("settings-pace-faster"),
            "cheaper": tr("settings-pace-cheaper"),
        }
        self.pace = labelled(
            self, sizer, tr("settings-pace"), lambda page: OneOf(page, paces, settings["pace"])
        )
        self.SetSizer(sizer)
        self._show()

    # One service at a time.

    @property
    def current(self) -> FilledIn:
        return self.filled_in[self.name]

    @property
    def needs_address(self) -> bool:
        return catalog.SERVICES[self.name].needs_address

    def _show(self) -> None:
        current = self.current
        self._show_models()
        self.key_list.show(select=0)
        self.address.SetValue(current.address)
        self.address.Enable(self.needs_address)
        self.known_address.Enable(self.needs_address)
        self.known_address.SetSelection(0)

    def _show_models(self) -> None:
        label = partial(catalog.model_label, self.name)
        self.model.Set([label(model) for model in self.current.models])
        self.model.SetValue(label(self.current.model))

    def keep(self) -> None:
        """Put the model and the address with their service. The key list does so by itself."""
        model = catalog.model_from_label(self.model.GetValue())
        if model:
            self.current.model = model
        if self.needs_address:
            self.current.address = self.address.GetValue().strip()

    def _on_service(self, _event: wx.CommandEvent) -> None:
        self.keep()
        self.name = self.service.value
        self._show()

    def _on_known_address(self, _event: wx.CommandEvent) -> None:
        if self.known_address.value:
            self.address.SetValue(self.known_address.value)
            # The address decides in which environment variable the key is looked for, and
            # which models there are.
            self.keep()
            current = self.current
            current.models = catalog.suggested(self.name, current.address)
            if current.models and current.model not in current.models:
                current.model = current.models[0]
            self._show_models()
            self.key_list.show()

    def _as_they_stand(self) -> dict[str, Any]:
        """The settings with the service, model and keys of this moment."""
        self.keep()
        return {
            **self.settings,
            "provider": self.name,
            f"{self.name}_api_keys": list(self.current.keys),
            f"{self.name}_model": self.current.model,
            f"{self.name}_base_url": self.current.address,
            "pace": "",
        }

    def refresh_models(self) -> None:
        self.keep()
        current, title = self.current, tr("settings-refresh-model-list")
        keys = api_keys.usable(self.name, current.keys, current.address)
        try:
            with wx.BusyCursor():
                current.models = connect.fetch_models(
                    self.name, keys[0] if keys else "", current.address
                )
        except ApiError as error:
            complain(self.TopLevelParent, str(error), title)
            return
        if current.model not in current.models:
            current.model = current.models[0]
        self._show()
        found = tr("settings-found-models-service-model", models=len(current.models))
        tell(self.TopLevelParent, found, title)
        self.model.SetFocus()

    # OK.

    def save(self, settings: dict[str, Any]) -> bool:
        """Put everything in the settings. False, after saying why, when something is wrong."""
        pages = self._number(self.pages, tr("settings-pages-per-request-title"), int, 1, 20)
        if pages is None:
            return False
        delay = self._number(self.delay, tr("settings-delay-between-requests"), float, 0, 120)
        if delay is None:
            return False
        self.keep()
        self._renew_models()
        if self.needs_address and self.current.keys and not self.current.address:
            complain(
                self.TopLevelParent,
                tr("settings-service-needs-endpoint-url"),
                tr("settings-settings"),
            )
            self._go_to(self.address)
            return False
        settings |= {
            "provider": self.name,
            "pages_per_request": pages,
            "request_delay_seconds": delay,
            "pace": self.pace.value,
        }
        for name, filled_in in self.filled_in.items():
            service = catalog.SERVICES[name]
            settings[f"{name}_api_keys"] = filled_in.keys
            settings[f"{name}_model"] = filled_in.model or next(iter(service.models.suggested), "")
            if service.needs_address:
                settings[f"{name}_base_url"] = filled_in.address
        return True

    def _renew_models(self) -> None:
        """As the app does with a model it finds in the settings, but here somebody chose it."""
        said = []
        for name, filled_in in self.filled_in.items():
            old = filled_in.model
            if new := catalog.SERVICES[name].models.retired.get(old):
                filled_in.model = new
                said.append(tr("settings-model-renewed", old=old, new=new))
        if said:
            tell(self.TopLevelParent, "\n".join(said), tr("settings-settings"))

    def _number[Number: (int, float)](
        self,
        field: wx.TextCtrl,
        name: str,
        kind: Callable[[str], Number],
        lowest: int,
        highest: int,
    ) -> Number | None:
        """The number in a field. None, after saying what it has to be, when it is not one."""
        try:
            number = kind(field.GetValue())
        except ValueError:
            number = None
        if number is not None and lowest <= number <= highest:
            return number
        complain(
            self.TopLevelParent,
            tr("settings-must-number-between", name=name, minimum=lowest, maximum=highest),
            tr("settings-settings"),
        )
        self._go_to(field)
        field.SelectAll()
        return None

    def _go_to(self, field: wx.TextCtrl) -> None:
        """The reader may have pressed OK on another page."""
        self.notebook.SetSelection(self.notebook.FindPage(self))
        field.SetFocus()
