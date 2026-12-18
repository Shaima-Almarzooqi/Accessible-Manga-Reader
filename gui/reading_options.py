"""One window for everything a book needs settled before it is read.

These choices used to arrive as three separate prompts -- AI
instructions, then a script style question when the global preference
disagreed with the book, then an offer to save characters once the run
had finished. Three interruptions for one decision, and the last one
came too late to affect the run it followed.

So they are asked together, once, before processing starts, and they
belong to the book rather than to the app: two books can be read in
different styles, which a single global preference could never allow.

What the reader settles here is also kept against the series, so the
next volume opens already set instead of asking the same four
questions again.
"""

import wx

from core import library, series
from core.texts import tr

from . import character_bank
from . import keys as keyhelp

STYLES = ["panel", "story"]
STYLE_LABELS = [tr("options-panel-by-panel-description"), tr("options-continuous-story-narration")]


def describe_series(name):
    """What the reader needs to know about a series' bank, in one line."""
    name = (name or "").strip()
    if not name:
        return tr("options-no-series-set-so")
    record = series.load_series(name)
    characters = record.get("characters") or []
    pictures = sum(len(c.get("pictures") or []) for c in characters)
    if not characters:
        return tr("options-has-no-saved-characters", name=name)
    return tr(
        "options-has-saved-reference", name=name, characters=len(characters), pictures=pictures
    )


class ReadingOptionsDialog(wx.Dialog):
    """Script style, series, character bank and AI instructions."""

    def __init__(self, parent, book, before_processing=False):
        title = book.title or tr("options-this-book")
        super().__init__(
            parent,
            title=tr("options-before-processing", title=title)
            if before_processing
            else tr("options-for-book", title=title),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        self.book = book
        self.before_processing = before_processing
        self.started_style = library.script_style_of(book)

        # A book that has been read already keeps its own answers. One
        # that has not takes whatever its series settled last time, so
        # a long series is set up once rather than once per volume.
        remembered = series.load_series(book.series)["options"]
        chosen_style = self.started_style or remembered["script_style"] or "panel"
        instructions = book.user_instructions or remembered["user_instructions"]
        use_bank = (
            getattr(book, "use_character_bank", True)
            if book.series
            else remembered["use_character_bank"]
        )

        panel = wx.Panel(self)
        sizer = wx.BoxSizer(wx.VERTICAL)

        self.style = wx.RadioBox(
            panel,
            label=tr("options-script-style"),
            choices=STYLE_LABELS,
            majorDimension=1,
            style=wx.RA_SPECIFY_COLS,
        )
        self.style.SetSelection(STYLES.index(chosen_style) if chosen_style in STYLES else 0)
        sizer.Add(self.style, 0, wx.EXPAND | wx.ALL, 8)

        sizer.Add(wx.StaticText(panel, label=tr("options-series")), 0, wx.LEFT | wx.TOP, 8)
        self.series_name = wx.TextCtrl(
            panel, value=series.suggested_series_name(book), size=(360, -1)
        )
        self.series_name.Bind(wx.EVT_KILL_FOCUS, self.on_series_typed)
        sizer.Add(self.series_name, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)

        self.choose = wx.Button(panel, label=tr("options-choose-from-saved-series"))
        self.choose.Bind(wx.EVT_BUTTON, self.on_choose)
        sizer.Add(self.choose, 0, wx.LEFT | wx.TOP, 8)

        self.use_bank = wx.CheckBox(panel, label=tr("options-use-update-character-bank"))
        self.use_bank.SetValue(bool(use_bank))
        sizer.Add(self.use_bank, 0, wx.LEFT | wx.TOP, 8)

        self.bank_state = wx.StaticText(panel, label=describe_series(self.series_name.GetValue()))
        self.bank_state.Wrap(440)
        sizer.Add(self.bank_state, 0, wx.EXPAND | wx.ALL, 8)

        sizer.Add(
            wx.StaticText(panel, label=tr("options-instructions-ai-optional")),
            0,
            wx.LEFT | wx.TOP,
            8,
        )
        self.instructions = wx.TextCtrl(
            panel, value=instructions, style=wx.TE_MULTILINE, size=(440, 120)
        )
        sizer.Add(self.instructions, 1, wx.EXPAND | wx.ALL, 8)

        # Buttons belong to the panel that owns their sizer. Parented to
        # the dialog instead, they draw correctly but never receive the
        # Enter and Space the reader presses on them.
        buttons = wx.BoxSizer(wx.HORIZONTAL)
        ok_label = tr("options-process") if before_processing else tr("options-save")
        self.ok_button = wx.Button(panel, wx.ID_OK, ok_label)
        self.ok_button.SetDefault()
        self.cancel_button = wx.Button(
            panel,
            wx.ID_CANCEL,
            tr("options-cancel-processing") if before_processing else tr("common-cancel"),
        )
        self.ok_button.Bind(wx.EVT_BUTTON, self.on_ok)
        self.cancel_button.Bind(wx.EVT_BUTTON, self.on_cancel)
        buttons.AddStretchSpacer()
        buttons.Add(self.ok_button, 0, wx.RIGHT, 6)
        buttons.Add(self.cancel_button, 0)
        sizer.Add(buttons, 0, wx.EXPAND | wx.ALL, 10)

        self.SetAffirmativeId(wx.ID_OK)
        self.SetEscapeId(wx.ID_CANCEL)
        panel.SetSizer(sizer)
        sizer.SetSizeHints(self)
        self.Bind(wx.EVT_CHAR_HOOK, self.on_char_hook)
        self.style.SetFocus()

    # ----- what the reader chose -------------------------------------

    @property
    def chosen_style(self):
        return STYLES[self.style.GetSelection()]

    @property
    def chosen_series(self):
        return self.series_name.GetValue().strip()

    @property
    def chosen_instructions(self):
        return self.instructions.GetValue().strip()

    @property
    def bank_wanted(self):
        return bool(self.use_bank.GetValue()) and bool(self.chosen_series)

    # ----- events ----------------------------------------------------

    def on_series_typed(self, event):
        self.bank_state.SetLabel(describe_series(self.chosen_series))
        event.Skip()

    def on_choose(self, event):
        name = character_bank.choose_series(self, self.book)
        if name:
            self.series_name.SetValue(name)
            self.bank_state.SetLabel(describe_series(name))
            # A series the reader picked brings its own answers with it,
            # which is the point of remembering them.
            remembered = series.load_series(name)["options"]
            if remembered["script_style"] in STYLES and not self.started_style:
                self.style.SetSelection(STYLES.index(remembered["script_style"]))
            self.use_bank.SetValue(bool(remembered["use_character_bank"]))
            if remembered["user_instructions"] and not self.chosen_instructions:
                self.instructions.SetValue(remembered["user_instructions"])
        self.choose.SetFocus()

    def on_ok(self, event):
        if self.use_bank.GetValue() and not self.chosen_series:
            wx.MessageBox(
                tr("options-enter-series-name-use"),
                tr("options-reading-options"),
                wx.OK | wx.ICON_INFORMATION,
                self,
            )
            self.series_name.SetFocus()
            return
        self.EndModal(wx.ID_OK)

    def on_cancel(self, event):
        self.EndModal(wx.ID_CANCEL)

    def on_char_hook(self, event):
        code = event.GetKeyCode()
        if code == wx.WXK_ESCAPE:
            self.EndModal(wx.ID_CANCEL)
            return
        focused = wx.Window.FindFocus()
        # Enter is not routed to OK from anywhere here: the
        # instructions box needs it for a new line.
        if keyhelp.activate_focused_button(event, focused):
            return
        if keyhelp.consume_arrow_navigation(event, focused):
            return
        event.Skip()


def apply_choices(dialog, book):
    """Write what the reader chose onto the book and onto its series."""
    book.series = dialog.chosen_series
    book.use_character_bank = dialog.bank_wanted
    book.user_instructions = dialog.chosen_instructions
    if book.processed_count() == 0:
        book.script_style = dialog.chosen_style
    book.save()
    if not book.series:
        return
    try:
        record = series.load_series(book.series)
        record["name"] = book.series
        series.remember_options(
            record,
            script_style=dialog.chosen_style,
            use_character_bank=dialog.bank_wanted,
            user_instructions=dialog.chosen_instructions,
        )
        series.save_series(record)
    except (OSError, ValueError):
        # Remembering the choices is a convenience for the next volume.
        # Failing at it must not stop this one being read.
        pass


STYLE_NAMES = {"panel": tr("common-style-panel"), "story": tr("common-style-story")}


def confirm_conversion(parent, book, chosen):
    """Ask before rewriting a book that is already partly read.

    One book never holds both styles: a reader moving from one page to
    the next would cross from a transcript into prose halfway through.
    So changing the style of a book with processed pages means reading
    it again from page one, which is the reader's call to make.
    """
    existing = library.script_style_of(book) or "panel"
    if chosen == existing or book.processed_count() == 0:
        return True
    answer = wx.MessageBox(
        tr(
            "options-books-processed-pages-use",
            value=STYLE_NAMES[existing],
            value2=STYLE_NAMES[chosen],
        ),
        tr("options-change-books-script-style"),
        wx.YES_NO | wx.CANCEL | wx.ICON_QUESTION,
        parent,
    )
    if answer == wx.CANCEL:
        return False
    if answer == wx.NO:
        return True
    if not book.has_all_page_images():
        wx.MessageBox(
            tr("options-changing-script-style-needs"),
            tr("options-page-images-required"),
            wx.OK | wx.ICON_INFORMATION,
            parent,
        )
        return False
    book.scripts = {}
    book.character_notes = ""
    book.script_style = chosen
    book.save()
    return True


def show(parent, book, before_processing=False):
    """Open the window. Returns the chosen style, or "" when cancelled."""
    dialog = ReadingOptionsDialog(parent, book, before_processing=before_processing)
    try:
        if dialog.ShowModal() != wx.ID_OK:
            return ""
        chosen = dialog.chosen_style
        if not confirm_conversion(parent, book, chosen):
            return ""
        apply_choices(dialog, book)
        return library.script_style_of(book) or chosen
    finally:
        dialog.Destroy()
