import os
import unittest


class TestTheReadingOptionsWindow(unittest.TestCase):
    """One window where three prompts used to be."""

    def setUp(self):
        self.source = open(os.path.join("gui", "reading_options.py"), encoding="utf-8").read()
        self.frame = open(os.path.join("gui", "main_frame.py"), encoding="utf-8-sig").read()
        self.settings = open(os.path.join("gui", "settings_dialog.py"), encoding="utf-8-sig").read()

    def test_it_holds_all_four_choices(self):
        self.assertIn("wx.RadioBox", self.source)  # script style
        self.assertIn("self.series_name", self.source)  # series
        self.assertIn("self.use_bank", self.source)  # character bank
        self.assertIn("self.instructions", self.source)  # AI instructions

    def test_it_opens_before_processing_a_fresh_book(self):
        handler = self.frame[self.frame.index("def on_process") :]
        handler = handler[: handler.index("def _busy_with")]
        self.assertIn("reading_options.show", handler)
        self.assertIn("show_reading_options", handler)

    def test_the_book_menu_opens_the_same_window(self):
        self.assertIn("def on_reading_options", self.frame)
        self.assertIn("Reading &options for this book", self.frame)

    def test_the_old_prompts_are_gone(self):
        self.assertNotIn("InstructionsDialog", self.frame)
        self.assertNotIn("offer_to_save", self.frame)
        self.assertNotIn("ask_instructions_before_processing", self.frame)

    def test_settings_offers_one_checkbox_in_place_of_two(self):
        self.assertIn("show_reading_options", self.settings)
        self.assertNotIn("ask_instructions_before_processing", self.settings)
        self.assertNotIn("ask_character_bank_after_processing", self.settings)

    def test_the_global_script_style_choice_is_gone(self):
        self.assertNotIn("Script style for new books", self.settings)

    def test_a_series_is_required_before_a_bank_can_be_used(self):
        on_ok = self.source[self.source.index("def on_ok") :]
        on_ok = on_ok[: on_ok.index("def on_cancel")]
        self.assertIn("Enter a series name", on_ok)

    def test_changing_the_style_of_a_read_book_asks_first(self):
        confirm = self.source[self.source.index("def confirm_conversion") :]
        confirm = confirm[: confirm.index("def show")]
        self.assertIn("wx.YES_NO | wx.CANCEL", confirm)
        self.assertIn("has_all_page_images", confirm)
        self.assertIn("book.scripts = {}", confirm)

    def test_the_series_description_counts_what_it_holds(self):
        describe = self.source[self.source.index("def describe_series") :]
        describe = describe[: describe.index("class ReadingOptionsDialog")]
        self.assertIn("no saved characters yet", describe)
        self.assertIn("reference picture", describe)
