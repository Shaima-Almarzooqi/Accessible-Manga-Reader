import os
import shutil
import tempfile
import unittest

from core import app_settings, config, library


class TestTheDetailedLog(unittest.TestCase):
    """The log a reader turns on when something goes wrong.

    Two things matter more than what it records: it is off until it is
    asked for, and it never writes a key. A log is a file a reader may
    well send to somebody else for help.
    """

    def setUp(self):
        from core import diagnostics

        self.diagnostics = diagnostics
        self.appdata = tempfile.mkdtemp()
        self.previous = os.environ.get("APPDATA")
        os.environ["APPDATA"] = self.appdata
        os.makedirs(config.data_dir(), exist_ok=True)
        diagnostics.start({"detailed_log": False})

    def tearDown(self):
        self.diagnostics.start({"detailed_log": False})
        if self.previous is None:
            os.environ.pop("APPDATA", None)
        else:
            os.environ["APPDATA"] = self.previous
        shutil.rmtree(self.appdata, ignore_errors=True)

    def _files(self):
        folder = self.diagnostics.logs_dir()
        return [name for name in os.listdir(folder) if name.startswith("log-")]

    def _text(self):
        with open(self.diagnostics.current_path(), encoding="utf-8") as handle:
            return handle.read()

    def test_nothing_is_written_until_it_is_turned_on(self):
        self.diagnostics.write("processing", "batch sent", pages="1-4")
        self.assertFalse(self.diagnostics.is_on())
        self.assertEqual(self._files(), [])

    def test_a_default_settings_file_leaves_it_off(self):
        self.diagnostics.start(dict(app_settings.DEFAULTS))
        self.assertFalse(self.diagnostics.is_on())

    def test_turning_it_on_records_what_happens(self):
        self.diagnostics.start({"detailed_log": True, "provider": "gemini"})
        self.diagnostics.write("processing", "batch sent", pages="1-4", model="a-model")
        text = self._text()
        self.assertIn("batch sent", text)
        self.assertIn("pages=1-4", text)
        self.assertIn("model=a-model", text)

    def test_turning_it_off_stops_the_writing(self):
        self.diagnostics.start({"detailed_log": True})
        path = self.diagnostics.current_path()
        self.diagnostics.start({"detailed_log": False})
        self.diagnostics.write("processing", "batch sent")
        with open(path, encoding="utf-8") as handle:
            self.assertNotIn("batch sent", handle.read())

    def test_a_failure_records_the_kind_of_error(self):
        self.diagnostics.start({"detailed_log": True})
        try:
            raise ValueError("a page could not be read")
        except ValueError as error:
            self.diagnostics.failure("export", "failed", error, format="epub")
        text = self._text()
        self.assertIn("ValueError", text)
        self.assertIn("a page could not be read", text)
        self.assertIn("format=epub", text)

    def test_keys_are_removed_whatever_shape_they_arrive_in(self):
        samples = [
            "AIzaSyExampleKeyMaterial0000",
            "sk-ExampleKeyMaterial0000",
            "sk-ant-ExampleKeyMaterial0000",
            "sk-or-ExampleKeyMaterial0000",
            "x-goog-api-key: AIzaSyExampleKeyMaterial0000",
            "Authorization: Bearer sk-ExampleKeyMaterial0000",
            "api_key=AIzaSyExampleKeyMaterial0000",
        ]
        for sample in samples:
            cleaned = self.diagnostics.redact(sample)
            self.assertNotIn("ExampleKeyMaterial", cleaned, sample)
            self.assertIn("[key removed]", cleaned, sample)

    def test_a_key_in_a_recorded_field_is_removed_too(self):
        self.diagnostics.start({"detailed_log": True})
        self.diagnostics.write(
            "api", "request refused", detail="key AIzaSyExampleKeyMaterial0000 bad"
        )
        self.assertNotIn("ExampleKeyMaterial", self._text())

    def test_ordinary_text_is_left_alone(self):
        self.assertEqual(
            self.diagnostics.redact("page 12 of 40, 3 characters named"),
            "page 12 of 40, 3 characters named",
        )

    def test_one_marker_is_left_where_two_patterns_overlap(self):
        cleaned = self.diagnostics.redact("x-goog-api-key: AIzaSyExampleKeyMaterial0000")
        self.assertEqual(cleaned.count("[key removed]"), 1)

    def test_a_broken_log_does_not_break_the_app(self):
        self.diagnostics.start({"detailed_log": True})
        self.diagnostics._path = os.path.join(self.appdata, "no-such-folder", "log.txt")
        self.diagnostics.write("processing", "batch sent")
        try:
            raise ValueError("boom")
        except ValueError as error:
            self.diagnostics.failure("processing", "batch failed", error)

    def test_only_the_last_few_logs_are_kept(self):
        folder = self.diagnostics.logs_dir()
        for index in range(self.diagnostics.MAX_FILES + 4):
            name = os.path.join(folder, "log-2026-01-%02d-000000.txt" % (index + 1))
            with open(name, "w", encoding="utf-8") as handle:
                handle.write("old\n")
            os.utime(name, (index, index))
        self.diagnostics.start({"detailed_log": True})
        self.assertLessEqual(len(self._files()), self.diagnostics.MAX_FILES)
        self.assertIn(os.path.basename(self.diagnostics.current_path()), self._files())

    def test_saving_a_book_is_recorded(self):
        self.diagnostics.start({"detailed_log": True})
        workspace = os.path.join(self.appdata, "book")
        os.makedirs(workspace, exist_ok=True)
        book = library.Book(workspace)
        book.title = "Harbour Lights"
        book.page_count = 12
        book.save()
        text = self._text()
        self.assertIn("book saved", text)
        self.assertIn("pages=12", text)

    def test_an_export_records_its_start_and_its_end(self):
        from core import export

        self.diagnostics.start({"detailed_log": True})
        workspace = os.path.join(self.appdata, "exported")
        os.makedirs(workspace, exist_ok=True)
        book = library.Book(workspace)
        book.title = "Harbour Lights"
        book.page_count = 1
        book.scripts = {1: "Page 1\nA quiet street."}
        target = os.path.join(self.appdata, "out.txt")
        export.write_text(book, target)
        text = self._text()
        self.assertIn("started", text)
        self.assertIn("finished", text)
        self.assertIn("format=text", text)

    def test_an_export_that_fails_is_recorded_and_still_raises(self):
        from core import export

        self.diagnostics.start({"detailed_log": True})
        workspace = os.path.join(self.appdata, "unexported")
        os.makedirs(workspace, exist_ok=True)
        book = library.Book(workspace)
        with self.assertRaises(Exception):
            export.write_text(book, os.path.join(self.appdata, "no-folder", "out.txt"))
        self.assertIn("failed", self._text())
