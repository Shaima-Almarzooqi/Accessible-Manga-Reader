import os
import unittest


class TestFolderImportSummary(unittest.TestCase):
    """Importing a batch of folders reports once at the end.

    Twenty message boxes in a row is worse than no news at all,
    particularly read aloud, so the counts come first and names only
    appear when the reader has to act on them.
    """

    def setUp(self):
        # The summary is plain text, so it is loaded without wx.
        source = open(os.path.join("gui", "main_frame.py"), encoding="utf-8-sig").read()
        namespace = {"os": os}
        start = source.index("def folder_title(")
        end = source.index("class MainFrame(")
        exec(source[start:end], namespace)
        self.summary = namespace["import_summary"]
        self.title = namespace["folder_title"]
        self.archive_title = namespace["archive_title"]
        self.archive_kind = namespace["archive_kind"]
        self.chosen = namespace["chosen_paths"]

    def test_a_single_book_is_not_described_as_several(self):
        text = self.summary(["Chapter 1"], [], [])
        self.assertIn("Imported 1 book.", text)
        self.assertNotIn("books", text)

    def test_counts_come_before_names(self):
        text = self.summary(["a", "b"], ["c"], [])
        self.assertLess(text.index("Imported 2"), text.index("already"))

    def test_only_failures_are_named(self):
        # Listing twenty successes would bury the one that needs
        # attention.
        text = self.summary(["a", "b"], [], ["c (no images found)"])
        self.assertNotIn("a", text.split("could not")[0].replace("already", ""))
        self.assertIn("no images found", text)

    def test_nothing_imported_still_says_something(self):
        self.assertIn("Nothing was imported", self.summary([], [], []))

    def test_what_to_do_next_is_only_offered_when_there_is_something(self):
        self.assertIn("choose Process", self.summary(["a"], [], []))
        self.assertNotIn("choose Process", self.summary([], ["a"], []))

    def test_one_selection_still_gives_one_path(self):
        # Multiple selection must not change what happens when someone
        # picks a single book, which is the ordinary case.
        class Dialog:
            def GetPaths(self):
                return ["/manga/Chapter 1.cbz"]

            def GetPath(self):
                return "/manga/Chapter 1.cbz"

        self.assertEqual(self.chosen(Dialog()), ["/manga/Chapter 1.cbz"])

    def test_a_dialog_without_multiple_selection_still_works(self):
        # GetPaths is the multiple-selection call and is not on every
        # wxWidgets build.
        class OldDialog:
            def GetPath(self):
                return "/manga/Chapter 1"

        self.assertEqual(self.chosen(OldDialog()), ["/manga/Chapter 1"])

    def test_an_empty_selection_gives_nothing(self):
        class Cancelled:
            def GetPaths(self):
                return []

            def GetPath(self):
                return ""

        self.assertEqual(self.chosen(Cancelled()), [])

    def test_an_archive_name_becomes_the_title(self):
        self.assertEqual(self.archive_title("/manga/Volume 3.cbz"), "Volume 3")

    def test_a_pdf_is_unpacked_as_a_pdf(self):
        # PDFs are read differently from zipped archives, so the batch
        # has to tell them apart per file rather than once.
        self.assertEqual(self.archive_kind("/manga/Ch1.pdf"), "pdf")
        self.assertEqual(self.archive_kind("/manga/Ch1.CBZ"), "book")
        self.assertEqual(self.archive_kind("/manga/Ch1.zip"), "book")

    def test_a_folder_name_becomes_the_title(self):
        self.assertEqual(self.title("/manga/Chapter 12"), "Chapter 12")

    def test_a_trailing_separator_is_ignored(self):
        self.assertEqual(self.title("/manga/Chapter 12/"), "Chapter 12")


class TestDeletingKeepsYourPlace(unittest.TestCase):
    """Removing a book rebuilt the list and left the selection on the
    first book, so a reader deleting from the middle of a long library
    was thrown back to the top every time.
    """

    def setUp(self):
        source = open(os.path.join("gui", "main_frame.py"), encoding="utf-8-sig").read()
        start = source.index("    def _book_above_selection(self):")
        end = source.index("    def _selected_books(self):")
        namespace = {}
        exec("class Stub:\n" + source[start:end], namespace)
        self.above = namespace["Stub"]._book_above_selection
        self.source = source

    def _frame(self, books, selected):
        holder = type("Holder", (), {})()
        holder.books = list(books)
        holder.book_list = type("List", (), {"GetSelections": lambda self: list(selected)})()
        return holder

    def test_the_book_above_the_deleted_one(self):
        frame = self._frame(["a", "b", "c", "d"], [2])
        self.assertEqual("b", self.above(frame))

    def test_deleting_the_last_lands_on_the_new_last(self):
        frame = self._frame(["a", "b", "c", "d"], [3])
        self.assertEqual("c", self.above(frame))

    def test_deleting_the_first_falls_back_to_the_top(self):
        frame = self._frame(["a", "b", "c"], [0])
        self.assertIsNone(self.above(frame))

    def test_several_removed_lands_above_the_first_of_them(self):
        frame = self._frame(["a", "b", "c", "d"], [1, 3])
        self.assertEqual("a", self.above(frame))

    def test_nothing_selected_is_not_an_error(self):
        self.assertIsNone(self.above(self._frame(["a"], [])))

    def test_both_delete_paths_restore_the_place_and_the_focus(self):
        # Guards the wiring the logic above cannot reach without wx.
        handler = self.source[
            self.source.index("def on_delete(") : self.source.index("def on_settings(")
        ]
        self.assertEqual(2, handler.count("_book_above_selection()"))
        self.assertEqual(2, handler.count("refresh_books(select_book=above)"))
        self.assertEqual(2, handler.count("self.book_list.SetFocus()"))
        self.assertNotIn("self.refresh_books()", handler)
