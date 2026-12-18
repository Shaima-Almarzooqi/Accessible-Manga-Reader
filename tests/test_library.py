import json
import os
import shutil
import tempfile
import unittest

from core import app_settings, config, library
from tests.helpers import WorkspaceTestCase, make_test_image


class TestLibrary(WorkspaceTestCase):
    def _book_with_pages(self, count):
        book = library.Book(self.workspace)
        book.title = "Test Volume"
        pages_dir = os.path.join(self.workspace, "pages")
        os.makedirs(pages_dir, exist_ok=True)
        for i in range(1, count + 1):
            make_test_image().save(os.path.join(pages_dir, "%04d.jpg" % i), "JPEG")
        book.detect_page_count()
        return book

    def test_save_load_round_trip(self):
        book = self._book_with_pages(3)
        book.scripts[1] = "Panel 1: something happens."
        book.character_notes = "Hero: red scarf."
        book.user_instructions = "The main character is Yuki."
        book.script_style = "story"
        book.last_position = 42
        book.save()

        loaded = library.Book.load(self.workspace)
        loaded.detect_page_count()
        self.assertEqual(loaded.title, "Test Volume")
        self.assertEqual(loaded.scripts[1], "Panel 1: something happens.")
        self.assertEqual(loaded.character_notes, "Hero: red scarf.")
        self.assertEqual(loaded.user_instructions, "The main character is Yuki.")
        self.assertEqual(loaded.script_style, "story")
        self.assertEqual(loaded.last_position, 42)
        self.assertEqual(loaded.page_count, 3)

    def test_an_old_processed_book_is_a_panel_script(self):
        book = self._book_with_pages(1)
        with open(book.meta_path, "w", encoding="utf-8") as handle:
            json.dump({"page_count": 1, "scripts": {"1": "Panel 1: A door opens."}}, handle)
        loaded = library.Book.load(self.workspace)
        self.assertEqual(loaded.script_style, "panel")
        self.assertEqual(library.script_style_of(loaded), "panel")

    def test_a_book_keeps_one_style_whatever_the_settings_ask(self):
        for style, scripts, asked, used in (
            ("panel", {1: "Panel 1: A door."}, "story", "panel"),
            ("story", {}, "panel", "story"),
            ("", {}, "story", "panel"),
        ):
            book = self._book_with_pages(1)
            book.script_style, book.scripts = style, scripts
            settings = library.processing_settings(book, {"script_style": asked})
            self.assertEqual(settings["script_style"], used)

    def test_resume_logic(self):
        book = self._book_with_pages(5)
        book.scripts[1] = "done"
        book.scripts[2] = "done"
        book.scripts[4] = "done"
        self.assertEqual(book.unprocessed_pages(), [3, 5])
        self.assertFalse(book.is_complete())
        book.scripts[3] = "done"
        book.scripts[5] = "done"
        self.assertTrue(book.is_complete())

    def test_full_text_includes_placeholders(self):
        book = self._book_with_pages(2)
        book.scripts[1] = "Panel 1: dawn over the city."
        text = book.full_text()
        self.assertIn("Page 1 of 2", text)
        self.assertNotIn("===", text)
        self.assertIn("dawn over the city", text)
        self.assertIn("not been processed yet", text)

    def test_whole_book_reprocessing_needs_every_page_image(self):
        book = self._book_with_pages(2)
        self.assertTrue(book.has_all_page_images())
        os.remove(book.page_image_path(2))
        self.assertTrue(book.has_page_images())
        self.assertFalse(book.has_all_page_images())

    def test_unicode_scripts_survive_round_trip(self):
        # Non-ASCII scripts must survive the JSON round trip.
        book = self._book_with_pages(1)
        book.scripts[1] = 'Aiko: "Ã‡ok teÅŸekkÃ¼rler! ã‚ã‚ŠãŒã¨ã† â™ª"'
        book.save()
        loaded = library.Book.load(self.workspace)
        self.assertEqual(loaded.scripts[1], 'Aiko: "Ã‡ok teÅŸekkÃ¼rler! ã‚ã‚ŠãŒã¨ã† â™ª"')


class TestBookKindAndPositions(unittest.TestCase):
    def test_source_kind_and_panel_position_round_trip(self):
        tmp = tempfile.mkdtemp(prefix="amr_kind_")
        try:
            book = library.Book(tmp)
            book.title = "Images batch"
            book.source_kind = "images"
            book.last_page = 7
            book.last_panel = 2
            book.save()
            loaded = library.Book.load(tmp)
            self.assertEqual(loaded.source_kind, "images")
            self.assertEqual(loaded.last_page, 7)
            self.assertEqual(loaded.last_panel, 2)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_new_settings_defaults(self):
        self.assertEqual(app_settings.DEFAULTS["reader_view"], "book")
        self.assertEqual(app_settings.DEFAULTS["gemini_model"], "gemini-3.6-flash")


class TestCurrentPageForRanges(unittest.TestCase):
    """Every range dialog starts on the page you are on.

    Starting at page one meant retyping the number already in front of
    you, every time.
    """

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.tmp, "pages"))
        self.book = library.Book(self.tmp)
        self.book.page_count = 189
        self.book.last_page = 42

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_the_reader_wins_when_a_book_is_open(self):
        class Reader:
            current_page = 77

        self.assertEqual(library.current_page_of(self.book, Reader()), 77)

    def test_the_saved_position_is_used_from_the_library(self):
        self.assertEqual(library.current_page_of(self.book), 42)

    def test_a_position_past_the_end_is_brought_back(self):
        self.book.last_page = 5000
        self.assertEqual(library.current_page_of(self.book), 189)

    def test_an_unread_book_starts_at_one(self):
        self.book.last_page = 0
        self.assertEqual(library.current_page_of(self.book), 1)

    def test_nonsense_does_not_break_it(self):
        self.book.last_page = "somewhere"
        self.assertEqual(library.current_page_of(self.book), 1)


class TestMovingBooks(unittest.TestCase):
    """Books can be put in the order the reader wants them.

    A library nobody has reordered still comes out alphabetically, so
    this changes nothing until somebody uses it.
    """

    def setUp(self):
        self.appdata = tempfile.mkdtemp()
        self.previous = os.environ.get("APPDATA")
        os.environ["APPDATA"] = self.appdata
        root = config.books_dir()
        os.makedirs(root, exist_ok=True)
        for folder, title in (("a", "Cherry"), ("b", "Apple"), ("c", "Banana")):
            workspace = os.path.join(root, folder)
            os.makedirs(os.path.join(workspace, "pages"), exist_ok=True)
            book = library.Book(workspace)
            book.title = title
            book.page_count = 1
            book.save()

    def tearDown(self):
        if self.previous is None:
            os.environ.pop("APPDATA", None)
        else:
            os.environ["APPDATA"] = self.previous
        shutil.rmtree(self.appdata, ignore_errors=True)

    def _titles(self):
        return [book.title for book in library.list_books()]

    def _find(self, title):
        return [b for b in library.list_books() if b.title == title][0]

    def test_an_untouched_library_is_still_alphabetical(self):
        self.assertEqual(self._titles(), ["Apple", "Banana", "Cherry"])

    def test_a_book_moves_up(self):
        library.move_book(self._find("Banana"), -1)
        self.assertEqual(self._titles(), ["Banana", "Apple", "Cherry"])

    def test_a_book_moves_down(self):
        library.move_book(self._find("Apple"), 1)
        self.assertEqual(self._titles(), ["Banana", "Apple", "Cherry"])

    def test_the_order_survives_reloading(self):
        # The whole point: it is remembered, not just shown.
        library.move_book(self._find("Cherry"), -1)
        self.assertEqual(self._titles(), ["Apple", "Cherry", "Banana"])
        self.assertEqual(self._titles(), ["Apple", "Cherry", "Banana"])

    def test_the_top_book_cannot_go_further_up(self):
        self.assertIsNone(library.move_book(self._find("Apple"), -1))

    def test_the_bottom_book_cannot_go_further_down(self):
        self.assertIsNone(library.move_book(self._find("Cherry"), 1))

    def test_a_refused_move_changes_nothing(self):
        before = self._titles()
        library.move_book(self._find("Apple"), -1)
        self.assertEqual(self._titles(), before)

    def test_moving_back_and_forth_returns_to_where_it_was(self):
        library.move_book(self._find("Apple"), 1)
        library.move_book(self._find("Apple"), -1)
        self.assertEqual(self._titles(), ["Apple", "Banana", "Cherry"])

    def test_a_new_book_joins_the_end_of_an_arranged_library(self):
        # Not the front: putting the newest import above an order the
        # reader chose on purpose would undo the arranging.
        library.move_book(self._find("Cherry"), -1)
        arranged = self._titles()
        library.create_book("d", "Damson", "src")
        self.assertEqual(self._titles(), arranged + ["Damson"])

    def test_new_books_still_sort_by_title_until_something_is_moved(self):
        # Nothing has been arranged, so titles decide, and an import
        # lands where the alphabet puts it rather than at the end.
        library.create_book("d", "Damson", "src")
        self.assertEqual(self._titles(), ["Apple", "Banana", "Cherry", "Damson"])

    def test_several_imports_keep_their_order_at_the_end(self):
        library.move_book(self._find("Cherry"), -1)
        library.create_book("d", "Zebra", "src")
        library.create_book("e", "Mango", "src")
        self.assertEqual(self._titles()[-2:], ["Zebra", "Mango"])

    def test_a_book_imported_at_the_end_can_still_be_moved(self):
        library.move_book(self._find("Cherry"), -1)
        library.create_book("d", "Damson", "src")
        library.move_book(self._find("Damson"), -1)
        self.assertEqual(self._titles()[-2:], ["Damson", "Banana"])


class TestFinishedReading(unittest.TestCase):
    """Marking a book as read. The mark is the reader's, never inferred
    from where they happen to have stopped."""

    def setUp(self):
        self.appdata = tempfile.mkdtemp()
        self.previous = os.environ.get("APPDATA")
        os.environ["APPDATA"] = self.appdata
        root = config.books_dir()
        os.makedirs(root, exist_ok=True)
        workspace = os.path.join(root, "a")
        os.makedirs(os.path.join(workspace, "pages"), exist_ok=True)
        book = library.Book(workspace)
        book.title = "Cherry"
        book.page_count = 10
        book.save()
        self.workspace = workspace

    def tearDown(self):
        if self.previous is None:
            os.environ.pop("APPDATA", None)
        else:
            os.environ["APPDATA"] = self.previous
        shutil.rmtree(self.appdata, ignore_errors=True)

    def _reload(self):
        return library.Book.load(self.workspace)

    def test_a_book_with_no_mark_is_not_finished(self):
        # Covers a new book and one made before the feature existed:
        # neither has the marker file, so they load the same way.
        self.assertFalse(self._reload().finished)

    def test_marking_is_remembered(self):
        library.set_finished(self._reload(), True)
        self.assertTrue(self._reload().finished)

    def test_the_mark_can_be_taken_back(self):
        library.set_finished(self._reload(), True)
        library.set_finished(self._reload(), False)
        self.assertFalse(self._reload().finished)

    def test_setting_it_reports_the_new_state(self):
        self.assertTrue(library.set_finished(self._reload(), True))
        self.assertFalse(library.set_finished(self._reload(), False))

    def test_reaching_the_last_page_does_not_mark_it(self):
        # Being on the last page is not the same as being done, and a
        # reader who flicks to the end has not finished the book.
        book = self._reload()
        book.last_page = book.page_count
        book.save()
        self.assertFalse(self._reload().finished)

    def test_marking_leaves_the_reading_position_alone(self):
        # A book marked by mistake and unmarked again is exactly where
        # it was, and a finished book still reopens where it stopped.
        book = self._reload()
        book.last_page = 4
        book.last_position = 120
        book.save()
        library.set_finished(self._reload(), True)
        library.set_finished(self._reload(), False)
        again = self._reload()
        self.assertEqual(again.last_page, 4)
        self.assertEqual(again.last_position, 120)

    def test_the_mark_is_not_kept_in_the_book_file(self):
        # It lives in a file of its own precisely so that a whole-file
        # save of book.json cannot carry a stale value over it.
        library.set_finished(self._reload(), True)
        with open(os.path.join(self.workspace, "book.json"), encoding="utf-8") as f:
            self.assertNotIn("finished", json.load(f))

    def test_a_stale_copy_saving_does_not_clear_the_mark(self):
        # The reader window and a running processing job each hold a
        # Book for as long as they are open and save it periodically.
        # A copy loaded before the mark was made must not undo it.
        stale = self._reload()
        library.set_finished(self._reload(), True)
        stale.last_page = 3
        stale.save()
        self.assertTrue(self._reload().finished)

    def test_a_stale_copy_saving_does_not_restore_a_cleared_mark(self):
        # The same hazard the other way round.
        library.set_finished(self._reload(), True)
        stale = self._reload()
        library.set_finished(self._reload(), False)
        stale.save()
        self.assertFalse(self._reload().finished)

    def test_a_marked_book_reports_it_through_any_copy(self):
        # Read from disk each time, so two live copies never disagree.
        one, two = self._reload(), self._reload()
        library.set_finished(one, True)
        self.assertTrue(two.finished)

    def test_clearing_a_mark_that_was_never_set_is_harmless(self):
        self.assertFalse(library.set_finished(self._reload(), False))

    def test_a_vanished_workspace_is_reported_not_raised(self):
        # Pressing the key must never throw into the window. The state
        # read back is the real one, so a mark that did not take comes
        # back as not taken and the caller can say so.
        book = self._reload()
        shutil.rmtree(self.workspace)
        self.assertFalse(library.set_finished(book, True))

    def test_clearing_a_mark_in_a_vanished_workspace_is_quiet(self):
        book = self._reload()
        library.set_finished(book, True)
        shutil.rmtree(self.workspace)
        self.assertFalse(library.set_finished(book, False))

    def test_a_reimport_does_not_inherit_an_old_mark(self):
        # A delete that could not remove everything can leave the mark
        # behind; a book imported into that folder is not finished.
        library.set_finished(self._reload(), True)
        os.remove(os.path.join(self.workspace, "book.json"))
        fresh = library.create_book(os.path.basename(self.workspace), "Something else", "src")
        self.assertFalse(fresh.finished)

    def test_reusing_a_workspace_keeps_an_existing_book_marked(self):
        # Importing the same source again reuses its workspace and
        # returns the book already there, mark and all.
        library.set_finished(self._reload(), True)
        again = library.create_book(os.path.basename(self.workspace), "Cherry", "src")
        self.assertTrue(again.finished)

    def test_the_mark_does_not_disturb_the_order(self):
        for folder, title in (("b", "Apple"), ("c", "Banana")):
            workspace = os.path.join(config.books_dir(), folder)
            os.makedirs(workspace, exist_ok=True)
            book = library.Book(workspace)
            book.title = title
            book.save()
        before = [b.title for b in library.list_books()]
        library.set_finished(self._reload(), True)
        self.assertEqual([b.title for b in library.list_books()], before)


class TestLibraryStatusText(unittest.TestCase):
    """What a screen reader reads out for each book in the library.

    This line is the whole of what a reader hears when arrowing down
    the list, so each wording is pinned rather than left to the window.
    """

    def setUp(self):
        self.appdata = tempfile.mkdtemp()
        self.previous = os.environ.get("APPDATA")
        os.environ["APPDATA"] = self.appdata
        self.workspace = os.path.join(config.books_dir(), "a")
        os.makedirs(self.workspace, exist_ok=True)

    def tearDown(self):
        if self.previous is None:
            os.environ.pop("APPDATA", None)
        else:
            os.environ["APPDATA"] = self.previous
        shutil.rmtree(self.appdata, ignore_errors=True)

    def _book(self, pages=3, done=None, finished=False):
        book = library.Book(self.workspace)
        book.title = "Cherry"
        book.page_count = pages
        done = pages if done is None else done
        book.scripts = {n: "text" for n in range(1, done + 1)}
        if finished:
            library.set_finished(book, True)
        return book

    def test_a_processed_book_is_ready_to_read(self):
        self.assertEqual(library.status_text(self._book()), "ready to read, 3 pages")

    def test_a_finished_book_is_not_told_it_is_ready_to_read(self):
        # It has been read. Saying "ready to read" after the reader has
        # marked it done is noise in front of everything else.
        self.assertEqual(library.status_text(self._book(finished=True)), "finished, 3 pages")

    def test_a_finished_book_still_gives_its_length(self):
        status = library.status_text(self._book(pages=208, finished=True))
        self.assertEqual(status, "finished, 208 pages")
        self.assertNotIn("ready to read", status)

    def test_the_mark_is_heard_first(self):
        # Before the counts, so arrowing down the library does not mean
        # listening past a page count to learn the book was finished.
        self.assertTrue(library.status_text(self._book(finished=True)).startswith("finished, "))

    def test_a_part_processed_book_reports_its_progress(self):
        self.assertEqual(
            library.status_text(self._book(pages=17, done=12)), "12 of 17 pages processed"
        )

    def test_a_finished_part_processed_book_keeps_its_progress(self):
        # The unconverted pages are worth saying: the mark means the
        # reader is done, not that every page was converted. This has no
        # "ready to read" in it to drop.
        self.assertEqual(
            library.status_text(self._book(pages=17, done=12, finished=True)),
            "finished, 12 of 17 pages processed",
        )

    def test_a_book_with_no_pages_says_so(self):
        self.assertEqual(library.status_text(self._book(pages=0, done=0)), "no pages")

    def test_a_running_job_is_announced(self):
        status = library.status_text(self._book(pages=17, done=2), processing=True)
        self.assertEqual(status, "being processed now, 2 of 17 pages processed")

    def test_a_finished_book_being_reprocessed_reports_both(self):
        status = library.status_text(self._book(finished=True), processing=True)
        self.assertEqual(status, "finished, being processed now, 3 pages")

    def test_nothing_is_announced_twice(self):
        for finished in (False, True):
            for processing in (False, True):
                status = library.status_text(self._book(finished=finished), processing=processing)
                self.assertEqual(status.count("finished,"), 1 if finished else 0, status)
                self.assertEqual(status.count("pages"), 1, status)


class TestRangeForScope(unittest.TestCase):
    """The page fields have to agree with the chosen scope.

    They stay enabled whatever is selected, because a disabled control
    is skipped by Tab and its value is never announced. That means they
    are read out even when the choice is the whole book, so leaving
    them showing "from page 42" contradicted the choice.
    """

    def test_the_whole_book_starts_at_one(self):
        self.assertEqual(library.range_for_scope("whole", 42, 189), (1, 189))

    def test_a_range_starts_where_the_reader_is(self):
        self.assertEqual(library.range_for_scope("range", 42, 189), (42, 189))

    def test_this_page_is_just_that_page(self):
        self.assertEqual(library.range_for_scope("current", 42, 189), (42, 42))

    def test_a_position_past_the_end_is_brought_back(self):
        self.assertEqual(library.range_for_scope("range", 500, 189), (189, 189))

    def test_an_unread_book_starts_at_one(self):
        self.assertEqual(library.range_for_scope("range", 0, 189), (1, 189))

    def test_a_single_page_book_is_not_confused(self):
        self.assertEqual(library.range_for_scope("whole", 1, 1), (1, 1))

    def test_changing_your_mind_returns_the_reader(self):
        # Choosing the whole book and going back to a range should not
        # lose the page you were on.
        self.assertEqual(library.range_for_scope("whole", 42, 189), (1, 189))
        self.assertEqual(library.range_for_scope("range", 42, 189), (42, 189))


class TestPageImageCleanup(WorkspaceTestCase):
    def _book(self):
        book = library.Book(self.workspace)
        book.title = "Cleanup Book"
        pages_dir = os.path.join(self.workspace, "pages")
        os.makedirs(pages_dir, exist_ok=True)
        for i in (1, 2):
            make_test_image().save(os.path.join(pages_dir, "%04d.jpg" % i), "JPEG")
        book.detect_page_count()
        book.scripts = {1: "Panel 1 (top right): x.", 2: "Panel 1 (top right): y."}
        book.save()
        return book

    def test_cleanup_keeps_book_readable(self):
        book = self._book()
        self.assertTrue(book.has_page_images())
        self.assertGreater(book.page_images_size(), 0)
        book.delete_page_images()
        self.assertFalse(book.has_page_images())
        self.assertEqual(book.page_images_size(), 0)
        # Reading is unaffected: page count and scripts persist on disk.
        loaded = library.Book.load(self.workspace)
        self.assertEqual(loaded.page_count, 2)
        self.assertIn("Panel 1 (top right): x.", loaded.full_text())
        self.assertTrue(loaded.is_complete())


class TestReprocessPageRange(unittest.TestCase):
    """Reprocessing a chosen range: clearing those pages' scripts and
    processing only them, leaving the rest of the book alone."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.book = library.Book(self.tmp)
        self.book.page_count = 10
        self.book.scripts = {n: "Panel 1 (top right): page %d" % n for n in range(1, 11)}
        self.book.character_notes = "Aiko: short dark hair."

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_clearing_a_range_leaves_other_pages(self):
        cleared = self.book.clear_pages([4, 5, 6])
        self.assertEqual(cleared, [4, 5, 6])
        self.assertEqual(self.book.processed_count(), 7)
        self.assertIn(3, self.book.scripts)
        self.assertIn(7, self.book.scripts)
        self.assertNotIn(5, self.book.scripts)

    def test_cleared_pages_become_the_pending_work(self):
        self.book.clear_pages([4, 5, 6])
        self.assertEqual(self.book.unprocessed_pages(), [4, 5, 6])

    def test_clearing_keeps_character_notes(self):
        # Redoing a page in the middle of a book keeps the cast in mind.
        self.book.clear_pages([2])
        self.assertEqual(self.book.character_notes, "Aiko: short dark hair.")

    def test_clear_pages_never_touches_notes_even_for_every_page(self):
        # clear_pages only ever drops scripts. A whole-book reprocess
        # resets the notes, but that is the caller's job, not this
        # method's -- see the reprocess handlers in the GUI.
        self.book.clear_pages(list(range(1, 11)))
        self.assertEqual(self.book.processed_count(), 0)
        self.assertEqual(self.book.character_notes, "Aiko: short dark hair.")

    def test_clearing_a_single_page(self):
        cleared = self.book.clear_pages([7])
        self.assertEqual(cleared, [7])
        self.assertEqual(self.book.processed_count(), 9)

    def test_clearing_an_unprocessed_page_reports_nothing_cleared(self):
        self.book.clear_pages([3])
        self.assertEqual(self.book.clear_pages([3]), [])

    def test_clearing_pages_outside_the_book_is_harmless(self):
        self.assertEqual(self.book.clear_pages([99, 100]), [])
        self.assertEqual(self.book.processed_count(), 10)

    def test_cleared_range_survives_save_and_load(self):
        self.book.clear_pages([4, 5])
        self.book.save()
        reloaded = library.Book.load(self.tmp)
        self.assertEqual(reloaded.unprocessed_pages(), [4, 5])
        self.assertEqual(reloaded.character_notes, "Aiko: short dark hair.")


class TestReadableAfterProcessing(unittest.TestCase):
    """The processing dialog offers "Read now" when the book has any
    saved pages, which is what makes a book readable -- including after
    a cancelled or partly failed run. The condition is tested here
    against the real Book; the button itself is wxPython and is not
    imported by the test suite."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.book = library.Book(self.tmp)
        self.book.page_count = 4

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_nothing_processed_is_not_readable(self):
        self.assertEqual(self.book.processed_count(), 0)

    def test_a_partial_run_is_readable(self):
        # A cancelled or rate-limited run still saves what it finished,
        # and those pages can be read straight away.
        self.book.scripts = {1: "Panel 1 (top right): A street."}
        self.assertGreater(self.book.processed_count(), 0)
        self.assertFalse(self.book.is_complete())

    def test_a_complete_run_is_readable(self):
        self.book.scripts = {n: "Panel 1 (top right): x" for n in range(1, 5)}
        self.assertGreater(self.book.processed_count(), 0)
        self.assertTrue(self.book.is_complete())

    def test_pages_outside_the_book_do_not_count(self):
        # A stray script for a page beyond page_count must not make an
        # otherwise unprocessed book look readable.
        self.book.scripts = {99: "orphan"}
        self.assertEqual(self.book.processed_count(), 0)

    def test_saved_pages_survive_for_the_reader(self):
        self.book.scripts = {1: "Panel 1 (top right): A street."}
        self.book.save()
        reloaded = library.Book.load(self.tmp)
        self.assertEqual(reloaded.processed_count(), 1)
