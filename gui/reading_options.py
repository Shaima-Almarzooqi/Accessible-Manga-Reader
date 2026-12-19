"""Everything a book needs settled before it is read, asked once.

The answers belong to the book, so two books can be read in different styles. They are kept
with the series too: the next volume opens with them.
"""

from collections.abc import Mapping
from typing import Any

import wx

from core import diagnostics, series
from core.library import Book, parse_pages, write_pages
from core.texts import tr

from . import bank
from .bases import Dialog
from .fields import button
from .messages import tell

STYLE_LABELS = {
    "panel": tr("options-panel-by-panel-description"),
    "story": tr("options-continuous-story-narration"),
}
STYLES = list(STYLE_LABELS)
# Within a sentence.
STYLE_NAMES = {"panel": tr("common-style-panel"), "story": tr("common-style-story")}


def describe_series(name: str) -> str:
    """What its bank holds, in one line."""
    if not name.strip():
        return tr("options-no-series-set-so")
    characters = series.load_series(name)["characters"]
    if not characters:
        return tr("options-has-no-saved-characters", name=name)
    return tr(
        "options-has-saved-reference",
        name=name,
        characters=len(characters),
        pictures=sum(len(character["pictures"]) for character in characters),
    )


class ReadingOptionsDialog(Dialog):
    """How the book is told, series, character bank and instructions for the AI.

    A book that was read keeps its own answers. Another starts with those of its series,
    and without a series with the style from Settings.
    """

    def __init__(
        self,
        parent: wx.Window | None,
        book: Book,
        settings: Mapping[str, Any],
        before_processing: bool = False,
    ) -> None:
        super().__init__(
            parent,
            title=tr("options-before-processing", title=book.name)
            if before_processing
            else tr("options-for-book", title=book.name),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        self.book = book
        self.settled_style = book.style
        remembered = series.load_series(book.series)["options"]

        panel = wx.Panel(self)
        self.style = wx.RadioBox(
            panel,
            label=tr("options-script-style"),
            choices=list(STYLE_LABELS.values()),
            majorDimension=1,
            style=wx.RA_SPECIFY_COLS,
        )
        self._choose_style(
            self.settled_style or remembered["script_style"] or settings["script_style"]
        )
        pages_label = wx.StaticText(panel, label=tr("options-pages"))
        self.pages = wx.TextCtrl(panel, value=write_pages(book.wanted_pages), size=(360, -1))
        series_label = wx.StaticText(panel, label=tr("options-series"))
        self.series_name = wx.TextCtrl(
            panel, value=series.suggested_series_name(book), size=(360, -1)
        )
        self.series_name.Bind(wx.EVT_KILL_FOCUS, self._on_series_typed)
        self.choose = button(panel, tr("options-choose-from-saved-series"), self.choose_series)
        self.use_bank = wx.CheckBox(panel, label=tr("options-use-update-character-bank"))
        self.use_bank.SetValue(
            book.use_character_bank if book.series else remembered["use_character_bank"]
        )
        self.bank_state = wx.StaticText(panel, label=describe_series(self.chosen_series))
        self.bank_state.Wrap(440)
        instructions_label = wx.StaticText(panel, label=tr("options-instructions-ai-optional"))
        self.instructions = wx.TextCtrl(
            panel,
            value=book.user_instructions or remembered["user_instructions"],
            style=wx.TE_MULTILINE,
            size=(440, 120),
        )

        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.Add(self.style, 0, wx.EXPAND | wx.ALL, 8)
        sizer.Add(pages_label, 0, wx.LEFT | wx.TOP, 8)
        sizer.Add(self.pages, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)
        sizer.Add(series_label, 0, wx.LEFT | wx.TOP, 8)
        sizer.Add(self.series_name, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)
        sizer.Add(self.choose, 0, wx.LEFT | wx.TOP, 8)
        sizer.Add(self.use_bank, 0, wx.LEFT | wx.TOP, 8)
        sizer.Add(self.bank_state, 0, wx.EXPAND | wx.ALL, 8)
        sizer.Add(instructions_label, 0, wx.LEFT | wx.TOP, 8)
        sizer.Add(self.instructions, 1, wx.EXPAND | wx.ALL, 8)
        self.lay_out(
            panel,
            sizer,
            self.accept,
            ok_label=tr("options-process") if before_processing else tr("options-save"),
            cancel_label=tr("options-cancel-processing") if before_processing else "",
        )
        self.style.SetFocus()

    def _choose_style(self, style: str) -> None:
        self.style.SetSelection(STYLES.index(style))

    # What the reader chose.

    @property
    def chosen_style(self) -> str:
        return STYLES[self.style.GetSelection()]

    @property
    def chosen_pages(self) -> list[int]:
        """Of an empty field all of them. ValueError: the book has no such pages."""
        typed = self.pages.GetValue().strip()
        pages = parse_pages(typed) if typed else list(self.book.pages)
        if not set(pages) <= set(self.book.pages):
            raise ValueError(typed)
        return pages

    @property
    def chosen_series(self) -> str:
        return str(self.series_name.GetValue().strip())

    @property
    def chosen_instructions(self) -> str:
        return str(self.instructions.GetValue().strip())

    @property
    def bank_wanted(self) -> bool:
        return bool(self.use_bank.GetValue() and self.chosen_series)

    # What the window does.

    def _on_series_typed(self, event: wx.FocusEvent) -> None:
        self.bank_state.SetLabel(describe_series(self.chosen_series))
        event.Skip()

    def choose_series(self) -> None:
        name = bank.choose_series(self, self.book)
        if name:
            self.series_name.SetValue(name)
            self.bank_state.SetLabel(describe_series(name))
            remembered = series.load_series(name)["options"]
            if remembered["script_style"] and not self.settled_style:
                self._choose_style(remembered["script_style"])
            self.use_bank.SetValue(remembered["use_character_bank"])
            if not self.chosen_instructions:
                self.instructions.SetValue(remembered["user_instructions"])
        self.choose.SetFocus()

    def accept(self) -> None:
        if self.use_bank.GetValue() and not self.chosen_series:
            tell(self, tr("options-enter-series-name-use"), tr("options-reading-options"))
            self.series_name.SetFocus()
            return
        if not self._pages_exist():
            typed, pages = self.pages.GetValue(), self.book.page_count
            wrong = tr("common-pages-wrong", text=typed, page_count=pages)
            tell(self, wrong, tr("options-reading-options"))
            self.pages.SetFocus()
            return
        self.EndModal(wx.ID_OK)

    def _pages_exist(self) -> bool:
        try:
            return bool(self.chosen_pages)
        except ValueError:
            return False


def apply_choices(dialog: ReadingOptionsDialog, book: Book) -> None:
    """Keep what the reader chose with the book and with its series."""
    book.series = dialog.chosen_series
    book.use_character_bank = dialog.bank_wanted
    book.user_instructions = dialog.chosen_instructions
    if not book.scripts:
        book.script_style = dialog.chosen_style
    book.choose_pages(dialog.chosen_pages)
    book.save()
    if not book.series:
        return
    record = series.load_series(book.series)
    record["name"] = book.series
    series.remember_options(
        record,
        script_style=dialog.chosen_style,
        use_character_bank=dialog.bank_wanted,
        user_instructions=dialog.chosen_instructions,
    )
    try:
        series.save_series(record)
    except OSError as error:
        # Only the next volume misses it. This one can be read.
        diagnostics.failure("bank", "options not remembered", error)


def confirm_conversion(parent: wx.Window | None, book: Book, chosen: str) -> bool:
    """Ask before a book that is partly read gets another style. False: do nothing at all.

    A book has one style. With two, a reader would go from a description per panel into a
    story halfway, so another style means reading it again from the first page.
    """
    current = book.style or "panel"
    if chosen == current or not book.scripts:
        return True
    answer = wx.MessageBox(
        tr(
            "options-books-processed-pages-use",
            value=STYLE_NAMES[current],
            value2=STYLE_NAMES[chosen],
        ),
        tr("options-change-books-script-style"),
        wx.YES_NO | wx.CANCEL | wx.ICON_QUESTION,
        parent,
    )
    if answer != wx.YES:
        return bool(answer == wx.NO)
    if not book.has_all_page_images():
        tell(parent, tr("options-changing-script-style-needs"), tr("options-page-images-required"))
        return False
    book.start_over()
    book.script_style = chosen
    book.save()
    return True


def show(
    parent: wx.Window | None,
    book: Book,
    settings: Mapping[str, Any],
    before_processing: bool = False,
) -> bool:
    """Open the window and keep what was chosen. False when the reader thought better of it."""
    dialog = ReadingOptionsDialog(parent, book, settings, before_processing)
    chosen = dialog.ShowModal() == wx.ID_OK and confirm_conversion(
        parent, book, dialog.chosen_style
    )
    if chosen:
        apply_choices(dialog, book)
    dialog.Destroy()
    return chosen
