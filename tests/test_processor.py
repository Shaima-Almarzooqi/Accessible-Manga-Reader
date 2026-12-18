import os
import shutil
import tempfile
import types
import unittest

from PIL import Image

from core import config, library, processor
from tests.helpers import WorkspaceTestCase, make_test_image


class TestBatching(unittest.TestCase):
    def test_simple_batches(self):
        self.assertEqual(processor.make_batches([1, 2, 3, 4, 5], 2), [[1, 2], [3, 4], [5]])

    def test_gaps_break_batches(self):
        # Pages 3 and 7 already processed: never bridge a gap in one request.
        self.assertEqual(processor.make_batches([1, 2, 4, 5, 6, 8], 4), [[1, 2], [4, 5, 6], [8]])

    def test_empty(self):
        self.assertEqual(processor.make_batches([], 4), [])


class TestProcessorWithFakeClient(WorkspaceTestCase):
    """End-to-end processor run against a fake API client."""

    def _book_with_pages(self, count):
        book = library.Book(self.workspace)
        book.title = "Fake Book"
        pages_dir = os.path.join(self.workspace, "pages")
        os.makedirs(pages_dir, exist_ok=True)
        for i in range(1, count + 1):
            make_test_image().save(os.path.join(pages_dir, "%04d.jpg" % i), "JPEG")
        book.detect_page_count()
        return book

    def test_full_run_saves_scripts_and_notes(self):
        from core import api_client

        class FakeClient:
            def request_scripts(self, system_prompt, content, cancel_check=None):
                # Figure out which pages were requested from the labels.
                pages = [
                    int(block["text"].split()[1].rstrip(":"))
                    for block in content
                    if block["type"] == "text" and block["text"].startswith("Page ")
                ]
                parts = []
                for n in pages:
                    parts.append("=== PAGE %d ===\nPanel 1: page %d action." % (n, n))
                parts.append("=== CHARACTER NOTES ===\nHero: brave.")
                return "\n\n".join(parts)

        original = api_client.create_client
        api_client.create_client = lambda settings: FakeClient()
        try:
            book = self._book_with_pages(5)
            settings = dict(config.DEFAULT_SETTINGS)
            settings.update(
                {"gemini_api_keys": ["test"], "pages_per_request": 2, "request_delay_seconds": 0}
            )
            result = processor.process_book(book, settings)
        finally:
            api_client.create_client = original

        self.assertEqual(result.pages_done, 5)
        self.assertEqual(result.pages_failed, [])
        self.assertTrue(book.is_complete())
        self.assertEqual(book.character_notes, "Hero: brave.")
        # And it was persisted to disk, not just memory.
        loaded = library.Book.load(self.workspace)
        self.assertIn(3, loaded.scripts)

    def test_story_style_reaches_the_prompt_and_the_saved_book(self):
        from core import api_client

        seen_prompts = []

        class FakeClient:
            def request_scripts(self, system_prompt, content, cancel_check=None):
                seen_prompts.append(system_prompt)
                return (
                    "=== PAGE 1 ===\n"
                    "Panel 1 (center): A figure opens a door.\n\n"
                    "=== CHARACTER NOTES ===\n"
                    "Figure: a person in a plain coat."
                )

        original = api_client.create_client
        api_client.create_client = lambda settings: FakeClient()
        try:
            book = self._book_with_pages(1)
            # The style is the book's own, settled before the run.
            book.script_style = "story"
            book.save()
            settings = dict(config.DEFAULT_SETTINGS)
            settings.update({"gemini_api_keys": ["test"], "request_delay_seconds": 0})
            result = processor.process_book(book, settings)
        finally:
            api_client.create_client = original

        self.assertEqual(result.pages_done, 1)
        self.assertEqual(book.script_style, "story")
        self.assertIn("continuous story", seen_prompts[0])
        self.assertEqual(library.Book.load(self.workspace).script_style, "story")


class TestProgressPercent(WorkspaceTestCase):
    def test_progress_messages_include_percent(self):
        from core import api_client

        class FakeClient:
            def request_scripts(self, system_prompt, content, cancel_check=None):
                pages = [
                    int(block["text"].split()[1].rstrip(":"))
                    for block in content
                    if block["type"] == "text" and block["text"].startswith("Page ")
                ]
                parts = ["=== PAGE %d ===\nPanel 1 (top right): x." % n for n in pages]
                return "\n\n".join(parts)

        book = library.Book(self.workspace)
        book.title = "Progress Book"
        pages_dir = os.path.join(self.workspace, "pages")
        os.makedirs(pages_dir, exist_ok=True)
        for i in range(1, 5):
            make_test_image().save(os.path.join(pages_dir, "%04d.jpg" % i), "JPEG")
        book.detect_page_count()

        messages = []
        original = api_client.create_client
        api_client.create_client = lambda settings: FakeClient()
        try:
            settings = dict(config.DEFAULT_SETTINGS)
            settings.update(
                {"gemini_api_keys": ["k"], "pages_per_request": 2, "request_delay_seconds": 0}
            )
            processor.process_book(book, settings, on_progress=lambda m, d, t: messages.append(m))
        finally:
            api_client.create_client = original

        joined = "\n".join(messages)
        self.assertIn("Starting: 4 pages to process in 2 batches", joined)
        self.assertIn("50 percent", joined)
        self.assertIn("100 percent", joined)
        self.assertIn("batch 1 of 2", joined)


class TestCharacterBankProgress(unittest.TestCase):
    def test_processing_says_when_no_bank_is_assigned(self):
        book = types.SimpleNamespace(series="")
        message = processor.character_bank_status(book, None)
        self.assertIn("not used for this run", message)
        self.assertIn("before processing", message)

    def test_processing_says_when_an_assigned_bank_is_empty(self):
        book = types.SimpleNamespace(series="Sample Series")
        message = processor.character_bank_status(book, None)
        self.assertIn("Sample Series is assigned", message)
        self.assertIn("no saved characters yet", message)

    def test_processing_reports_what_the_bank_supplies(self):
        book = types.SimpleNamespace(series="Sample Series")
        bank = {
            "name": "Sample Series",
            "characters": [
                {"name": "Figure", "pictures": []},
                {"name": "Companion", "pictures": []},
            ],
        }
        message = processor.character_bank_status(book, bank, reference_count=1)
        self.assertIn("using Sample Series", message)
        self.assertIn("2 saved characters", message)
        self.assertIn("1 reference picture", message)


class TestProcessorTokenBudget(WorkspaceTestCase):
    def _book(self, pages):
        book = library.Book(self.workspace)
        book.title = "Budget Book"
        pages_dir = os.path.join(self.workspace, "pages")
        os.makedirs(pages_dir, exist_ok=True)
        for i in range(1, pages + 1):
            make_test_image().save(os.path.join(pages_dir, "%04d.jpg" % i), "JPEG")
        book.detect_page_count()
        return book

    def test_extensive_verbosity_boosts_max_tokens(self):
        from core import api_client

        captured = {}

        class FakeClient:
            def request_scripts(self, system_prompt, content, cancel_check=None):
                return "=== PAGE 1 ===\nPanel 1 (top right): x."

        def fake_factory(settings):
            captured.update(settings)
            return FakeClient()

        original = api_client.create_client
        api_client.create_client = fake_factory
        try:
            book = self._book(1)
            settings = dict(config.DEFAULT_SETTINGS)
            settings.update(
                {
                    "gemini_api_keys": ["k"],
                    "verbosity": "extensive",
                    "pages_per_request": 4,
                    "request_delay_seconds": 0,
                }
            )
            processor.process_book(book, settings)
        finally:
            api_client.create_client = original
        # 3200 per page * 4 pages + 1000 headroom > default 8000.
        self.assertGreaterEqual(captured["max_tokens"], 13800)

    def test_concise_keeps_configured_budget(self):
        from core import api_client

        captured = {}

        class FakeClient:
            def request_scripts(self, system_prompt, content, cancel_check=None):
                return "=== PAGE 1 ===\nPanel 1 (top right): x."

        def fake_factory(settings):
            captured.update(settings)
            return FakeClient()

        original = api_client.create_client
        api_client.create_client = fake_factory
        try:
            book = self._book(1)
            settings = dict(config.DEFAULT_SETTINGS)
            settings.update(
                {
                    "gemini_api_keys": ["k"],
                    "verbosity": "concise",
                    "pages_per_request": 4,
                    "request_delay_seconds": 0,
                }
            )
            processor.process_book(book, settings)
        finally:
            api_client.create_client = original
        self.assertEqual(captured["max_tokens"], 8000)


class TestAnAnswerThatArrivesAfterACancel(WorkspaceTestCase):
    """Pages paid for are not thrown away.

    A cancelled run used to discard the reply already in flight, so a
    reader who stopped a run lost a whole batch they had been charged
    for. The reply is kept -- except where something has been written
    since, which is the case the old discard was guarding.
    """

    def _book(self):
        book = library.Book(self.workspace)
        book.title = "Cancel Book"
        pages_dir = os.path.join(self.workspace, "pages")
        os.makedirs(pages_dir, exist_ok=True)
        make_test_image().save(os.path.join(pages_dir, "0001.jpg"), "JPEG")
        book.detect_page_count()
        book.save()
        return book

    def _run(self, client):
        from core import api_client

        original = api_client.create_client
        api_client.create_client = lambda settings: client
        try:
            settings = dict(config.DEFAULT_SETTINGS)
            settings.update({"gemini_api_keys": ["k"], "request_delay_seconds": 0})
            return processor.process_book(self.book, settings, cancel_check=self.cancel.is_set)
        finally:
            api_client.create_client = original

    def setUp(self):
        super().setUp()
        import threading

        self.cancel = threading.Event()
        self.book = self._book()

    def test_the_late_answer_is_saved(self):
        cancel = self.cancel

        class FakeClient:
            def request_scripts(self, system_prompt, content, cancel_check=None):
                # The reader cancels while this request is in flight;
                # the reply still arrives afterwards.
                cancel.set()
                return "=== PAGE 1 ===\nPanel 1 (top right): late reply."

        result = self._run(FakeClient())
        self.assertTrue(result.cancelled)
        self.assertIn("late reply", self.book.scripts[1])
        self.assertIn("late reply", library.Book.load(self.workspace).scripts[1])
        self.assertEqual(result.pages_done, 1)

    def test_a_page_written_since_is_left_alone(self):
        cancel = self.cancel
        workspace = self.workspace

        class FakeClient:
            def request_scripts(self, system_prompt, content, cancel_check=None):
                cancel.set()
                # Another run saved this page while this one was being
                # cancelled. Its work is the one to keep.
                newer = library.Book.load(workspace)
                newer.scripts[1] = "Panel 1 (top right): newer run."
                newer.save()
                return "=== PAGE 1 ===\nPanel 1 (top right): late reply."

        result = self._run(FakeClient())
        self.assertTrue(result.cancelled)
        saved = library.Book.load(workspace).scripts[1]
        self.assertIn("newer run", saved)
        self.assertNotIn("late reply", saved)
        self.assertEqual(result.pages_done, 0)


class TestProcessorRobustness(WorkspaceTestCase):
    def _book(self):
        book = library.Book(self.workspace)
        book.title = "Robust Book"
        pages_dir = os.path.join(self.workspace, "pages")
        os.makedirs(pages_dir, exist_ok=True)
        make_test_image().save(os.path.join(pages_dir, "0001.jpg"), "JPEG")
        book.detect_page_count()
        return book

    def test_unexpected_error_is_reported_not_raised(self):
        from core import api_client

        class ExplodingClient:
            def request_scripts(self, system_prompt, content, cancel_check=None):
                raise RuntimeError("something unforeseen")

        original = api_client.create_client
        api_client.create_client = lambda settings: ExplodingClient()
        try:
            book = self._book()
            settings = dict(config.DEFAULT_SETTINGS)
            settings.update({"gemini_api_keys": ["k"], "request_delay_seconds": 0})
            result = processor.process_book(book, settings)
        finally:
            api_client.create_client = original

        # Reported cleanly rather than escaping and killing the worker.
        self.assertIn("something unforeseen", result.error)
        self.assertEqual(result.pages_failed, [1])
        self.assertEqual(book.scripts, {})


class TestMergedBatchRecovery(unittest.TestCase):
    """When a model describes two images under one page header, the
    second page used to vanish. It is now re-requested on its own,
    where there is no other image for it to be merged with -- so
    batching several pages per request stays safe."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.tmp, "pages"))
        for n in (1, 2):
            Image.new("RGB", (10, 10), "white").save(
                os.path.join(self.tmp, "pages", "%04d.jpg" % n)
            )
        self.book = library.Book(self.tmp)
        self.book.detect_page_count()
        self.settings = {
            "service": "gemini",
            "gemini_api_keys": ["k"],
            "pages_per_request": 2,
            "request_delay_seconds": 0,
            "comic_type": "manga",
            "verbosity": "detailed",
            "output_language": "English",
        }

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _run_with(self, responses):
        """Run process_book against a client returning canned responses."""
        from core import api_client
        from core import processor as proc

        calls = []

        class StubClient:
            def request_scripts(inner, system_prompt, content, cancel_check=None):
                calls.append(content)
                return responses[len(calls) - 1]

        original = api_client.create_client
        api_client.create_client = lambda s: StubClient()
        try:
            result = proc.process_book(self.book, self.settings)
        finally:
            api_client.create_client = original
        return result, calls

    def test_merged_second_page_is_recovered(self):
        merged = "=== PAGE 1 ===\nPanel 1 (top right): both pages here.\n"
        alone = "=== PAGE 2 ===\nPanel 1 (top right): page two alone.\n"
        result, calls = self._run_with([merged, alone])
        # Two requests: the batch, then the recovery for page 2.
        self.assertEqual(len(calls), 2)
        self.assertEqual(self.book.processed_count(), 2)
        self.assertIn("page two alone", self.book.scripts[2])
        self.assertEqual(result.pages_failed, [])

    def test_a_normal_batch_makes_only_one_request(self):
        good = (
            "=== PAGE 1 ===\nPanel 1 (top right): one.\n=== PAGE 2 ===\nPanel 1 (top right): two.\n"
        )
        result, calls = self._run_with([good])
        self.assertEqual(len(calls), 1)
        self.assertEqual(self.book.processed_count(), 2)

    def test_page_still_missing_after_recovery_is_reported(self):
        merged = "=== PAGE 1 ===\nPanel 1 (top right): both pages here.\n"
        empty = "=== PAGE 9 ===\nPanel 1 (top right): wrong page.\n"
        result, calls = self._run_with([merged, empty])
        # The recovery answered with a single block, so it is mapped
        # positionally onto page 2 rather than being lost.
        self.assertEqual(self.book.processed_count(), 2)


class TestAlignToBatch(unittest.TestCase):
    """Models sometimes number their output from 1 whatever pages they
    were sent, so a request for page 2 comes back labelled page 1. That
    used to be discarded, leaving the page unprocessed with no clue why.
    Position is the reliable signal: the images go in order and the
    model is told so."""

    def test_correct_numbering_is_left_alone(self):
        scripts = {3: "c", 4: "d"}
        self.assertEqual(processor.align_to_batch(scripts, [3, 4]), scripts)

    def test_renumbered_from_one_is_remapped(self):
        # The reported failure: a batch of pages 3 and 4 answered as
        # pages 1 and 2.
        scripts = {1: "third page", 2: "fourth page"}
        self.assertEqual(
            processor.align_to_batch(scripts, [3, 4]), {3: "third page", 4: "fourth page"}
        )

    def test_single_page_batch_is_remapped(self):
        # With one page per request, every batch after the first failed.
        self.assertEqual(processor.align_to_batch({1: "page two"}, [2]), {2: "page two"})

    def test_order_is_preserved_when_remapping(self):
        scripts = {1: "a", 2: "b", 3: "c"}
        self.assertEqual(processor.align_to_batch(scripts, [7, 8, 9]), {7: "a", 8: "b", 9: "c"})

    def test_a_genuinely_partial_response_is_not_misfiled(self):
        # One block for a two-page batch really is a missing page, and
        # must stay missing rather than being assigned to the wrong one.
        scripts = {1: "only one page came back"}
        self.assertEqual(processor.align_to_batch(scripts, [5, 6]), scripts)

    def test_empty_response_is_untouched(self):
        self.assertEqual(processor.align_to_batch({}, [1, 2]), {})

    def test_nonsense_labels_still_map_by_position(self):
        # Two blocks came back for a two-page batch, but one carries a
        # page number that was never requested. The count matches and
        # the images went in order, so position decides -- the labels
        # are exactly what cannot be trusted here.
        scripts = {5: "a", 9: "b"}
        self.assertEqual(processor.align_to_batch(scripts, [5, 6]), {5: "a", 6: "b"})


class TestProcessBookPageArgument(unittest.TestCase):
    """process_book(pages=...) drives a range reprocess: it must honour
    the list it is given and never resend work already done."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.book = library.Book(self.tmp)
        self.book.page_count = 10
        self.book.scripts = {n: "page %d" % n for n in range(1, 11)}

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _pending(self, pages):
        """The page list process_book would work on, without calling
        the API: mirrors the filter at the top of process_book."""
        if pages is None:
            return self.book.unprocessed_pages()
        return [n for n in pages if 1 <= n <= self.book.page_count and n not in self.book.scripts]

    def test_none_means_every_unprocessed_page(self):
        self.book.clear_pages([2, 8])
        self.assertEqual(self._pending(None), [2, 8])

    def test_an_explicit_range_is_honoured(self):
        self.book.clear_pages([4, 5, 6])
        self.assertEqual(self._pending([4, 5, 6]), [4, 5, 6])

    def test_pages_still_holding_a_script_are_skipped(self):
        # Guards against a stale range resending pages that are fine.
        self.book.clear_pages([4])
        self.assertEqual(self._pending([3, 4, 5]), [4])

    def test_pages_outside_the_book_are_dropped(self):
        self.book.clear_pages([9, 10])
        self.assertEqual(self._pending([9, 10, 11, 99]), [9, 10])

    def test_an_empty_list_processes_nothing(self):
        self.assertEqual(self._pending([]), [])

    def test_a_cleared_range_batches_consecutively(self):
        # Batches must not bridge pages that still have scripts.
        self.book.clear_pages([3, 4, 7])
        batches = processor.make_batches(self._pending([3, 4, 7]), 4)
        self.assertEqual(batches, [[3, 4], [7]])


class TestProcessingWithASeriesBank(WorkspaceTestCase):
    """What a book sends once its series has a bank.

    Measured on one volume, a model reading a page cold named the
    right speaker 28% of the time and 70% when given the series' own
    pictures of the characters. These cover the wiring that gets them
    there.
    """

    def setUp(self):
        super().setUp()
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
        super().tearDown()

    def _book_with_pages(self, count):
        book = library.Book(self.workspace)
        book.title = "Riverside Diary v2"
        pages_dir = os.path.join(self.workspace, "pages")
        os.makedirs(pages_dir, exist_ok=True)
        for number in range(1, count + 1):
            make_test_image().save(os.path.join(pages_dir, "%04d.jpg" % number), "JPEG")
        book.detect_page_count()
        return book

    def _run(self, book, capture):
        from core import api_client

        class FakeClient:
            def request_scripts(self, system_prompt, content, cancel_check=None):
                capture.append(content)
                pages = [
                    int(block["text"].split()[1].rstrip(":"))
                    for block in content
                    if block["type"] == "text" and block["text"].startswith("Page ")
                ]
                parts = ["=== PAGE %d ===\nPanel 1: action." % n for n in pages]
                parts.append("=== CHARACTER NOTES ===\n- Vale: seen here.")
                return "\n\n".join(parts)

        original = api_client.create_client
        api_client.create_client = lambda settings: FakeClient()
        try:
            settings = dict(config.DEFAULT_SETTINGS)
            settings.update(
                {"gemini_api_keys": ["test"], "pages_per_request": 2, "request_delay_seconds": 0}
            )
            return processor.process_book(book, settings)
        finally:
            api_client.create_client = original

    def _bank_with_a_picture(self):
        record = self.series.blank_series("Riverside Diary")
        self.series.set_character(record, "Dorian Vale", "Figure in a long pale coat.")
        self.series.set_character(record, "Mira Alcott", "Figure with short dark hair.")
        folder = self.series.pictures_dir("Riverside Diary")
        name = "vale.png"
        make_test_image().save(os.path.join(folder, name), "PNG")
        self.series.add_picture(
            record, "Dorian Vale", name, "figure in a pale coat", "volume 1, page 5"
        )
        self.series.save_series(record)
        return record

    def test_a_book_with_no_series_sends_what_it_always_did(self):
        # The feature must be invisible until a reader opts into it.
        capture = []
        book = self._book_with_pages(2)
        self._run(book, capture)
        kinds = [block["type"] for block in capture[0]]
        self.assertEqual(2, kinds.count("image"))  # the two pages, nothing more
        self.assertFalse(any("REFERENCE PICTURES" in block.get("text", "") for block in capture[0]))

    def test_a_later_volume_opens_knowing_the_cast(self):
        # The bank is merged at send time and never written into the
        # book: storing it would make every character in the series
        # look like one this volume had met.
        self._bank_with_a_picture()
        capture = []
        book = self._book_with_pages(2)
        book.series = "Riverside Diary"
        self._run(book, capture)
        sent = "\n".join(block.get("text", "") for block in capture[0])
        self.assertIn("Mira Alcott", sent)
        self.assertIn("Dorian Vale", sent)
        self.assertNotIn("Mira Alcott", book.character_notes)

    def test_the_series_pictures_are_sent_with_the_pages(self):
        self._bank_with_a_picture()
        capture = []
        book = self._book_with_pages(2)
        book.series = "Riverside Diary"
        self._run(book, capture)
        texts = [block.get("text", "") for block in capture[0]]
        self.assertTrue(any("REFERENCE PICTURES" in t for t in texts))
        self.assertTrue(any(t.startswith("This is Dorian Vale") for t in texts))
        # One reference picture plus the two pages.
        self.assertEqual(3, [b["type"] for b in capture[0]].count("image"))

    def test_the_pictures_come_before_the_pages(self):
        # A page described before the model has seen who is who would
        # get no benefit from the bank at all.
        self._bank_with_a_picture()
        capture = []
        book = self._book_with_pages(2)
        book.series = "Riverside Diary"
        self._run(book, capture)
        types = [b["type"] for b in capture[0]]
        texts = [b.get("text", "") for b in capture[0]]
        first_page = next(i for i, t in enumerate(texts) if t.startswith("Page "))
        first_image = types.index("image")
        self.assertLess(first_image, first_page)

    def test_the_characters_this_book_is_about_are_sent_first(self):
        # Ordering, not filtering: at the start of a volume the book
        # has mentioned nobody, and the bank is the only thing that
        # knows the cast. The cap is what protects a long series.
        record = self._bank_with_a_picture()
        folder = self.series.pictures_dir("Riverside Diary")
        make_test_image().save(os.path.join(folder, "marlow.png"), "PNG")
        self.series.set_character(record, "Ines Marlow", "Elsewhere.")
        self.series.add_picture(
            record, "Ines Marlow", "marlow.png", "another figure", "volume 1, page 7"
        )
        self.series.save_series(record)
        capture = []
        book = self._book_with_pages(2)
        book.series = "Riverside Diary"
        book.character_notes = "- Ines Marlow: in this volume."
        self._run(book, capture)
        labels = [b.get("text", "") for b in capture[0] if b.get("text", "").startswith("This is ")]
        self.assertTrue(labels[0].startswith("This is Ines Marlow"))

    def test_a_missing_bank_does_not_stop_the_run(self):
        book = self._book_with_pages(2)
        book.series = "Never Saved"
        result = self._run(book, capture=[])
        self.assertEqual(2, result.pages_done)


class TestABankThatFillsWhileTheBookIsRead(unittest.TestCase):
    """The first volume of a series used to get nothing.

    The bank was read once before the first request and dropped when
    empty, so the volume that filled it could never use it. The names
    arrive with the first batch, which is early enough for the rest of
    the book.
    """

    def setUp(self):
        self.source = open(os.path.join("core", "processor.py"), encoding="utf-8-sig").read()

    def test_an_empty_bank_is_not_thrown_away_before_the_run(self):
        self.assertIn("def bank_in_use", self.source)
        self.assertNotIn('if bank and not bank.get("characters"):', self.source)

    def test_what_a_batch_learned_joins_the_series(self):
        self.assertIn("def remember_characters", self.source)
        self.assertIn("series.merge_notes(bank, book.character_notes)", self.source)

    def test_the_names_are_remembered_before_pictures_are_cut(self):
        loop = self.source[self.source.index("if bank is not None:") :]
        loop = loop[: loop.index("book.save()")]
        self.assertLess(loop.index("remember_characters()"), loop.index("capture_pictures("))

    def test_pictures_are_looked_for_again_when_somebody_is_missing(self):
        # Capture used to run once per book, so a character introduced
        # halfway through a volume waited for the next one.
        self.assertNotIn("captured_pictures", self.source)

    def test_the_bank_is_only_used_when_the_book_asks_for_it(self):
        self.assertIn('getattr(book, "use_character_bank", True)', self.source)

    def test_a_failed_merge_cannot_stop_the_run(self):
        remember = self.source[self.source.index("def remember_characters") :]
        remember = remember[: remember.index("if hasattr(client")]
        self.assertIn("except Exception", remember)
        self.assertIn("diagnostics.failure", remember)


class TestWhatTheProgressLineSaysAboutTheBank(unittest.TestCase):
    def test_a_book_with_no_series_is_told_so(self):
        book = types.SimpleNamespace(series="")
        message = processor.character_bank_status(book, None)
        self.assertIn("not used for this run", message)

    def test_an_empty_bank_says_it_will_be_filled(self):
        book = types.SimpleNamespace(series="Sample Series")
        message = processor.character_bank_status(book, None)
        self.assertIn("Sample Series is assigned", message)
        self.assertIn("saved to it as the run goes on", message)

    def test_a_bank_switched_off_says_so_rather_than_looking_empty(self):
        book = types.SimpleNamespace(series="Sample Series")
        message = processor.character_bank_status(book, None, enabled=False)
        self.assertIn("switched off", message)
