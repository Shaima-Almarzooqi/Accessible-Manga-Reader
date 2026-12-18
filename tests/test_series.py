import os
import shutil
import tempfile
import unittest

from core import config


class TestSeriesBank(unittest.TestCase):
    """A character bank kept against the series, not the book.

    A book's notes are thrown away at the book boundary today, so each
    new volume starts knowing nothing the last one learned. These
    cover the storage that lets a series carry what it has worked out
    into its later volumes.
    """

    def setUp(self):
        from core import series

        self.series = series
        self.appdata = tempfile.mkdtemp()
        self.previous = os.environ.get("APPDATA")
        os.environ["APPDATA"] = self.appdata
        os.makedirs(config.data_dir(), exist_ok=True)

    def tearDown(self):
        if self.previous is None:
            os.environ.pop("APPDATA", None)
        else:
            os.environ["APPDATA"] = self.previous
        shutil.rmtree(self.appdata, ignore_errors=True)

    # ----- which series a book belongs to -----------------------------

    def test_volume_and_year_are_not_part_of_the_series(self):
        self.assertEqual(
            "Riverside Diary", self.series.series_name_from_title("Riverside Diary v14 (2012)")
        )

    def test_other_book_markers_are_stripped(self):
        for title, expected in (
            ("Harbour Lights Ch1168", "Harbour Lights"),
            ("Paper Lanterns (Batch 2)", "Paper Lanterns"),
            ("Stone Garden Vol. 3", "Stone Garden"),
            ("Blue Kite - Volume 100", "Blue Kite"),
            ("Silver Fox #12", "Silver Fox"),
        ):
            self.assertEqual(expected, self.series.series_name_from_title(title))

    def test_a_title_with_no_marker_is_its_own_series(self):
        self.assertEqual("Winter Market", self.series.series_name_from_title("Winter Market"))

    def test_a_title_that_is_only_a_marker_is_kept(self):
        # Stripping everything would file the book under "", which
        # would collect every such book into one series.
        self.assertEqual("v14", self.series.series_name_from_title("v14"))

    # ----- the folder a series is stored in ---------------------------

    def test_case_punctuation_and_accents_are_one_series(self):
        self.assertEqual(self.series.slug("Riverside Diary"), self.series.slug("riverside diary!"))
        self.assertEqual(self.series.slug("Hârbour Lights"), self.series.slug("Harbour Lights"))

    def test_titles_in_another_script_do_not_collide(self):
        # Removing non-Latin characters leaves nothing, and every such
        # title would otherwise share one folder and overwrite the
        # previous series' bank.
        first = self.series.slug("アイウエ")
        second = self.series.slug("カキクケ")
        self.assertNotEqual(first, second)
        self.assertTrue(first and second)

    # ----- names the model uses interchangeably -----------------------

    def test_a_short_name_finds_the_character_already_stored(self):
        record = self.series.blank_series("Riverside Diary")
        self.series.set_character(record, "Dorian Vale", "Figure in a long pale coat.")
        self.assertEqual("Dorian Vale", self.series.find_character(record, "Vale")["name"])

    def test_a_surname_finds_the_character_too(self):
        record = self.series.blank_series("Riverside Diary")
        self.series.set_character(record, "Mira Alcott", "Plain.")
        self.assertEqual("Mira Alcott", self.series.find_character(record, "Alcott")["name"])

    def test_a_later_book_does_not_duplicate_the_same_person(self):
        record = self.series.blank_series("Riverside Diary")
        self.series.merge_notes(record, "- Dorian Vale: Figure in a long pale coat.")
        self.series.merge_notes(record, "- Vale: ")
        self.assertEqual(1, len(record["characters"]))

    def test_the_fuller_name_replaces_the_shorter_one(self):
        record = self.series.blank_series("Riverside Diary")
        self.series.set_character(record, "Vale", "Figure in a long pale coat.")
        self.series.set_character(record, "Dorian Vale", "")
        self.assertEqual("Dorian Vale", record["characters"][0]["name"])

    def test_a_blank_description_does_not_wipe_what_is_stored(self):
        record = self.series.blank_series("Riverside Diary")
        self.series.set_character(record, "Vale", "Figure in a long pale coat.")
        self.series.set_character(record, "Vale", "")
        self.assertEqual("Figure in a long pale coat.", record["characters"][0]["description"])

    def test_a_shared_surname_is_left_alone_rather_than_guessed(self):
        # Filing a line under the wrong sibling is worse than not
        # recognising the name at all.
        record = self.series.blank_series("Siblings")
        self.series.set_character(record, "Mira Alcott", "sister")
        self.series.set_character(record, "Jonas Alcott", "brother")
        self.assertIsNone(self.series.find_character(record, "Alcott"))
        self.assertEqual(
            "brother", self.series.find_character(record, "Jonas Alcott")["description"]
        )

    # ----- saving and loading -----------------------------------------

    def test_a_bank_survives_a_differently_spelled_series_name(self):
        record = self.series.blank_series("Riverside Diary")
        self.series.set_character(record, "Vale", "Figure in a long pale coat.")
        self.series.save_series(record)
        back = self.series.load_series("riverside diary!")
        self.assertEqual(1, len(back["characters"]))

    def test_an_unsaved_series_loads_empty_rather_than_failing(self):
        record = self.series.load_series("Never Saved")
        self.assertEqual([], record["characters"])

    def test_a_bank_without_a_name_is_refused(self):
        with self.assertRaises(ValueError):
            self.series.save_series({"name": "  ", "characters": []})

    def test_listing_counts_characters_and_pictures(self):
        record = self.series.blank_series("Riverside Diary")
        self.series.add_picture(record, "Vale", "a.png", "short hair", "p62")
        self.series.save_series(record)
        listed = self.series.list_series()
        self.assertEqual(1, len(listed))
        self.assertEqual(1, listed[0]["characters"])
        self.assertEqual(1, listed[0]["pictures"])

    # ----- pictures a reader cannot see -------------------------------

    def test_a_picture_reads_out_as_its_description_and_source(self):
        line = self.series.describe_picture(
            {"file": "a.png", "description": "figure with short hair", "source": "volume 1, page 5"}
        )
        self.assertEqual("figure with short hair, from volume 1, page 5", line)

    def test_a_picture_with_no_description_says_so(self):
        # A reader who cannot see it has only this line to go on, so a
        # missing description must not look like an ordinary entry.
        line = self.series.describe_picture({"file": "a.png", "source": "volume 1, page 9"})
        self.assertIn("No description", line)

    def test_the_same_file_is_not_stored_twice(self):
        record = self.series.blank_series("Riverside Diary")
        self.series.add_picture(record, "Vale", "a.png", "first", "p1")
        self.series.add_picture(record, "Vale", "a.png", "second", "p1")
        pictures = self.series.find_character(record, "Vale")["pictures"]
        self.assertEqual(1, len(pictures))
        self.assertEqual("second", pictures[0]["description"])

    def test_the_oldest_picture_is_dropped_at_the_limit(self):
        # Every picture is sent with every request, so an unbounded
        # bank would quietly make each request larger and slower.
        record = self.series.blank_series("Riverside Diary")
        limit = self.series.MAX_PICTURES_PER_CHARACTER
        for number in range(limit + 2):
            self.series.add_picture(
                record, "Vale", "%d.png" % number, "crop %d" % number, "page %d" % number
            )
        pictures = self.series.find_character(record, "Vale")["pictures"]
        self.assertEqual(limit, len(pictures))
        self.assertEqual("2.png", pictures[0]["file"])

    def test_removing_a_picture_reports_whether_there_was_one(self):
        record = self.series.blank_series("Riverside Diary")
        self.series.add_picture(record, "Vale", "a.png", "x", "y")
        self.assertTrue(self.series.remove_picture(record, "Vale", "a.png"))
        self.assertFalse(self.series.remove_picture(record, "Vale", "a.png"))

    def test_a_picture_whose_file_is_gone_is_not_sent(self):
        record = self.series.blank_series("Riverside Diary")
        self.series.add_picture(record, "Vale", "missing.png", "x", "y")
        self.series.save_series(record)
        self.assertEqual([], self.series.pictures_for_prompt(record))

    # ----- the format the AI already uses ------------------------------

    def test_notes_round_trip_through_the_block_the_model_writes(self):
        record = self.series.blank_series("Riverside Diary")
        written = (
            "LABELS: thinking, narration, sound effect, text\n"
            "- Mira Alcott: Figure with short dark hair.\n"
            "- Dorian Vale: Figure in a long pale coat."
        )
        added = self.series.merge_notes(record, written)
        self.assertEqual(["Mira Alcott", "Dorian Vale"], added)
        text = self.series.notes_text(record)
        self.assertIn("- Mira Alcott: Figure with short dark hair.", text)
        self.assertNotIn("LABELS", text)

    def test_a_character_with_no_description_still_appears(self):
        record = self.series.blank_series("Riverside Diary")
        self.series.set_character(record, "Vale", "")
        self.assertEqual("- Vale", self.series.notes_text(record))

    def test_deleting_a_series_removes_it_from_the_listing(self):
        record = self.series.blank_series("Riverside Diary")
        self.series.set_character(record, "Vale", "Figure in a long pale coat.")
        self.series.save_series(record)
        self.series.delete_series("Riverside Diary")
        self.assertEqual([], self.series.list_series())

    # ----- what is stored, and what is actually sent ------------------

    def test_the_whole_recurring_cast_can_be_stored(self):
        record = self.series.blank_series("Long Series")
        for number in range(20):
            self.series.set_character(record, "Character %d" % number, "x")
        self.assertEqual(20, len(record["characters"]))

    def test_only_a_bounded_number_of_pictures_is_sent(self):
        # Every picture rides along on every request. Twenty
        # characters at six pictures each would be a hundred and
        # twenty images per call, which a busy service refuses.
        record = self.series.blank_series("Long Series")
        folder = self.series.pictures_dir("Long Series")
        for number in range(20):
            name = "c%d.png" % number
            with open(os.path.join(folder, name), "wb") as handle:
                handle.write(b"x")
            self.series.add_picture(record, "Character %d" % number, name, "crop", "page 1")
        self.series.save_series(record)
        sent = self.series.pictures_for_prompt(record)
        self.assertEqual(self.series.PICTURES_SENT_IN_TOTAL, len(sent))

    def test_one_picture_per_character_is_sent_by_default(self):
        record = self.series.blank_series("Riverside Diary")
        folder = self.series.pictures_dir("Riverside Diary")
        for number in range(4):
            name = "vale-%d.png" % number
            with open(os.path.join(folder, name), "wb") as handle:
                handle.write(b"x")
            self.series.add_picture(record, "Vale", name, "crop", "page 1")
        self.series.save_series(record)
        self.assertEqual(1, len(self.series.pictures_for_prompt(record)))

    def test_a_mentioned_character_is_sent_ahead_of_the_rest(self):
        # Naming orders the bank rather than filtering it: a volume
        # that has mentioned nobody yet still needs the cast, and the
        # cap is what keeps a long series in bounds.
        record = self.series.blank_series("Long Series")
        folder = self.series.pictures_dir("Long Series")
        for who in ("Dorian Vale", "Mira Alcott", "Teacher Brand"):
            name = "%s.png" % self.series.slug(who)
            with open(os.path.join(folder, name), "wb") as handle:
                handle.write(b"x")
            self.series.add_picture(record, who, name, "crop", "page 1")
        self.series.save_series(record)
        sent = self.series.pictures_for_prompt(record, names=["Brand"])
        self.assertEqual("Teacher Brand", sent[0][1])
        self.assertEqual(3, len(sent))

    def test_the_cap_drops_the_characters_nobody_mentioned(self):
        record = self.series.blank_series("Long Series")
        folder = self.series.pictures_dir("Long Series")
        for number in range(20):
            name = "c%d.png" % number
            with open(os.path.join(folder, name), "wb") as handle:
                handle.write(b"x")
            self.series.add_picture(record, "Character %d" % number, name, "crop", "page 1")
        self.series.save_series(record)
        sent = self.series.pictures_for_prompt(record, names=["Character 19"])
        self.assertEqual("Character 19", sent[0][1])
        self.assertEqual(self.series.PICTURES_SENT_IN_TOTAL, len(sent))

    def test_moving_a_picture_up_changes_which_one_is_sent(self):
        # A character may be stored front and profile, in costume and
        # out of it; this is how a reader picks the one to send.
        record = self.series.blank_series("Riverside Diary")
        folder = self.series.pictures_dir("Riverside Diary")
        for name in ("first.png", "second.png"):
            with open(os.path.join(folder, name), "wb") as handle:
                handle.write(b"x")
            self.series.add_picture(record, "Vale", name, name, "page 1")
        self.series.save_series(record)
        self.assertTrue(self.series.promote_picture(record, "Vale", "second.png"))
        sent = self.series.pictures_for_prompt(record)
        self.assertTrue(sent[0][0].endswith("second.png"))

    def test_promoting_a_picture_that_is_not_there_reports_it(self):
        record = self.series.blank_series("Riverside Diary")
        self.series.set_character(record, "Vale", "x")
        self.assertFalse(self.series.promote_picture(record, "Vale", "no.png"))

    # ----- names the reader chooses -----------------------------------

    def test_a_name_the_reader_typed_is_not_overwritten(self):
        # Scripts call a character whatever the bank calls them, so
        # shortening Dorian Vale to Vale decides how every later
        # volume reads. A book mentioning the full name must not
        # quietly undo that.
        record = self.series.blank_series("Riverside Diary")
        self.series.merge_notes(record, "- Dorian Vale: coat.")
        self.series.set_character(record, "Vale", "", chosen_by_reader=True)
        self.series.merge_notes(record, "- Dorian Vale: more detail.")
        self.assertEqual("Vale", record["characters"][0]["name"])

    def test_a_chosen_name_still_takes_new_descriptions(self):
        record = self.series.blank_series("Riverside Diary")
        self.series.set_character(record, "Vale", "", chosen_by_reader=True)
        self.series.merge_notes(record, "- Dorian Vale: wears a coat.")
        self.assertEqual("wears a coat.", record["characters"][0]["description"])

    def test_the_fuller_name_still_wins_when_nobody_chose(self):
        record = self.series.blank_series("Riverside Diary")
        self.series.merge_notes(record, "- Vale: coat.")
        self.series.merge_notes(record, "- Dorian Vale: more.")
        self.assertEqual("Dorian Vale", record["characters"][0]["name"])

    def test_a_chosen_name_is_what_the_script_is_told(self):
        record = self.series.blank_series("Riverside Diary")
        self.series.merge_notes(record, "- Dorian Vale: coat.")
        self.series.set_character(record, "Vale", "", chosen_by_reader=True)
        self.assertIn("- Vale:", self.series.notes_text(record))
        self.assertNotIn("Dorian", self.series.notes_text(record))

    def test_a_chosen_name_survives_saving_and_loading(self):
        record = self.series.blank_series("Riverside Diary")
        self.series.set_character(record, "Vale", "coat", chosen_by_reader=True)
        self.series.save_series(record)
        back = self.series.load_series("Riverside Diary")
        self.series.merge_notes(back, "- Dorian Vale: more.")
        self.assertEqual("Vale", back["characters"][0]["name"])


class TestWorkingOutWhichSeriesABookBelongsTo(unittest.TestCase):
    """Chapter files are named after the chapter, not the series.

    A book downloaded as "Ch001" tells the app nothing about which
    series it belongs to. Suggesting that title would file every
    chapter as a series of its own, and two unrelated series both
    downloaded as "Ch001" would share one bank, so one series'
    characters would be used to read the other.
    """

    def setUp(self):
        from core import series

        self.series = series

    class _Book:
        def __init__(self, title="", source="", series=""):
            self.title = title
            self.source = source
            self.series = series

    def test_a_title_that_is_only_a_chapter_marker_is_recognised(self):
        for title in [
            "Ch001",
            "Vol01",
            "v03",
            "Chapter 12",
            "01",
            "Vol. 2",
            "[Scan] Ch 4",
            "volume_7",
            "ep12",
            "",
        ]:
            self.assertTrue(self.series.says_nothing_about_the_series(title), title)

    def test_a_real_title_is_not_mistaken_for_a_marker(self):
        for title in [
            "Riverside Diary",
            "Riverside Diary v14 (2012)",
            "Chapter of Rain",
            "Bookshop",
            "Harbour Lights 2",
        ]:
            self.assertFalse(self.series.says_nothing_about_the_series(title), title)

    def test_a_named_title_is_still_suggested(self):
        book = self._Book(title="Riverside Diary v14 (2012)")
        self.assertEqual(self.series.suggested_series_name(book), "Riverside Diary")

    def test_a_chapter_file_falls_back_to_its_folder(self):
        book = self._Book(title="Ch001", source=r"C:\Comics\Riverside Diary\Ch001.cbz")
        self.assertEqual(self.series.suggested_series_name(book), "Riverside Diary")

    def test_the_folder_loses_its_own_volume_marker(self):
        book = self._Book(title="Ch001", source=r"C:\Comics\Riverside Diary v2\Ch001.cbz")
        self.assertEqual(self.series.suggested_series_name(book), "Riverside Diary")

    def test_a_batch_of_images_is_read_from_the_first_path(self):
        book = self._Book(
            title="Ch001",
            source=(
                r"C:\Comics\Harbour Lights\a.jpg|"
                r"C:\Comics\Harbour Lights\b.jpg"
            ),
        )
        self.assertEqual(self.series.suggested_series_name(book), "Harbour Lights")

    def test_forward_slashes_work_the_same_way(self):
        book = self._Book(title="Ch001", source="/comics/Harbour Lights/Ch001.cbz")
        self.assertEqual(self.series.suggested_series_name(book), "Harbour Lights")

    def test_nothing_is_suggested_when_the_folder_says_nothing_either(self):
        book = self._Book(title="Vol01", source=r"C:\Comics\Ch001\Vol01.cbz")
        self.assertEqual(self.series.suggested_series_name(book), "")

    def test_nothing_is_suggested_when_there_is_no_source(self):
        self.assertEqual(self.series.suggested_series_name(self._Book(title="Ch002")), "")

    def test_two_chapter_files_from_different_series_stay_apart(self):
        first = self._Book(title="Ch001", source=r"C:\Comics\Riverside Diary\Ch001.cbz")
        second = self._Book(title="Ch001", source=r"C:\Comics\Harbour Lights\Ch001.cbz")
        self.assertNotEqual(
            self.series.suggested_series_name(first), self.series.suggested_series_name(second)
        )
        self.assertNotEqual(
            self.series.slug(self.series.suggested_series_name(first)),
            self.series.slug(self.series.suggested_series_name(second)),
        )

    def test_the_book_s_own_series_wins_over_any_guess(self):
        book = self._Book(
            title="Ch001", source=r"C:\Comics\Riverside Diary\Ch001.cbz", series="Harbour Lights"
        )
        self.assertEqual(self.series.suggested_series_name(book), "Harbour Lights")


class TestPuttingABookIntoASeries(unittest.TestCase):
    """Attaching a book to a bank, from either end.

    A bank does nothing until a book points at it, and a series name
    typed slightly differently each time is how one series becomes
    two banks. So the series already saved are offered to pick from,
    and the whole library can be ticked off from the bank itself.
    """

    def setUp(self):
        self.bank = open(os.path.join("gui", "character_bank.py"), encoding="utf-8-sig").read()
        self.frame = open(os.path.join("gui", "main_frame.py"), encoding="utf-8-sig").read()
        self.settings = open(os.path.join("gui", "settings_dialog.py"), encoding="utf-8-sig").read()

    def test_the_saved_series_are_offered_to_choose_from(self):
        dialog = self.bank[self.bank.index("class ChooseSeriesDialog") :]
        self.assertIn("series.list_series()", dialog)
        self.assertIn("wx.ListBox", dialog)

    def test_a_new_name_can_still_be_typed(self):
        dialog = self.bank[self.bank.index("class ChooseSeriesDialog") :]
        self.assertIn("new series name", dialog)
        self.assertIn("wx.TextCtrl", dialog)

    def test_the_book_menu_offers_the_list_instead_of_a_bare_box(self):
        handler = self.frame[self.frame.index("def on_character_bank") :]
        handler = handler[: handler.index("def on_reading_options")]
        self.assertIn("character_bank.choose_series", handler)
        self.assertNotIn("wx.TextEntryDialog", handler)

    def test_a_suggestion_that_names_a_saved_series_selects_it(self):
        from core import series

        names = ["Riverside Diary", "Harbour Lights"]
        self.assertEqual(series.index_of_series(names, "riverside diary!"), 0)
        self.assertEqual(series.index_of_series(names, "Harbour Lights"), 1)
        self.assertIsNone(series.index_of_series(names, "Something Else"))
        self.assertIsNone(series.index_of_series(names, ""))
        dialog = self.bank[self.bank.index("class ChooseSeriesDialog") :]
        self.assertIn("index_of_series", dialog)

    def test_two_spellings_of_one_series_are_treated_as_one(self):
        from core import series

        self.assertTrue(series.same_series("Riverside Diary", "riverside diary"))
        self.assertFalse(series.same_series("Riverside Diary", "Harbour Lights"))
        self.assertFalse(series.same_series("", "Riverside Diary"))

    def test_the_bank_tab_can_list_the_books_in_a_series(self):
        self.assertIn("on_bank_books", self.settings)
        self.assertIn("Books in the selected series", self.settings)
        self.assertIn("character_bank.BooksDialog", self.settings)

    def test_the_books_dialog_ticks_off_the_whole_library(self):
        dialog = self.bank[self.bank.index("class BooksDialog") :]
        self.assertIn("library.list_books()", dialog)
        self.assertIn("wx.CheckListBox", dialog)

    def test_a_book_already_in_another_series_says_so(self):
        dialog = self.bank[self.bank.index("class BooksDialog") :]
        entry = dialog[dialog.index("def _entry") :]
        self.assertIn('"%s, in %s"', entry)

    def test_unticking_only_clears_this_series(self):
        dialog = self.bank[self.bank.index("class BooksDialog") :]
        on_ok = dialog[dialog.index("def on_ok") :]
        self.assertIn("same_series(current, self.series_name)", on_ok)
        self.assertIn('book.series = ""', on_ok)

    def test_settings_reloads_the_books_it_may_have_moved(self):
        handler = self.frame[self.frame.index("def on_settings") :]
        handler = handler[: handler.index("def ", 10)]
        self.assertIn("refresh_books", handler)


class TestReadingTheCharactersTheModelWrote(unittest.TestCase):
    """The notes the app's own prompt asks for have to parse.

    The prompt asks for "name, visual features, role" and forbids
    bullets. An earlier parser read only "- Name: description", so it
    read nothing at all: no character ever reached a bank, the offer
    to save them never appeared because the list was empty, and every
    run reported no characters even while the book was learning them.
    """

    def setUp(self):
        from core import series

        self.series = series

    def test_the_format_the_prompt_asks_for_is_read(self):
        notes = (
            "LABELS: thinking, narration, sound effect, text\n"
            "Dorian Vale, tall man with a scarred jaw, the harbour "
            "master\n"
            "Mara, short dark hair and a courier's satchel, his niece\n"
        )
        self.assertEqual(
            self.series.notes_from_text(notes),
            [
                ("Dorian Vale", "tall man with a scarred jaw, the harbour master"),
                ("Mara", "short dark hair and a courier's satchel, his niece"),
            ],
        )

    def test_a_readers_own_bullet_notes_still_work(self):
        notes = "- Dorian Vale: tall man with a scarred jaw\n"
        self.assertEqual(
            self.series.notes_from_text(notes), [("Dorian Vale", "tall man with a scarred jaw")]
        )

    def test_a_plain_colon_line_works_too(self):
        notes = "Mara: short dark hair, a courier's satchel\n"
        self.assertEqual(
            self.series.notes_from_text(notes), [("Mara", "short dark hair, a courier's satchel")]
        )

    def test_the_labels_line_is_not_a_character(self):
        notes = "LABELS: thinking, narration, sound effect, text\n"
        self.assertEqual(self.series.notes_from_text(notes), [])

    def test_a_sentence_is_not_mistaken_for_a_character(self):
        for line in [
            "She turns away, and the room goes quiet.",
            "After the long walk home, nothing was said.",
            "Hello, hi",
            "Dorian Vale",
            "",
        ]:
            self.assertEqual(self.series.notes_from_text(line), [], line)

    def test_the_names_reach_the_run_and_the_bank(self):
        notes = "Dorian Vale, tall man with a scarred jaw\nMara, short dark hair and a satchel\n"
        self.assertEqual(self.series.names_in_notes(notes), ["Dorian Vale", "Mara"])
        record = self.series.blank_series("Harbour Lights")
        self.assertEqual(self.series.merge_notes(record, notes), ["Dorian Vale", "Mara"])
        self.assertEqual(len(record["characters"]), 2)


class TestOptionsRememberedForASeries(unittest.TestCase):
    """Set up a series once, not once per volume."""

    def setUp(self):
        from core import series

        self.series = series
        self.appdata = tempfile.mkdtemp()
        self.previous = os.environ.get("APPDATA")
        os.environ["APPDATA"] = self.appdata
        os.makedirs(config.data_dir(), exist_ok=True)

    def tearDown(self):
        if self.previous is None:
            os.environ.pop("APPDATA", None)
        else:
            os.environ["APPDATA"] = self.previous
        shutil.rmtree(self.appdata, ignore_errors=True)

    def test_a_new_series_starts_with_the_app_defaults(self):
        options = self.series.options_of(self.series.blank_series("Harbour Lights"))
        self.assertEqual(options["script_style"], "")
        self.assertTrue(options["use_character_bank"])
        self.assertEqual(options["user_instructions"], "")

    def test_choices_survive_saving_and_loading(self):
        record = self.series.blank_series("Harbour Lights")
        self.series.remember_options(
            record,
            script_style="story",
            use_character_bank=False,
            user_instructions="Use surnames.",
        )
        self.series.save_series(record)

        options = self.series.options_of(self.series.load_series("Harbour Lights"))
        self.assertEqual(options["script_style"], "story")
        self.assertFalse(options["use_character_bank"])
        self.assertEqual(options["user_instructions"], "Use surnames.")

    def test_a_record_saved_before_options_existed_still_loads(self):
        record = {"name": "Harbour Lights", "characters": []}
        self.series.save_series(record)
        options = self.series.options_of(self.series.load_series("Harbour Lights"))
        self.assertTrue(options["use_character_bank"])

    def test_remembering_nothing_is_harmless(self):
        self.series.remember_options(None)


class TestTheNotesBlockKeepsItsCast(unittest.TestCase):
    """Characters met early used to fall out of the notes.

    The model rewrites the whole block each batch under a word limit,
    so as the cast grows it drops the people it met first -- the notes
    shrink, and from then on those characters are strangers again on
    every page. The model's own text is kept; only the names it
    stopped mentioning are put back.
    """

    def setUp(self):
        from core import series

        self.series = series
        self.previous = (
            "LABELS: thinking, narration, sound effect, text\n"
            "Dorian Vale, tall man with a scarred jaw\n"
            "Mara, short dark hair and a satchel\n"
            "Elin, the lighthouse keeper\n"
        )
        self.fresh = (
            "LABELS: thinking, narration, sound effect, text\n"
            "Mara, short dark hair, now in a harbour coat\n"
            "Tobias, a boy with a kite\n"
        )

    def merged(self):
        return self.series.notes_with_dropped_characters(self.previous, self.fresh)

    def test_nobody_is_lost(self):
        self.assertEqual(
            self.series.names_in_notes(self.merged()), ["Mara", "Tobias", "Dorian Vale", "Elin"]
        )

    def test_the_fresh_description_wins(self):
        merged = self.merged()
        self.assertIn("now in a harbour coat", merged)
        self.assertNotIn("short dark hair and a satchel", merged)

    def test_the_models_own_block_is_left_as_it_wrote_it(self):
        self.assertTrue(self.merged().startswith(self.fresh.rstrip()))

    def test_a_first_batch_has_nothing_to_restore(self):
        self.assertEqual(self.series.notes_with_dropped_characters("", self.fresh), self.fresh)

    def test_a_batch_that_reported_no_notes_keeps_what_was_known(self):
        self.assertEqual(
            self.series.notes_with_dropped_characters(self.previous, ""), self.previous
        )

    def test_a_name_spelled_differently_is_not_doubled(self):
        merged = self.series.notes_with_dropped_characters(
            "Mara, short dark hair\n", "mara, in a harbour coat\n"
        )
        self.assertEqual(len(self.series.names_in_notes(merged)), 1)

    def test_the_block_cannot_grow_without_end(self):
        many = "\n".join("Person %d, a description of them" % number for number in range(80))
        merged = self.series.notes_with_dropped_characters(many, "Someone Else, newly arrived\n")
        self.assertLessEqual(
            len(self.series.names_in_notes(merged)), self.series.MAX_RESTORED_CHARACTERS + 1
        )

    def test_the_cast_survives_several_batches(self):
        # What the log showed: notes going 316 -> 287 characters as the
        # model forgot people. Each batch here names only its own.
        notes = ""
        for batch in range(4):
            fresh = "Person %d, seen on this page\n" % batch
            notes = self.series.notes_with_dropped_characters(notes, fresh)
        self.assertEqual(
            sorted(self.series.names_in_notes(notes)),
            ["Person 0", "Person 1", "Person 2", "Person 3"],
        )

    def test_the_processor_merges_rather_than_replaces(self):
        source = open(os.path.join("core", "processor.py"), encoding="utf-8-sig").read()
        self.assertIn(
            "series.notes_with_dropped_characters(book.character_notes,notes)",
            "".join(source.split()),
        )
