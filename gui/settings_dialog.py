"""Settings dialog, organized into two categories via a tab control:

  AI engine: service, model (with live Refresh from the service's own
             model-list endpoint), API key, pages per request, delay.
  General:   output language, verbosity, reading direction, reader view.

Accessibility notes that shape this file:
  - Every control is created immediately after its StaticText label,
    with the same parent, so screen readers associate labels correctly.
  - Numeric fields are plain TextCtrls (validated on OK) because spin
    controls are unreliably labeled by screen readers on Windows.
  - OK/Cancel are children of the dialog itself; OK is the default
    button so Enter activates it anywhere in the dialog, and Escape
    cancels via the standard escape ID plus a char hook for safety.
  - Switching the AI service swaps the model list and key list in
    place; per-service keys and models are all preserved.
  - API keys live in a list with Add and Remove buttons rather than a
    text box. Ten keys in one box cannot be told apart by ear, and
    deleting one by hand risks damaging the key on the line above.
    Each entry names its position and last four characters, which is
    what the key test and the quota messages report by.
"""

import os

import wx

from core import diagnostics, languages, library, series
from core.services import api_keys, catalog, connect
from core.services.errors import ApiError
from core.texts import tr

from . import character_bank
from . import keys as keyhelp


def add_labeled(parent, sizer, label_text, control_factory):
    """Create label + control in the order screen readers require."""
    row = wx.BoxSizer(wx.HORIZONTAL)
    label = wx.StaticText(parent, label=label_text)
    control = control_factory(parent)
    row.Add(label, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
    row.Add(control, 1, wx.EXPAND)
    sizer.Add(row, 0, wx.EXPAND | wx.ALL, 6)
    return control


class SettingsDialog(wx.Dialog):
    def __init__(self, parent, settings):
        super().__init__(parent, title=tr("settings-settings"))
        self.settings = dict(settings)

        # Working copy of each service's key and model, so switching the
        # service in the dialog never loses what was typed.
        self.service_state = {
            key: {
                "api_keys": list(self.settings["%s_api_keys" % key]),
                "model": self.settings["%s_model" % key],
                "models": list(catalog.SERVICES[key].models.suggested),
                "base_url": self.settings.get("%s_base_url" % key, ""),
            }
            for key in catalog.SERVICES
        }
        self.current_service = self.settings["provider"]
        if self.current_service not in self.service_state:
            self.current_service = "gemini"

        main_sizer = wx.BoxSizer(wx.VERTICAL)
        self.notebook = wx.Notebook(self)
        main_sizer.Add(self.notebook, 1, wx.EXPAND | wx.ALL, 8)

        # ----- AI engine tab ---------------------------------------------
        ai_panel = wx.Panel(self.notebook)
        ai_sizer = wx.BoxSizer(wx.VERTICAL)

        self.service = add_labeled(
            ai_panel,
            ai_sizer,
            tr("settings-ai-service"),
            lambda p: wx.Choice(
                p, choices=[service.label for service in catalog.SERVICES.values()]
            ),
        )
        service_keys = [key for key in catalog.SERVICES]
        self.service.SetSelection(service_keys.index(self.current_service))
        self.service.Bind(wx.EVT_CHOICE, self.on_service_changed)

        self.base_url = add_labeled(
            ai_panel,
            ai_sizer,
            tr("settings-endpoint-url-only-openai"),
            lambda p: wx.TextCtrl(p),
        )

        self.preset = add_labeled(
            ai_panel,
            ai_sizer,
            tr("settings-endpoint-preset"),
            lambda p: wx.Choice(
                p,
                choices=[tr("settings-choose-fill-url")]
                + [address.name for address in catalog.SERVICES["custom"].addresses],
            ),
        )
        self.preset.SetSelection(0)
        self.preset.Bind(wx.EVT_CHOICE, self.on_preset_chosen)

        self.model = add_labeled(
            ai_panel, ai_sizer, tr("settings-model"), lambda p: wx.ComboBox(p, style=wx.CB_DROPDOWN)
        )

        self.refresh_button = wx.Button(ai_panel, label=tr("settings-refresh-model-list-from"))
        self.refresh_button.Bind(wx.EVT_BUTTON, self.on_refresh_models)
        ai_sizer.Add(self.refresh_button, 0, wx.LEFT | wx.BOTTOM, 6)

        self.api_keys = add_labeled(
            ai_panel,
            ai_sizer,
            tr("settings-api-keys-service-when"),
            lambda p: wx.ListBox(p, size=(-1, 90), style=wx.LB_SINGLE),
        )

        self.add_key = wx.Button(ai_panel, label=tr("settings-add-key"))
        self.add_key.Bind(wx.EVT_BUTTON, self.on_add_key)
        ai_sizer.Add(self.add_key, 0, wx.LEFT | wx.BOTTOM, 6)

        self.edit_key = wx.Button(ai_panel, label=tr("settings-edit-selected-key"))
        self.edit_key.Bind(wx.EVT_BUTTON, self.on_edit_key)
        ai_sizer.Add(self.edit_key, 0, wx.LEFT | wx.BOTTOM, 6)

        self.remove_key = wx.Button(ai_panel, label=tr("settings-remove-selected-key"))
        self.remove_key.Bind(wx.EVT_BUTTON, self.on_remove_key)
        ai_sizer.Add(self.remove_key, 0, wx.LEFT | wx.BOTTOM, 6)

        self.key_counts = wx.Button(ai_panel, label=tr("settings-how-many-keys-saved"))
        self.key_counts.Bind(wx.EVT_BUTTON, self.on_key_counts)
        ai_sizer.Add(self.key_counts, 0, wx.LEFT | wx.BOTTOM, 6)

        self.test_button = wx.Button(ai_panel, label=tr("settings-test-these-keys"))
        self.test_button.Bind(wx.EVT_BUTTON, self.on_test_keys)
        ai_sizer.Add(self.test_button, 0, wx.LEFT | wx.BOTTOM, 6)

        self.pages_per_request = add_labeled(
            ai_panel,
            ai_sizer,
            tr("settings-pages-per-request"),
            lambda p: wx.TextCtrl(p, value=str(int(self.settings["pages_per_request"]))),
        )

        self.request_delay = add_labeled(
            ai_panel,
            ai_sizer,
            tr("settings-delay-between-requests-seconds"),
            lambda p: wx.TextCtrl(p, value=str(self.settings["request_delay_seconds"])),
        )

        ai_panel.SetSizer(ai_sizer)
        self.notebook.AddPage(ai_panel, tr("settings-ai-engine"))

        # ----- General tab -------------------------------------------------
        general_panel = wx.Panel(self.notebook)
        general_sizer = wx.BoxSizer(wx.VERTICAL)

        self.language = add_labeled(
            general_panel,
            general_sizer,
            tr("settings-output-language-choose-or"),
            lambda p: wx.ComboBox(
                p,
                value=self.settings["output_language"],
                choices=languages.OFFERED,
                style=wx.CB_DROPDOWN,
            ),
        )

        self.verbosity = add_labeled(
            general_panel,
            general_sizer,
            tr("settings-verbosity"),
            lambda p: wx.Choice(
                p,
                choices=[
                    tr("settings-concise"),
                    tr("settings-detailed"),
                    tr("settings-extensive-maximum-detail"),
                ],
            ),
        )
        self.verbosity.SetSelection(
            {"concise": 0, "detailed": 1, "extensive": 2}.get(self.settings["verbosity"], 1)
        )

        self.comic_types = ["manga", "manhwa", "webtoon", "western"]
        self.comic_type = add_labeled(
            general_panel,
            general_sizer,
            tr("settings-comic-type"),
            lambda p: wx.Choice(
                p,
                choices=[
                    tr("settings-manga-japanese-right-left"),
                    tr("settings-manhwa-or-manhua-korean"),
                    tr("settings-webtoon-vertical-scroll"),
                    tr("settings-western-comic-left-right"),
                ],
            ),
        )
        current_type = self.settings.get("comic_type") or {
            "rtl": "manga",
            "ltr": "western",
            "vertical": "webtoon",
        }.get(self.settings.get("reading_direction", "manga"), "manga")
        if current_type not in self.comic_types:
            current_type = "manga"
        self._current_comic_type = current_type
        self.comic_type.SetSelection(self.comic_types.index(current_type))
        self.comic_type.Bind(wx.EVT_CHOICE, self._on_comic_type_change)

        # Per-type custom instructions. The field shows the instructions
        # for the currently selected comic type; each type keeps its own.
        self._custom_prompts = dict(self.settings.get("custom_prompts") or {})
        for key in self.comic_types:
            self._custom_prompts.setdefault(key, "")
        self.custom_prompt = add_labeled(
            general_panel,
            general_sizer,
            tr("settings-custom-instructions-comic-type"),
            lambda p: wx.TextCtrl(p, style=wx.TE_MULTILINE, size=(-1, 70)),
        )
        self.custom_prompt.SetValue(self._custom_prompts[current_type])

        self.reader_view = add_labeled(
            general_panel,
            general_sizer,
            tr("settings-reader-displays"),
            lambda p: wx.Choice(
                p,
                choices=[
                    tr("settings-entire-book-as-document"),
                    tr("settings-page-at-time"),
                    tr("settings-panel-at-time"),
                ],
            ),
        )
        self.reader_view.SetSelection(
            {"book": 0, "page": 1, "panel": 2}.get(self.settings["reader_view"], 0)
        )

        self.show_reading_options = wx.CheckBox(
            general_panel, label=tr("settings-show-reading-options-before")
        )
        self.show_reading_options.SetValue(bool(self.settings.get("show_reading_options", True)))
        general_sizer.Add(self.show_reading_options, 0, wx.ALL, 6)

        self.panel_labels = wx.CheckBox(
            general_panel, label=tr("settings-show-panel-numbers-positions")
        )
        self.panel_labels.SetValue(bool(self.settings.get("show_panel_labels", True)))
        general_sizer.Add(self.panel_labels, 0, wx.ALL, 6)

        self.one_page_converted = wx.CheckBox(general_panel, label=tr("settings-show-page-at-time"))
        self.one_page_converted.SetValue(bool(self.settings.get("converted_pages_one_page", True)))
        general_sizer.Add(self.one_page_converted, 0, wx.ALL, 6)

        self.detailed_log = wx.CheckBox(general_panel, label=tr("settings-save-detailed-log"))
        self.detailed_log.SetValue(bool(self.settings.get("detailed_log", False)))
        general_sizer.Add(self.detailed_log, 0, wx.ALL, 6)

        self.open_logs = wx.Button(general_panel, label=tr("settings-open-log-folder"))
        self.open_logs.Bind(wx.EVT_BUTTON, self.on_open_logs)
        general_sizer.Add(self.open_logs, 0, wx.LEFT | wx.BOTTOM, 6)

        self.check_updates = wx.CheckBox(general_panel, label=tr("settings-check-updates-when-app"))
        self.check_updates.SetValue(bool(self.settings.get("check_updates_on_start", True)))
        general_sizer.Add(self.check_updates, 0, wx.ALL, 6)

        self.include_betas = wx.CheckBox(general_panel, label=tr("settings-include-beta-versions"))
        self.include_betas.SetValue(bool(self.settings.get("include_beta_updates", True)))
        general_sizer.Add(self.include_betas, 0, wx.ALL, 6)

        general_panel.SetSizer(general_sizer)
        self.notebook.AddPage(general_panel, tr("settings-general"))

        # ----- Character bank tab ------------------------------------------
        bank_panel = wx.Panel(self.notebook)
        bank_sizer = wx.BoxSizer(wx.VERTICAL)

        bank_sizer.Add(
            wx.StaticText(
                bank_panel,
                label=tr("settings-series-with-character-bank"),
            ),
            0,
            wx.ALL,
            6,
        )
        self.series_list = wx.ListBox(bank_panel, size=(-1, 150), style=wx.LB_SINGLE)
        bank_sizer.Add(self.series_list, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 6)

        for label, handler in (
            (tr("settings-characters-selected-series"), self.on_bank_characters),
            (tr("settings-books-selected-series"), self.on_bank_books),
            (tr("settings-add-series"), self.on_bank_add),
            (tr("settings-rename-selected-series"), self.on_bank_rename),
            (tr("settings-remove-selected-series"), self.on_bank_remove),
        ):
            button = wx.Button(bank_panel, label=label)
            button.Bind(wx.EVT_BUTTON, handler)
            bank_sizer.Add(button, 0, wx.LEFT | wx.TOP, 6)

        bank_panel.SetSizer(bank_sizer)
        self.notebook.AddPage(bank_panel, tr("common-character-bank"))
        self._show_series()

        # ----- OK / Cancel -------------------------------------------------
        button_sizer = wx.BoxSizer(wx.HORIZONTAL)
        ok_button = wx.Button(self, wx.ID_OK, tr("settings-ok"))
        cancel_button = wx.Button(self, wx.ID_CANCEL, tr("common-cancel"))
        button_sizer.AddStretchSpacer()
        button_sizer.Add(ok_button, 0, wx.RIGHT, 6)
        button_sizer.Add(cancel_button, 0)
        main_sizer.Add(button_sizer, 0, wx.EXPAND | wx.ALL, 8)

        ok_button.SetDefault()
        self.SetAffirmativeId(wx.ID_OK)
        self.SetEscapeId(wx.ID_CANCEL)
        self.Bind(wx.EVT_BUTTON, self.on_ok, id=wx.ID_OK)
        self.Bind(wx.EVT_CHAR_HOOK, self.on_char_hook)

        self._load_service_fields()
        self.SetSizerAndFit(main_sizer)
        self.SetMinSize((560, -1))
        self.service.SetFocus()

    # ----- service switching ----------------------------------------------

    def _selected_service_key(self):
        return list(catalog.SERVICES)[self.service.GetSelection()]

    def _needs_base_url(self):
        return catalog.SERVICES[self.current_service].needs_address

    def _stash_custom_prompt(self):
        """Save the visible custom-prompt text into the type it belongs to."""
        self._custom_prompts[self._current_comic_type] = self.custom_prompt.GetValue().strip()

    def _on_comic_type_change(self, event):
        # Keep what was typed for the old type, then show the new type's.
        self._stash_custom_prompt()
        new_type = self.comic_types[self.comic_type.GetSelection()]
        self._current_comic_type = new_type
        self.custom_prompt.SetValue(self._custom_prompts.get(new_type, ""))

    def _stash_service_fields(self):
        """Save the visible model and URL into the service they belong to.

        The keys are not read back from the list: Add and Remove change
        service_state directly, so it is already current.
        """
        state = self.service_state[self.current_service]
        model = catalog.model_from_label(self.model.GetValue())
        if model:
            state["model"] = model
        if self._needs_base_url():
            state["base_url"] = self.base_url.GetValue().strip()

    def _load_service_fields(self):
        state = self.service_state[self.current_service]
        service = self.current_service
        self.model.Set([catalog.model_label(service, name) for name in state["models"]])
        self.model.SetValue(catalog.model_label(service, state["model"]))
        self._show_keys(0 if state["api_keys"] else None)
        self.base_url.SetValue(state.get("base_url", ""))
        # The URL and its presets only apply to a custom endpoint; the
        # other services have fixed addresses.
        needs_url = self._needs_base_url()
        self.base_url.Enable(needs_url)
        self.preset.Enable(needs_url)
        self.preset.SetSelection(0)

    # ----- character bank ---------------------------------------------

    def _series_names(self):
        return [item["name"] for item in series.list_series()]

    def _show_series(self, select=None):
        """Redraw the series list with what each bank holds."""
        listed = series.list_series()
        self.series_list.Set(
            [
                tr(
                    "settings-series-line",
                    name=item["name"],
                    characters=item["characters"],
                    pictures=item["pictures"],
                )
                for item in listed
            ]
        )
        if listed and select is not None:
            self.series_list.SetSelection(max(0, min(select, len(listed) - 1)))

    def _selected_series(self):
        index = self.series_list.GetSelection()
        names = self._series_names()
        if index == wx.NOT_FOUND or index >= len(names):
            wx.MessageBox(
                tr("settings-choose-series-from-list"),
                tr("common-character-bank"),
                wx.OK | wx.ICON_INFORMATION,
                self,
            )
            self.series_list.SetFocus()
            return None
        return names[index]

    def on_bank_books(self, event):
        name = self._selected_series()
        if name is None:
            return
        index = self.series_list.GetSelection()
        dialog = character_bank.BooksDialog(self, name)
        dialog.ShowModal()
        dialog.Destroy()
        self._show_series(index)
        self.series_list.SetFocus()

    def on_bank_add(self, event):
        dialog = wx.TextEntryDialog(
            self, tr("settings-series-name"), tr("settings-add-series-title")
        )
        pressed = dialog.ShowModal()
        name = dialog.GetValue().strip()
        dialog.Destroy()
        if pressed != wx.ID_OK or not name:
            self.series_list.SetFocus()
            return
        if series.slug(name) in [series.slug(n) for n in self._series_names()]:
            wx.MessageBox(
                tr("settings-already-here", name=name),
                tr("common-character-bank"),
                wx.OK | wx.ICON_INFORMATION,
                self,
            )
            self.series_list.SetFocus()
            return
        series.save_series(series.blank_series(name))
        names = self._series_names()
        self._show_series(names.index(name) if name in names else 0)
        self.series_list.SetFocus()

    def on_bank_rename(self, event):
        name = self._selected_series()
        if name is None:
            return
        dialog = wx.TextEntryDialog(
            self, tr("settings-series-name"), tr("settings-rename-series"), name
        )
        pressed = dialog.ShowModal()
        new_name = dialog.GetValue().strip()
        dialog.Destroy()
        if pressed != wx.ID_OK or not new_name or new_name == name:
            self.series_list.SetFocus()
            return
        try:
            library.rename_series(name, new_name)
        except FileExistsError:
            wx.MessageBox(
                tr("settings-already-here", name=new_name),
                tr("common-character-bank"),
                wx.OK | wx.ICON_INFORMATION,
                self,
            )
            self.series_list.SetFocus()
            return
        names = self._series_names()
        self._show_series(names.index(new_name) if new_name in names else 0)
        self.series_list.SetFocus()

    def on_bank_remove(self, event):
        name = self._selected_series()
        if name is None:
            return
        if (
            wx.MessageBox(
                tr("settings-remove-character-bank-pictures", name=name),
                tr("settings-remove-series"),
                wx.YES_NO | wx.ICON_QUESTION,
                self,
            )
            != wx.YES
        ):
            self.series_list.SetFocus()
            return
        index = self.series_list.GetSelection()
        series.delete_series(name)
        self._show_series(index)
        self.series_list.SetFocus()

    def on_bank_characters(self, event):
        name = self._selected_series()
        if name is None:
            return
        index = self.series_list.GetSelection()
        dialog = character_bank.CharactersDialog(self, name)
        dialog.ShowModal()
        dialog.Destroy()
        self._show_series(index)
        self.series_list.SetFocus()

    def on_open_logs(self, event):
        """Open the folder holding the log files."""
        folder = diagnostics.logs_dir()
        try:
            os.startfile(folder)
        except Exception:
            wx.MessageBox(
                tr("settings-logs", folder=folder),
                tr("settings-log-folder"),
                wx.OK | wx.ICON_INFORMATION,
                self,
            )
        self.open_logs.SetFocus()

    def on_preset_chosen(self, event):
        index = self.preset.GetSelection()
        if index > 0:
            url = catalog.SERVICES["custom"].addresses[index - 1].url
            self.base_url.SetValue(url)
            # The address decides which environment variable holds the key.
            self._stash_service_fields()
            self._show_keys()

    def on_service_changed(self, event):
        self._stash_service_fields()
        self.current_service = self._selected_service_key()
        self._load_service_fields()

    def _counts_text(self):
        """How many keys each service has saved, longest form."""
        parts = []
        for key, service in catalog.SERVICES.items():
            count = len(self.service_state[key]["api_keys"])
            if count:
                parts.append("%s %d" % (service.label.split()[0], count))
        saved = ", ".join(parts) if parts else tr("settings-none")
        outside = [
            catalog.key_variable(key, self.service_state[key]["base_url"])
            for key in catalog.SERVICES
            if self._environment_line(key)
        ]
        if not outside:
            return saved
        return tr("settings-found-environment", saved=saved, join=", ".join(outside))

    def _environment_line(self, service):
        """What the key list shows when the key comes from outside the app."""
        address = self.service_state[service]["base_url"]
        key = api_keys.from_environment(service, address)
        if not key:
            return []
        ending = tr("settings-ending", end=key[-4:]) if len(key) >= 8 else ""
        return [
            tr(
                "settings-from-environment-variable",
                key_variable=catalog.key_variable(service, address),
                ending=ending,
            )
        ]

    def _usable_keys(self, service):
        state = self.service_state[service]
        return api_keys.usable(service, state["api_keys"], state["base_url"])

    def _show_keys(self, select=None):
        """Redraw the key list, then put the selection on one entry.

        Selecting an entry is what tells a screen-reader user what just
        happened: after adding, the new key is read out; after removing,
        whichever key took its place is.
        """
        state = self.service_state[self.current_service]
        keys = state["api_keys"]
        lines = [api_keys.describe(position, key) for position, key in enumerate(keys, 1)]
        self.api_keys.Set(lines or self._environment_line(self.current_service))
        if keys and select is not None:
            self.api_keys.SetSelection(max(0, min(select, len(keys) - 1)))

    def on_add_key(self, event):
        """Add one key to the end of the list."""
        state = self.service_state[self.current_service]
        dialog = wx.TextEntryDialog(self, tr("settings-paste-key"), tr("settings-add-key-title"))
        pressed = dialog.ShowModal()
        typed = dialog.GetValue()
        dialog.Destroy()
        if pressed != wx.ID_OK:
            self.add_key.SetFocus()
            return
        # One field, so one key: a second line pasted into a single-line
        # field is not reliably delivered, and silently joining two keys
        # into one would be worse than taking them one at a time.
        key = typed.strip()
        if not key:
            self.add_key.SetFocus()
            return
        if self._already_listed(key, state, None, tr("settings-add-key-title")):
            return
        state["api_keys"].append(key)
        self._show_keys(len(state["api_keys"]) - 1)
        self.api_keys.SetFocus()

    def _selected_key(self, title):
        """The position of the selected key, or None with a message said.

        Add works with nothing selected; Edit and Remove cannot.
        """
        keys = self.service_state[self.current_service]["api_keys"]
        index = self.api_keys.GetSelection()
        if index == wx.NOT_FOUND or index >= len(keys):
            wx.MessageBox(
                tr("settings-choose-key-from-list"), title, wx.OK | wx.ICON_INFORMATION, self
            )
            self.api_keys.SetFocus()
            return None
        return index

    def _already_listed(self, key, state, index, title):
        """True, with a message said, when another entry holds this key."""
        if key in state["api_keys"] and state["api_keys"].index(key) != index:
            wx.MessageBox(
                tr(
                    "settings-key-already-list",
                    describe=api_keys.describe(state["api_keys"].index(key) + 1, key),
                ),
                title,
                wx.OK | wx.ICON_INFORMATION,
                self,
            )
            self.api_keys.SetFocus()
            return True
        return False

    def on_edit_key(self, event):
        """Replace the selected key, starting from what it is now."""
        state = self.service_state[self.current_service]
        index = self._selected_key(tr("settings-edit-key"))
        if index is None:
            return
        dialog = wx.TextEntryDialog(
            self, tr("settings-edit-key-label"), tr("settings-edit-key"), state["api_keys"][index]
        )
        pressed = dialog.ShowModal()
        typed = dialog.GetValue()
        dialog.Destroy()
        if pressed != wx.ID_OK:
            self.api_keys.SetFocus()
            return
        key = typed.strip()
        if not key:
            # Emptying the box would otherwise store a blank key, which
            # the app would then take its turn trying to use.
            wx.MessageBox(
                tr("settings-key-cannot-empty-use"),
                tr("settings-edit-key"),
                wx.OK | wx.ICON_INFORMATION,
                self,
            )
            self.api_keys.SetFocus()
            return
        if self._already_listed(key, state, index, tr("settings-edit-key")):
            return
        state["api_keys"][index] = key
        self._show_keys(index)
        self.api_keys.SetFocus()

    def on_remove_key(self, event):
        """Remove the selected key, after reading back which one it is."""
        state = self.service_state[self.current_service]
        index = self._selected_key(tr("settings-remove-key"))
        if index is None:
            return
        described = api_keys.describe(index + 1, state["api_keys"][index])
        if (
            wx.MessageBox(
                tr("settings-remove", described=described),
                tr("settings-remove-key"),
                wx.YES_NO | wx.ICON_QUESTION,
                self,
            )
            != wx.YES
        ):
            self.api_keys.SetFocus()
            return
        del state["api_keys"][index]
        self._show_keys(index)
        self.api_keys.SetFocus()

    def on_key_counts(self, event):
        """Say how many keys each service has."""
        wx.MessageBox(
            tr("settings-keys-saved", counts_text=self._counts_text()),
            tr("settings-keys-saved-title"),
            wx.OK | wx.ICON_INFORMATION,
            self,
        )
        self.key_counts.SetFocus()

    def on_test_keys(self, event):
        """Try every key for this service against its model list."""
        self._stash_service_fields()
        service = self.current_service
        state = self.service_state[service]
        busy = wx.BusyCursor()
        results = connect.check_keys(service, self._usable_keys(service), address=state["base_url"])
        del busy
        wx.MessageBox(
            connect.describe_key_check(results),
            tr("settings-test-these-keys-title"),
            wx.OK | wx.ICON_INFORMATION,
            self,
        )
        self.test_button.SetFocus()

    def on_refresh_models(self, event):
        self._stash_service_fields()
        service = self.current_service
        state = self.service_state[service]
        service_keys = self._usable_keys(service)
        key = service_keys[0] if service_keys else ""
        busy = wx.BusyCursor()
        try:
            models = connect.fetch_models(service, key, address=state["base_url"])
        except ApiError as error:
            del busy
            wx.MessageBox(
                str(error), tr("settings-refresh-model-list"), wx.OK | wx.ICON_ERROR, self
            )
            return
        del busy
        state = self.service_state[service]
        state["models"] = models
        if state["model"] not in models:
            state["model"] = models[0]
        self._load_service_fields()
        wx.MessageBox(
            tr("settings-found-models-service-model", models=len(models)),
            tr("settings-refresh-model-list"),
            wx.OK | wx.ICON_INFORMATION,
            self,
        )
        self.model.SetFocus()

    # ----- closing -----------------------------------------------------------

    def on_char_hook(self, event):
        if event.GetKeyCode() == wx.WXK_ESCAPE:
            self.EndModal(wx.ID_CANCEL)
            return
        if keyhelp.activate_focused_button(event, wx.Window.FindFocus()):
            return
        if keyhelp.consume_arrow_navigation(event, wx.Window.FindFocus()):
            return  # Tab moves between controls; arrows do not
        event.Skip()

    def _validate_number(self, control, name, minimum, maximum, integer):
        text = control.GetValue().strip()
        try:
            value = int(text) if integer else float(text)
            if not (minimum <= value <= maximum):
                raise ValueError
            return value
        except ValueError:
            wx.MessageBox(
                tr("settings-must-number-between", name=name, minimum=minimum, maximum=maximum),
                tr("settings-settings"),
                wx.OK | wx.ICON_ERROR,
                self,
            )
            control.SetFocus()
            control.SelectAll()
            return None

    def on_ok(self, event):
        pages = self._validate_number(
            self.pages_per_request, tr("settings-pages-per-request-title"), 1, 20, True
        )
        if pages is None:
            return
        delay = self._validate_number(
            self.request_delay, tr("settings-delay-between-requests"), 0, 120, False
        )
        if delay is None:
            return

        self._stash_service_fields()
        if (
            self._needs_base_url()
            and self.service_state[self.current_service]["api_keys"]
            and not self.service_state[self.current_service]["base_url"]
        ):
            wx.MessageBox(
                tr("settings-service-needs-endpoint-url"),
                tr("settings-settings"),
                wx.OK | wx.ICON_ERROR,
                self,
            )
            self.notebook.SetSelection(0)
            self.base_url.SetFocus()
            return
        self.settings["provider"] = self.current_service
        for key in catalog.SERVICES:
            state = self.service_state[key]
            suggestions = catalog.SERVICES[key].models.suggested
            self.settings["%s_api_keys" % key] = state["api_keys"]
            self.settings["%s_model" % key] = state["model"] or (
                suggestions[0] if suggestions else ""
            )
            if catalog.SERVICES[key].needs_address:
                self.settings["%s_base_url" % key] = state["base_url"]
        self.settings["pages_per_request"] = pages
        self.settings["request_delay_seconds"] = delay
        self.settings["output_language"] = self.language.GetValue().strip() or "English"
        self.settings["verbosity"] = ["concise", "detailed", "extensive"][
            self.verbosity.GetSelection()
        ]
        self._stash_custom_prompt()
        self.settings["comic_type"] = self.comic_types[self.comic_type.GetSelection()]
        self.settings["custom_prompts"] = self._custom_prompts
        self.settings.pop("reading_direction", None)
        self.settings["reader_view"] = ["book", "page", "panel"][self.reader_view.GetSelection()]
        self.settings["show_panel_labels"] = self.panel_labels.GetValue()
        self.settings["detailed_log"] = self.detailed_log.GetValue()
        self.settings["show_reading_options"] = self.show_reading_options.GetValue()
        self.settings["converted_pages_one_page"] = self.one_page_converted.GetValue()
        self.settings["check_updates_on_start"] = self.check_updates.GetValue()
        self.settings["include_beta_updates"] = self.include_betas.GetValue()
        event.Skip()  # lets the dialog close with wx.ID_OK
