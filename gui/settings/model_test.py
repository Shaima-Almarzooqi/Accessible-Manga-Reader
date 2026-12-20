"""Trying the model that was chosen: can it see, and was it ever tried on a story."""

import threading
from collections.abc import Callable
from typing import Any

import wx

from core import diagnostics
from core.services import catalog, sight
from core.texts import tr
from gui.bases import Dialog, post
from gui.fields import button
from gui.messages import tell


class ModelTest:
    """A button that asks the model one thing. That can take as long as it wants to think."""

    def __init__(self, page: wx.Panel, chosen: Callable[[], dict[str, Any]]) -> None:
        """chosen: the settings as they stand in the window."""
        window = page.TopLevelParent
        assert isinstance(window, Dialog)
        self.window, self.chosen = window, chosen
        self.button = button(page, tr("settings-test-model"), self.start)
        self._busy = False

    def start(self) -> None:
        if self._busy:
            return
        self._busy = True
        self.button.SetLabel(tr("settings-testing-model"))
        threading.Thread(target=self._ask, args=(self.chosen(),), daemon=True).start()

    def _ask(self, settings: dict[str, Any]) -> None:
        """On the thread."""
        service = settings["provider"]
        model = settings[f"{service}_model"]
        try:
            sees = sight.can_see(settings)
        except Exception as error:  # noqa: BLE001 whatever it was, the reader is waiting
            diagnostics.failure("settings", "model not tested", error)
            said = tr("settings-model-no-answer", model=model, error=error)
        else:
            said = tr("settings-model-sees" if sees else "settings-model-blind", model=model)
            if sees and not catalog.was_tried(service, model):
                said = f"{said} {tr('settings-model-never-tried')}"
        post(self.window, self._on_answer, said)

    def _on_answer(self, said: str) -> None:
        self._busy = False
        self.button.SetLabel(tr("settings-test-model"))
        tell(self.window, said, tr("settings-test-model-title"))
