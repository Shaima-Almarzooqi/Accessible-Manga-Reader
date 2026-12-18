"""Editing a series' character bank.

Two dialogs, opened from the Character bank tab in Settings and from
the Book menu: the characters a series holds, and the pictures held
for one of them.

Screen-reader shape: each level is a plain list with buttons beside
it, the same arrangement as the API key list, because a list plus
buttons is reachable by Tab and read out one entry at a time. Nothing
is nested inside anything else on a page.

Every picture is listed by its description rather than its file name.
A reader who cannot see the picture has only that line to judge it by,
so a picture filed under the wrong character can be found and removed.
A file name would tell them nothing.
"""

import os
import shutil

import wx

from core import library, series
from core.texts import tr

from . import keys as keyhelp
from .file_types import file_type


def _describe_character(character):
    """One list line: the name, and how much is known about them."""
    key = "bank-character-described" if character["description"].strip() else "bank-character"
    return tr(key, name=character["name"], pictures=len(character["pictures"]))


class PicturesDialog(wx.Dialog):
    """The pictures held for one character."""

    def __init__(self, parent, record, character_name):
        super().__init__(parent, title=tr("bank-pictures", character_name=character_name))
        self.record = record
        self.character_name = character_name

        panel = wx.Panel(self)
        sizer = wx.BoxSizer(wx.VERTICAL)

        sizer.Add(
            wx.StaticText(
                panel,
                label=tr("bank-pictures-first-sent-ai", character_name=character_name),
            ),
            0,
            wx.ALL,
            8,
        )
        self.pictures = wx.ListBox(panel, size=(460, 150), style=wx.LB_SINGLE)
        sizer.Add(self.pictures, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)

        for label, handler in (
            (tr("bank-add-picture"), self.on_add),
            (tr("bank-move-up"), self.on_up),
            (tr("bank-remove-selected-picture"), self.on_remove),
        ):
            button = wx.Button(panel, label=label)
            button.Bind(wx.EVT_BUTTON, handler)
            sizer.Add(button, 0, wx.LEFT | wx.TOP, 8)

        buttons = wx.StdDialogButtonSizer()
        close_button = wx.Button(panel, wx.ID_OK)
        buttons.AddButton(close_button)
        buttons.Realize()
        sizer.Add(buttons, 0, wx.ALL | wx.ALIGN_RIGHT, 10)
        panel.SetSizer(sizer)
        sizer.SetSizeHints(self)
        close_button.SetDefault()
        self.SetAffirmativeId(wx.ID_OK)
        # Close is the only way out, so Escape presses it rather than
        # looking for a Cancel that does not exist.
        self.SetEscapeId(wx.ID_OK)
        close_button.Bind(wx.EVT_BUTTON, lambda event: self.EndModal(wx.ID_OK))
        self.Bind(wx.EVT_CHAR_HOOK, self.on_char_hook)
        self._show(0)

    def _entries(self):
        character = series.find_character(self.record, self.character_name)
        return (character.get("pictures") or []) if character else []

    def _show(self, select=None):
        entries = self._entries()
        self.pictures.Set([series.describe_picture(p) for p in entries])
        if entries and select is not None:
            self.pictures.SetSelection(max(0, min(select, len(entries) - 1)))

    def _selected(self):
        index = self.pictures.GetSelection()
        entries = self._entries()
        if index == wx.NOT_FOUND or index >= len(entries):
            wx.MessageBox(
                tr("bank-choose-picture-from-list"),
                tr("bank-picture-files"),
                wx.OK | wx.ICON_INFORMATION,
                self,
            )
            self.pictures.SetFocus()
            return None
        return index

    def on_add(self, event):
        dialog = wx.FileDialog(
            self,
            tr("bank-choose-picture"),
            wildcard=file_type(tr("bank-picture-files"), "png", "jpg", "jpeg"),
            style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST,
        )
        if dialog.ShowModal() != wx.ID_OK:
            dialog.Destroy()
            self.pictures.SetFocus()
            return
        chosen = dialog.GetPath()
        dialog.Destroy()

        described = wx.TextEntryDialog(
            self, tr("bank-describe-picture-few-words"), tr("bank-add-picture-title")
        )
        pressed = described.ShowModal()
        description = described.GetValue().strip()
        described.Destroy()
        if pressed != wx.ID_OK:
            self.pictures.SetFocus()
            return

        folder = series.pictures_dir(self.record.get("name", ""))
        name = os.path.basename(chosen)
        target = os.path.join(folder, name)
        count = 1
        stem, extension = os.path.splitext(name)
        while os.path.exists(target):
            name = "%s-%d%s" % (stem, count, extension)
            target = os.path.join(folder, name)
            count += 1
        try:
            shutil.copyfile(chosen, target)
        except OSError as error:
            wx.MessageBox(
                tr("bank-could-not-copy-picture", error=error),
                tr("bank-picture-files"),
                wx.OK | wx.ICON_ERROR,
                self,
            )
            return
        series.add_picture(
            self.record, self.character_name, name, description, tr("bank-added-by-hand")
        )
        self._show(len(self._entries()) - 1)
        self.pictures.SetFocus()

    def on_up(self, event):
        index = self._selected()
        if index is None:
            return
        entries = self._entries()
        series.promote_picture(self.record, self.character_name, entries[index].get("file"))
        self._show(0)
        self.pictures.SetFocus()

    def on_remove(self, event):
        index = self._selected()
        if index is None:
            return
        entries = self._entries()
        picture = entries[index]
        if (
            wx.MessageBox(
                tr("bank-remove", describe_picture=series.describe_picture(picture)),
                tr("bank-remove-picture"),
                wx.YES_NO | wx.ICON_QUESTION,
                self,
            )
            != wx.YES
        ):
            self.pictures.SetFocus()
            return
        series.remove_picture(self.record, self.character_name, picture.get("file"))
        self._show(index)
        self.pictures.SetFocus()

    def on_char_hook(self, event):
        if event.GetKeyCode() == wx.WXK_ESCAPE:
            self.EndModal(wx.ID_OK)
            return
        if keyhelp.activate_focused_button(event, wx.Window.FindFocus()):
            return
        if keyhelp.consume_arrow_navigation(event, wx.Window.FindFocus()):
            return
        event.Skip()


class CharactersDialog(wx.Dialog):
    """The characters one series holds."""

    def __init__(self, parent, series_name):
        super().__init__(parent, title=tr("bank-character-bank", series_name=series_name))
        self.record = series.load_series(series_name)

        panel = wx.Panel(self)
        sizer = wx.BoxSizer(wx.VERTICAL)

        sizer.Add(
            wx.StaticText(
                panel,
                label=tr("bank-characters-these-sent-ai", series_name=series_name),
            ),
            0,
            wx.ALL,
            8,
        )
        self.characters = wx.ListBox(panel, size=(460, 170), style=wx.LB_SINGLE)
        sizer.Add(self.characters, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)

        for label, handler in (
            (tr("bank-add-character"), self.on_add),
            (tr("bank-edit-selected-character"), self.on_edit),
            (tr("bank-pictures-selected-character"), self.on_pictures),
            (tr("bank-remove-selected-character"), self.on_remove),
        ):
            button = wx.Button(panel, label=label)
            button.Bind(wx.EVT_BUTTON, handler)
            sizer.Add(button, 0, wx.LEFT | wx.TOP, 8)

        buttons = wx.StdDialogButtonSizer()
        ok_button = wx.Button(panel, wx.ID_OK)
        cancel_button = wx.Button(panel, wx.ID_CANCEL)
        buttons.AddButton(ok_button)
        buttons.AddButton(cancel_button)
        buttons.Realize()
        sizer.Add(buttons, 0, wx.ALL | wx.ALIGN_RIGHT, 10)
        panel.SetSizer(sizer)
        sizer.SetSizeHints(self)
        ok_button.SetDefault()
        self.SetAffirmativeId(wx.ID_OK)
        self.SetEscapeId(wx.ID_CANCEL)
        self.Bind(wx.EVT_CHAR_HOOK, self.on_char_hook)
        ok_button.Bind(wx.EVT_BUTTON, self.on_ok)
        cancel_button.Bind(wx.EVT_BUTTON, lambda event: self.EndModal(wx.ID_CANCEL))
        self._show(0)

    def _show(self, select=None):
        entries = self.record.get("characters", [])
        self.characters.Set([_describe_character(c) for c in entries])
        if entries and select is not None:
            self.characters.SetSelection(max(0, min(select, len(entries) - 1)))

    def _selected(self):
        index = self.characters.GetSelection()
        entries = self.record.get("characters", [])
        if index == wx.NOT_FOUND or index >= len(entries):
            wx.MessageBox(
                tr("bank-choose-character-from-list"),
                tr("common-character-bank"),
                wx.OK | wx.ICON_INFORMATION,
                self,
            )
            self.characters.SetFocus()
            return None
        return index

    def _ask(self, title, name="", description=""):
        """Name and description in one dialog."""
        dialog = wx.TextEntryDialog(self, tr("bank-name"), title, name)
        pressed = dialog.ShowModal()
        got_name = dialog.GetValue().strip()
        dialog.Destroy()
        if pressed != wx.ID_OK or not got_name:
            return None, None
        dialog = wx.TextEntryDialog(
            self, tr("bank-describe-few-words-optional", got_name=got_name), title, description
        )
        pressed = dialog.ShowModal()
        got_description = dialog.GetValue().strip()
        dialog.Destroy()
        if pressed != wx.ID_OK:
            return None, None
        return got_name, got_description

    def on_add(self, event):
        name, description = self._ask(tr("bank-add-character-title"))
        if not name:
            self.characters.SetFocus()
            return
        if series.find_character(self.record, name) is not None:
            wx.MessageBox(
                tr("bank-already-series", name=name),
                tr("common-character-bank"),
                wx.OK | wx.ICON_INFORMATION,
                self,
            )
            self.characters.SetFocus()
            return
        series.set_character(self.record, name, description, chosen_by_reader=True)
        self._show(len(self.record["characters"]) - 1)
        self.characters.SetFocus()

    def on_edit(self, event):
        index = self._selected()
        if index is None:
            return
        character = self.record["characters"][index]
        name, description = self._ask(
            tr("bank-edit-character"), character.get("name", ""), character.get("description", "")
        )
        if not name:
            self.characters.SetFocus()
            return
        character["name"] = name
        character["description"] = description
        # A name somebody typed is how every later volume will read,
        # so a future book mentioning a fuller one must not undo it.
        character["chosen_by_reader"] = True
        self._show(index)
        self.characters.SetFocus()

    def on_pictures(self, event):
        index = self._selected()
        if index is None:
            return
        name = self.record["characters"][index].get("name", "")
        dialog = PicturesDialog(self, self.record, name)
        dialog.ShowModal()
        dialog.Destroy()
        self._show(index)
        self.characters.SetFocus()

    def on_remove(self, event):
        index = self._selected()
        if index is None:
            return
        character = self.record["characters"][index]
        name = character.get("name", "")
        if (
            wx.MessageBox(
                tr("bank-remove-from-series", name=name),
                tr("bank-remove-character"),
                wx.YES_NO | wx.ICON_QUESTION,
                self,
            )
            != wx.YES
        ):
            self.characters.SetFocus()
            return
        series.remove_character(self.record, name)
        self._show(index)
        self.characters.SetFocus()

    def on_ok(self, event):
        try:
            series.save_series(self.record)
        except (OSError, ValueError) as error:
            wx.MessageBox(
                tr("common-could-not-save", error=error),
                tr("common-character-bank"),
                wx.OK | wx.ICON_ERROR,
                self,
            )
            return
        self.EndModal(wx.ID_OK)

    def on_char_hook(self, event):
        if event.GetKeyCode() == wx.WXK_ESCAPE:
            self.EndModal(wx.ID_CANCEL)
            return
        if keyhelp.activate_focused_button(event, wx.Window.FindFocus()):
            return
        if keyhelp.consume_arrow_navigation(event, wx.Window.FindFocus()):
            return
        event.Skip()


class ChooseSeriesDialog(wx.Dialog):
    """Which series a book belongs to: one already saved, or a new one.

    Typing the name every time is how one series ends up as two
    banks, so the series already saved are offered first and the box
    is for a name that is not among them.
    """

    def __init__(self, parent, suggested=""):
        super().__init__(parent, title=tr("common-character-bank"))
        self.series_name = ""
        self.names = [item["name"] for item in series.list_series()]

        panel = wx.Panel(self)
        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.Add(wx.StaticText(panel, label=tr("bank-series-book-belongs")), 0, wx.ALL, 8)
        self.choices = wx.ListBox(panel, size=(360, 150), style=wx.LB_SINGLE, choices=self.names)
        sizer.Add(self.choices, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)

        sizer.Add(wx.StaticText(panel, label=tr("bank-or-type-new-series")), 0, wx.LEFT | wx.TOP, 8)
        self.typed = wx.TextCtrl(panel, size=(360, -1))
        sizer.Add(self.typed, 0, wx.EXPAND | wx.ALL, 8)

        # A suggestion that names a series already saved selects it
        # rather than filling the box, so accepting the dialog adds
        # the book to that bank instead of starting another one.
        chosen = series.index_of_series(self.names, suggested)
        if chosen is not None:
            self.choices.SetSelection(chosen)
            self.choices.SetFocus()
        else:
            self.typed.SetValue(suggested)
            self.typed.SetFocus()

        # Create the buttons on the same panel as the sizer that owns them.
        # CreateStdDialogButtonSizer would parent them to the dialog instead;
        # on Windows that left these two visible but unable to activate from
        # the keyboard when this dialog was opened from a context menu.
        buttons = wx.StdDialogButtonSizer()
        self.ok_button = wx.Button(panel, wx.ID_OK)
        self.cancel_button = wx.Button(panel, wx.ID_CANCEL)
        buttons.AddButton(self.ok_button)
        buttons.AddButton(self.cancel_button)
        buttons.Realize()
        sizer.Add(buttons, 0, wx.ALL | wx.ALIGN_RIGHT, 10)
        panel.SetSizer(sizer)
        sizer.SetSizeHints(self)
        self.SetAffirmativeId(wx.ID_OK)
        self.SetEscapeId(wx.ID_CANCEL)
        self.ok_button.Bind(wx.EVT_BUTTON, self.on_ok)
        self.cancel_button.Bind(wx.EVT_BUTTON, self.on_cancel)
        self.Bind(wx.EVT_CHAR_HOOK, self.on_char_hook)

    def on_ok(self, event):
        typed = self.typed.GetValue().strip()
        index = self.choices.GetSelection()
        if typed:
            self.series_name = typed
        elif index != wx.NOT_FOUND and index < len(self.names):
            self.series_name = self.names[index]
        else:
            wx.MessageBox(
                tr("bank-choose-series-or-type"),
                tr("common-character-bank"),
                wx.OK | wx.ICON_INFORMATION,
                self,
            )
            self.choices.SetFocus()
            return
        self.EndModal(wx.ID_OK)

    def on_cancel(self, event):
        self.EndModal(wx.ID_CANCEL)

    def on_char_hook(self, event):
        code = event.GetKeyCode()
        focus = wx.Window.FindFocus()
        if code == wx.WXK_ESCAPE:
            self.on_cancel(event)
            return
        if keyhelp.activate_focused_button(event, focus):
            return
        if code in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER):
            # Enter from the list or the name box accepts the dialog;
            # neither has its own use for the key.
            self.on_ok(event)
            return
        if keyhelp.consume_arrow_navigation(event, focus):
            return
        event.Skip()


def choose_series(parent, book):
    """Ask which series a book belongs to. Returns "" when cancelled."""
    dialog = ChooseSeriesDialog(parent, series.suggested_series_name(book))
    try:
        if dialog.ShowModal() != wx.ID_OK:
            return ""
        return dialog.series_name
    finally:
        dialog.Destroy()


class BooksDialog(wx.Dialog):
    """Which books belong to one series, ticked off in a list.

    A bank built by hand does nothing until a book points at it, and
    the Book menu asks one book at a time. Here the whole library is
    listed, so a series can be assembled where it was created.
    """

    def __init__(self, parent, series_name):
        super().__init__(parent, title=tr("bank-books", series_name=series_name))
        self.series_name = series_name
        self.books = library.list_books()

        panel = wx.Panel(self)
        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.Add(
            wx.StaticText(panel, label=tr("bank-books-button", series_name=series_name)),
            0,
            wx.ALL,
            8,
        )
        self.list = wx.CheckListBox(
            panel, size=(420, 220), choices=[self._entry(book) for book in self.books]
        )
        sizer.Add(self.list, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)
        for index, book in enumerate(self.books):
            if series.same_series(getattr(book, "series", ""), series_name):
                self.list.Check(index)

        buttons = wx.StdDialogButtonSizer()
        ok_button = wx.Button(panel, wx.ID_OK)
        cancel_button = wx.Button(panel, wx.ID_CANCEL)
        buttons.AddButton(ok_button)
        buttons.AddButton(cancel_button)
        buttons.Realize()
        sizer.Add(buttons, 0, wx.ALL | wx.ALIGN_RIGHT, 10)
        panel.SetSizer(sizer)
        sizer.SetSizeHints(self)
        ok_button.SetDefault()
        self.SetAffirmativeId(wx.ID_OK)
        self.SetEscapeId(wx.ID_CANCEL)
        ok_button.Bind(wx.EVT_BUTTON, self.on_ok)
        cancel_button.Bind(wx.EVT_BUTTON, lambda event: self.EndModal(wx.ID_CANCEL))
        self.Bind(wx.EVT_CHAR_HOOK, self.on_char_hook)
        self.list.SetFocus()

    def _entry(self, book):
        """One line per book, saying where it belongs now.

        A book already in another series is said so here, because
        ticking it moves it, and that is worth seeing first.
        """
        title = book.title or tr("common-untitled")
        current = (getattr(book, "series", "") or "").strip()
        if current and not series.same_series(current, self.series_name):
            return tr("bank-book-in-series", title=title, current=current)
        return title

    def on_ok(self, event):
        for index, book in enumerate(self.books):
            current = (getattr(book, "series", "") or "").strip()
            if self.list.IsChecked(index):
                if current != self.series_name:
                    book.series = self.series_name
                    book.save()
            elif current and series.same_series(current, self.series_name):
                book.series = ""
                book.save()
        self.EndModal(wx.ID_OK)

    def on_char_hook(self, event):
        focus = wx.Window.FindFocus()
        if event.GetKeyCode() == wx.WXK_ESCAPE:
            self.EndModal(wx.ID_CANCEL)
            return
        if keyhelp.activate_focused_button(event, focus):
            return
        if keyhelp.consume_arrow_navigation(event, focus):
            return
        event.Skip()
