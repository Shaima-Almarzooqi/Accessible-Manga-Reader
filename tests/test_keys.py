import os
import re
import unittest


class TestArrowKeyHandling(unittest.TestCase):
    """Arrows must reach a radio box's choices.

    Windows builds a radio box from a group box plus one native radio
    button per choice, and those children are not wx windows, so the
    focused window is reported as nothing recognisable. The helper used
    to swallow the key in that case, which left the choices in the
    Reprocess and Ask dialogs unreachable with a screen reader.
    """

    class FakeEvent:
        def __init__(self, code, alt=False, ctrl=False):
            self._code, self._alt, self._ctrl = code, alt, ctrl

        def GetKeyCode(self):
            return self._code

        def AltDown(self):
            return self._alt

        def ControlDown(self):
            return self._ctrl

    def setUp(self):
        from gui import keys

        self.keys = keys
        self.down = self.FakeEvent(list(keys.DOWN_KEYS)[0])

    def test_unknown_focus_never_swallows_the_key(self):
        self.assertFalse(self.keys.consume_arrow_navigation(self.down, None))

    def test_a_radio_box_child_is_recognised_by_its_parent(self):
        from unittest import mock

        import wx

        box = mock.MagicMock(spec=wx.RadioBox)
        box.GetParent.return_value = None
        child = mock.MagicMock()
        child.GetParent.return_value = box
        self.assertFalse(self.keys.consume_arrow_navigation(self.down, child))

    def test_the_radio_box_itself_is_still_recognised(self):
        from unittest import mock

        import wx

        box = mock.MagicMock(spec=wx.RadioBox)
        box.GetParent.return_value = None
        self.assertFalse(self.keys.consume_arrow_navigation(self.down, box))

    def test_an_ordinary_control_still_has_arrows_swallowed(self):
        # The helper's original purpose: Tab, not arrows, moves between
        # buttons.
        from unittest import mock

        plain = mock.MagicMock()
        plain.GetParent.return_value = None
        self.assertTrue(self.keys.consume_arrow_navigation(self.down, plain))

    def test_a_control_inside_a_notebook_page_is_unaffected(self):
        # Only composite controls are looked for up the chain: walking
        # up for a notebook would let arrows move focus inside a tab.
        from unittest import mock

        import wx

        notebook = mock.MagicMock(spec=wx.Notebook)
        notebook.GetParent.return_value = None
        button = mock.MagicMock()
        button.GetParent.return_value = notebook
        self.assertTrue(self.keys.consume_arrow_navigation(self.down, button))

    def test_modified_arrows_are_left_alone(self):
        for event in (
            self.FakeEvent(list(self.keys.DOWN_KEYS)[0], alt=True),
            self.FakeEvent(list(self.keys.DOWN_KEYS)[0], ctrl=True),
        ):
            self.assertFalse(self.keys.consume_arrow_navigation(event, None))


class TestEveryDialogAnswersTheKeyboard(unittest.TestCase):
    """OK and Cancel have to work with Enter and with Space.

    One dialog had buttons parented to the dialog while their sizer
    belonged to a child panel: they drew correctly and never received
    the keys pressed on them. Rather than check the dialogs that were
    fixed, this walks every dialog in the app, so one added later is
    held to the same rule.
    """

    FILES = [
        "ask_dialog.py",
        "audio_dialog.py",
        "character_bank.py",
        "main_frame.py",
        "processing_dialog.py",
        "reading_options.py",
        "reprocess_dialog.py",
        "settings_dialog.py",
    ]

    def dialogs(self):
        """Every wx.Dialog in the GUI, as (file, class, source)."""
        found = []
        for name in self.FILES:
            source = open(os.path.join("gui", name), encoding="utf-8-sig").read()
            starts = [m.start() for m in re.finditer(r"^class \w+\(", source, re.M)]
            for index, start in enumerate(starts):
                end = starts[index + 1] if index + 1 < len(starts) else len(source)
                body = source[start:end]
                if not re.match(r"^class (\w+)\(wx\.Dialog\)", body):
                    continue
                cls = re.match(r"^class (\w+)\(", body).group(1)
                found.append((name, cls, body))
        return found

    def test_the_sweep_finds_the_dialogs(self):
        names = [cls for _file, cls, _body in self.dialogs()]
        self.assertIn("ReadingOptionsDialog", names)
        self.assertIn("SettingsDialog", names)
        self.assertIn("CharactersDialog", names)
        self.assertGreaterEqual(len(names), 8)

    def test_no_dialog_parents_a_button_away_from_its_sizer(self):
        """A button must belong to a window that owns a sizer.

        This is the defect itself: a button parented to the dialog
        while the sizer holding it belongs to a child panel draws in
        the right place and never receives a key press.
        """
        for name, cls, body in self.dialogs():
            where = "%s %s" % (name, cls)
            owners = set(re.findall(r"(\w+)\.SetSizer(?:AndFit)?\(", body))
            owners.discard("")
            self.assertTrue(owners, where)
            parents = set(re.findall(r"wx\.Button\(\s*(\w+)[,)]", body))
            for parent in parents:
                self.assertIn(parent, owners, "%s button on %s" % (where, parent))
            # This one parents the buttons to the dialog itself, which
            # is the arrangement that swallowed the keys.
            self.assertNotIn("self.CreateStdDialogButtonSizer(", body, where)

    def test_every_dialog_names_its_affirmative_and_escape_button(self):
        for name, cls, body in self.dialogs():
            where = "%s %s" % (name, cls)
            self.assertIn("SetAffirmativeId", body, where)
            self.assertIn("SetEscapeId", body, where)

    def test_every_dialog_presses_the_button_the_reader_is_on(self):
        for name, cls, body in self.dialogs():
            where = "%s %s" % (name, cls)
            self.assertIn("activate_focused_button", body, where)

    def test_the_helper_takes_enter_space_and_numpad_enter(self):
        source = open(os.path.join("gui", "keys.py"), encoding="utf-8-sig").read()
        helper = source[source.index("ACTIVATE_KEYS") :]
        helper = helper[: helper.index("def _needs_arrows")]
        for key in ("wx.WXK_RETURN", "wx.WXK_NUMPAD_ENTER", "wx.WXK_SPACE"):
            self.assertIn(key, helper)
        # Only buttons, and only ones the reader can actually press.
        self.assertIn("isinstance(focus, wx.Button)", helper)
        self.assertIn("focus.IsEnabled()", helper)

    def test_a_close_only_dialog_lets_escape_press_close(self):
        bank = open(os.path.join("gui", "character_bank.py"), encoding="utf-8").read()
        pictures = bank[bank.index("class PicturesDialog") :]
        pictures = pictures[: pictures.index("class CharactersDialog")]
        self.assertIn("self.SetEscapeId(wx.ID_OK)", pictures)
