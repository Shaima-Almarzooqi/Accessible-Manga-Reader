"""The page about how books are written and shown, the log and updates."""

import os
from typing import Any

import wx

from core import diagnostics, languages
from core.texts import tr
from gui.fields import OneOf, button, labelled
from gui.messages import tell
from gui.reading_options import STYLE_LABELS

VERBOSITY = {
    "concise": tr("settings-concise"),
    "detailed": tr("settings-detailed"),
    "extensive": tr("settings-extensive-maximum-detail"),
}
COMIC_TYPES = {
    "manga": tr("settings-manga-japanese-right-left"),
    "manhwa": tr("settings-manhwa-or-manhua-korean"),
    "webtoon": tr("settings-webtoon-vertical-scroll"),
    "western": tr("settings-western-comic-left-right"),
}
READER_VIEWS = {
    "book": tr("settings-entire-book-as-document"),
    "page": tr("settings-page-at-time"),
    "panel": tr("settings-panel-at-time"),
}


class GeneralPage(wx.Panel):
    def __init__(self, notebook: wx.Notebook, settings: dict[str, Any]) -> None:
        super().__init__(notebook)
        self._settings = settings
        self._sizer = wx.BoxSizer(wx.VERTICAL)
        self._boxes: dict[str, wx.CheckBox] = {}

        self.language = labelled(
            self,
            self._sizer,
            tr("settings-output-language-choose-or"),
            lambda page: wx.ComboBox(
                page,
                value=settings["output_language"],
                choices=languages.OFFERED,
                style=wx.CB_DROPDOWN,
            ),
        )
        self.style = self._one_of("script_style", tr("settings-new-books-are-told"), STYLE_LABELS)
        self.verbosity = self._one_of("verbosity", tr("settings-verbosity"), VERBOSITY)
        self.comic_type = self._one_of("comic_type", tr("settings-comic-type"), COMIC_TYPES)
        self.comic_type.Bind(wx.EVT_CHOICE, self._on_comic_type)
        # The field shows the instructions of the type that is chosen; each has its own.
        self._instructions = {**dict.fromkeys(COMIC_TYPES, ""), **settings["custom_prompts"]}
        self._shown_type = self.comic_type.value
        self.instructions = labelled(
            self,
            self._sizer,
            tr("settings-custom-instructions-comic-type"),
            lambda page: wx.TextCtrl(page, style=wx.TE_MULTILINE, size=(-1, 70)),
        )
        self.instructions.SetValue(self._instructions[self._shown_type])
        self.reader_view = self._one_of("reader_view", tr("settings-reader-displays"), READER_VIEWS)

        self._box("check_stories", tr("settings-check-stories"))
        self._box("show_reading_options", tr("settings-show-reading-options-before"))
        self._box("show_panel_labels", tr("settings-show-panel-numbers-positions"))
        self._box("converted_pages_one_page", tr("settings-show-page-at-time"))
        self._box("detailed_log", tr("settings-save-detailed-log"))
        self.logs = button(self, tr("settings-open-log-folder"), self.open_logs)
        self._sizer.Add(self.logs, 0, wx.LEFT | wx.BOTTOM, 6)
        self._box("check_updates_on_start", tr("settings-check-updates-when-app"))
        self._box("include_beta_updates", tr("settings-include-beta-versions"))
        self.SetSizer(self._sizer)

    def _one_of(self, setting: str, label: str, labels: dict[str, str]) -> OneOf:
        return labelled(
            self, self._sizer, label, lambda page: OneOf(page, labels, self._settings[setting])
        )

    def _box(self, setting: str, label: str) -> None:
        box = wx.CheckBox(self, label=label)
        box.SetValue(self._settings[setting])
        self._sizer.Add(box, 0, wx.ALL, 6)
        self._boxes[setting] = box

    def _keep_instructions(self) -> None:
        self._instructions[self._shown_type] = self.instructions.GetValue().strip()

    def _on_comic_type(self, _event: wx.CommandEvent) -> None:
        self._keep_instructions()
        self._shown_type = self.comic_type.value
        self.instructions.SetValue(self._instructions[self._shown_type])

    def open_logs(self) -> None:
        folder = diagnostics.logs_dir()
        try:
            os.startfile(folder)
        except OSError:
            tell(self.TopLevelParent, tr("settings-logs", folder=folder), tr("settings-log-folder"))
        self.logs.SetFocus()

    def save(self, settings: dict[str, Any]) -> None:
        self._keep_instructions()
        settings |= {
            "output_language": self.language.GetValue().strip() or "English",
            "script_style": self.style.value,
            "verbosity": self.verbosity.value,
            "comic_type": self.comic_type.value,
            "custom_prompts": self._instructions,
            "reader_view": self.reader_view.value,
        }
        settings |= {setting: box.GetValue() for setting, box in self._boxes.items()}
