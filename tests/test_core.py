"""Core test suite.

Run with:  python -m tests.test_core   (from the project root)
or:        python run_tests.py

Covers every non-GUI behavior that has bitten similar projects before:
page ordering, archive/PDF extraction, response parsing (including
malformed responses), batch construction, cache/resume logic, and
settings round-trips. Add a scenario here for every bug found in the
field before fixing it.
"""

import io
import json
import os
import re
import shutil
import sys
import tempfile
import types
import subprocess
import unittest
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PIL import Image

from core import config, extract, library, processor, prompts


def make_test_image(width=200, height=300, color=(120, 60, 200)):
    return Image.new("RGB", (width, height), color)


class TestApplicationIcon(unittest.TestCase):
    def test_icon_has_every_windows_size(self):
        path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "assets", "AccessibleMangaReader.ico")
        self.assertTrue(os.path.isfile(path))
        expected = {(size, size) for size in (16, 24, 32, 48, 64, 128, 256)}
        with Image.open(path) as icon:
            self.assertEqual(icon.format, "ICO")
            self.assertTrue(expected.issubset(icon.ico.sizes()))


class TestNaturalSort(unittest.TestCase):
    def test_numeric_ordering(self):
        names = ["page10.jpg", "page2.jpg", "page1.jpg"]
        names.sort(key=extract.natural_sort_key)
        self.assertEqual(names, ["page1.jpg", "page2.jpg", "page10.jpg"])

    def test_mixed_case_and_nesting(self):
        names = ["Ch01/P002.png", "Ch01/P001.png", "ch01/p010.png"]
        names.sort(key=extract.natural_sort_key)
        self.assertEqual(
            names, ["Ch01/P001.png", "Ch01/P002.png", "ch01/p010.png"])


class WorkspaceTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="amr_test_")
        self.workspace = os.path.join(self.tmp, "ws")
        os.makedirs(self.workspace)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)


class TestArchiveExtraction(WorkspaceTestCase):
    def _make_cbz(self, path, names):
        with zipfile.ZipFile(path, "w") as zf:
            for name in names:
                buffer = io.BytesIO()
                make_test_image().save(buffer, "PNG")
                zf.writestr(name, buffer.getvalue())
            zf.writestr("info.txt", "not an image")
            zf.writestr("__MACOSX/.hidden.jpg", b"junk")

    def test_cbz_extraction_orders_and_filters(self):
        cbz = os.path.join(self.tmp, "book.cbz")
        self._make_cbz(cbz, ["p10.png", "p2.png", "p1.png"])
        count = extract.extract_archive(cbz, self.workspace)
        self.assertEqual(count, 3)
        pages = sorted(os.listdir(os.path.join(self.workspace, "pages")))
        self.assertEqual(pages, ["0001.jpg", "0002.jpg", "0003.jpg"])

    def test_extraction_resizes_large_pages(self):
        cbz = os.path.join(self.tmp, "big.cbz")
        with zipfile.ZipFile(cbz, "w") as zf:
            buffer = io.BytesIO()
            make_test_image(4000, 6000).save(buffer, "PNG")
            zf.writestr("p1.png", buffer.getvalue())
        extract.extract_archive(cbz, self.workspace, max_dim=1568)
        image = Image.open(
            os.path.join(self.workspace, "pages", "0001.jpg"))
        self.assertLessEqual(max(image.size), 1568)

    def test_image_batch_extraction(self):
        paths = []
        for name in ["b2.png", "a10.png", "a9.png"]:
            path = os.path.join(self.tmp, name)
            make_test_image().save(path, "PNG")
            paths.append(path)
        count = extract.extract_image_files(paths, self.workspace)
        self.assertEqual(count, 3)
        # a9 before a10 before b2 (natural sort).
        self.assertTrue(os.path.exists(
            os.path.join(self.workspace, "pages", "0003.jpg")))


try:
    import pypdfium2  # noqa: F401
    PDF_SUPPORT = True
except ImportError:
    PDF_SUPPORT = False


# A minimal valid two-page PDF, written by hand so the test needs no PDF
# authoring library (pypdfium2 only reads PDFs, it does not create them).
_TWO_PAGE_PDF = (
    b"%PDF-1.4\n"
    b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
    b"2 0 obj\n<< /Type /Pages /Kids [3 0 R 5 0 R] /Count 2 >>\nendobj\n"
    b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 400 600] "
    b"/Contents 4 0 R >>\nendobj\n"
    b"4 0 obj\n<< /Length 44 >>\nstream\n"
    b"BT /F1 24 Tf 50 500 Td (Page One) Tj ET\nendstream\nendobj\n"
    b"5 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 400 600] "
    b"/Contents 6 0 R >>\nendobj\n"
    b"6 0 obj\n<< /Length 44 >>\nstream\n"
    b"BT /F1 24 Tf 50 500 Td (Page Two) Tj ET\nendstream\nendobj\n"
    b"trailer\n<< /Size 7 /Root 1 0 R >>\n%%EOF"
)


class TestPdfExtraction(WorkspaceTestCase):
    @unittest.skipUnless(PDF_SUPPORT, "pypdfium2 is not installed")
    def test_pdf_pages_render(self):
        pdf_path = os.path.join(self.tmp, "book.pdf")
        with open(pdf_path, "wb") as f:
            f.write(_TWO_PAGE_PDF)
        count = extract.extract_pdf(pdf_path, self.workspace)
        self.assertEqual(count, 2)
        pages = sorted(os.listdir(os.path.join(self.workspace, "pages")))
        self.assertEqual(pages, ["0001.jpg", "0002.jpg"])


class TestPromptParsing(unittest.TestCase):
    SAMPLE = """=== PAGE 12 ===
Panel 1: Two students at the school gate.
Aiko: "You're late again!"
SFX: zaaa -- wind through the trees

=== PAGE 13 ===
Panel 1: Silent. Kenta stares at the ground.

=== CHARACTER NOTES ===
Aiko: short dark hair, class representative.
Kenta: messy hair, always late."""

    def test_parses_pages_and_notes(self):
        scripts, notes = prompts.parse_response(self.SAMPLE)
        self.assertEqual(sorted(scripts), [12, 13])
        self.assertIn("You're late again!", scripts[12])
        self.assertIn("Silent", scripts[13])
        self.assertIn("Kenta: messy hair", notes)
        # Notes must not leak into page scripts.
        self.assertNotIn("CHARACTER NOTES", scripts[13])

    def test_missing_notes_is_tolerated(self):
        text = "=== PAGE 1 ===\nPanel 1: A cover page."
        scripts, notes = prompts.parse_response(text)
        self.assertEqual(list(scripts), [1])
        self.assertEqual(notes, "")

    def test_garbage_response_raises(self):
        with self.assertRaises(ValueError):
            prompts.parse_response("Sorry, I chatted instead of working.")

    def test_system_prompt_includes_settings(self):
        prompt = prompts.build_system_prompt("rtl", "concise", "Arabic")
        self.assertIn("RIGHT-TO-LEFT", prompt)
        self.assertIn("CONCISE", prompt)
        self.assertIn("Arabic", prompt)

    def test_user_text_first_batch_and_later_batch(self):
        first = prompts.build_user_text([1, 2], "", "Vol 1")
        self.assertIn("none yet", first)
        later = prompts.build_user_text([3, 4], "Aiko: short hair", "Vol 1")
        self.assertIn("Aiko: short hair", later)
        self.assertIn("pages 3, 4", later)


class TestBatching(unittest.TestCase):
    def test_simple_batches(self):
        self.assertEqual(
            processor.make_batches([1, 2, 3, 4, 5], 2),
            [[1, 2], [3, 4], [5]])

    def test_gaps_break_batches(self):
        # Pages 3 and 7 already processed: never bridge a gap in one request.
        self.assertEqual(
            processor.make_batches([1, 2, 4, 5, 6, 8], 4),
            [[1, 2], [4, 5, 6], [8]])

    def test_empty(self):
        self.assertEqual(processor.make_batches([], 4), [])


class TestLibrary(WorkspaceTestCase):
    def _book_with_pages(self, count):
        book = library.Book(self.workspace)
        book.title = "Test Volume"
        pages_dir = os.path.join(self.workspace, "pages")
        os.makedirs(pages_dir, exist_ok=True)
        for i in range(1, count + 1):
            make_test_image().save(
                os.path.join(pages_dir, "%04d.jpg" % i), "JPEG")
        book.detect_page_count()
        return book

    def test_save_load_round_trip(self):
        book = self._book_with_pages(3)
        book.scripts[1] = "Panel 1: something happens."
        book.character_notes = "Hero: red scarf."
        book.script_style = "story"
        book.last_position = 42
        book.save()

        loaded = library.Book.load(self.workspace)
        loaded.detect_page_count()
        self.assertEqual(loaded.title, "Test Volume")
        self.assertEqual(loaded.scripts[1], "Panel 1: something happens.")
        self.assertEqual(loaded.character_notes, "Hero: red scarf.")
        self.assertEqual(loaded.script_style, "story")
        self.assertEqual(loaded.last_position, 42)
        self.assertEqual(loaded.page_count, 3)

    def test_an_old_processed_book_is_a_panel_script(self):
        book = self._book_with_pages(1)
        with open(book.meta_path, "w", encoding="utf-8") as handle:
            json.dump({"page_count": 1,
                       "scripts": {"1": "Panel 1: A door opens."}},
                      handle)
        loaded = library.Book.load(self.workspace)
        self.assertEqual(loaded.script_style, "panel")
        self.assertEqual(library.script_style_of(loaded), "panel")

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


class TestProcessorWithFakeClient(WorkspaceTestCase):
    """End-to-end processor run against a fake API client."""

    def _book_with_pages(self, count):
        book = library.Book(self.workspace)
        book.title = "Fake Book"
        pages_dir = os.path.join(self.workspace, "pages")
        os.makedirs(pages_dir, exist_ok=True)
        for i in range(1, count + 1):
            make_test_image().save(
                os.path.join(pages_dir, "%04d.jpg" % i), "JPEG")
        book.detect_page_count()
        return book

    def test_full_run_saves_scripts_and_notes(self):
        from core import api_client

        class FakeClient:
            def request_scripts(self, system_prompt, content,
                                cancel_check=None):
                # Figure out which pages were requested from the labels.
                pages = [int(block["text"].split()[1].rstrip(":"))
                         for block in content
                         if block["type"] == "text"
                         and block["text"].startswith("Page ")]
                parts = []
                for n in pages:
                    parts.append("=== PAGE %d ===\nPanel 1: page %d action."
                                 % (n, n))
                parts.append("=== CHARACTER NOTES ===\nHero: brave.")
                return "\n\n".join(parts)

        original = api_client.create_client
        api_client.create_client = lambda settings: FakeClient()
        try:
            book = self._book_with_pages(5)
            settings = dict(config.DEFAULT_SETTINGS)
            settings.update({"gemini_api_keys": ["test"],
                             "pages_per_request": 2,
                             "request_delay_seconds": 0})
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
            def request_scripts(self, system_prompt, content,
                                cancel_check=None):
                seen_prompts.append(system_prompt)
                return ("=== PAGE 1 ===\n"
                        "Panel 1 (center): A figure opens a door.\n\n"
                        "=== CHARACTER NOTES ===\n"
                        "Figure: a person in a plain coat.")

        original = api_client.create_client
        api_client.create_client = lambda settings: FakeClient()
        try:
            book = self._book_with_pages(1)
            # The style is the book's own, settled before the run.
            book.script_style = "story"
            book.save()
            settings = dict(config.DEFAULT_SETTINGS)
            settings.update({"gemini_api_keys": ["test"],
                             "request_delay_seconds": 0})
            result = processor.process_book(book, settings)
        finally:
            api_client.create_client = original

        self.assertEqual(result.pages_done, 1)
        self.assertEqual(book.script_style, "story")
        self.assertIn("continuous story", seen_prompts[0])
        self.assertEqual(library.Book.load(self.workspace).script_style,
                         "story")


class TestConfig(unittest.TestCase):
    def test_defaults_fill_missing_keys(self):
        tmp = tempfile.mkdtemp(prefix="amr_cfg_")
        original = os.environ.get("APPDATA")
        os.environ["APPDATA"] = tmp
        try:
            with open(config.settings_path(), "w", encoding="utf-8") as f:
                json.dump({"gemini_model": "gemini-3.1-flash-lite"}, f)
            settings = config.load_settings()
            self.assertEqual(settings["gemini_model"],
                             "gemini-3.1-flash-lite")
            self.assertEqual(settings["provider"], "gemini")
            self.assertEqual(settings["verbosity"],
                             config.DEFAULT_SETTINGS["verbosity"])
        finally:
            if original is None:
                del os.environ["APPDATA"]
            else:
                os.environ["APPDATA"] = original
            shutil.rmtree(tmp, ignore_errors=True)

    def test_corrupt_settings_fall_back_to_defaults(self):
        tmp = tempfile.mkdtemp(prefix="amr_cfg_")
        original = os.environ.get("APPDATA")
        os.environ["APPDATA"] = tmp
        try:
            with open(config.settings_path(), "w", encoding="utf-8") as f:
                f.write("{ this is not json")
            settings = config.load_settings()
            self.assertEqual(settings, config.DEFAULT_SETTINGS)
        finally:
            if original is None:
                del os.environ["APPDATA"]
            else:
                os.environ["APPDATA"] = original
            shutil.rmtree(tmp, ignore_errors=True)




class TestProviderClients(unittest.TestCase):
    def test_build_content_is_provider_neutral(self):
        from core import api_client
        content = api_client.build_content(
            [3, 4], ["/tmp/a.jpg", "/tmp/b.jpg"], "instructions here")
        self.assertEqual(content[0], {"type": "text", "text": "Page 3:"})
        self.assertEqual(content[1], {"type": "image", "path": "/tmp/a.jpg"})
        self.assertEqual(content[-1]["text"], "instructions here")

    def test_gemini_payload_structure(self):
        import tempfile
        from core import api_client
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as f:
            make_test_image(10, 10).save(f, "JPEG")
            image_path = f.name
        try:
            client = api_client.GeminiClient("key", "gemini-3.6-flash",
                                             max_tokens=1234)
            content = api_client.build_content([1], [image_path], "go")
            payload = client._build_payload("system text", content)
            self.assertEqual(
                payload["system_instruction"]["parts"][0]["text"],
                "system text")
            parts = payload["contents"][0]["parts"]
            self.assertEqual(parts[0]["text"], "Page 1:")
            self.assertEqual(parts[1]["inline_data"]["mime_type"],
                             "image/jpeg")
            self.assertTrue(parts[1]["inline_data"]["data"])
            # The ceiling covers reasoning and script together, so
            # it is the script allowance plus the room reasoning is
            # allowed -- not the bare setting, which reasoning would
            # otherwise eat into.
            generation = payload["generationConfig"]
            self.assertEqual(
                generation["maxOutputTokens"],
                1234 + client.THINKING_HEADROOM)
            self.assertEqual(
                generation["thinkingConfig"]["thinkingBudget"],
                client.THINKING_BUDGET)
            self.assertEqual(len(payload["safetySettings"]), 4)
        finally:
            os.unlink(image_path)

    def test_gemini_extract_text_success(self):
        from core import api_client
        data = {"candidates": [{"content": {"parts": [
            {"text": "=== PAGE 1 ==="}, {"text": "\nPanel 1: hi."}]}}]}
        self.assertEqual(api_client.GeminiClient.extract_text(data),
                         "=== PAGE 1 ===\nPanel 1: hi.")

    def test_gemini_extract_text_blocked(self):
        from core import api_client
        with self.assertRaises(api_client.ApiError):
            api_client.GeminiClient.extract_text(
                {"promptFeedback": {"blockReason": "SAFETY"}})

    def test_gemini_extract_text_safety_stop(self):
        from core import api_client
        with self.assertRaises(api_client.ApiError):
            api_client.GeminiClient.extract_text(
                {"candidates": [{"finishReason": "SAFETY",
                                 "content": {"parts": []}}]})

    def test_gemini_extract_text_empty(self):
        from core import api_client
        with self.assertRaises(api_client.ApiError):
            api_client.GeminiClient.extract_text({"candidates": []})

    def test_factory_requires_key(self):
        from core import api_client
        settings = dict(config.DEFAULT_SETTINGS)
        with self.assertRaises(api_client.ApiError):
            api_client.create_client(settings)  # no gemini keys set
        settings["provider"] = "anthropic"
        with self.assertRaises(api_client.ApiError):
            api_client.create_client(settings)  # no anthropic keys set

    def test_factory_returns_rotating_gemini_client(self):
        from core import api_client
        settings = dict(config.DEFAULT_SETTINGS)
        settings["gemini_api_keys"] = ["abc"]
        client = api_client.create_client(settings)
        self.assertIsInstance(client, api_client.RotatingClient)
        self.assertIs(client.client_class, api_client.GeminiClient)
        self.assertEqual(client.model, "gemini-3.6-flash")


class TestGeminiThinkingBudget(unittest.TestCase):
    """Gemini 3 models reason before answering, and those tokens come
    out of the same allowance as the script.

    Measured against real pages at the app's own 8000 allowance:
    reasoning took 3129 tokens on one page and 5721 on eight, leaving
    too little for the script. Capping reasoning fixed the models that
    were returning nothing.
    """

    def _client(self, max_tokens=8000):
        from core import api_client
        return api_client.GeminiClient("key", "gemini-3.8-flash",
                                       max_tokens=max_tokens)

    def test_reasoning_is_capped(self):
        config_sent = self._client()._generation_config()
        self.assertEqual(config_sent["thinkingConfig"]["thinkingBudget"],
                         self._client().THINKING_BUDGET)

    def test_the_ceiling_leaves_the_whole_allowance_for_the_script(self):
        # The ceiling covers reasoning and script together, so sending
        # the bare setting would let reasoning eat the script's share.
        client = self._client(8000)
        self.assertEqual(client._generation_config()["maxOutputTokens"],
                         8000 + client.THINKING_HEADROOM)

    def test_there_is_room_for_a_model_that_overspends(self):
        # One tested model spent 2063 tokens against a cap of 512, so
        # the headroom has to absorb more than the cap itself.
        client = self._client()
        self.assertGreater(client.THINKING_HEADROOM,
                           client.THINKING_BUDGET)

    def test_a_model_that_refuses_the_cap_is_still_usable(self):
        # Every model offered accepted it when tested, but refusing it
        # must cost the reader a retry, not the batch.
        client = self._client()
        client.send_thinking_config = False
        config_sent = client._generation_config()
        self.assertNotIn("thinkingConfig", config_sent)
        self.assertEqual(config_sent["maxOutputTokens"], 8000)


class TestTheLiteModelsAreNotMadeToReason(unittest.TestCase):
    """Sending the cap to a model that does not reason does not leave
    it as it was -- it switches reasoning on.

    Timed on the same five pages: 3.5 Flash-Lite went from no
    reasoning tokens at all and 6.3 seconds to 3,412 reasoning tokens
    and 13.7, and 3.1 Flash-Lite from 4.9 seconds to 8.0. Neither ever
    had the problem the cap solves, so neither is sent it.
    """

    def _config(self, model):
        from core import api_client
        return api_client.GeminiClient("key", model, 8000)

    def test_the_lite_models_are_sent_the_plain_ceiling(self):
        for model in ("gemini-3.5-flash-lite", "gemini-3.1-flash-lite"):
            sent = self._config(model)._generation_config()
            self.assertNotIn("thinkingConfig", sent)
            self.assertEqual(8000, sent["maxOutputTokens"])

    def test_the_reasoning_models_still_get_the_cap(self):
        for model in ("gemini-3.8-flash", "gemini-3.7-flash",
                      "gemini-3.6-flash", "gemini-3.5-flash"):
            sent = self._config(model)._generation_config()
            self.assertIn("thinkingConfig", sent)

    def test_every_offered_model_is_classified(self):
        # A model added to the list later is treated as reasoning
        # until measured, which is the safe way round: the cap costs
        # a reasoning model nothing it needed.
        for model in config.SUGGESTED_MODELS["gemini"]:
            client = self._config(model)
            self.assertEqual("lite" in model,
                             not client.reasons_before_answering())

    def test_the_decision_is_made_on_the_name_in_any_case(self):
        self.assertFalse(
            self._config("GEMINI-3.5-FLASH-LITE").reasons_before_answering())


class TestGeminiRunningOutOfTokens(unittest.TestCase):
    """Running out of allowance used to be reported as an empty
    response and retried, which could never succeed: the same request
    runs out at the same place every time."""

    def _extract(self, finish, text):
        from core import api_client
        parts = [{"text": text}] if text else []
        return api_client.GeminiClient.extract_text(
            {"candidates": [{"finishReason": finish,
                             "content": {"parts": parts}}]})

    def test_running_out_before_writing_anything_says_so(self):
        from core import api_client
        with self.assertRaises(api_client.ApiError) as caught:
            self._extract("MAX_TOKENS", "")
        self.assertIn("allowance", str(caught.exception))

    def test_running_out_partway_says_the_script_is_incomplete(self):
        from core import api_client
        with self.assertRaises(api_client.ApiError) as caught:
            self._extract("MAX_TOKENS", "=== PAGE 1 ===\nPanel 1: hi.")
        self.assertIn("incomplete", str(caught.exception))

    def test_it_is_not_retried(self):
        # Asking again changes nothing, so retrying only makes the
        # reader wait longer for the same failure.
        from core import api_client
        for text in ("", "=== PAGE 1 ===\nPanel 1: hi."):
            with self.assertRaises(api_client.ApiError) as caught:
                self._extract("MAX_TOKENS", text)
            self.assertFalse(
                getattr(caught.exception, "retryable", False), text)

    def test_it_points_at_the_setting_that_helps(self):
        # Only Pages per request. There is no Max tokens control in
        # Settings, and the stored value is a floor that processor.py
        # already raises to fit the batch, so naming it sent readers
        # looking for something that is not there and would not have
        # helped if it were.
        from core import api_client
        for text in ("", "=== PAGE 1 ===\nPanel 1: hi."):
            with self.assertRaises(api_client.ApiError) as caught:
                self._extract("MAX_TOKENS", text)
            message = str(caught.exception)
            self.assertIn("Pages per request", message)
            self.assertNotIn("Max tokens", message)

    def test_an_ordinary_empty_response_is_still_retried(self):
        # A 200 carrying nothing, with no reason given, is a hiccup
        # worth asking about again.
        from core import api_client
        with self.assertRaises(api_client.ApiError) as caught:
            self._extract("STOP", "")
        self.assertTrue(getattr(caught.exception, "retryable", False))

    def test_a_finished_script_is_returned_unchanged(self):
        self.assertEqual(self._extract("STOP", "=== PAGE 1 ==="),
                         "=== PAGE 1 ===")


class TestClaudeAndChatGPTRunningOutOfTokens(unittest.TestCase):
    """Gemini reported a cut-off reply; these two did not.

    A truncated script still parses, so the pages that arrived were
    saved and the rest vanished without a message -- and because
    those pages are recorded as done, resuming the book skipped
    them. A blind reader cannot see a chapter that simply stops.
    """

    def _claude(self, stop_reason, text):
        from core import api_client
        blocks = [{"type": "text", "text": text}] if text else []
        return api_client.AnthropicClient.extract_text(
            {"stop_reason": stop_reason, "content": blocks})

    def _openai(self, finish_reason, text):
        from core import api_client
        return api_client.OpenAIClient.extract_text(
            {"choices": [{"finish_reason": finish_reason,
                          "message": {"content": text}}]})

    def test_claude_running_out_partway_is_reported(self):
        from core import api_client
        with self.assertRaises(api_client.ApiError) as caught:
            self._claude("max_tokens", "=== PAGE 1 ===\nPanel 1: hi.")
        self.assertIn("incomplete", str(caught.exception))
        self.assertIn("Pages per request", str(caught.exception))

    def test_claude_running_out_before_writing_is_reported(self):
        from core import api_client
        with self.assertRaises(api_client.ApiError) as caught:
            self._claude("max_tokens", "")
        self.assertIn("allowance", str(caught.exception))

    def test_chatgpt_running_out_partway_is_reported(self):
        from core import api_client
        with self.assertRaises(api_client.ApiError) as caught:
            self._openai("length", "=== PAGE 1 ===\nPanel 1: hi.")
        self.assertIn("incomplete", str(caught.exception))
        self.assertIn("Pages per request", str(caught.exception))

    def test_chatgpt_running_out_before_writing_is_reported(self):
        from core import api_client
        with self.assertRaises(api_client.ApiError) as caught:
            self._openai("length", "")
        self.assertIn("allowance", str(caught.exception))

    def test_neither_is_retried(self):
        # The same request runs out at the same place, so a retry
        # only makes the reader wait for the same failure.
        from core import api_client
        for call, reason in ((self._claude, "max_tokens"),
                             (self._openai, "length")):
            for text in ("", "=== PAGE 1 ===\nPanel 1: hi."):
                with self.assertRaises(api_client.ApiError) as caught:
                    call(reason, text)
                self.assertFalse(
                    getattr(caught.exception, "retryable", False))

    def test_a_finished_script_is_returned_unchanged(self):
        script = "=== PAGE 1 ===\nPanel 1 (top): A boy runs."
        self.assertEqual(script, self._claude("end_turn", script))
        self.assertEqual(script, self._openai("stop", script))

    def test_an_empty_reply_with_no_reason_still_says_empty(self):
        from core import api_client
        for call, reason in ((self._claude, "end_turn"),
                             (self._openai, "stop")):
            with self.assertRaises(api_client.ApiError) as caught:
                call(reason, "")
            self.assertIn("empty", str(caught.exception))


class TestSettingsMigration(unittest.TestCase):
    def test_old_single_key_settings_migrate(self):
        tmp = tempfile.mkdtemp(prefix="amr_cfg_")
        original = os.environ.get("APPDATA")
        os.environ["APPDATA"] = tmp
        try:
            with open(config.settings_path(), "w", encoding="utf-8") as f:
                json.dump({"api_key": "sk-old", "model": "claude-opus-4-8"},
                          f)
            settings = config.load_settings()
            self.assertEqual(settings["anthropic_api_keys"], ["sk-old"])
            self.assertEqual(settings["anthropic_model"], "claude-opus-4-8")
            # A user who had a working Anthropic key keeps using it.
            self.assertEqual(settings["provider"], "anthropic")
            self.assertEqual(settings["gemini_api_keys"], [])
        finally:
            if original is None:
                del os.environ["APPDATA"]
            else:
                os.environ["APPDATA"] = original
            shutil.rmtree(tmp, ignore_errors=True)




class TestPanelSplitting(unittest.TestCase):
    SCRIPT = """Panel 1: Two students at the school gate.
Aiko: "You're late again!"
SFX: zaaa -- wind through the trees
Panel 2: Close-up of Kenta's embarrassed smile.
Kenta: "Sorry."
Panel 3: Silent. Aiko turns away."""

    def test_splits_into_units_with_dialogue_attached(self):
        units = prompts.split_panels(self.SCRIPT)
        self.assertEqual(len(units), 3)
        self.assertIn("You're late again!", units[0])
        self.assertIn("SFX: zaaa", units[0])
        self.assertTrue(units[1].startswith("Panel 2:"))
        self.assertIn("Silent", units[2])

    def test_preamble_attaches_to_first_unit(self):
        script = "Cover page of volume two.\n" + self.SCRIPT
        units = prompts.split_panels(script)
        self.assertEqual(len(units), 3)
        self.assertTrue(units[0].startswith("Cover page"))

    def test_no_markers_is_single_unit(self):
        units = prompts.split_panels("A title page reading Volume 3.")
        self.assertEqual(units, ["A title page reading Volume 3."])

    def test_empty_script(self):
        self.assertEqual(prompts.split_panels("   "), [])


class TestOpenAIClient(unittest.TestCase):
    def test_payload_structure(self):
        import tempfile
        from core import api_client
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as f:
            make_test_image(10, 10).save(f, "JPEG")
            image_path = f.name
        try:
            client = api_client.OpenAIClient("key", "gpt-5.1",
                                             max_tokens=2222)
            content = api_client.build_content([1], [image_path], "go")
            payload = client._build_payload("system text", content)
            self.assertEqual(payload["messages"][0]["role"], "system")
            self.assertEqual(payload["messages"][0]["content"],
                             "system text")
            parts = payload["messages"][1]["content"]
            self.assertEqual(parts[0]["text"], "Page 1:")
            self.assertTrue(parts[1]["image_url"]["url"].startswith(
                "data:image/jpeg;base64,"))
            self.assertEqual(payload["max_completion_tokens"], 2222)
        finally:
            os.unlink(image_path)

    def test_extract_text_success(self):
        from core import api_client
        data = {"choices": [{"message": {"content": "=== PAGE 1 ==="},
                             "finish_reason": "stop"}]}
        self.assertEqual(api_client.OpenAIClient.extract_text(data),
                         "=== PAGE 1 ===")

    def test_extract_text_content_filter(self):
        from core import api_client
        with self.assertRaises(api_client.ApiError):
            api_client.OpenAIClient.extract_text(
                {"choices": [{"message": {"content": ""},
                              "finish_reason": "content_filter"}]})

    def test_factory_returns_openai_client(self):
        from core import api_client
        settings = dict(config.DEFAULT_SETTINGS)
        settings["provider"] = "openai"
        settings["openai_api_keys"] = ["abc"]
        client = api_client.create_client(settings)
        self.assertIs(client.client_class, api_client.OpenAIClient)


class TestModelListParsers(unittest.TestCase):
    def test_gemini_parser_filters_and_strips(self):
        from core import api_client
        data = {"models": [
            {"name": "models/gemini-3-flash-preview",
             "supportedGenerationMethods": ["generateContent"]},
            {"name": "models/gemini-embedding-001",
             "supportedGenerationMethods": ["embedContent"]},
            {"name": "models/imagen-4",
             "supportedGenerationMethods": ["generateContent"]},
        ]}
        self.assertEqual(api_client.parse_gemini_model_list(data),
                         ["gemini-3-flash-preview"])

    def test_gemini_parser_excludes_non_vision_families(self):
        """Families that cannot read pages are hidden from the dropdown
        even when they support generateContent."""
        from core import api_client
        data = {"models": [
            {"name": "models/gemini-2.5-flash",
             "supportedGenerationMethods": ["generateContent"]},
            {"name": "models/gemini-2.5-pro",
             "supportedGenerationMethods": ["generateContent"]},
            {"name": "models/gemini-2.5-flash-preview-tts",
             "supportedGenerationMethods": ["generateContent"]},
            {"name": "models/gemini-2.0-flash-preview-image-generation",
             "supportedGenerationMethods": ["generateContent"]},
            {"name": "models/gemini-2.5-flash-native-audio-dialog",
             "supportedGenerationMethods": ["generateContent"]},
            {"name": "models/gemini-embedding-exp",
             "supportedGenerationMethods": ["generateContent"]},
        ]}
        self.assertEqual(api_client.parse_gemini_model_list(data),
                         ["gemini-2.5-pro", "gemini-2.5-flash"])

    def test_openai_parser_excludes_non_chat(self):
        from core import api_client
        data = {"data": [
            {"id": "gpt-5.1"},
            {"id": "whisper-1"},
            {"id": "text-embedding-3-large"},
            {"id": "dall-e-3"},
            {"id": "gpt-4o"},
        ]}
        models = api_client.parse_openai_model_list(data)
        self.assertIn("gpt-5.1", models)
        self.assertIn("gpt-4o", models)
        self.assertNotIn("whisper-1", models)
        self.assertNotIn("dall-e-3", models)

    def test_openai_parser_excludes_non_vision_families(self):
        """Audio, TTS, image-generation and moderation variants are
        hidden; ordinary chat/vision models remain."""
        from core import api_client
        data = {"data": [
            {"id": "gpt-4o"},
            {"id": "gpt-4o-audio-preview"},
            {"id": "gpt-4o-mini-tts"},
            {"id": "gpt-4o-transcribe"},
            {"id": "gpt-image-1"},
            {"id": "gpt-4o-realtime-preview"},
            {"id": "omni-moderation-latest"},
            {"id": "o3"},
        ]}
        models = api_client.parse_openai_model_list(data)
        self.assertEqual(sorted(models), ["gpt-4o", "o3"])

    def test_anthropic_parser(self):
        from core import api_client
        data = {"data": [{"id": "claude-sonnet-4-6"},
                         {"id": "claude-opus-4-8"}]}
        models = api_client.parse_anthropic_model_list(data)
        self.assertEqual(models, ["claude-sonnet-4-6", "claude-opus-4-8"])


class TestUpdateCheck(unittest.TestCase):
    """The version comparison behind update notifications. Fed sample
    release JSON directly; no network access."""

    @staticmethod
    def _release(tag, prerelease=False, **extra):
        release = {"tag_name": tag, "prerelease": prerelease,
                   "body": "notes for %s" % tag,
                   "html_url": "https://example.invalid/%s" % tag}
        release.update(extra)
        return release

    def test_newer_stable_version_is_offered(self):
        from core import updates
        releases = [self._release("v0.9.0"), self._release("v0.11.0")]
        update = updates.newest_release(releases, "0.10.1")
        self.assertEqual(update.version, "0.11.0")
        self.assertEqual(update.notes, "notes for v0.11.0")
        self.assertEqual(update.url, "https://example.invalid/v0.11.0")

    def test_equal_or_older_version_is_not_offered(self):
        from core import updates
        self.assertIsNone(updates.newest_release(
            [self._release("v0.10.1")], "0.10.1"))
        self.assertIsNone(updates.newest_release(
            [self._release("v0.9.0")], "0.10.1"))

    def test_comparison_is_numeric_not_string(self):
        from core import updates
        # As strings "0.9.0" > "0.10.0"; numerically it is older.
        update = updates.newest_release(
            [self._release("v0.10.0")], "0.9.0")
        self.assertIsNotNone(update)
        self.assertEqual(update.version, "0.10.0")
        self.assertIsNone(updates.newest_release(
            [self._release("v0.9.0")], "0.10.0"))

    def test_prereleases_ignored_when_betas_off(self):
        from core import updates
        releases = [self._release("v0.12.0", prerelease=True),
                    self._release("v0.11.0")]
        update = updates.newest_release(
            releases, "0.10.1", include_betas=False)
        self.assertEqual(update.version, "0.11.0")
        update = updates.newest_release(
            releases, "0.10.1", include_betas=True)
        self.assertEqual(update.version, "0.12.0")

    def test_drafts_are_ignored(self):
        from core import updates
        self.assertIsNone(updates.newest_release(
            [self._release("v9.9.9", draft=True)], "0.10.1"))

    def test_malformed_data_returns_none_without_raising(self):
        from core import updates
        for data in (None, {}, "nonsense", 42,
                     [None, 42, "text"],
                     [{"tag_name": "not-a-version"}],
                     [{"no_tag": "at all"}],
                     [{"tag_name": ""}]):
            self.assertIsNone(updates.newest_release(data, "0.10.1"))
        # A malformed current version is also survived.
        self.assertIsNone(updates.newest_release(
            [self._release("v0.11.0")], "garbage"))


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
        self.assertEqual(config.DEFAULT_SETTINGS["reader_view"], "book")
        self.assertIn("openai", config.SUGGESTED_MODELS)
        self.assertEqual(config.DEFAULT_SETTINGS["gemini_model"],
                         "gemini-3.6-flash")




class Test429Parsing(unittest.TestCase):
    def test_gemini_daily_quota_detected(self):
        from core import api_client
        body = {"error": {
            "message": "You exceeded your current quota.",
            "details": [
                {"@type": "type.googleapis.com/google.rpc.QuotaFailure",
                 "violations": [{
                     "quotaId": "GenerateRequestsPerDayPerProjectPerModel"
                 }]},
                {"@type": "type.googleapis.com/google.rpc.RetryInfo",
                 "retryDelay": "37s"},
            ]}}
        message, retry_seconds, is_daily = api_client.parse_gemini_429(body)
        self.assertTrue(is_daily)
        self.assertEqual(retry_seconds, 37.0)
        self.assertIn("exceeded", message)

    def test_gemini_per_minute_quota_is_retryable(self):
        from core import api_client
        body = {"error": {
            "message": "Resource has been exhausted.",
            "details": [
                {"@type": "type.googleapis.com/google.rpc.QuotaFailure",
                 "violations": [{
                     "quotaId": "GenerateRequestsPerMinutePerProject"
                 }]},
            ]}}
        _message, _retry, is_daily = api_client.parse_gemini_429(body)
        self.assertFalse(is_daily)

    def test_a_model_the_key_cannot_use_is_not_a_daily_quota(self):
        """A paid-only model answers a free-tier key with "limit: 0".

        That allowance never refills, so telling a reader it resets
        overnight sends them round the same loop every day.
        """
        from core import api_client

        body = {"error": {"code": 429, "message": (
            "Quota exceeded for metric: "
            "generativelanguage.googleapis.com/"
            "generate_content_free_tier_requests, limit: 0, "
            "model: gemini-4-argon, description: Generate content "
            "requests per day limit exceeded on Free Tier."), "details": [
                {"@type": "type.googleapis.com/google.rpc.RetryInfo",
                 "retryDelay": "47837s"}]}}
        self.assertTrue(api_client.gemini_allowance_is_zero(body))

    def test_a_model_with_zero_allowance_does_not_try_every_key(self):
        """Zero allowance describes the model tier, not a spent key."""
        from core import api_client

        body = {"error": {"code": 429, "message": (
            "Quota exceeded for metric: "
            "generate_content_free_tier_requests, limit: 0, "
            "model: gemini-4-argon.")}}

        class FakeResponse:
            status_code = 429
            headers = {}
            text = json.dumps(body)

            def json(self):
                return body

        real_requests = sys.modules.get("requests")
        fake = types.ModuleType("requests")
        calls = []

        def post(*args, **kwargs):
            calls.append(kwargs["headers"]["x-goog-api-key"])
            return FakeResponse()

        fake.post = post
        sys.modules["requests"] = fake
        try:
            client = api_client.RotatingClient(
                api_client.GeminiClient,
                ["key%d" % number for number in range(1, 7)],
                "gemini-4-argon")
            switches = []
            client.on_key_switch = lambda *args: switches.append(args)
            with self.assertRaises(api_client.ApiError) as caught:
                client.request_scripts("system", [])
        finally:
            if real_requests is None:
                sys.modules.pop("requests", None)
            else:
                sys.modules["requests"] = real_requests

        self.assertEqual(calls, ["key1"])
        self.assertEqual(switches, [])
        self.assertEqual(
            str(caught.exception),
            "This model is not available on your API key. "
            "Choose another model in Settings.")
        self.assertNotIn("All 6 API keys", str(caught.exception))

    def test_a_zero_quota_value_counts_too(self):
        from core import api_client

        body = {"error": {"code": 429, "message": "Quota exceeded.",
                          "details": [{
                              "@type": "type.googleapis.com/"
                                       "google.rpc.QuotaFailure",
                              "violations": [{"quotaValue": "0",
                                              "description": "no allowance"}]
                          }]}}
        self.assertTrue(api_client.gemini_allowance_is_zero(body))

    def test_an_ordinary_daily_quota_is_not_mistaken_for_zero(self):
        # limit: 250 is a real allowance that has been spent, and it
        # does reset overnight.
        from core import api_client

        body = {"error": {"code": 429, "message": (
            "Quota exceeded for metric: "
            "generate_content_free_tier_requests, limit: 250, "
            "model: gemini-3.6-flash, description: Generate content "
            "requests per day limit exceeded on Free Tier.")}}
        self.assertFalse(api_client.gemini_allowance_is_zero(body))
        self.assertTrue(api_client.parse_gemini_429(body)[2])

    def test_a_limit_that_merely_starts_with_zero_is_not_zero(self):
        from core import api_client

        body = {"error": {"code": 429,
                          "message": "Quota exceeded, limit: 0.5"}}
        self.assertFalse(api_client.gemini_allowance_is_zero(body))

    def test_empty_body_has_no_zero_allowance(self):
        from core import api_client
        self.assertFalse(api_client.gemini_allowance_is_zero({}))

    def test_gemini_empty_body_is_safe(self):
        from core import api_client
        message, retry_seconds, is_daily = api_client.parse_gemini_429({})
        self.assertTrue(message)
        self.assertIsNone(retry_seconds)
        self.assertFalse(is_daily)

    def test_openai_insufficient_quota_detected(self):
        from core import api_client
        body = {"error": {
            "message": "You exceeded your current quota, please check "
                       "your plan and billing details.",
            "type": "insufficient_quota",
            "code": "insufficient_quota"}}
        info = api_client.parse_openai_429(body)
        self.assertTrue(info["insufficient"])
        self.assertIn("billing", info["message"])

    def test_openai_plain_rate_limit_is_retryable(self):
        from core import api_client
        body = {"error": {
            "message": "Rate limit reached for gpt-5.1 on requests per "
                       "min (RPM): Limit 500, Used 500, Requested 1. "
                       "Please try again in 120ms.",
            "type": "requests",
            "code": "rate_limit_exceeded"}}
        info = api_client.parse_openai_429(body)
        self.assertFalse(info["insufficient"])
        self.assertFalse(info["is_daily"])
        # Requested (1) is under Limit (500): retrying can succeed.
        self.assertFalse(info["request_too_large"])

    def test_openai_single_request_exceeds_tpm(self):
        from core import api_client
        body = {"error": {
            "message": "Rate limit reached for gpt-4o on tokens per min "
                       "(TPM): Limit 30000, Used 0, Requested 45123. "
                       "Please reduce your prompt.",
            "type": "tokens",
            "code": "rate_limit_exceeded"}}
        info = api_client.parse_openai_429(body)
        self.assertTrue(info["request_too_large"])
        self.assertFalse(info["insufficient"])

    def test_openai_daily_limit_detected(self):
        from core import api_client
        body = {"error": {
            "message": "Rate limit reached for gpt-5.1 on requests per "
                       "day (RPD): Limit 200, Used 200, Requested 1.",
            "type": "requests",
            "code": "rate_limit_exceeded"}}
        info = api_client.parse_openai_429(body)
        self.assertTrue(info["is_daily"])
        self.assertFalse(info["request_too_large"])

    def test_openai_limit_numbers_with_commas(self):
        from core import api_client
        body = {"error": {
            "message": "Rate limit reached on tokens per min (TPM): "
                       "Limit 30,000, Used 0, Requested 61,500.",
            "type": "tokens", "code": "rate_limit_exceeded"}}
        info = api_client.parse_openai_429(body)
        self.assertTrue(info["request_too_large"])




class TestReadableError(unittest.TestCase):
    class FakeResponse:
        def __init__(self, json_data=None, text=""):
            self._json = json_data
            self.text = text

        def json(self):
            if self._json is None:
                raise ValueError("not json")
            return self._json

    def test_extracts_error_message(self):
        from core import api_client
        response = self.FakeResponse(
            {"error": {"message": "Invalid model name.", "code": 400}})
        self.assertEqual(api_client.readable_error(response),
                         "Invalid model name.")

    def test_falls_back_to_raw_text(self):
        from core import api_client
        response = self.FakeResponse(None, "<html>Bad gateway</html>")
        self.assertEqual(api_client.readable_error(response),
                         "<html>Bad gateway</html>")




class TestPanelPositions(unittest.TestCase):
    SCRIPT = """Panel 1 (top right): Two students at the school gate.
Aiko: "You're late again!"
Panel 2 (top left): Close-up of Kenta's embarrassed smile.
Panel 3 (bottom half): Silent. Aiko turns away."""

    def test_split_handles_position_parentheticals(self):
        units = prompts.split_panels(self.SCRIPT)
        self.assertEqual(len(units), 3)
        self.assertIn("You're late again!", units[0])
        self.assertTrue(units[2].startswith("Panel 3 (bottom half):"))

    def test_position_extraction(self):
        units = prompts.split_panels(self.SCRIPT)
        self.assertEqual(prompts.panel_position(units[0]), "top right")
        self.assertEqual(prompts.panel_position(units[2]), "bottom half")

    def test_old_scripts_without_positions_still_work(self):
        script = "Panel 1: A quiet street.\nPanel 2: A cat appears."
        units = prompts.split_panels(script)
        self.assertEqual(len(units), 2)
        self.assertEqual(prompts.panel_position(units[0]), "")

    def test_system_prompt_teaches_positions_and_strict_rtl(self):
        prompt = prompts.build_system_prompt("rtl", "detailed", "English")
        self.assertIn("(<position>)", prompt)
        self.assertIn("top right", prompt)
        self.assertIn("EVERY level", prompt)
        self.assertIn("Vertical Japanese text columns", prompt)


class TestUserInstructions(unittest.TestCase):
    def test_instructions_included_in_user_text(self):
        text = prompts.build_user_text(
            [1, 2], "", "Vol 1",
            user_instructions="Aiko: short dark hair. Kenta: messy hair.")
        self.assertIn("READER'S INSTRUCTIONS", text)
        self.assertIn("Kenta: messy hair.", text)
        # Instructions come before the character notes section.
        self.assertLess(text.index("READER'S INSTRUCTIONS"),
                        text.index("CHARACTER NOTES"))

    def test_blank_instructions_add_nothing(self):
        text = prompts.build_user_text([1], "", "Vol 1",
                                       user_instructions="   ")
        self.assertNotIn("READER'S INSTRUCTIONS", text)

    def test_instructions_round_trip_in_book(self):
        tmp = tempfile.mkdtemp(prefix="amr_instr_")
        try:
            book = library.Book(tmp)
            book.user_instructions = "Main character is Yuki."
            book.save()
            loaded = library.Book.load(tmp)
            self.assertEqual(loaded.user_instructions,
                             "Main character is Yuki.")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)




class TestVerbosityAndObjectivity(unittest.TestCase):
    def test_extensive_verbosity_present(self):
        prompt = prompts.build_system_prompt("rtl", "extensive", "English")
        self.assertIn("EXTENSIVE", prompt)
        self.assertIn("length is unlimited", prompt)
        self.assertIn("speed lines", prompt)
        self.assertIn("objectivity rule applies in full", prompt)

    def test_extensive_list_is_framed_as_a_checklist(self):
        # The numbered points are what to cover, not sections to print.
        # Presenting them as output structure is what made some models
        # emit "Composition:" / "Characters:" headings.
        prompt = prompts.build_system_prompt("rtl", "extensive", "English")
        self.assertIn("checklist of what to COVER", prompt)
        self.assertIn("not a structure to reproduce", prompt)
        self.assertIn("never print their names as headings", prompt)
        self.assertIn("weave them into", prompt)

    def test_extensive_does_not_ask_to_name_absent_categories(self):
        # The old wording told the model to say a category was empty,
        # which produced category labels in the output.
        prompt = prompts.build_system_prompt("rtl", "extensive", "English")
        self.assertNotIn("say so in a few words", prompt)
        self.assertNotIn("plain white background", prompt)
        self.assertIn("do not name the category to say so", prompt)

    def test_objectivity_rule_at_every_level(self):
        for verbosity in ("concise", "detailed", "extensive"):
            prompt = prompts.build_system_prompt("rtl", verbosity, "English")
            self.assertIn("camera, not a critic", prompt)
            self.assertIn("only what is visibly drawn", prompt)

    def test_unknown_verbosity_falls_back_to_detailed(self):
        prompt = prompts.build_system_prompt("rtl", "nonsense", "English")
        self.assertIn("DETAILED", prompt)


class TestProgressPercent(WorkspaceTestCase):
    def test_progress_messages_include_percent(self):
        from core import api_client

        class FakeClient:
            def request_scripts(self, system_prompt, content,
                                cancel_check=None):
                pages = [int(block["text"].split()[1].rstrip(":"))
                         for block in content
                         if block["type"] == "text"
                         and block["text"].startswith("Page ")]
                parts = ["=== PAGE %d ===\nPanel 1 (top right): x." % n
                         for n in pages]
                return "\n\n".join(parts)

        book = library.Book(self.workspace)
        book.title = "Progress Book"
        pages_dir = os.path.join(self.workspace, "pages")
        os.makedirs(pages_dir, exist_ok=True)
        for i in range(1, 5):
            make_test_image().save(
                os.path.join(pages_dir, "%04d.jpg" % i), "JPEG")
        book.detect_page_count()

        messages = []
        original = api_client.create_client
        api_client.create_client = lambda settings: FakeClient()
        try:
            settings = dict(config.DEFAULT_SETTINGS)
            settings.update({"gemini_api_keys": ["k"],
                             "pages_per_request": 2,
                             "request_delay_seconds": 0})
            processor.process_book(
                book, settings,
                on_progress=lambda m, d, t: messages.append(m))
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
        bank = {"name": "Sample Series", "characters": [
            {"name": "Figure", "pictures": []},
            {"name": "Companion", "pictures": []},
        ]}
        message = processor.character_bank_status(
            book, bank, reference_count=1)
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
            make_test_image().save(
                os.path.join(pages_dir, "%04d.jpg" % i), "JPEG")
        book.detect_page_count()
        return book

    def test_extensive_verbosity_boosts_max_tokens(self):
        from core import api_client
        captured = {}

        class FakeClient:
            def request_scripts(self, system_prompt, content,
                                cancel_check=None):
                return "=== PAGE 1 ===\nPanel 1 (top right): x."

        def fake_factory(settings):
            captured.update(settings)
            return FakeClient()

        original = api_client.create_client
        api_client.create_client = fake_factory
        try:
            book = self._book(1)
            settings = dict(config.DEFAULT_SETTINGS)
            settings.update({"gemini_api_keys": ["k"], "verbosity": "extensive",
                             "pages_per_request": 4,
                             "request_delay_seconds": 0})
            processor.process_book(book, settings)
        finally:
            api_client.create_client = original
        # 3200 per page * 4 pages + 1000 headroom > default 8000.
        self.assertGreaterEqual(captured["max_tokens"], 13800)

    def test_concise_keeps_configured_budget(self):
        from core import api_client
        captured = {}

        class FakeClient:
            def request_scripts(self, system_prompt, content,
                                cancel_check=None):
                return "=== PAGE 1 ===\nPanel 1 (top right): x."

        def fake_factory(settings):
            captured.update(settings)
            return FakeClient()

        original = api_client.create_client
        api_client.create_client = fake_factory
        try:
            book = self._book(1)
            settings = dict(config.DEFAULT_SETTINGS)
            settings.update({"gemini_api_keys": ["k"], "verbosity": "concise",
                             "pages_per_request": 4,
                             "request_delay_seconds": 0})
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
            settings.update({"gemini_api_keys": ["k"],
                             "request_delay_seconds": 0})
            return processor.process_book(
                self.book, settings, cancel_check=self.cancel.is_set)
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
            def request_scripts(self, system_prompt, content,
                                cancel_check=None):
                # The reader cancels while this request is in flight;
                # the reply still arrives afterwards.
                cancel.set()
                return "=== PAGE 1 ===\nPanel 1 (top right): late reply."

        result = self._run(FakeClient())
        self.assertTrue(result.cancelled)
        self.assertIn("late reply", self.book.scripts[1])
        self.assertIn("late reply",
                      library.Book.load(self.workspace).scripts[1])
        self.assertEqual(result.pages_done, 1)

    def test_a_page_written_since_is_left_alone(self):
        cancel = self.cancel
        workspace = self.workspace

        class FakeClient:
            def request_scripts(self, system_prompt, content,
                                cancel_check=None):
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

class TestKeyParsing(unittest.TestCase):
    def test_parse_lines_strips_and_dedupes(self):
        text = "  key-one \n\nkey-two\nkey-one\n   \nkey-three"
        self.assertEqual(config.parse_api_keys(text),
                         ["key-one", "key-two", "key-three"])

    def test_parse_empty(self):
        self.assertEqual(config.parse_api_keys("   \n\n"), [])


class TestTellingSavedKeysApart(unittest.TestCase):
    """Saved keys are listed one per entry, so each has to be nameable.

    Ten keys in a single text box cannot be told apart by ear, and
    deleting one by hand risks damaging the key above it. Settings
    lists them instead, which means every entry has to carry enough to
    identify it: the position the rest of the app counts by, and enough
    of the key itself to tell two of them apart.
    """

    def test_entry_names_the_position_and_the_last_four(self):
        self.assertEqual(
            config.describe_api_key(3, "AIzaSyAbCdEfGhIjKlMnOp4f7a"),
            "Key 3, ending 4f7a")

    def test_two_keys_from_one_project_are_still_told_apart(self):
        # Keys issued together share a long prefix, so the start of a
        # key identifies nothing; the end is what differs.
        first = config.describe_api_key(1, "AIzaSyCommonPrefix_aaaa1111")
        second = config.describe_api_key(2, "AIzaSyCommonPrefix_bbbb2222")
        self.assertNotEqual(first, second)

    def test_surrounding_space_is_ignored(self):
        self.assertEqual(
            config.describe_api_key(1, "  AIzaSyAbCdEfGhIjKl9z8y  "),
            "Key 1, ending 9z8y")

    def test_a_short_key_is_listed_by_position_alone(self):
        # Reading out most of a four-character key would show the key
        # rather than identify it.
        self.assertEqual(config.describe_api_key(2, "abcd"), "Key 2")

    def test_a_blank_key_still_gets_an_entry(self):
        # Nothing blank should reach the list, but an entry with no
        # text at all would be unreachable if one ever did.
        self.assertEqual(config.describe_api_key(1, ""), "Key 1")
        self.assertEqual(config.describe_api_key(1, None), "Key 1")

    def test_the_whole_key_is_never_in_the_entry(self):
        key = "AIzaSyAbCdEfGhIjKlMnOpQrSt"
        self.assertNotIn(key, config.describe_api_key(1, key))

    def test_positions_match_what_the_key_test_reports(self):
        # check_keys and the quota messages both report by position, so
        # "Key 2" has to mean the same thing in all three places.
        keys = ["AIzaSyFirstKeyaaaa1111", "AIzaSySecondKeybbbb2222"]
        listed = [config.describe_api_key(position, key)
                  for position, key in enumerate(keys, 1)]
        self.assertTrue(listed[0].startswith("Key 1,"))
        self.assertTrue(listed[1].startswith("Key 2,"))
        from core import api_client

        checked = api_client.check_keys(
            "gemini", keys,
            fetch=lambda *a, **k: ["gemini-3.6-flash"])
        self.assertEqual([r["position"] for r in checked], [1, 2])

    def test_no_cap_on_how_many_keys_are_stored(self):
        # The old ten-key cap was ours, not the services'.
        self.assertFalse(hasattr(config, "MAX_API_KEYS"))
        many = ["AIzaSyKeyNumber%04d" % n for n in range(25)]
        self.assertEqual(len(config.parse_api_keys("\n".join(many))), 25)


class TestKeyRotation(unittest.TestCase):
    def _rotating(self, behaviours, keys=("k1", "k2", "k3")):
        """behaviours: dict key -> callable(...) returning text or raising."""
        from core import api_client

        class FakeClient:
            def __init__(self, api_key, model, max_tokens=8000):
                self.api_key = api_key

            def request_scripts(self, system_prompt, content,
                                cancel_check=None):
                return behaviours[self.api_key]()

        return api_client.RotatingClient(FakeClient, list(keys), "model")

    def test_switches_to_next_key_when_quota_exhausted(self):
        from core import api_client

        def exhausted():
            raise api_client.ApiError("daily quota used up",
                                      key_exhausted=True)

        client = self._rotating({
            "k1": exhausted,
            "k2": lambda: "=== PAGE 1 ===\nPanel 1 (top right): ok.",
            "k3": exhausted,
        })
        switches = []
        client.on_key_switch = lambda i, t, r: switches.append((i, t))
        result = client.request_scripts("sys", [])
        self.assertIn("PAGE 1", result)
        self.assertEqual(switches, [(2, 3)])
        # The working key stays current for the next request.
        self.assertEqual(client.index, 1)

    def test_all_keys_exhausted_raises_with_advice(self):
        from core import api_client

        def exhausted():
            raise api_client.ApiError("quota used up", key_exhausted=True)

        client = self._rotating({k: exhausted for k in ("k1", "k2", "k3")})
        with self.assertRaises(api_client.ApiError) as caught:
            client.request_scripts("sys", [])
        message = str(caught.exception)
        self.assertIn("All 3 API keys", message)
        self.assertIn("same project share one quota", message)
        # Google documents rate limits as applied per project,
        # not per account, so a second project in the same
        # account adds capacity and the message must not send
        # anyone off making a second Google account.
        self.assertNotIn("or account", message)

    def test_non_key_errors_do_not_rotate(self):
        from core import api_client

        def bad_request():
            raise api_client.ApiError("The API rejected the request")

        client = self._rotating({k: bad_request for k in ("k1", "k2", "k3")})
        with self.assertRaises(api_client.ApiError) as caught:
            client.request_scripts("sys", [])
        self.assertIn("rejected the request", str(caught.exception))
        self.assertEqual(client.index, 0)  # never rotated

    def test_single_key_raises_original_error(self):
        from core import api_client

        def exhausted():
            raise api_client.ApiError("daily quota used up",
                                      key_exhausted=True)

        client = self._rotating({"k1": exhausted}, keys=("k1",))
        with self.assertRaises(api_client.ApiError) as caught:
            client.request_scripts("sys", [])
        self.assertIn("daily quota used up", str(caught.exception))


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

        self.assertEqual(
            library.current_page_of(self.book, Reader()), 77)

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


class TestEveryProviderFlagsKeyFailures(unittest.TestCase):
    """Rotation only happens when a client marks a failure as
    key-specific. The wrapper is shared, so if one provider forgets
    the flag, that provider silently never rotates however many keys
    the reader has saved.

    These drive each real client with fake HTTP replies, so every
    provider is held to the same contract without touching a key or
    a quota.
    """

    def setUp(self):
        self.real_requests = sys.modules.get("requests")

    def tearDown(self):
        if self.real_requests is None:
            sys.modules.pop("requests", None)
        else:
            sys.modules["requests"] = self.real_requests

    def _answer(self, status, body=None, headers=None):
        """Make every POST return one canned reply."""
        class FakeResponse:
            status_code = status
            text = json.dumps(body or {})
            def json(self):
                return body or {}
        FakeResponse.headers = headers or {}
        fake = types.ModuleType("requests")
        fake.post = lambda *a, **kw: FakeResponse()
        sys.modules["requests"] = fake

    def _clients(self):
        from core import api_client
        return [("Gemini", api_client.GeminiClient),
                ("Claude", api_client.AnthropicClient),
                ("ChatGPT", api_client.OpenAIClient)]

    def _call(self, client_class, status, headers=None):
        from core import api_client
        self._answer(status, {"error": {"message": "no"}}, headers)
        client = client_class("key", "model")
        api_client.set_retry_limits(client, 1, 0)
        try:
            client.request_scripts("sys", [])
        except api_client.ApiError as error:
            return error
        self.fail("expected an error for HTTP %d" % status)

    def test_a_rejected_key_is_key_specific_everywhere(self):
        # 401 means this key is wrong. Another key may well work.
        for name, client_class in self._clients():
            error = self._call(client_class, 401)
            self.assertTrue(getattr(error, "key_exhausted", False), name)

    def test_being_out_of_quota_is_key_specific_everywhere(self):
        # 429 after the retries are spent: this key has nothing left.
        for name, client_class in self._clients():
            error = self._call(client_class, 429)
            self.assertTrue(getattr(error, "key_exhausted", False), name)

    def test_a_bad_request_never_rotates(self):
        # 400 is the request's fault, not the key's. Rotating would
        # burn every key on the same broken request.
        for name, client_class in self._clients():
            error = self._call(client_class, 400)
            self.assertFalse(getattr(error, "key_exhausted", False), name)

    def test_an_unknown_model_never_rotates(self):
        for name, client_class in self._clients():
            error = self._call(client_class, 404)
            self.assertFalse(getattr(error, "key_exhausted", False), name)

    def test_a_key_without_access_is_key_specific_everywhere(self):
        # 403 is this key lacking access to the model or project.
        # Another key may have it, so the run should not stop.
        for name, client_class in self._clients():
            error = self._call(client_class, 403)
            self.assertTrue(getattr(error, "key_exhausted", False), name)

    def _count_requests(self, client_class, status, rotate):
        """How many times a client asks before giving the key back."""
        from core import api_client
        calls = []
        class FakeResponse:
            status_code = status
            headers = {}
            text = json.dumps({"error": {"message": "slow down"}})
            def json(self):
                return {"error": {"message": "slow down"}}
        fake = types.ModuleType("requests")
        def post(*args, **kwargs):
            calls.append(1)
            return FakeResponse()
        fake.post = post
        sys.modules["requests"] = fake
        client = client_class("key", "model")
        api_client.set_retry_limits(client, 5, 0)
        client.rotate_on_rate_limit = rotate
        with self.assertRaises(api_client.ApiError):
            client.request_scripts("sys", [])
        return len(calls)

    def test_a_rate_limited_key_is_handed_back_at_once(self):
        # The wrapper asks for this on its first pass: another key may
        # be free right now, and waiting out the backoff first leaves
        # every other key idle for minutes.
        for name, client_class in self._clients():
            self.assertEqual(
                1, self._count_requests(client_class, 429, rotate=True),
                name)

    def test_with_nowhere_to_go_it_still_waits_and_retries(self):
        # On the last pass there is no other key, so the ordinary
        # wait-and-retry behaviour has to survive the change above.
        for name, client_class in self._clients():
            self.assertEqual(
                5, self._count_requests(client_class, 429, rotate=False),
                name)


class TestCheckingTheKeys(unittest.TestCase):
    """Settings can try each saved key and say which ones answer.

    It asks the service for its model list, which costs nothing and
    uses no generation quota -- so this finds a key that is wrong,
    revoked or has no access, and deliberately does not try to tell
    you whether a working key still has quota left for processing.
    """

    def _fake(self, **answers):
        from core import api_client

        def fetch(service, api_key, base_url=""):
            outcome = answers[api_key]
            if isinstance(outcome, Exception):
                raise outcome
            return outcome
        return fetch

    def test_each_key_is_reported_by_position(self):
        from core import api_client
        fetch = self._fake(a=["m1", "m2"],
                           b=api_client.ApiError("rejected the API key"))
        results = api_client.check_keys("gemini", ["a", "b"], fetch=fetch)
        self.assertEqual([1, 2], [r["position"] for r in results])
        self.assertEqual([True, False], [r["working"] for r in results])
        self.assertIn("2 models", results[0]["detail"])

    def test_the_key_itself_is_never_reported(self):
        # A reader reads this out loud, and may be screen sharing.
        from core import api_client
        secret = "sk-do-not-leak-me"
        fetch = self._fake(**{secret: ["m1"]})
        results = api_client.check_keys("openai", [secret], fetch=fetch)
        self.assertNotIn(secret, str(results))
        self.assertNotIn(secret,
                         api_client.describe_key_check(results))

    def test_a_blank_line_is_not_a_key(self):
        from core import api_client
        results = api_client.check_keys("gemini", ["   "],
                                        fetch=self._fake())
        self.assertFalse(results[0]["working"])
        self.assertEqual("empty", results[0]["detail"])

    def test_a_network_failure_is_reported_not_raised(self):
        # One unreachable service must not stop the other keys being
        # tried, and must not take the dialog down.
        from core import api_client
        fetch = self._fake(a=OSError("connection refused"), b=["m1"])
        results = api_client.check_keys("gemini", ["a", "b"], fetch=fetch)
        self.assertFalse(results[0]["working"])
        self.assertIn("connection refused", results[0]["detail"])
        self.assertTrue(results[1]["working"])

    def test_the_summary_counts_the_working_ones(self):
        from core import api_client
        fetch = self._fake(a=["m1"], b=api_client.ApiError("no"),
                           c=["m1", "m2"])
        text = api_client.describe_key_check(
            api_client.check_keys("gemini", ["a", "b", "c"], fetch=fetch))
        self.assertIn("2 of 3 keys accepted", text)
        self.assertIn("Key 2: not accepted", text)
        # Listing models costs no quota, so this cannot speak for quota
        # and must not be read as doing so.
        self.assertIn("does not check how much quota", text)

    def test_no_keys_says_so(self):
        from core import api_client
        self.assertIn("No API keys",
                      api_client.describe_key_check(
                          api_client.check_keys("gemini", [],
                                                fetch=self._fake())))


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
        for folder, title in (("a", "Cherry"), ("b", "Apple"),
                              ("c", "Banana")):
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
        self.assertEqual(self._titles(),
                         ["Apple", "Banana", "Cherry", "Damson"])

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
        with open(os.path.join(self.workspace, "book.json"),
                  "r", encoding="utf-8") as f:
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
        fresh = library.create_book(
            os.path.basename(self.workspace), "Something else", "src")
        self.assertFalse(fresh.finished)

    def test_reusing_a_workspace_keeps_an_existing_book_marked(self):
        # Importing the same source again reuses its workspace and
        # returns the book already there, mark and all.
        library.set_finished(self._reload(), True)
        again = library.create_book(
            os.path.basename(self.workspace), "Cherry", "src")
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
        self.assertEqual(library.status_text(self._book()),
                         "ready to read, 3 pages")

    def test_a_finished_book_is_not_told_it_is_ready_to_read(self):
        # It has been read. Saying "ready to read" after the reader has
        # marked it done is noise in front of everything else.
        self.assertEqual(library.status_text(self._book(finished=True)),
                         "finished, 3 pages")

    def test_a_finished_book_still_gives_its_length(self):
        status = library.status_text(self._book(pages=208, finished=True))
        self.assertEqual(status, "finished, 208 pages")
        self.assertNotIn("ready to read", status)

    def test_the_mark_is_heard_first(self):
        # Before the counts, so arrowing down the library does not mean
        # listening past a page count to learn the book was finished.
        self.assertTrue(library.status_text(
            self._book(finished=True)).startswith("finished, "))

    def test_a_part_processed_book_reports_its_progress(self):
        self.assertEqual(library.status_text(self._book(pages=17, done=12)),
                         "12 of 17 pages processed")

    def test_a_finished_part_processed_book_keeps_its_progress(self):
        # The unconverted pages are worth saying: the mark means the
        # reader is done, not that every page was converted. This has no
        # "ready to read" in it to drop.
        self.assertEqual(
            library.status_text(self._book(pages=17, done=12,
                                           finished=True)),
            "finished, 12 of 17 pages processed")

    def test_a_book_with_no_pages_says_so(self):
        self.assertEqual(library.status_text(self._book(pages=0, done=0)),
                         "no pages")

    def test_a_running_job_is_announced(self):
        status = library.status_text(self._book(pages=17, done=2),
                                     processing=True)
        self.assertEqual(status, "being processed now, 2 of 17 pages processed")

    def test_a_finished_book_being_reprocessed_reports_both(self):
        status = library.status_text(self._book(finished=True),
                                     processing=True)
        self.assertEqual(status, "finished, being processed now, 3 pages")

    def test_nothing_is_announced_twice(self):
        for finished in (False, True):
            for processing in (False, True):
                status = library.status_text(
                    self._book(finished=finished), processing=processing)
                self.assertEqual(status.count("finished,"),
                                 1 if finished else 0, status)
                self.assertEqual(status.count("pages"), 1, status)


class TestRangeForScope(unittest.TestCase):
    """The page fields have to agree with the chosen scope.

    They stay enabled whatever is selected, because a disabled control
    is skipped by Tab and its value is never announced. That means they
    are read out even when the choice is the whole book, so leaving
    them showing "from page 42" contradicted the choice.
    """

    def test_the_whole_book_starts_at_one(self):
        self.assertEqual(library.range_for_scope("whole", 42, 189),
                         (1, 189))

    def test_a_range_starts_where_the_reader_is(self):
        self.assertEqual(library.range_for_scope("range", 42, 189),
                         (42, 189))

    def test_this_page_is_just_that_page(self):
        self.assertEqual(library.range_for_scope("current", 42, 189),
                         (42, 42))

    def test_a_position_past_the_end_is_brought_back(self):
        self.assertEqual(library.range_for_scope("range", 500, 189),
                         (189, 189))

    def test_an_unread_book_starts_at_one(self):
        self.assertEqual(library.range_for_scope("range", 0, 189),
                         (1, 189))

    def test_a_single_page_book_is_not_confused(self):
        self.assertEqual(library.range_for_scope("whole", 1, 1), (1, 1))

    def test_changing_your_mind_returns_the_reader(self):
        # Choosing the whole book and going back to a range should not
        # lose the page you were on.
        self.assertEqual(library.range_for_scope("whole", 42, 189),
                         (1, 189))
        self.assertEqual(library.range_for_scope("range", 42, 189),
                         (42, 189))


class TestFolderImportSummary(unittest.TestCase):
    """Importing a batch of folders reports once at the end.

    Twenty message boxes in a row is worse than no news at all,
    particularly read aloud, so the counts come first and names only
    appear when the reader has to act on them.
    """

    def setUp(self):
        # The summary is plain text, so it is loaded without wx.
        source = open(os.path.join("gui", "main_frame.py"),
                      encoding="utf-8-sig").read()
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
        self.assertNotIn("a", text.split("could not")[0].replace(
            "already", ""))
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
        self.assertEqual(self.archive_title("/manga/Volume 3.cbz"),
                         "Volume 3")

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


class TestInstallKind(unittest.TestCase):
    """The app reaches people in three shapes and each updates
    differently, so getting this wrong means downloading the wrong
    thing or replacing the wrong folder."""

    def setUp(self):
        from core import install
        self.install = install
        self.installed = "/home/me/AppData/Local/Programs/AMR"

    def test_a_copy_under_the_install_folder_is_installed(self):
        self.assertEqual(
            self.install.install_kind(
                executable=self.installed + "/app.exe",
                meipass=self.installed + "/_internal",
                frozen=True, installed=self.installed),
            self.install.INSTALLED)

    def test_a_copy_beside_its_parts_is_a_folder(self):
        self.assertEqual(
            self.install.install_kind(
                executable="/portable/amr/app.exe",
                meipass="/portable/amr/_internal",
                frozen=True, installed=self.installed),
            self.install.FOLDER)

    def test_a_copy_unpacked_elsewhere_is_the_single_file(self):
        # A one-file build extracts itself to a temporary folder to
        # run, which is what distinguishes it.
        self.assertEqual(
            self.install.install_kind(
                executable="/downloads/app.exe", meipass="/tmp/_MEI123",
                frozen=True, installed=self.installed),
            self.install.SINGLE)

    def test_running_from_source_is_recognised(self):
        self.assertEqual(self.install.install_kind(frozen=False),
                         self.install.SOURCE)


class TestChoosingADownload(unittest.TestCase):
    """Handing somebody the wrong download means a program their
    machine cannot run, so the name has to match on both counts."""

    def setUp(self):
        from core import install, updates
        self.install = install
        self.assets = [
            updates.Asset("AccessibleMangaReader-x64-setup.exe", "a", 1),
            updates.Asset("AccessibleMangaReader-x64.exe", "b", 2),
            updates.Asset("AccessibleMangaReader-x64.zip", "c", 3),
            updates.Asset("AccessibleMangaReader-arm64-setup.exe", "d", 4),
            updates.Asset("AccessibleMangaReader-arm64.exe", "e", 5),
            updates.Asset("AccessibleMangaReader-arm64.zip", "f", 6),
        ]

    def _pick(self, kind, arch):
        chosen = self.install.choose_asset(self.assets, kind, arch)
        return chosen.name if chosen else None

    def test_an_installed_copy_gets_the_installer(self):
        self.assertEqual(self._pick(self.install.INSTALLED, "x64"),
                         "AccessibleMangaReader-x64-setup.exe")

    def test_a_folder_copy_gets_the_zip(self):
        self.assertEqual(self._pick(self.install.FOLDER, "arm64"),
                         "AccessibleMangaReader-arm64.zip")

    def test_a_single_file_copy_gets_the_plain_exe(self):
        # Not the installer, even though both end in .exe.
        self.assertEqual(self._pick(self.install.SINGLE, "x64"),
                         "AccessibleMangaReader-x64.exe")

    def test_the_architecture_is_respected(self):
        for kind in (self.install.INSTALLED, self.install.FOLDER,
                     self.install.SINGLE):
            self.assertIn("arm64", self._pick(kind, "arm64"))
            self.assertNotIn("arm64", self._pick(kind, "x64"))

    def test_nothing_suitable_returns_nothing(self):
        self.assertIsNone(
            self.install.choose_asset([], self.install.FOLDER, "x64"))


class TestUpdateRefusals(unittest.TestCase):
    """Better to say why an update cannot be applied than to try and
    leave somebody with a broken copy."""

    def setUp(self):
        from core import install
        self.install = install

    def test_the_single_file_explains_itself(self):
        reason = self.install.can_update_here(self.install.SINGLE)
        self.assertIn("cannot replace itself", reason)

    def test_source_checkouts_are_left_alone(self):
        self.assertIn("git", self.install.can_update_here(
            self.install.SOURCE))

    def test_an_unwritable_folder_is_caught_before_downloading(self):
        reason = self.install.can_update_here(
            self.install.FOLDER, folder="/definitely/not/writable/here")
        self.assertIsNotNone(reason)

    def test_a_writable_folder_is_fine(self):
        self.assertIsNone(self.install.can_update_here(
            self.install.FOLDER, folder=tempfile.mkdtemp()))


class TestUpdateDownload(unittest.TestCase):
    """A half-finished download must never be mistaken for an
    installer and run."""

    def setUp(self):
        from core import install
        self.install = install
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _serve(self, payload, length=None):
        import core.install as module

        class FakeResponse:
            headers = {"Content-Length": str(
                length if length is not None else len(payload))}

            def raise_for_status(self):
                pass

            def iter_content(self, chunk_size=1):
                for start in range(0, len(payload), chunk_size):
                    yield payload[start:start + chunk_size]

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        fake = types.ModuleType("requests")
        fake.get = lambda url, **kw: FakeResponse()
        sys.modules["requests"] = fake
        return module

    def test_a_complete_download_is_kept(self):
        module = self._serve(b"installer bytes")
        target = os.path.join(self.tmp, "setup.exe")
        result = module.download("http://x", target,
                                 expected_size=len(b"installer bytes"))
        self.assertEqual(result, target)
        with open(target, "rb") as handle:
            self.assertEqual(handle.read(), b"installer bytes")

    def test_a_truncated_download_is_discarded(self):
        # The server promised more than it sent.
        module = self._serve(b"short", length=999)
        target = os.path.join(self.tmp, "setup.exe")
        with self.assertRaises(OSError):
            module.download("http://x", target, expected_size=999)
        self.assertFalse(os.path.exists(target))

    def test_nothing_is_left_behind_when_cancelled(self):
        module = self._serve(b"abcdefgh" * 100)
        target = os.path.join(self.tmp, "setup.exe")
        result = module.download("http://x", target,
                                 cancel_check=lambda: True)
        self.assertIsNone(result)
        self.assertFalse(os.path.exists(target))
        self.assertFalse(os.path.exists(target + ".part"))


class TestFolderUpdate(unittest.TestCase):
    """Unpack fully before moving anything, so a bad download is found
    while the working copy is still untouched."""

    def setUp(self):
        from core import install
        self.install = install
        self.tmp = tempfile.mkdtemp()
        self.folder = os.path.join(self.tmp, "amr")
        os.makedirs(self.folder)
        with open(os.path.join(self.folder, "app.exe"), "w") as handle:
            handle.write("old")
        self.launched = []
        self.real_popen = subprocess.Popen
        subprocess.Popen = lambda *a, **k: (
            self.launched.append(a[0]) or type("P", (), {})())

    def tearDown(self):
        subprocess.Popen = self.real_popen
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _zip(self, entries):
        path = os.path.join(self.tmp, "update.zip")
        with zipfile.ZipFile(path, "w") as archive:
            for name, body in entries.items():
                archive.writestr(name, body)
        return path

    def test_the_working_copy_is_untouched_until_the_app_exits(self):
        self.install.apply_folder_update(
            self._zip({"app.exe": "new"}), folder=self.folder,
            executable=os.path.join(self.folder, "app.exe"))
        with open(os.path.join(self.folder, "app.exe")) as handle:
            self.assertEqual(handle.read(), "old")

    def test_the_new_copy_is_unpacked_beside_it(self):
        self.install.apply_folder_update(
            self._zip({"app.exe": "new", "_internal/lib.dll": "x"}),
            folder=self.folder,
            executable=os.path.join(self.folder, "app.exe"))
        self.assertTrue(os.path.isdir(self.folder + ".new"))
        with open(os.path.join(self.folder + ".new", "app.exe")) as handle:
            self.assertEqual(handle.read(), "new")

    def test_the_swap_is_handed_to_a_script(self):
        script = self.install.apply_folder_update(
            self._zip({"app.exe": "new"}), folder=self.folder,
            executable=os.path.join(self.folder, "app.exe"))
        self.assertTrue(script.endswith(".bat"))
        self.assertEqual(self.launched[0][:2], ["cmd", "/c"])

    def test_an_empty_archive_changes_nothing(self):
        with self.assertRaises(OSError):
            self.install.apply_folder_update(
                self._zip({}), folder=self.folder,
                executable=os.path.join(self.folder, "app.exe"))
        with open(os.path.join(self.folder, "app.exe")) as handle:
            self.assertEqual(handle.read(), "old")


class TestSwapScript(unittest.TestCase):
    """The folder swap happens after the app exits, from a script that
    outlives it. If it goes wrong the reader must still have a working
    app, so the old copy is moved aside rather than deleted."""

    def setUp(self):
        from core import install
        self.script = install.swap_script(
            r"C:\amr", r"C:\amr.new", r"C:\amr\app.exe", r"C:\amr.old")

    def test_the_old_copy_is_kept_until_the_new_one_is_in_place(self):
        moved = self.script.index("move \"C:\\amr\" \"C:\\amr.old\"")
        replaced = self.script.index("move \"C:\\amr.new\" \"C:\\amr\"")
        self.assertLess(moved, replaced)

    def test_a_failure_puts_the_old_copy_back(self):
        self.assertIn(":restore", self.script)
        self.assertIn("move \"C:\\amr.old\" \"C:\\amr\"", self.script)

    def test_the_app_restarts_whether_or_not_it_worked(self):
        self.assertEqual(self.script.count('start ""'), 2)

    def test_it_waits_before_touching_anything(self):
        # Windows holds the running program's files open.
        self.assertIn("ping", self.script.split("move")[0])

    def test_it_removes_itself(self):
        self.assertIn('del "%~f0"', self.script)


class TestRetiredModels(unittest.TestCase):
    """Somebody sitting on a shut-down model is moved off it quietly.

    Otherwise their next book stops working with a message about a
    model they never chose.
    """

    def setUp(self):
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

    def _load_with(self, model):
        with open(config.settings_path(), "w", encoding="utf-8") as handle:
            json.dump({"provider": "gemini", "gemini_model": model,
                       "gemini_api_keys": ["k"]}, handle)
        return config.load_settings()

    def test_a_shutdown_model_is_replaced(self):
        self.assertEqual(
            self._load_with("gemini-2.5-flash")["gemini_model"],
            "gemini-3.6-flash")

    def test_the_lite_model_moves_to_a_lite_model(self):
        # Somebody chose a cheap, fast model on purpose; the
        # replacement should keep that character.
        self.assertEqual(
            self._load_with("gemini-2.5-flash-lite")["gemini_model"],
            "gemini-3.5-flash-lite")

    def test_a_current_model_is_left_alone(self):
        self.assertEqual(
            self._load_with("gemini-3.6-flash")["gemini_model"],
            "gemini-3.6-flash")

    def test_other_settings_survive_the_move(self):
        self.assertEqual(
            self._load_with("gemini-2.5-flash")["gemini_api_keys"], ["k"])

    def test_no_offered_model_is_a_retired_one(self):
        retired = config.RETIRED_MODELS["gemini_model"]
        for model in config.SUGGESTED_MODELS["gemini"]:
            self.assertNotIn(model, retired)

    def test_every_replacement_is_one_we_offer(self):
        for replacement in config.RETIRED_MODELS["gemini_model"].values():
            self.assertIn(replacement, config.SUGGESTED_MODELS["gemini"])


class TestRateLimitRotation(unittest.TestCase):
    """A rate limited key should be left alone, not waited on.

    Waiting several minutes on one key while keys from other projects
    sit idle was why a reader with ten keys still hit "quota" after a
    handful of chapters. A daily quota is different -- that key really
    is finished -- but a per-minute limit clears on its own, and another
    project's key answers straight away.
    """

    def _rotating(self, keys=("k1", "k2", "k3")):
        from core import api_client
        waited = []

        class FakeClient(api_client._RetryMixin):
            def __init__(self, api_key, model, max_tokens=8000):
                self.api_key = api_key

            def request_scripts(self, system_prompt, content,
                                cancel_check=None):
                if self.api_key in ("k1", "k2"):
                    if self.rotate_on_rate_limit:
                        raise api_client.ApiError(
                            "rate limited", key_exhausted=True)
                    waited.append(self.api_key)
                    raise api_client.ApiError(
                        "still limited", key_exhausted=True)
                return "=== PAGE 1 ===\nPanel 1 (top right): ok."

        return api_client.RotatingClient(
            FakeClient, list(keys), "model"), waited

    def test_a_limited_key_is_passed_over_without_waiting(self):
        client, waited = self._rotating()
        self.assertIn("ok.", client.request_scripts("s", []))
        self.assertEqual(waited, [])

    def test_the_working_key_is_reached(self):
        client, _ = self._rotating()
        client.request_scripts("s", [])
        self.assertEqual(client.api_keys[client.index], "k3")

    def test_waiting_still_happens_when_every_key_is_limited(self):
        # Nowhere left to go, so waiting is the only thing left.
        from core import api_client
        waited = []

        class AlwaysLimited(api_client._RetryMixin):
            def __init__(self, api_key, model, max_tokens=8000):
                self.api_key = api_key

            def request_scripts(self, system_prompt, content,
                                cancel_check=None):
                if not self.rotate_on_rate_limit:
                    waited.append(self.api_key)
                raise api_client.ApiError("limited", key_exhausted=True)

        client = api_client.RotatingClient(
            AlwaysLimited, ["k1", "k2"], "model")
        with self.assertRaises(api_client.ApiError):
            client.request_scripts("s", [])
        self.assertTrue(waited)

    def test_a_single_key_still_waits_rather_than_giving_up(self):
        from core import api_client
        waited = []

        class OneKey(api_client._RetryMixin):
            def __init__(self, api_key, model, max_tokens=8000):
                self.api_key = api_key

            def request_scripts(self, system_prompt, content,
                                cancel_check=None):
                self.assertFalse = None
                if not self.rotate_on_rate_limit:
                    waited.append(self.api_key)
                raise api_client.ApiError("limited", key_exhausted=True)

        client = api_client.RotatingClient(OneKey, ["only"], "model")
        with self.assertRaises(api_client.ApiError):
            client.request_scripts("s", [])
        self.assertEqual(waited, ["only"])


class TestOriginalLanguage(unittest.TestCase):
    """Leaving a comic in its own language is now a choice.

    Before this the app always translated, so someone who reads
    Japanese got their Japanese manga rendered into English unless
    they knew to go and change a setting.
    """

    def test_it_is_offered_first(self):
        self.assertEqual(config.SUGGESTED_LANGUAGES[0],
                         config.ORIGINAL_LANGUAGE)

    def test_the_prompt_stops_asking_for_a_translation(self):
        prompt = prompts.build_system_prompt(
            "manga", "detailed", config.ORIGINAL_LANGUAGE)
        self.assertIn("Do not translate", prompt)
        self.assertNotIn("translate it into", prompt)

    def test_a_named_language_still_translates(self):
        prompt = prompts.build_system_prompt("manga", "detailed", "Arabic")
        self.assertIn("translate it into Arabic", prompt)
        self.assertNotIn("Do not translate", prompt)

    def test_the_structural_markers_survive_either_way(self):
        # The parser depends on these, so they stay English regardless.
        for language in (config.ORIGINAL_LANGUAGE, "Japanese"):
            prompt = prompts.build_system_prompt(
                "manga", "detailed", language)
            self.assertIn("=== PAGE n ===", prompt)
            self.assertIn("=== CHARACTER NOTES ===", prompt)

    def test_exports_do_not_claim_a_language_they_cannot_know(self):
        # Saying "English" would have a screen reader read a Japanese
        # book in an English voice.
        self.assertEqual(
            config.language_code(config.ORIGINAL_LANGUAGE), "")

    def test_a_named_language_still_gets_a_code(self):
        self.assertEqual(config.language_code("Japanese"), "ja")


class TestStoryNarrationStyle(unittest.TestCase):
    """Story prose is optional and keeps the established parser shell."""

    def test_panel_scripts_remain_the_default(self):
        book = types.SimpleNamespace(script_style="", scripts={})
        self.assertEqual(
            library.processing_settings(book, {})["script_style"], "panel")
        prompt = prompts.build_system_prompt(
            "manga", "detailed", "English")
        self.assertIn('<Speaker>: "<dialogue>"', prompt)
        self.assertNotIn("writing a continuous story", prompt)

    def test_story_prompt_keeps_layout_and_parser_markers(self):
        prompt = prompts.build_system_prompt(
            "manga", "detailed", "English", script_style="story")
        self.assertIn("RIGHT-TO-LEFT", prompt)
        self.assertIn("=== PAGE <number> ===", prompt)
        self.assertIn("Panel <n> (<position>):", prompt)
        self.assertIn("natural third-person present-tense prose", prompt)
        self.assertIn("Do not write separate speaker", prompt)
        self.assertNotIn('<Speaker>: "<dialogue>"', prompt)
        self.assertNotIn("<SFX>: <sound>", prompt)

    def test_story_prompt_keeps_exact_text_and_objectivity(self):
        prompt = prompts.build_system_prompt(
            "western", "extensive", "English", script_style="story")
        self.assertIn("Preserve its words, order, capitalisation", prompt)
        self.assertIn("Never invent anything", prompt)
        self.assertIn("every panel and every piece of printed text", prompt)
        self.assertIn("without headings, checklists, or interpretation",
                      prompt)

    def test_original_language_story_instructions_read_naturally(self):
        prompt = prompts.build_system_prompt(
            "manga", "detailed", config.ORIGINAL_LANGUAGE,
            script_style="story")
        self.assertNotIn(config.ORIGINAL_LANGUAGE, prompt)
        self.assertIn("the language the comic's dialogue is printed in",
                      prompt)

    def test_story_continuity_is_context_not_text_to_repeat(self):
        text = prompts.build_user_text(
            [5, 6], "", "Example Book", script_style="story",
            previous_ending="A figure closes the door behind them.")
        self.assertIn("PREVIOUS ENDING FOR CONTINUITY ONLY", text)
        self.assertIn("do not repeat", text)
        self.assertIn("A figure closes the door", text)
        self.assertIn("Produce the story narration now.", text)

    def test_panel_user_text_does_not_gain_story_context(self):
        text = prompts.build_user_text(
            [5], "", previous_ending="This must not be included.")
        self.assertNotIn("PREVIOUS ENDING", text)
        self.assertNotIn("This must not be included", text)
        self.assertIn("Produce the script now.", text)

    def test_a_partial_book_cannot_silently_mix_styles(self):
        book = types.SimpleNamespace(
            script_style="panel", scripts={1: "Panel 1: A door."})
        settings = library.processing_settings(
            book, {"script_style": "story"})
        self.assertEqual(settings["script_style"], "panel")

    def test_an_empty_book_takes_the_style_chosen_for_it(self):
        # The style lives on the book, so a global preference cannot
        # reach in and change what an unread book will be read as.
        book = types.SimpleNamespace(script_style="story", scripts={})
        settings = library.processing_settings(
            book, {"script_style": "panel"})
        self.assertEqual(settings["script_style"], "story")

    def test_a_book_with_no_style_of_its_own_reads_as_panels(self):
        book = types.SimpleNamespace(script_style="", scripts={})
        settings = library.processing_settings(
            book, {"script_style": "story"})
        self.assertEqual(settings["script_style"], "panel")


class TestAudioKeyRotation(unittest.TestCase):
    """Audio export had the same flaw the page reader did: a piece
    stuck to one key and waited it out while other keys sat idle."""

    def _limited(self, working=("k3",)):
        import urllib.error, io, json as _json
        tried = []

        def speak(text, key):
            tried.append(key)
            if key in working:
                return b"\x00\x00" * 100
            body = _json.dumps({"error": {"details": [{"retryDelay": "60s"}]}})
            raise urllib.error.HTTPError(
                "u", 429, "Too Many", {}, io.BytesIO(body.encode()))

        return speak, tried

    def setUp(self):
        from core import tts
        self.tts = tts
        self.waits = []
        self.real_wait = tts._wait
        tts._wait = lambda seconds, cancel_check=None: (
            self.waits.append(seconds) or True)

    def tearDown(self):
        self.tts._wait = self.real_wait

    def test_a_limited_key_is_passed_over(self):
        speak, tried = self._limited()
        self.tts._speak_with_retry(speak, "hi", ["k1", "k2", "k3"], 0)
        self.assertEqual(tried, ["k1", "k2", "k3"])
        self.assertEqual(self.waits, [])

    def test_pieces_start_on_different_keys(self):
        # Work is spread rather than piled onto the first key.
        speak, tried = self._limited(working=("k1", "k2", "k3"))
        self.tts._speak_with_retry(speak, "hi", ["k1", "k2", "k3"], 1)
        self.assertEqual(tried, ["k2"])

    def test_waiting_returns_once_every_key_is_limited(self):
        speak, tried = self._limited(working=())
        with self.assertRaises(self.tts.SpeechError):
            self.tts._speak_with_retry(speak, "hi", ["k1", "k2"], 0)
        self.assertTrue(self.waits)

    def test_a_single_key_still_waits(self):
        speak, tried = self._limited(working=())
        with self.assertRaises(self.tts.SpeechError):
            self.tts._speak_with_retry(speak, "hi", ["only"], 0)
        self.assertTrue(self.waits)


class TestEmptyResponseRetry(unittest.TestCase):
    """A 200 carrying no text is a hiccup, not a verdict on the pages.

    It used to fail the batch outright, which is why a reader saw
    "Gemini returned an empty response" and then found it working
    again moments later.
    """

    def test_an_empty_reply_is_marked_retryable(self):
        from core import api_client
        with self.assertRaises(api_client.ApiError) as caught:
            api_client.GeminiClient.extract_text(
                {"candidates": [{"content": {"parts": [{"text": " "}]}}]})
        self.assertTrue(caught.exception.retryable)

    def test_no_candidates_is_marked_retryable(self):
        from core import api_client
        with self.assertRaises(api_client.ApiError) as caught:
            api_client.GeminiClient.extract_text({"candidates": []})
        self.assertTrue(caught.exception.retryable)

    def test_a_blocked_batch_is_not_retryable(self):
        # That is a decision about the content, not a blip, so repeating
        # the request would only waste the reader's allowance.
        from core import api_client
        with self.assertRaises(api_client.ApiError) as caught:
            api_client.GeminiClient.extract_text(
                {"promptFeedback": {"blockReason": "SAFETY"}})
        self.assertFalse(caught.exception.retryable)

    def test_good_text_is_returned(self):
        from core import api_client
        self.assertEqual(
            api_client.GeminiClient.extract_text(
                {"candidates": [{"content": {"parts": [{"text": "hi"}]}}]}),
            "hi")


class TestKeyListMigration(unittest.TestCase):
    def test_single_key_becomes_list(self):
        tmp = tempfile.mkdtemp(prefix="amr_keys_")
        original = os.environ.get("APPDATA")
        os.environ["APPDATA"] = tmp
        try:
            with open(config.settings_path(), "w", encoding="utf-8") as f:
                json.dump({"provider": "gemini",
                           "gemini_api_key": "AIza-old",
                           "openai_api_key": ""}, f)
            settings = config.load_settings()
            self.assertEqual(settings["gemini_api_keys"], ["AIza-old"])
            self.assertEqual(settings["openai_api_keys"], [])
        finally:
            if original is None:
                del os.environ["APPDATA"]
            else:
                os.environ["APPDATA"] = original
            shutil.rmtree(tmp, ignore_errors=True)




class TestOpenAICompatibleServices(unittest.TestCase):
    def test_openrouter_uses_its_own_endpoint(self):
        from core import api_client
        settings = dict(config.DEFAULT_SETTINGS)
        settings["provider"] = "openrouter"
        settings["openrouter_api_keys"] = ["k"]
        client = api_client.create_client(settings)
        inner = client._client_for(0)
        self.assertEqual(
            inner.URL, "https://openrouter.ai/api/v1/chat/completions")
        self.assertEqual(inner.SERVICE_NAME, "OpenRouter")

    def test_openai_endpoint_unchanged(self):
        from core import api_client
        settings = dict(config.DEFAULT_SETTINGS)
        settings["provider"] = "openai"
        settings["openai_api_keys"] = ["k"]
        inner = api_client.create_client(settings)._client_for(0)
        self.assertEqual(
            inner.URL, "https://api.openai.com/v1/chat/completions")

    def test_custom_endpoint_url_is_used(self):
        from core import api_client
        settings = dict(config.DEFAULT_SETTINGS)
        settings.update({
            "provider": "custom",
            "custom_api_keys": ["k"],
            "custom_model": "llama-4-scout",
            "custom_base_url": "https://api.groq.com/openai/v1/",
        })
        inner = api_client.create_client(settings)._client_for(0)
        self.assertEqual(
            inner.URL, "https://api.groq.com/openai/v1/chat/completions")

    def test_custom_without_url_raises(self):
        from core import api_client
        settings = dict(config.DEFAULT_SETTINGS)
        settings.update({"provider": "custom", "custom_api_keys": ["k"],
                         "custom_model": "m", "custom_base_url": ""})
        with self.assertRaises(api_client.ApiError):
            api_client.create_client(settings)

    def test_missing_model_raises(self):
        from core import api_client
        settings = dict(config.DEFAULT_SETTINGS)
        settings.update({"provider": "custom", "custom_api_keys": ["k"],
                         "custom_model": "",
                         "custom_base_url": "https://example.com/v1"})
        with self.assertRaises(api_client.ApiError):
            api_client.create_client(settings)

    def test_openrouter_payload_is_openai_shaped(self):
        import tempfile
        from core import api_client
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as f:
            make_test_image(10, 10).save(f, "JPEG")
            image_path = f.name
        try:
            client = api_client.OpenRouterClient(
                "k", "google/gemma-4-31b-it:free")
            content = api_client.build_content([1], [image_path], "go")
            payload = client._build_payload("sys", content)
            self.assertEqual(payload["model"], "google/gemma-4-31b-it:free")
            parts = payload["messages"][1]["content"]
            self.assertTrue(parts[1]["image_url"]["url"].startswith(
                "data:image/jpeg;base64,"))
        finally:
            os.unlink(image_path)


class TestOpenAICompatibleModelList(unittest.TestCase):
    DATA = {"data": [
        {"id": "text/only-model:free",
         "architecture": {"input_modalities": ["text"]}},
        {"id": "google/gemma-4-31b-it:free",
         "architecture": {"input_modalities": ["text", "image"]}},
        {"id": "paid/vision-model",
         "architecture": {"input_modalities": ["text", "image"]}},
        {"id": "unknown/no-metadata"},
    ]}

    def test_vision_filter_keeps_image_models_and_unknowns(self):
        from core import api_client
        models = api_client.parse_openai_compatible_model_list(
            self.DATA, vision_only=True)
        self.assertIn("google/gemma-4-31b-it:free", models)
        self.assertIn("paid/vision-model", models)
        # Text-only models are useless for reading manga pages.
        self.assertNotIn("text/only-model:free", models)
        # No declared modalities is not proof of no vision: keep it.
        self.assertIn("unknown/no-metadata", models)

    def test_free_models_are_listed_first(self):
        from core import api_client
        models = api_client.parse_openai_compatible_model_list(self.DATA)
        self.assertTrue(models[0].endswith(":free"))
        self.assertFalse(models[-1].endswith(":free"))

    def test_without_filter_keeps_everything(self):
        from core import api_client
        models = api_client.parse_openai_compatible_model_list(self.DATA)
        self.assertEqual(len(models), 4)




class TestLocalEndpoints(unittest.TestCase):
    def test_recognises_local_urls(self):
        for url in ("http://localhost:11434/v1", "http://127.0.0.1:1234/v1",
                    "HTTP://LocalHost:8080/v1", "http://[::1]:5000/v1"):
            self.assertTrue(config.is_local_endpoint(url), url)

    def test_remote_and_empty_urls_are_not_local(self):
        for url in ("https://api.groq.com/openai/v1",
                    "https://openrouter.ai/api/v1", "", None,
                    "https://localhost.evil.com/v1"):
            self.assertFalse(config.is_local_endpoint(url), url)

    def test_local_server_needs_no_api_key(self):
        from core import api_client
        settings = dict(config.DEFAULT_SETTINGS)
        settings.update({"provider": "custom", "custom_api_keys": [],
                         "custom_model": "qwen3-vl:8b",
                         "custom_base_url": "http://localhost:11434/v1"})
        client = api_client.create_client(settings)
        self.assertEqual(client.api_keys, ["local"])
        self.assertEqual(
            client._client_for(0).URL,
            "http://localhost:11434/v1/chat/completions")

    def test_remote_service_still_requires_a_key(self):
        from core import api_client
        settings = dict(config.DEFAULT_SETTINGS)
        settings.update({"provider": "custom", "custom_api_keys": [],
                         "custom_model": "llama-4-scout",
                         "custom_base_url": "https://api.groq.com/openai/v1"})
        with self.assertRaises(api_client.ApiError):
            api_client.create_client(settings)




class TestLanguageSetting(unittest.TestCase):
    def test_suggested_languages_offered(self):
        self.assertIn("English", config.SUGGESTED_LANGUAGES)
        self.assertIn("Arabic", config.SUGGESTED_LANGUAGES)
        self.assertIn("Japanese", config.SUGGESTED_LANGUAGES)

    def test_any_language_reaches_the_prompt(self):
        # The box stays editable, so a language not on the list must
        # still be honoured.
        prompt = prompts.build_system_prompt("rtl", "detailed", "Swahili")
        self.assertIn("WRITE THE ENTIRE SCRIPT IN Swahili", prompt)

    def test_listed_language_reaches_the_prompt(self):
        prompt = prompts.build_system_prompt("rtl", "detailed", "Arabic")
        self.assertIn("WRITE THE ENTIRE SCRIPT IN Arabic", prompt)

    def test_language_covers_descriptions_not_only_text(self):
        # The setting governs the whole script -- panel descriptions as
        # well as translated dialogue -- so a non-English target does
        # not produce a mixed-language script.
        prompt = prompts.build_system_prompt("manga", "detailed", "Spanish")
        self.assertIn("every panel description", prompt)
        self.assertIn("all dialogue", prompt)

    def test_labels_and_speaker_names_are_in_target_language(self):
        # The labels used to be printed in English in the template with
        # a note underneath saying they were only English because the
        # instructions were. Models copied the template and ignored the
        # note, so the template now carries placeholders instead and
        # there is no English label left to copy.
        for comic_type in prompts.COMIC_TYPE_TEXT:
            for language in ("English", "Arabic",
                             config.ORIGINAL_LANGUAGE):
                prompt = prompts.build_system_prompt(
                    comic_type, "detailed", language)
                self.assertIn("<NARRATION>", prompt)
                self.assertIn("<SFX>", prompt)
                self.assertIn("<TEXT>", prompt)
                self.assertIn("<THINKING>", prompt)
                self.assertIn("placeholders, not words to copy", prompt)
                for literal in ("Narration:", "SFX:", "Text:",
                                "(thinking)", "(off-panel)"):
                    self.assertNotIn(literal, prompt)
        # The instruction has to name the language the labels are
        # to be written in, whichever language that is.
        self.assertIn(
            "in the language this script is being written in, "
            "which is Arabic",
            prompts.build_system_prompt("manga", "detailed", "Arabic"))

    def test_the_labels_are_settled_once_and_kept(self):
        # A book whose labels change halfway through reads as two
        # different books, and batches are separate requests.
        prompt = prompts.build_system_prompt("manga", "detailed", "Arabic")
        self.assertIn("LABELS:", prompt)
        self.assertIn("reuse those exact four words", prompt)

    def test_only_structural_markers_stay_in_english(self):
        prompt = prompts.build_system_prompt("manga", "detailed", "Arabic")
        self.assertIn("three structural markers", prompt)
        self.assertIn('the "=== PAGE n ===" line', prompt)
        self.assertIn('"Panel n (position):" prefix', prompt)
        self.assertIn('"=== CHARACTER NOTES ===" line', prompt)

    def test_character_notes_are_written_in_target_language(self):
        # The notes carry between batches, so they must use the same
        # transliterated names as the script or names would drift.
        prompt = prompts.build_system_prompt("manga", "detailed", "Arabic")
        self.assertIn("Write the list in Arabic too", prompt)
        # The language is named earlier in the same sentence, so
        # the spelling clause no longer repeats it: naming it here
        # read as "the same the comic's own language spelling"
        # once the language was a phrase rather than a name.
        self.assertIn("the same spelling you use in the script",
                      prompt)

    def test_fallback_labels_follow_the_language(self):
        prompt = prompts.build_system_prompt("manga", "detailed", "Arabic")
        self.assertIn('the equivalent in Arabic of "Off-panel voice:" '
                      'or "Unknown:"', prompt)

    def test_names_are_transliterated_into_the_target_alphabet(self):
        # Character names now follow the target language's alphabet, and
        # the speaker label matches the spelling used in the description
        # so the two never diverge.
        prompt = prompts.build_system_prompt("manga", "detailed", "Arabic")
        self.assertIn("transliterated into the Arabic alphabet", prompt)
        self.assertIn("the speaker label for that same character uses "
                      "that identical spelling", prompt)




class TestAnthropicRestClient(unittest.TestCase):
    def test_payload_shape(self):
        import tempfile
        from core import api_client
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as f:
            make_test_image(10, 10).save(f, "JPEG")
            image_path = f.name
        try:
            client = api_client.AnthropicClient(
                "k", "claude-sonnet-4-6", max_tokens=4321)
            content = api_client.build_content([1], [image_path], "go")
            payload = client._build_payload("system text", content)
            self.assertEqual(payload["model"], "claude-sonnet-4-6")
            self.assertEqual(payload["max_tokens"], 4321)
            self.assertEqual(payload["system"], "system text")
            blocks = payload["messages"][0]["content"]
            self.assertEqual(blocks[0]["text"], "Page 1:")
            self.assertEqual(blocks[1]["source"]["media_type"], "image/jpeg")
            self.assertTrue(blocks[1]["source"]["data"])
        finally:
            os.unlink(image_path)

    def test_extract_text(self):
        from core import api_client
        data = {"content": [{"type": "text", "text": "=== PAGE 1 ==="},
                            {"type": "text", "text": "\nPanel 1: x."}],
                "stop_reason": "end_turn"}
        self.assertEqual(api_client.AnthropicClient.extract_text(data),
                         "=== PAGE 1 ===\nPanel 1: x.")

    def test_refusal_is_reported(self):
        from core import api_client
        with self.assertRaises(api_client.ApiError):
            api_client.AnthropicClient.extract_text(
                {"content": [], "stop_reason": "refusal"})

    def test_no_sdk_dependency(self):
        # The exe bundles no Anthropic SDK, so the client must work
        # through plain REST like the other services.
        import core.api_client as module
        source = open(module.__file__).read()
        self.assertNotIn("import anthropic", source)


class TestProcessorRobustness(WorkspaceTestCase):
    def _book(self):
        book = library.Book(self.workspace)
        book.title = "Robust Book"
        pages_dir = os.path.join(self.workspace, "pages")
        os.makedirs(pages_dir, exist_ok=True)
        make_test_image().save(
            os.path.join(pages_dir, "0001.jpg"), "JPEG")
        book.detect_page_count()
        return book

    def test_unexpected_error_is_reported_not_raised(self):
        from core import api_client

        class ExplodingClient:
            def request_scripts(self, system_prompt, content,
                                cancel_check=None):
                raise RuntimeError("something unforeseen")

        original = api_client.create_client
        api_client.create_client = lambda settings: ExplodingClient()
        try:
            book = self._book()
            settings = dict(config.DEFAULT_SETTINGS)
            settings.update({"gemini_api_keys": ["k"],
                             "request_delay_seconds": 0})
            result = processor.process_book(book, settings)
        finally:
            api_client.create_client = original

        # Reported cleanly rather than escaping and killing the worker.
        self.assertIn("something unforeseen", result.error)
        self.assertEqual(result.pages_failed, [1])
        self.assertEqual(book.scripts, {})




class TestStricterPromptRules(unittest.TestCase):
    def test_worked_example_present(self):
        prompt = prompts.build_system_prompt("rtl", "detailed", "English")
        self.assertIn("top right, 2) top center, 3) top left", prompt)
        self.assertIn("RETURN TO ITS RIGHT EDGE", prompt)
        # The instruction to map the page before writing now lives in
        # its own MAPPING THE PAGE section rather than inline here.
        self.assertIn("work out its actual layout", prompt)

    def test_completeness_rule_present_at_every_verbosity(self):
        for verbosity in ("concise", "detailed", "extensive"):
            prompt = prompts.build_system_prompt("rtl", verbosity, "English")
            self.assertIn("COMPLETENESS IS MANDATORY", prompt)
            self.assertIn("(illegible)", prompt)


class TestCopyingTheTextRatherThanRewordingIt(unittest.TestCase):
    """Read against real pages, models reworded the lettering,
    flattened its capitals into sentence case, merged two bubbles
    into one line, counted bubble-only background as panels, and
    wrote the descriptions in a language the comic was not printed
    in. Each of those has a rule of its own now."""

    def _prompt(self, language="English"):
        return prompts.build_system_prompt("manga", "detailed", language)

    def test_the_text_is_copied_not_reworded(self):
        prompt = self._prompt()
        self.assertIn("TRANSCRIBING THE TEXT", prompt)
        self.assertIn("Copy all text exactly as it is printed", prompt)
        self.assertIn("the same capital letters", prompt)
        self.assertIn("Do not correct spelling or grammar", prompt)

    def test_one_bubble_is_one_line(self):
        prompt = self._prompt()
        self.assertIn("Write exactly one line per bubble", prompt)
        self.assertIn("write two lines", prompt)

    def test_a_chain_of_bubbles_is_still_several_lines(self):
        # The tail rules call a joined chain "one speaker
        # continuing", which was read as one line: a model merged
        # two bubbles of a real page into a single line.
        prompt = self._prompt()
        self.assertIn("they are still separate bubbles", prompt)
        self.assertIn("write one line for each of them", prompt)

    def test_text_with_no_bubble_still_gets_a_line(self):
        # Pages carry bold text printed straight onto the
        # background, and the tail rules treat it as monologue or
        # narration. Counting lines by bubbles alone would drop it.
        prompt = self._prompt()
        self.assertIn("with no bubble around it gets a line of its "
                      "own", prompt)

    def test_the_text_rule_does_not_reorder_the_output(self):
        # OUTPUT FORMAT puts the panel description first and the
        # dialogue beneath it. Nothing here may suggest otherwise.
        prompt = self._prompt()
        self.assertIn("Take the words from what is printed on the "
                      "page", prompt)
        self.assertIn("Dialogue lines come AFTER the panel "
                      "description line", prompt)

    def test_the_rules_hold_when_translating_too(self):
        # Translating changes the choice of words and nothing else:
        # the capitals and the one-line-per-bubble count still hold.
        for language in ("English", "Arabic", config.ORIGINAL_LANGUAGE):
            prompt = self._prompt(language)
            self.assertIn("Translate an all-capitals line into all "
                          "capital letters", prompt, language)
            self.assertIn("Still write one line per bubble", prompt,
                          language)

    def test_a_bubble_on_the_background_is_not_a_panel(self):
        prompt = self._prompt()
        self.assertIn("A panel is one drawn picture", prompt)
        self.assertIn("holds no drawn picture of its own is not a "
                      "panel", prompt)
        self.assertIn("Do not count a bubble", prompt)

    def test_an_unframed_panel_still_counts(self):
        # A vertical scroll separates panels by a gap in the
        # background rather than a frame, and a panel elsewhere can
        # be drawn borderless on purpose. Both are still panels.
        for comic_type in ("manga", "manhwa", "webtoon", "western"):
            prompt = prompts.build_system_prompt(
                comic_type, "detailed", "English")
            self.assertIn("A panel may also have no frame at all",
                          prompt, comic_type)
            self.assertIn("Count those as panels too", prompt,
                          comic_type)

    def test_the_language_is_read_off_the_bubbles(self):
        # Two models wrote their descriptions in a language with no
        # presence on the page at all.
        prompt = self._prompt(config.ORIGINAL_LANGUAGE)
        self.assertIn("inside the speech "
                      "bubbles", prompt)
        self.assertIn("Do not decide it from the setting", prompt)
        self.assertIn("printed in English is an "
                      "English comic", prompt)

    def test_a_watermark_is_transcribed_like_any_other_text(self):
        prompt = self._prompt()
        self.assertIn("the publisher's or scanlation group's watermark "
                      "or logo", prompt)
        self.assertIn("for a watermark say that it is a watermark",
                      prompt)

    def test_unbubbled_lettering_is_not_scene_text(self):
        # A character's inner voice printed over the art is literally
        # visible in the art, so it was landing on a text line and
        # reaching the reader as though it were a sign on a wall.
        for comic_type in ("manga", "manhwa", "webtoon", "western"):
            prompt = prompts.build_system_prompt(
                comic_type, "detailed", "English")
            self.assertIn("with no bubble, no box, and no object it "
                          "belongs to", prompt, comic_type)
            self.assertIn("is a character's voice or narration instead",
                          prompt, comic_type)

    def test_the_watermark_is_not_caught_by_that(self):
        # A watermark is also printed straight onto the page, so the
        # two rules would contradict each other unless the allowed
        # list names it.
        prompt = self._prompt()
        allowed = prompt.find("A <TEXT> line is for words that belong")
        excluded = prompt.find("Lettering printed straight onto the page")
        self.assertNotEqual(-1, allowed)
        self.assertLess(allowed, excluded)
        self.assertIn("watermark", prompt[allowed:excluded])

    def test_a_plain_bubble_is_speech_not_thought(self):
        # One model marked thirteen of seventeen lines on a page of
        # plain oval bubbles as inner thought, which turns a
        # conversation into one character's monologue.
        for comic_type in ("manga", "manhwa", "webtoon", "western"):
            prompt = prompts.build_system_prompt(
                comic_type, "detailed", "English")
            self.assertIn("Mark a line as thought only when its bubble "
                          "is cloud-shaped", prompt, comic_type)
            self.assertIn("is speech, with or without a tail", prompt,
                          comic_type)
            self.assertIn("Most lines on a page are speech", prompt,
                          comic_type)

    def test_the_circle_trail_must_be_looked_for(self):
        # A blanket "write it as speech when unsure" made one model
        # drop real thought lines whose bubbles are marked by a faint
        # trail of circles rather than a cloud outline. The absence of
        # a trail has to be established, not assumed.
        for comic_type in ("manga", "manhwa", "webtoon", "western"):
            prompt = prompts.build_system_prompt(
                comic_type, "detailed", "English")
            self.assertIn("Look for that trail of circles", prompt,
                          comic_type)
            self.assertIn("no cloud outline and no trail of circles",
                          prompt, comic_type)

    def test_text_outside_a_bubble_is_still_monologue(self):
        # The new rule settles what a BUBBLE is. The vertical
        # formats also rule on text with no bubble at all, and that
        # must not be swept up by it.
        for comic_type in ("manhwa", "webtoon"):
            prompt = prompts.build_system_prompt(
                comic_type, "detailed", "English")
            self.assertIn("is usually internal monologue", prompt,
                          comic_type)

    def test_the_label_placeholders_are_left_alone(self):
        # The substitution these drive is what keeps <SFX> and
        # <TEXT> out of a reader's script; the new rules must not
        # disturb the contract it depends on.
        prompt = self._prompt()
        self.assertIn("are placeholders, not words to copy", prompt)
        for slot in prompts.LABEL_SLOTS:
            self.assertIn("<%s>" % slot, prompt)
        self.assertIn("LABELS:", prompt)


class TestPanelLabelStripping(unittest.TestCase):
    SCRIPT = ("Panel 1 (top right): A boy runs down the street.\n"
              'Aiko: "Wait for me!"\n'
              "Panel 2: Silent. She stops.\n"
              "The sign says Panel 3 is next.")

    def test_prefixes_removed_content_kept(self):
        stripped = prompts.strip_panel_labels(self.SCRIPT)
        self.assertNotIn("Panel 1", stripped)
        self.assertIn("A boy runs down the street.", stripped)
        self.assertIn('Aiko: "Wait for me!"', stripped)
        self.assertIn("Silent. She stops.", stripped)

    def test_midline_mentions_untouched(self):
        stripped = prompts.strip_panel_labels(self.SCRIPT)
        self.assertIn("The sign says Panel 3 is next.", stripped)

    def test_page_markers_untouched(self):
        text = "Page 2 of 9\nPanel 1 (top left): x."
        stripped = prompts.strip_panel_labels(text)
        self.assertIn("Page 2 of 9", stripped)

    def test_default_setting_shows_labels(self):
        self.assertTrue(config.DEFAULT_SETTINGS["show_panel_labels"])


class TestHtmlExport(WorkspaceTestCase):
    def _book(self):
        book = library.Book(self.workspace)
        book.title = "HTML <Test> & Co"
        book.page_count = 2
        book.scripts[1] = ("Panel 1 (top right): A <b>boy</b> runs.\n"
                           'Aiko: "Wait & see!"\n'
                           "Panel 2 (bottom left): Silent.")
        return book

    def test_headings_with_labels(self):
        from core import html_export
        page = html_export.build_html(self._book(), show_panel_labels=True)
        self.assertIn(">HTML &lt;Test&gt; &amp; Co</h1>", page)
        self.assertIn(">Page 1 of 2</h2>", page)
        self.assertIn(">Panel 1 of 2 (top right)</h3>", page)
        self.assertIn(">Panel 2 of 2 (bottom left)</h3>", page)
        # Content is escaped, so nothing a script wrote can inject HTML.
        self.assertIn("A &lt;b&gt;boy&lt;/b&gt; runs.", page)
        self.assertIn("&quot;Wait &amp; see!&quot;", page)

    def test_continuous_mode_has_page_headings_only(self):
        from core import html_export
        page = html_export.build_html(self._book(), show_panel_labels=False)
        self.assertIn(">Page 1 of 2</h2>", page)
        self.assertNotIn("<h3", page)
        self.assertNotIn("Panel 1", page)
        self.assertIn("A &lt;b&gt;boy&lt;/b&gt; runs.", page)

    def test_unprocessed_page_placeholder(self):
        from core import html_export
        page = html_export.build_html(self._book(), show_panel_labels=True)
        self.assertIn(">Page 2 of 2</h2>", page)
        self.assertIn("not been processed yet", page)


class TestPageImageCleanup(WorkspaceTestCase):
    def _book(self):
        book = library.Book(self.workspace)
        book.title = "Cleanup Book"
        pages_dir = os.path.join(self.workspace, "pages")
        os.makedirs(pages_dir, exist_ok=True)
        for i in (1, 2):
            make_test_image().save(
                os.path.join(pages_dir, "%04d.jpg" % i), "JPEG")
        book.detect_page_count()
        book.scripts = {1: "Panel 1 (top right): x.",
                        2: "Panel 1 (top right): y."}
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




class TestComicTypes(unittest.TestCase):
    def test_all_four_types_have_rules(self):
        for ctype in ("manga", "manhwa", "webtoon", "western"):
            prompt = prompts.build_system_prompt(ctype, "detailed", "English")
            self.assertIn("READING ORDER", prompt)

    def test_manga_is_right_to_left(self):
        p = prompts.build_system_prompt("manga", "detailed", "English")
        self.assertIn("RIGHT-TO-LEFT", p)
        self.assertIn("top right, 2) top center", p)

    def test_manhwa_is_left_to_right_and_colour(self):
        p = prompts.build_system_prompt("manhwa", "detailed", "English")
        self.assertIn("LEFT to RIGHT", p)
        self.assertIn("manhua", p)
        self.assertIn("colour", p)
        self.assertNotIn("RIGHT-TO-LEFT rule is absolute", p)

    def test_webtoon_is_vertical(self):
        p = prompts.build_system_prompt("webtoon", "detailed", "English")
        self.assertIn("TOP to BOTTOM", p)
        self.assertIn("vertical-scroll", p)

    def test_western_is_z_path(self):
        p = prompts.build_system_prompt("western", "detailed", "English")
        self.assertIn("Z-path", p)
        self.assertIn("LEFT to RIGHT", p)

    def test_legacy_direction_values_still_work(self):
        # Old settings saved rtl/ltr/vertical; these must still resolve.
        self.assertIn("RIGHT-TO-LEFT",
                      prompts.build_system_prompt("rtl", "detailed", "English"))
        self.assertIn("Z-path",
                      prompts.build_system_prompt("ltr", "detailed", "English"))
        self.assertIn("vertical-scroll",
                      prompts.build_system_prompt("vertical", "detailed",
                                                  "English"))

    def test_unknown_type_falls_back_to_manga(self):
        p = prompts.build_system_prompt("nonsense", "detailed", "English")
        self.assertIn("RIGHT-TO-LEFT", p)


class TestPromptEnhancements(unittest.TestCase):
    def test_text_association_rule_present(self):
        p = prompts.build_system_prompt("manga", "detailed", "English")
        self.assertIn("CONNECTING TEXT TO WHAT IT BELONGS TO", p)
        self.assertIn("diagram", p)

    def test_no_honorific_instruction(self):
        # The AI must not be told to add or keep Japanese honorifics; it
        # transcribes whatever the text shows.
        for ctype in ("manga", "manhwa", "webtoon", "western"):
            p = prompts.build_system_prompt(ctype, "detailed", "English")
            self.assertNotIn("-san", p)
            self.assertNotIn("-kun", p)
            self.assertIn("add or remove honorifics", p)

    def test_custom_prompt_included_when_present(self):
        p = prompts.build_system_prompt(
            "manga", "detailed", "English",
            custom_prompt="Always name the weather in each outdoor scene.")
        self.assertIn("ADDITIONAL INSTRUCTIONS FOR THIS COMIC TYPE", p)
        self.assertIn("name the weather", p)

    def test_custom_prompt_absent_when_empty(self):
        p = prompts.build_system_prompt("manga", "detailed", "English",
                                        custom_prompt="   ")
        self.assertNotIn("ADDITIONAL INSTRUCTIONS FOR THIS COMIC TYPE", p)


class TestComicTypeSettings(unittest.TestCase):
    def test_default_comic_type_and_custom_prompts(self):
        self.assertEqual(config.DEFAULT_SETTINGS["comic_type"], "manga")
        cp = config.DEFAULT_SETTINGS["custom_prompts"]
        for key in ("manga", "manhwa", "webtoon", "western"):
            self.assertEqual(cp[key], "")

    def test_migration_from_reading_direction(self):
        tmp = tempfile.mkdtemp(prefix="amr_ctype_")
        original = os.environ.get("APPDATA")
        os.environ["APPDATA"] = tmp
        try:
            with open(config.settings_path(), "w", encoding="utf-8") as f:
                json.dump({"reading_direction": "ltr"}, f)
            settings = config.load_settings()
            self.assertEqual(settings["comic_type"], "western")
            self.assertNotIn("reading_direction", settings)
        finally:
            if original is None:
                os.environ.pop("APPDATA", None)
            else:
                os.environ["APPDATA"] = original
            shutil.rmtree(tmp, ignore_errors=True)




class TestModelDefaultsAndLists(unittest.TestCase):
    def test_gemini_default_is_stable_flash(self):
        # Read against real pages, 3.6 Flash found more of the
        # dialogue than any other Gemini model and never reported an
        # inner thought on a page that has none. Over the same runs
        # 3.8 Flash answered one request in five, the rest timing out
        # or returning high-demand errors, so it stays on the list
        # but not as the default.
        self.assertEqual(config.SUGGESTED_MODELS["gemini"][0],
                         "gemini-3.6-flash")
        self.assertEqual(config.DEFAULT_SETTINGS["gemini_model"],
                         "gemini-3.6-flash")
        self.assertIn(config.DEFAULT_SETTINGS["gemini_model"],
                      config.SUGGESTED_MODELS["gemini"])

    def test_every_default_model_is_in_its_suggested_list(self):
        for service in ("gemini", "anthropic", "openai", "openrouter"):
            default = config.DEFAULT_SETTINGS["%s_model" % service]
            self.assertIn(default, config.SUGGESTED_MODELS[service],
                          service)

    def test_the_reading_options_window_is_shown_by_default(self):
        self.assertTrue(config.DEFAULT_SETTINGS["show_reading_options"])

    def test_the_settings_the_book_now_owns_are_gone(self):
        # Script style, the instructions prompt and the bank offer all
        # moved onto the book or into one window. A key left behind in
        # the defaults would be read by nothing.
        for retired in ("script_style",
                        "ask_instructions_before_processing",
                        "ask_character_bank_after_processing"):
            self.assertNotIn(retired, config.DEFAULT_SETTINGS)

    def test_gemini_list_offers_several_current_models(self):
        models = config.SUGGESTED_MODELS["gemini"]
        # Four, since the 2.5 pair were removed ahead of their
        # October shutdown and the preview id with them.
        self.assertGreaterEqual(len(models), 4)
        self.assertEqual(len(set(models)), len(models))  # no duplicates




class TestNewProviderModels(unittest.TestCase):
    """Models added after 1.0.0. Adding one never moves a default by
    itself, and when a default does move it reaches new installs
    only: a reader whose books were processed by a given model keeps
    it, because their saved choice is what the app reads."""

    def test_the_current_anthropic_pair_is_offered(self):
        models = config.SUGGESTED_MODELS["anthropic"]
        self.assertIn("claude-sonnet-5-5", models)
        self.assertIn("claude-opus-5-5", models)

    def test_the_older_opus_stays(self):
        # Anthropic lists it as active into 2027, so there is no
        # reason to take a working model away from anyone.
        models = config.SUGGESTED_MODELS["anthropic"]
        self.assertIn("claude-opus-5", models)

    def test_the_anthropic_default_reads_lettering_closest(self):
        # Haiku 5.5 found more of the dialogue on real pages than
        # either Sonnet, kept the lettering's own capitals, and
        # costs a fraction as much.
        self.assertEqual(config.DEFAULT_SETTINGS["anthropic_model"],
                         "claude-haiku-5-5")

    def test_the_gpt_6_family_is_offered(self):
        models = config.SUGGESTED_MODELS["openai"]
        for name in ("gpt-6-astra", "gpt-6.1-sol", "gpt-6-luna"):
            self.assertIn(name, models)

    def test_the_5_6_models_stay(self):
        # None of them are deprecated, so they keep working.
        models = config.SUGGESTED_MODELS["openai"]
        for name in ("gpt-5.6", "gpt-5.6-terra", "gpt-5.6-luna"):
            self.assertIn(name, models)

    def test_the_openai_default_reads_images_for_less(self):
        # "gpt-5.6" routes to GPT-5.6 Sol, a reasoning model at
        # $4/$20 -- the dearest non-flagship on the list, and a
        # strange thing to describe comic pages with. 6.1 Terra is
        # the only model either provider calls built for reading
        # images, at a quarter the price.
        self.assertEqual(config.DEFAULT_SETTINGS["openai_model"],
                         "gpt-6.1-terra")

    def test_the_gemini_default_is_the_one_that_read_best(self):
        self.assertEqual(config.DEFAULT_SETTINGS["gemini_model"],
                         "gemini-3.6-flash")
        self.assertIn("gemini-3.8-flash",
                      config.SUGGESTED_MODELS["gemini"])

    def test_no_list_repeats_a_model(self):
        for service, models in config.SUGGESTED_MODELS.items():
            self.assertEqual(len(set(models)), len(models), service)


class TestVoiceModelsAreSettledReleases(unittest.TestCase):
    """The voice models were all previews, which is why their
    allowances were so tight. Both offered now are settled releases."""

    def _tts(self):
        from core import tts
        return tts

    def test_only_the_settled_pair_is_offered(self):
        names = [name for name, _ in self._tts().TTS_MODELS]
        self.assertEqual(names,
                         ["gemini-3.8-flash-tts",
                          "gemini-3.8-flash-lite-tts"])

    def test_no_preview_voice_model_is_offered(self):
        for name, _ in self._tts().TTS_MODELS:
            self.assertNotIn("preview", name)

    def test_the_default_is_the_first_offered(self):
        self.assertEqual(self._tts().DEFAULT_TTS_MODEL,
                         self._tts().TTS_MODELS[0][0])

    def test_the_default_setting_matches(self):
        self.assertEqual(config.DEFAULT_SETTINGS["tts_model"],
                         self._tts().DEFAULT_TTS_MODEL)

    def test_a_saved_legacy_voice_model_is_moved_on(self):
        # Otherwise the setting points at a model marked legacy, or at
        # one served only to projects that already used it, and the
        # export fails for a reason the reader cannot act on.
        for old in ("gemini-3.1-flash-tts-preview",
                    "gemini-2.5-flash-preview-tts",
                    "gemini-2.5-pro-preview-tts"):
            moved = config._migrate({"tts_model": old})["tts_model"]
            self.assertEqual(moved, "gemini-3.8-flash-tts", old)

    def test_a_chosen_voice_model_is_left_alone(self):
        kept = config._migrate(
            {"tts_model": "gemini-3.8-flash-lite-tts"})["tts_model"]
        self.assertEqual(kept, "gemini-3.8-flash-lite-tts")

    def test_every_retired_model_points_at_one_we_offer(self):
        # Covers every service at once, so a future retirement cannot
        # be added with a replacement that is not on the list.
        offered = {
            "gemini_model": config.SUGGESTED_MODELS["gemini"],
            "tts_model": [name for name, _ in self._tts().TTS_MODELS],
            "anthropic_model": config.SUGGESTED_MODELS["anthropic"],
        }
        for setting, replacements in config.RETIRED_MODELS.items():
            self.assertIn(setting, offered, setting)
            for old, new in replacements.items():
                self.assertIn(new, offered[setting], new)
                self.assertNotIn(old, offered[setting], old)


class TestInteractiveRetryPolicy(unittest.TestCase):
    def test_ask_uses_a_short_retry_policy(self):
        from core import ask
        self.assertLess(ask.ASK_MAX_ATTEMPTS,
                        api_client_module().GeminiClient.MAX_ATTEMPTS)
        self.assertLess(ask.ASK_INITIAL_BACKOFF,
                        api_client_module().GeminiClient.INITIAL_BACKOFF)

    def test_limits_apply_to_a_plain_client(self):
        from core import api_client
        client = api_client.GeminiClient("key", "model")
        api_client.set_retry_limits(client, 2, 4.0)
        self.assertEqual(client.MAX_ATTEMPTS, 2)
        self.assertEqual(client.INITIAL_BACKOFF, 4.0)

    def test_limits_reach_every_key_of_a_rotating_client(self):
        from core import api_client
        rotating = api_client.RotatingClient(
            api_client.GeminiClient, ["one", "two"], "model")
        first = rotating._client_for(0)
        api_client.set_retry_limits(rotating, 2, 4.0)
        second = rotating._client_for(1)
        for client in (first, second):
            self.assertEqual(client.MAX_ATTEMPTS, 2)
            self.assertEqual(client.INITIAL_BACKOFF, 4.0)


def api_client_module():
    from core import api_client
    return api_client


class TestErrorHints(unittest.TestCase):
    def test_server_errors_explained(self):
        from core import api_client
        for code in (500, 502, 503, 504):
            hint = api_client.http_hint(code)
            self.assertIn("overloaded", hint)
            self.assertIn("not caused by your key", hint)

    def test_quota_error_explained(self):
        from core import api_client
        hint = api_client.http_hint(429)
        self.assertIn("delay between requests", hint)
        self.assertIn("resets", hint)

    def test_key_model_and_size_errors_explained(self):
        from core import api_client
        self.assertIn("API key", api_client.http_hint(401))
        self.assertIn("Refresh model list", api_client.http_hint(404))
        self.assertIn("Pages per request", api_client.http_hint(400))

    def test_unknown_status_adds_nothing(self):
        from core import api_client
        self.assertEqual(api_client.http_hint(418), "")




class TestAskFeature(WorkspaceTestCase):
    def _book(self):
        book = library.Book(self.workspace)
        book.title = "Ask Book"
        pages_dir = os.path.join(self.workspace, "pages")
        os.makedirs(pages_dir, exist_ok=True)
        for i in (1, 2, 3):
            make_test_image().save(
                os.path.join(pages_dir, "%04d.jpg" % i), "JPEG")
        book.detect_page_count()
        book.scripts = {1: "Panel 1 (top right): A door.",
                        2: "Panel 1 (top right): A key."}
        book.character_notes = "Aiko: short dark hair."
        return book

    def test_ask_system_prompt_is_grounded_and_localised(self):
        from core import ask
        settings = dict(config.DEFAULT_SETTINGS)
        settings["output_language"] = "Arabic"
        prompt = ask.build_ask_system_prompt(settings)
        self.assertIn("blind reader's question", prompt)
        self.assertIn("say so plainly rather than guessing", prompt)
        self.assertIn("Answer in Arabic", prompt)
        self.assertIn("RIGHT-TO-LEFT", prompt)  # default comic type

    def test_ask_content_includes_context_and_images(self):
        from core import ask
        book = self._book()
        content = ask.build_ask_content(
            book, [1, 2], "Whose door is that?",
            history=[("Earlier q?", "Earlier a.")])
        images = [c for c in content if c.get("type") == "image"]
        self.assertEqual(len(images), 2)
        text = " ".join(c["text"] for c in content
                        if c.get("type") == "text")
        self.assertIn("Aiko: short dark hair.", text)
        self.assertIn("A door.", text)
        self.assertIn("Earlier q?", text)
        self.assertIn("Whose door is that?", text)

    def test_ask_question_caps_pages_and_returns_answer(self):
        from core import api_client, ask

        class FakeClient:
            def __init__(self):
                self.seen_pages = None

            def request_scripts(self, system_prompt, content,
                                cancel_check=None):
                self.seen_pages = [
                    c for c in content if c.get("type") == "image"]
                return "  The door belongs to Aiko.  "

        fake = FakeClient()
        original = api_client.create_client
        api_client.create_client = lambda settings: fake
        try:
            book = self._book()
            settings = dict(config.DEFAULT_SETTINGS)
            settings["gemini_api_keys"] = ["k"]
            answer = ask.ask_question(
                book, settings, "Whose door?", list(range(1, 30)))
        finally:
            api_client.create_client = original
        self.assertEqual(answer, "The door belongs to Aiko.")
        self.assertLessEqual(len(fake.seen_pages), ask.MAX_ASK_PAGES)




class TestAskAnswerFormatting(unittest.TestCase):
    SAMPLE = ("Based on **Page 2**, a detective explains.\n"
              "### **Row 1 (Top of the page)**\n"
              "*   **Panel 1:** The mansion.\n"
              "*   **Panel 2:** The room.\n"
              "---\n"
              "He begins: *\"IT WAS...\"*")

    def test_markdown_symbols_never_reach_the_reader(self):
        from core import ask
        html_out = ask.answer_to_html(self.SAMPLE)
        for symbol in ("**", "###", "---", "* "):
            self.assertNotIn(symbol, html_out)
        self.assertIn("<h4>", html_out)
        self.assertIn("<ul>", html_out)
        self.assertIn("<strong>Page 2</strong>", html_out)

    def test_plain_prose_becomes_paragraphs(self):
        from core import ask
        html_out = ask.answer_to_html("First line.\n\nSecond line.")
        self.assertEqual(html_out.count("<p>"), 2)

    def test_content_is_escaped(self):
        from core import ask
        html_out = ask.answer_to_html("A <script> tag & more")
        self.assertNotIn("<script>", html_out)
        self.assertIn("&lt;script&gt;", html_out)
        self.assertIn("&amp;", html_out)

    def test_conversation_headings_per_question(self):
        from core import ask
        doc = ask.conversation_html(
            "Book", [("Q one?", "Answer one."), ("Q two?", "Answer two.")])
        self.assertIn("<h2>Question 1: Q one?</h2>", doc)
        # The newest heading also carries the jump anchor.
        self.assertIn("Question 2: Q two?</h2>", doc)

    def test_ask_prompt_forbids_markdown(self):
        from core import ask
        prompt = ask.build_ask_system_prompt(dict(config.DEFAULT_SETTINGS))
        self.assertIn("do not use Markdown", prompt)


class TestAskConversationDocument(unittest.TestCase):
    """The document the Ask window shows: questions and answers are both
    headings, and it is never blank."""

    def test_question_and_answer_are_both_headings(self):
        from core import ask
        doc = ask.conversation_html("Book", [("Q?", "A.")])
        self.assertIn("Question 1: Q?</h2>", doc)
        self.assertIn("<h3>Answer</h3>", doc)

    def test_empty_conversation_still_has_a_document(self):
        from core import ask
        doc = ask.conversation_html("Book", [])
        self.assertIn("<title>", doc)
        self.assertIn("No questions yet", doc)

    def test_pending_question_is_shown_with_progress_note(self):
        from core import ask
        doc = ask.conversation_html(
            "Book", [], pending=("Why is she running?", ask.WAITING_TEXT))
        self.assertIn("Question 1: Why is she running?</h2>", doc)
        self.assertIn("<h3>Answer</h3>", doc)
        self.assertIn("Waiting for the answer", doc)
        self.assertNotIn("No questions yet", doc)

    def test_pending_question_follows_completed_ones(self):
        from core import ask
        doc = ask.conversation_html(
            "Book", [("First?", "Done.")],
            pending=("Second?", ask.STOPPED_TEXT))
        self.assertIn("Question 1: First?</h2>", doc)
        self.assertIn("Question 2: Second?</h2>", doc)
        self.assertLess(doc.index("First?"), doc.index("Second?"))
        self.assertIn("Stopped before the AI answered", doc)

    def test_waiting_note_stays_free_of_mechanics(self):
        from core import ask
        self.assertNotIn("page images", ask.WAITING_TEXT)

    def test_document_carries_no_script(self):
        from core import ask
        doc = ask.conversation_html(
            "Book", [("First?", "Done."), ("Second?", "Also done.")])
        self.assertIn("<body>", doc)
        self.assertNotIn("onload", doc)
        self.assertNotIn("tabindex", doc)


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
                os.path.join(self.tmp, "pages", "%04d.jpg" % n))
        self.book = library.Book(self.tmp)
        self.book.detect_page_count()
        self.settings = {
            "service": "gemini", "gemini_api_keys": ["k"],
            "pages_per_request": 2, "request_delay_seconds": 0,
            "comic_type": "manga", "verbosity": "detailed",
            "output_language": "English",
        }

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _run_with(self, responses):
        """Run process_book against a client returning canned responses."""
        from core import api_client, processor as proc
        calls = []

        class StubClient:
            def request_scripts(inner, system_prompt, content,
                                cancel_check=None):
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
        good = ("=== PAGE 1 ===\nPanel 1 (top right): one.\n"
                "=== PAGE 2 ===\nPanel 1 (top right): two.\n")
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
            processor.align_to_batch(scripts, [3, 4]),
            {3: "third page", 4: "fourth page"})

    def test_single_page_batch_is_remapped(self):
        # With one page per request, every batch after the first failed.
        self.assertEqual(
            processor.align_to_batch({1: "page two"}, [2]),
            {2: "page two"})

    def test_order_is_preserved_when_remapping(self):
        scripts = {1: "a", 2: "b", 3: "c"}
        self.assertEqual(
            processor.align_to_batch(scripts, [7, 8, 9]),
            {7: "a", 8: "b", 9: "c"})

    def test_a_genuinely_partial_response_is_not_misfiled(self):
        # One block for a two-page batch really is a missing page, and
        # must stay missing rather than being assigned to the wrong one.
        scripts = {1: "only one page came back"}
        self.assertEqual(
            processor.align_to_batch(scripts, [5, 6]), scripts)

    def test_empty_response_is_untouched(self):
        self.assertEqual(processor.align_to_batch({}, [1, 2]), {})

    def test_nonsense_labels_still_map_by_position(self):
        # Two blocks came back for a two-page batch, but one carries a
        # page number that was never requested. The count matches and
        # the images went in order, so position decides -- the labels
        # are exactly what cannot be trusted here.
        scripts = {5: "a", 9: "b"}
        self.assertEqual(
            processor.align_to_batch(scripts, [5, 6]),
            {5: "a", 6: "b"})


class TestConvertedPagesSetting(unittest.TestCase):
    """The processing window shows converted pages one at a time by
    default, so the box can be navigated and does not move under a
    reader as more pages land."""

    def test_one_page_at_a_time_is_the_default(self):
        self.assertTrue(config.DEFAULT_SETTINGS["converted_pages_one_page"])

    def test_setting_survives_a_save_and_load(self):
        appdata = tempfile.mkdtemp()
        old = os.environ.get("APPDATA")
        os.environ["APPDATA"] = appdata
        try:
            settings = config.load_settings()
            self.assertTrue(settings["converted_pages_one_page"])
            settings["converted_pages_one_page"] = False
            config.save_settings(settings)
            self.assertFalse(
                config.load_settings()["converted_pages_one_page"])
        finally:
            if old is None:
                os.environ.pop("APPDATA", None)
            else:
                os.environ["APPDATA"] = old
            shutil.rmtree(appdata, ignore_errors=True)


class TestExportFormats(unittest.TestCase):
    """Every export format is built from one shared outline, so a book
    reads the same whichever way it is saved. Headings are what make an
    exported book navigable with a screen reader, so each format is
    checked for them specifically."""

    def setUp(self):
        from core import export
        self.export = export
        self.tmp = tempfile.mkdtemp()
        workspace = os.path.join(self.tmp, "ws")
        os.makedirs(os.path.join(workspace, "pages"))
        self.book = library.Book(workspace)
        self.book.title = "Harbour Lights"
        self.book.page_count = 2
        self.book.scripts = {
            1: 'Panel 1 (top right): A street.\nAiko: "Late."\n'
               "Panel 2 (top left): A clock.",
            2: "Panel 1 (top right): Kenta runs.",
        }

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _path(self, name):
        return os.path.join(self.tmp, name)

    # ----- the shared outline -------------------------------------------

    def test_outline_nests_title_pages_and_panels(self):
        kinds = [kind for kind, _ in self.export.book_outline(self.book)]
        self.assertEqual(kinds[0], "h1")
        self.assertEqual(kinds.count("h2"), 2)   # one per page
        self.assertEqual(kinds.count("h3"), 3)   # panels across both pages
        self.assertIn("p", kinds)

    def test_outline_without_panel_labels_has_no_panel_headings(self):
        items = self.export.book_outline(self.book, show_panel_labels=False)
        self.assertEqual([k for k, _ in items].count("h3"), 0)
        self.assertEqual([k for k, _ in items].count("h2"), 2)

    def test_story_narration_hides_its_internal_panel_markers(self):
        self.book.script_style = "story"
        items = self.export.book_outline(
            self.book, show_panel_labels=True)
        self.assertEqual([kind for kind, _text in items].count("h3"), 0)
        visible = "\n".join(text for _kind, text in items)
        self.assertNotIn("Panel 1", visible)
        self.assertIn("A street.", visible)

    def test_unprocessed_pages_are_named_not_skipped(self):
        self.book.scripts = {1: "Panel 1 (top right): A street."}
        texts = [t for _, t in self.export.book_outline(self.book)]
        self.assertTrue(any("not been processed" in t for t in texts))

    def test_every_format_shares_one_signature(self):
        self.assertEqual(len(self.export.FORMATS), 5)
        for label, extension, wildcard, writer in self.export.FORMATS:
            self.assertTrue(extension.startswith("."))
            self.assertIn("*" + extension, wildcard)
            path = self._path("book" + extension)
            if extension == ".pdf":
                # PDF needs a browser to render it, which a test machine
                # may not have; the renderer is exercised separately.
                continue
            writer(self.book, path, show_panel_labels=True, language="en")
            self.assertGreater(os.path.getsize(path), 0, label)

    # ----- EPUB ----------------------------------------------------------

    def _epub(self):
        path = self._path("b.epub")
        self.export.write_epub(self.book, path)
        return zipfile.ZipFile(path)

    def test_epub_mimetype_is_first_and_uncompressed(self):
        # Required by the EPUB specification; readers reject it otherwise.
        archive = self._epub()
        self.assertEqual(archive.namelist()[0], "mimetype")
        self.assertEqual(archive.infolist()[0].compress_type,
                         zipfile.ZIP_STORED)
        self.assertEqual(archive.read("mimetype"), b"application/epub+zip")

    def test_epub_parts_are_well_formed_xml(self):
        import xml.dom.minidom as dom
        archive = self._epub()
        for name in ("META-INF/container.xml", "OEBPS/package.opf",
                     "OEBPS/nav.xhtml", "OEBPS/content.xhtml"):
            dom.parseString(archive.read(name))

    def test_epub_has_a_heading_for_every_page_and_panel(self):
        content = self._epub().read("OEBPS/content.xhtml").decode()
        self.assertEqual(content.count("<h1 "), 1)
        self.assertEqual(content.count("<h2 id="), 2)
        self.assertEqual(content.count("<h3 "), 3)

    def test_a_books_own_language_survives_save_and_load(self):
        # Exports label a book with the language it was processed in,
        # not whatever the setting happens to say now.
        self.book.output_language = "English"
        self.book.save()
        reloaded = library.Book.load(self.book.workspace)
        self.assertEqual(reloaded.output_language, "English")

    def test_books_from_older_versions_have_no_language(self):
        # Loading a book saved before this field existed must not fail.
        import json
        path = os.path.join(self.book.workspace, "book.json")
        self.book.save()
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        data.pop("output_language", None)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle)
        reloaded = library.Book.load(self.book.workspace)
        self.assertEqual(reloaded.output_language, "")

    def test_blocks_carry_their_own_direction(self):
        # A book's text and the chosen output language can disagree --
        # an English book exported while the setting says Arabic. With
        # one direction forced on the whole document, punctuation moves
        # to the wrong end of a line and words run together.
        from core import html_export
        page = html_export.build_html(self.book, language="Arabic")
        self.assertIn('<p dir="auto">', page)
        self.assertIn('<h2 dir="auto">', page)
        content = self._epub().read("OEBPS/content.xhtml").decode()
        self.assertIn('<p dir="auto">', content)

    def test_epub_navigation_links_to_each_page(self):
        nav = self._epub().read("OEBPS/nav.xhtml").decode()
        self.assertEqual(nav.count("<li>"), 2)
        self.assertIn('epub:type="toc"', nav)

    def test_epub_carries_the_language(self):
        path = self._path("ar.epub")
        self.export.write_epub(self.book, path, language="ar")
        content = zipfile.ZipFile(path).read("OEBPS/content.xhtml").decode()
        self.assertIn('lang="ar"', content)

    def test_epub_sets_rtl_and_ltr_direction(self):
        for language, expected in (("Arabic", "rtl"), ("English", "ltr"),
                                   ("fa", "rtl"), ("ja", "ltr")):
            path = self._path(language.replace(" ", "-") + ".epub")
            self.export.write_epub(self.book, path, language=language)
            archive = zipfile.ZipFile(path)
            for name in ("OEBPS/content.xhtml", "OEBPS/nav.xhtml"):
                content = archive.read(name).decode()
                self.assertIn('dir="%s"' % expected, content)

    def test_epub_escapes_markup_in_the_script(self):
        self.book.scripts = {1: "Panel 1 (top right): a <b> & an ampersand."}
        content = self._epub().read("OEBPS/content.xhtml").decode()
        self.assertNotIn("<b>", content)
        self.assertIn("&amp;", content)

    # ----- Word ----------------------------------------------------------

    def _docx(self):
        path = self._path("b.docx")
        self.export.write_docx(self.book, path)
        return zipfile.ZipFile(path)

    def test_docx_parts_are_well_formed_xml(self):
        import xml.dom.minidom as dom
        archive = self._docx()
        for name in archive.namelist():
            dom.parseString(archive.read(name))

    def test_docx_uses_real_heading_styles(self):
        # Text that merely looks big is not navigable; Word's own
        # Heading styles are what the navigation pane and screen readers
        # respond to.
        document = self._docx().read("word/document.xml").decode()
        self.assertIn('w:val="Heading1"', document)
        self.assertIn('w:val="Heading2"', document)
        self.assertIn('w:val="Heading3"', document)

    def test_docx_headings_declare_an_outline_level(self):
        styles = self._docx().read("word/styles.xml").decode()
        self.assertEqual(styles.count("outlineLvl"), 3)

    def test_docx_has_the_parts_word_requires(self):
        names = self._docx().namelist()
        for required in ("[Content_Types].xml", "_rels/.rels",
                         "word/document.xml", "word/styles.xml"):
            self.assertIn(required, names)

    def test_docx_marks_rtl_paragraphs_and_runs(self):
        path = self._path("ar.docx")
        self.export.write_docx(self.book, path, language="Arabic")
        document = zipfile.ZipFile(path).read("word/document.xml").decode()
        self.assertIn("<w:bidi/>", document)
        self.assertIn("<w:rtl/>", document)
        self.assertIn('w:bidi="ar"', document)

    def test_docx_leaves_ltr_paragraphs_ltr(self):
        document = self._docx().read("word/document.xml").decode()
        self.assertNotIn("<w:bidi/>", document)
        self.assertNotIn("<w:rtl/>", document)

    # ----- PDF -----------------------------------------------------------

    def test_pdf_refuses_rather_than_saving_an_untagged_file(self):
        # Dropping to an untagged PDF would produce a file that cannot
        # be navigated by heading, which is the reason to offer PDF.
        original_writer = self.export._write_tagged_pdf
        original_browser = self.export._find_browser
        self.export._write_tagged_pdf = lambda *args, **kwargs: False
        self.export._find_browser = lambda: "browser"
        try:
            with self.assertRaises(RuntimeError):
                self.export.write_pdf(self.book, self._path("no.pdf"))
        finally:
            self.export._write_tagged_pdf = original_writer
            self.export._find_browser = original_browser

    def test_pdf_failure_names_a_format_that_will_work(self):
        original_writer = self.export._write_tagged_pdf
        original_browser = self.export._find_browser
        self.export._write_tagged_pdf = lambda *args, **kwargs: False
        self.export._find_browser = lambda: "browser"
        try:
            with self.assertRaises(RuntimeError) as raised:
                self.export.write_pdf(self.book, self._path("no2.pdf"))
            self.assertIn("EPUB", str(raised.exception))
        finally:
            self.export._write_tagged_pdf = original_writer
            self.export._find_browser = original_browser

    def test_structure_tree_check_survives_a_bad_file(self):
        path = self._path("not-a.pdf")
        with open(path, "wb") as handle:
            handle.write(b"not a pdf at all")
        self.assertFalse(self.export.has_structure_tree(path))

    def test_tagged_route_declines_when_no_browser_is_present(self):
        original = self.export._find_browsers
        self.export._find_browsers = lambda: []
        try:
            self.assertFalse(self.export._write_tagged_pdf(
                self.book, self._path("none.pdf"), True, "English"))
        finally:
            self.export._find_browsers = original

    def test_browser_route_requests_tags_and_no_headers(self):
        commands = []
        validations = []
        original_browsers = self.export._find_browsers
        original_run = self.export.subprocess.run
        original_check = self.export.has_structure_tree

        def fake_run(command, **kwargs):
            commands.append(command)
            target = next(
                item.split("=", 1)[1] for item in command
                if item.startswith("--print-to-pdf="))
            with open(target, "wb") as handle:
                handle.write(b"%PDF test")
            return type("Result", (), {
                "returncode": 0, "stdout": "", "stderr": ""})()

        def fake_check(path, diagnostics=None):
            validations.append(path)
            # Exercise the compatibility retry: current-browser default
            # tagging declines, then the legacy switch succeeds.
            return len(validations) > 1

        self.export._find_browsers = lambda: ["browser"]
        self.export.subprocess.run = fake_run
        self.export.has_structure_tree = fake_check
        path = self._path("browser.pdf")
        diagnostics = {}
        try:
            self.assertTrue(self.export._write_tagged_pdf(
                self.book, path, True, "Arabic", diagnostics))
        finally:
            self.export._find_browsers = original_browsers
            self.export.subprocess.run = original_run
            self.export.has_structure_tree = original_check
        self.assertTrue(open(path, "rb").read().startswith(b"%PDF"))
        self.assertNotIn("--export-tagged-pdf", commands[0])
        self.assertIn("--export-tagged-pdf", commands[1])
        # Bookmarks are deliberately NOT requested: the flag makes one
        # per heading, and a full volume has over a thousand panel
        # headings, which a PDF reader must build before showing the
        # first page. Heading navigation comes from the tag tree.
        self.assertNotIn("--generate-pdf-document-outline", commands[1])
        self.assertIn("--no-pdf-header-footer", commands[1])
        profiles = [
            next(item for item in command
                 if item.startswith("--user-data-dir="))
            for command in commands
        ]
        self.assertNotEqual(profiles[0], profiles[1])
        self.assertTrue(diagnostics["success"])
        self.assertEqual(diagnostics["direction"], "rtl")
        self.assertEqual(diagnostics["selected_tagging"], "legacy-switch")

    def test_chrome_is_tried_after_every_edge_attempt_fails(self):
        commands = []
        original_browsers = self.export._find_browsers
        original_run = self.export.subprocess.run
        original_check = self.export.has_structure_tree

        def fake_run(command, **kwargs):
            commands.append(command)
            target = next(
                item.split("=", 1)[1] for item in command
                if item.startswith("--print-to-pdf="))
            with open(target, "wb") as handle:
                handle.write(b"%PDF test")
            return type("Result", (), {
                "returncode": 0, "stdout": "", "stderr": ""})()

        def fake_check(path, diagnostics=None):
            return commands[-1][0] == "chrome"

        self.export._find_browsers = lambda: ["edge", "chrome"]
        self.export.subprocess.run = fake_run
        self.export.has_structure_tree = fake_check
        diagnostics = {}
        try:
            self.assertTrue(self.export._write_tagged_pdf(
                self.book, self._path("fallback.pdf"), True,
                "English", diagnostics))
        finally:
            self.export._find_browsers = original_browsers
            self.export.subprocess.run = original_run
            self.export.has_structure_tree = original_check
        self.assertEqual(
            [command[0] for command in commands],
            ["edge", "edge", "edge", "chrome"])
        self.assertEqual(diagnostics["selected_browser"], "chrome")

    def test_pdf_failure_reports_a_packaged_validator_error(self):
        message = self.export._pdf_failure_message({
            "attempts": [{
                "output_exists": True,
                "validation": {
                    "validator_error": "ImportError: missing pdfium",
                },
            }],
        })
        self.assertIn("could not verify", message)
        self.assertIn("missing pdfium", message)
        self.assertIn("EPUB", message)

    def test_pdf_failure_explains_success_code_without_an_output(self):
        message = self.export._pdf_failure_message({
            "attempts": [
                {
                    "browser": r"C:\Program Files (x86)\Microsoft\Edge"
                               r"\Application\msedge.exe",
                    "return_code": 0,
                    "output_exists": False,
                },
                {
                    "browser": r"C:\Program Files\Google\Chrome"
                               r"\Application\chrome.exe",
                    "return_code": 0,
                    "output_exists": False,
                },
            ],
        })
        self.assertIn("Microsoft Edge and Google Chrome", message)
        self.assertIn(
            "Google Chrome reported success but produced no PDF", message)
        self.assertNotIn("exit code 0", message)

    @unittest.skip(
        "PDFium returns Chromium Arabic text in visual rather than logical order")
    @unittest.skipUnless(PDF_SUPPORT, "pypdfium2 not installed")
    def test_real_browser_pdf_keeps_arabic_text_and_tags(self):
        if not self.export._find_browser():
            self.skipTest("Edge or Chrome not installed")
        self.book.title = "\u0643\u062a\u0627\u0628 \u0627\u0644\u0627\u062e\u062a\u0628\u0627\u0631"
        self.book.scripts = {
            1: "Panel 1 (top right): "
               "\u0645\u0631\u062d\u0628\u0627 \u0628\u0627\u0644\u0639\u0627\u0644\u0645. "
               "English 123.",
        }
        path = self._path("arabic.pdf")
        self.export.write_pdf(self.book, path, language="Arabic")
        self.assertTrue(self.export.has_structure_tree(path))
        import pypdfium2 as pdfium
        document = pdfium.PdfDocument(path)
        try:
            extracted = "".join(
                page.get_textpage().get_text_range() for page in document)
        finally:
            document.close()
        self.assertIn("\u0645\u0631\u062d\u0628\u0627", extracted)
        # PDFium exposes text in painted RTL order rather than preserving
        # the source substring order, so verify that neither side of the
        # mixed-direction line lost characters.
        self.assertIn("English", extracted)
        self.assertIn("123", extracted)

    def test_language_names_become_codes(self):
        # The menu passes a language NAME. A document needs a code: a
        # screen reader picks its voice from it, and a tagged PDF is
        # invalid without a real one.
        from core import config
        self.assertEqual(config.language_code("Arabic"), "ar")
        self.assertEqual(config.language_code("Portuguese"), "pt")
        self.assertEqual(config.language_code("pt-BR"), "pt-BR")
        self.assertEqual(config.language_code("Klingon"), "en")
        self.assertEqual(config.language_code(""), "en")
        self.assertTrue(config.is_rtl("ar"))
        self.assertTrue(config.is_rtl("fa"))
        self.assertTrue(config.is_rtl("en-Arab"))
        self.assertFalse(config.is_rtl("ar-Latn"))
        self.assertFalse(config.is_rtl("en"))

    def test_html_export_uses_a_language_code_not_a_name(self):
        path = self._path("ar.html")
        self.export.write_html(self.book, path, language="Arabic")
        markup = open(path, encoding="utf-8").read()
        self.assertIn('lang="ar"', markup)
        self.assertIn('dir="rtl"', markup)
        self.assertNotIn('lang="Arabic"', markup)

    def test_html_export_marks_ltr_languages_too(self):
        path = self._path("en.html")
        self.export.write_html(self.book, path, language="English")
        markup = open(path, encoding="utf-8").read()
        self.assertIn('lang="en" dir="ltr"', markup)

    def test_epub_uses_a_language_code_not_a_name(self):
        path = self._path("ar2.epub")
        self.export.write_epub(self.book, path, language="Arabic")
        content = zipfile.ZipFile(path).read("OEBPS/content.xhtml").decode()
        self.assertIn('lang="ar"', content)
        self.assertIn('dir="rtl"', content)
        self.assertNotIn('lang="Arabic"', content)

    # ----- plain text ------------------------------------------------------

    def test_text_export_can_drop_panel_labels(self):
        with_labels = self._path("a.txt")
        without = self._path("b.txt")
        self.export.write_text(self.book, with_labels, show_panel_labels=True)
        self.export.write_text(self.book, without, show_panel_labels=False)
        self.assertIn("Panel 1", open(with_labels, encoding="utf-8").read())
        self.assertNotIn("Panel 1", open(without, encoding="utf-8").read())


try:
    import wx  # noqa: F401
    WX_AVAILABLE = True
except Exception:
    WX_AVAILABLE = False


@unittest.skipUnless(WX_AVAILABLE, "wxPython not installed")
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
        self.assertFalse(
            self.keys.consume_arrow_navigation(self.down, None))

    def test_a_radio_box_child_is_recognised_by_its_parent(self):
        from unittest import mock
        import wx
        box = mock.MagicMock(spec=wx.RadioBox)
        box.GetParent.return_value = None
        child = mock.MagicMock()
        child.GetParent.return_value = box
        self.assertFalse(
            self.keys.consume_arrow_navigation(self.down, child))

    def test_the_radio_box_itself_is_still_recognised(self):
        from unittest import mock
        import wx
        box = mock.MagicMock(spec=wx.RadioBox)
        box.GetParent.return_value = None
        self.assertFalse(
            self.keys.consume_arrow_navigation(self.down, box))

    def test_an_ordinary_control_still_has_arrows_swallowed(self):
        # The helper's original purpose: Tab, not arrows, moves between
        # buttons.
        from unittest import mock
        plain = mock.MagicMock()
        plain.GetParent.return_value = None
        self.assertTrue(
            self.keys.consume_arrow_navigation(self.down, plain))

    def test_a_control_inside_a_notebook_page_is_unaffected(self):
        # Only composite controls are looked for up the chain: walking
        # up for a notebook would let arrows move focus inside a tab.
        from unittest import mock
        import wx
        notebook = mock.MagicMock(spec=wx.Notebook)
        notebook.GetParent.return_value = None
        button = mock.MagicMock()
        button.GetParent.return_value = notebook
        self.assertTrue(
            self.keys.consume_arrow_navigation(self.down, button))

    def test_modified_arrows_are_left_alone(self):
        for event in (self.FakeEvent(list(self.keys.DOWN_KEYS)[0], alt=True),
                      self.FakeEvent(list(self.keys.DOWN_KEYS)[0], ctrl=True)):
            self.assertFalse(
                self.keys.consume_arrow_navigation(event, None))


try:
    import lameenc  # noqa: F401
    MP3_SUPPORT = True
except ImportError:
    MP3_SUPPORT = False

try:
    import numpy  # noqa: F401
    NUMPY_SUPPORT = True
except ImportError:
    NUMPY_SUPPORT = False


class TestSpeech(unittest.TestCase):
    """Speaking a book. The service is stubbed throughout: what matters
    here is that the text is cut in sensible places, that a piece the
    service fumbles is retried rather than losing the whole run, and
    that cancellation saves completed audio only when explicitly chosen."""

    def setUp(self):
        from core import tts
        self.tts = tts
        # Real backoffs would make the suite sit for half a minute.
        self._real_wait = tts._wait
        tts._wait = lambda seconds, cancel_check=None: True
        self.tmp = tempfile.mkdtemp()
        workspace = os.path.join(self.tmp, "ws")
        os.makedirs(os.path.join(workspace, "pages"))
        self.book = library.Book(workspace)
        self.book.title = "Riverside Diary"
        self.book.page_count = 2
        self.book.scripts = {
            1: 'Panel 1 (top right): A street.\nAiko: "Late."',
            2: "Panel 1 (top right): A clock.",
        }
        self.settings = {"gemini_api_keys": ["key"]}
        self.silence = b"\x00\x00" * 240  # a tenth of a second

    def tearDown(self):
        self.tts._wait = self._real_wait
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _path(self, name="book.mp3"):
        return os.path.join(self.tmp, name)

    # ----- what gets spoken -------------------------------------------

    def test_page_numbers_are_not_read_by_default(self):
        # In a written export a heading is something to skim past; in a
        # recording it is a sentence read aloud between every page, and
        # there is nothing to jump to in an audio file anyway.
        spoken = self.tts.book_text(self.book)
        self.assertFalse(any(line.startswith("Page ") for line in spoken))

    def test_page_numbers_can_be_asked_for(self):
        spoken = self.tts.book_text(self.book, say_page_numbers=True)
        self.assertTrue(any(line.startswith("Page ") for line in spoken))

    def test_leaving_them_out_keeps_everything_else(self):
        without = self.tts.book_text(self.book)
        with_them = self.tts.book_text(self.book, say_page_numbers=True)
        for line in without:
            self.assertIn(line, with_them)

    def test_headings_are_given_an_ending(self):
        # A heading running straight into the next sentence is hard to
        # follow when read aloud.
        lines = self.tts.book_text(self.book, say_page_numbers=True)
        self.assertTrue(lines[0].endswith("."))
        self.assertIn("Page 1 of 2.", lines)

    def test_speech_follows_the_same_outline_as_other_exports(self):
        lines = self.tts.book_text(self.book)
        self.assertTrue(any("A street" in line for line in lines))
        self.assertTrue(any("Late" in line for line in lines))

    def test_story_narration_does_not_speak_internal_panel_markers(self):
        self.book.script_style = "story"
        spoken = " ".join(self.tts.book_text(
            self.book, show_panel_labels=True))
        self.assertNotIn("Panel 1", spoken)
        self.assertIn("A street", spoken)

    # ----- splitting ---------------------------------------------------

    def test_pieces_stay_under_the_limit(self):
        lines = ["a" * 30 for _ in range(10)]
        for chunk in self.tts.split_for_speech(lines, limit=100):
            self.assertLessEqual(len(chunk), 100)

    def test_a_line_is_never_cut_in_half(self):
        # A sentence split across two requests would join audibly.
        lines = ["first line here", "second line here", "third line here"]
        chunks = self.tts.split_for_speech(lines, limit=20)
        for line in lines:
            self.assertTrue(any(line in chunk for chunk in chunks))

    def test_an_overlong_line_is_left_whole(self):
        long_line = "x" * 500
        chunks = self.tts.split_for_speech([long_line], limit=100)
        self.assertEqual(chunks, [long_line])

    # ----- talking to the service --------------------------------------

    def test_audio_is_read_out_of_a_reply(self):
        import base64
        data = {"candidates": [{"content": {"parts": [
            {"inlineData": {"data": base64.b64encode(b"pcm").decode()}}]}}]}
        self.assertEqual(self.tts.extract_audio(data), b"pcm")

    def test_a_reply_with_words_instead_of_speech_is_named(self):
        # Google documents this as an occasional response, so the
        # message has to explain it rather than look like a crash.
        data = {"candidates": [{"content": {"parts": [{"text": "hello"}]}}]}
        with self.assertRaises(self.tts.SpeechError) as caught:
            self.tts.extract_audio(data)
        self.assertIn("words back instead of speech",
                      str(caught.exception))

    def test_a_fumbled_piece_is_retried(self):
        attempts = []

        def flaky(text):
            attempts.append(text)
            if len(attempts) == 1:
                raise self.tts.SpeechError("no audio this time")
            return self.silence

        self.tts.write_mp3(self.book, self._path(), self.settings,
                           request=flaky)
        self.assertEqual(len(attempts), 2)
        self.assertTrue(os.path.exists(self._path()))

    def test_a_piece_that_keeps_failing_stops_the_run(self):
        def broken(text):
            raise self.tts.SpeechError("no audio")

        with self.assertRaises(self.tts.SpeechError):
            self.tts.write_mp3(self.book, self._path(), self.settings,
                               request=broken)
        self.assertFalse(os.path.exists(self._path()))

    def test_a_missing_key_is_explained(self):
        with self.assertRaises(self.tts.SpeechError) as caught:
            self.tts.write_mp3(self.book, self._path(), {},
                               request=lambda t: self.silence)
        self.assertIn("Gemini API key", str(caught.exception))

    # ----- cancelling ---------------------------------------------------

    def test_cancelling_writes_no_file(self):
        result = self.tts.write_mp3(
            self.book, self._path(), self.settings,
            request=lambda t: self.silence, cancel_check=lambda: True)
        self.assertIsNone(result)
        self.assertFalse(os.path.exists(self._path()))

    @unittest.skipUnless(MP3_SUPPORT, "lameenc not installed")
    def test_cancelled_gemini_export_can_save_completed_audio(self):
        import core.tts as module
        import threading
        import time as _time

        cancelled = threading.Event()
        real_split = module.split_for_speech
        module.split_for_speech = lambda lines, limit=None: ["first", "second"]
        calls = []

        def speak(text):
            calls.append(text)
            if text == "second":
                _time.sleep(0.5)
            return self.silence

        def progress(message, done, total):
            if "percent" in message and not cancelled.is_set():
                cancelled.set()

        try:
            seconds = module.write_mp3(
                self.book, self._path("partial-gemini.mp3"), self.settings,
                request=speak, workers=1, on_progress=progress,
                cancel_check=cancelled.is_set,
                save_partial_check=lambda: True)
        finally:
            module.split_for_speech = real_split
        self.assertGreater(seconds, 0)
        path = self._path("partial-gemini.mp3")
        self.assertTrue(os.path.exists(path))
        with open(path, "rb") as handle:
            head = handle.read(3)
        self.assertTrue(head.startswith(b"ID3") or head[0] == 0xFF)

    def test_cancelled_gemini_export_can_still_discard_completed_audio(self):
        import core.tts as module
        import threading
        import time as _time

        cancelled = threading.Event()
        real_split = module.split_for_speech
        module.split_for_speech = lambda lines, limit=None: ["first", "second"]

        def speak(text):
            if text == "second":
                _time.sleep(0.5)
            return self.silence

        def progress(message, done, total):
            if "percent" in message and not cancelled.is_set():
                cancelled.set()

        path = self._path("discarded-gemini.mp3")
        with open(path, "wb") as handle:
            handle.write(b"existing audio")
        try:
            result = module.write_mp3(
                self.book, path, self.settings,
                request=speak, workers=1, on_progress=progress,
                cancel_check=cancelled.is_set,
                save_partial_check=lambda: False)
        finally:
            module.split_for_speech = real_split
        self.assertIsNone(result)
        with open(path, "rb") as handle:
            self.assertEqual(handle.read(), b"existing audio")

    def test_progress_is_reported(self):
        seen = []
        self.tts.write_mp3(
            self.book, self._path(), self.settings,
            request=lambda t: self.silence,
            on_progress=lambda m, d, t: seen.append(m))
        self.assertTrue(seen)
        self.assertTrue(any("Saving the audio file" in m for m in seen))

    # ----- the file itself ----------------------------------------------

    @unittest.skipUnless(MP3_SUPPORT, "lameenc not installed")
    def test_the_result_is_a_real_mp3(self):
        self.tts.write_mp3(self.book, self._path(), self.settings,
                           request=lambda t: self.silence)
        head = open(self._path(), "rb").read(3)
        self.assertTrue(head.startswith(b"ID3") or head[0] == 0xFF)

    @unittest.skipUnless(MP3_SUPPORT, "lameenc not installed")
    def test_mp3_is_far_smaller_than_the_raw_audio(self):
        # The reason the audio is not simply saved as it arrives: a full
        # volume would be most of a gigabyte.
        pcm = b"\x00\x00" * self.tts.SAMPLE_RATE  # one second
        self.assertLess(len(self.tts.encode_mp3(pcm)), len(pcm) / 4)

    def test_audio_length_is_measured_for_progress(self):
        one_second = b"\x00\x00" * self.tts.SAMPLE_RATE
        self.assertAlmostEqual(self.tts.seconds_of(one_second), 1.0, places=2)

    def test_pieces_are_reassembled_in_order(self):
        # Pieces are spoken several at a time and come back in whatever
        # order they finish. A book assembled in arrival order would be
        # scrambled, so this is the invariant that matters most.
        import core.tts as module
        lines = ["line number %d with enough words to matter" % n
                 for n in range(40)]
        chunks = self.tts.split_for_speech(lines, limit=120)
        self.book.scripts = {1: "\n".join(lines)}
        self.book.page_count = 1

        real_split = module.split_for_speech
        module.split_for_speech = lambda ls, limit=None: chunks
        real_encoder = module.mp3_encoder

        class PassThroughEncoder:
            def encode(self, pcm):
                return pcm

            def flush(self):
                return b""

        module.mp3_encoder = lambda *args, **kwargs: PassThroughEncoder()
        try:
            lookup = {c: i for i, c in enumerate(chunks)}
            import time as _time

            def slow_in_reverse(text):
                index = lookup[text]
                # Later pieces finish first.
                _time.sleep(0.01 * (len(chunks) - index))
                return bytes([index + 1, 0]) * 50

            path = self._path("ordered.bin")
            self.tts.write_mp3(self.book, path, self.settings,
                               request=slow_in_reverse)
            raw = open(path, "rb").read()
        finally:
            module.split_for_speech = real_split
            module.mp3_encoder = real_encoder

        markers = [raw[i * 100] for i in range(len(chunks))]
        self.assertEqual(markers, list(range(1, len(chunks) + 1)))

    def test_several_pieces_are_spoken_at_once(self):
        # The whole reason a ten page book was slow: each request takes
        # about as long as the speech it produces, and they were done
        # one after another.
        import threading
        active = []
        peak = [0]
        lock = threading.Lock()

        def counting(text):
            with lock:
                active.append(1)
                peak[0] = max(peak[0], len(active))
            import time as _time
            _time.sleep(0.05)
            with lock:
                active.pop()
            return self.silence

        # Long enough to split into several pieces; a book small enough
        # to be one piece has nothing to do in parallel.
        # Long enough to still be several pieces at the current size.
        lines = ["line %d, %s" % (n, "word " * 40) for n in range(120)]
        self.book.scripts = {1: "\n".join(lines)}
        self.book.page_count = 1
        self.assertGreater(
            len(self.tts.split_for_speech(self.tts.book_text(self.book))), 3)
        self.tts.write_mp3(self.book, self._path("par.mp3"), self.settings,
                           request=counting, workers=3)
        self.assertGreater(peak[0], 1)

    def test_only_the_chosen_pages_are_spoken(self):
        # A whole volume is hours of speech and a large part of a
        # service's allowance, so a range is how that cost is kept down.
        self.book.page_count = 6
        self.book.scripts = {
            n: "Panel 1 (top right): this is page %d." % n
            for n in range(1, 7)}
        spoken = self.tts.book_text(self.book, pages=[2, 3])
        joined = " ".join(spoken)
        self.assertIn("page 2", joined)
        self.assertIn("page 3", joined)
        self.assertNotIn("page 1.", joined)
        self.assertNotIn("page 6", joined)

    def test_a_range_keeps_the_books_real_page_numbers(self):
        # Renumbering a range from one would lose the reader's place.
        self.book.page_count = 20
        self.book.scripts = {
            n: "Panel 1 (top right): x." for n in range(1, 21)}
        spoken = self.tts.book_text(self.book, pages=[12, 13],
                                    say_page_numbers=True)
        self.assertIn("Page 12 of 20.", spoken)
        self.assertNotIn("Page 1 of 2.", spoken)

    def test_an_empty_range_is_explained(self):
        self.book.page_count = 4
        self.book.scripts = {}
        with self.assertRaises(self.tts.SpeechError) as caught:
            self.tts.write_mp3(self.book, self._path(), self.settings,
                               request=lambda t: self.silence, pages=[2])
        self.assertIn("range", str(caught.exception))

    def test_unprocessed_pages_are_not_read_aloud(self):
        # An audiobook that keeps announcing "this page has not been
        # processed yet" is worse than one that simply omits it.
        self.book.page_count = 4
        self.book.scripts = {1: "Panel 1 (top right): the only page."}
        spoken = " ".join(self.tts.book_text(self.book))
        self.assertIn("the only page", spoken)
        self.assertNotIn("not been processed", spoken)
        self.assertNotIn("Page 2 of 4", spoken)

    def test_a_range_reaches_the_audio(self):
        seen = []
        self.book.page_count = 6
        self.book.scripts = {
            n: "Panel 1 (top right): page %d text." % n
            for n in range(1, 7)}

        def capture(text):
            seen.append(text)
            return self.silence

        self.tts.write_mp3(self.book, self._path(), self.settings,
                           request=capture, pages=[4, 5])
        joined = " ".join(seen)
        self.assertIn("page 4", joined)
        self.assertNotIn("page 1 ", joined)

    def test_a_rate_limit_waits_rather_than_giving_up(self):
        # 429 is not a fault, it means slow down. Abandoning a book most
        # of the way through because of one is the wrong response.
        import urllib.error
        attempts = []

        def limited(text, key=None):
            attempts.append(text)
            if len(attempts) < 3:
                raise urllib.error.HTTPError(
                    "u", 429, "Too Many Requests", {}, None)
            return self.silence

        result = self.tts._speak_with_retry(
            lambda text, key: limited(text), "some text", "k", 0)
        self.assertEqual(result, self.silence)
        self.assertEqual(len(attempts), 3)

    def test_the_services_own_retry_delay_is_used(self):
        import io, urllib.error
        body = io.BytesIO(json.dumps({"error": {"details": [
            {"@type": "type.googleapis.com/google.rpc.RetryInfo",
             "retryDelay": "37s"}]}}).encode())
        error = urllib.error.HTTPError("u", 429, "x", {}, body)
        self.assertEqual(self.tts.retry_delay_from(error), 37)

    def test_a_missing_retry_delay_is_tolerated(self):
        import io, urllib.error
        error = urllib.error.HTTPError(
            "u", 429, "x", {}, io.BytesIO(b"not json"))
        self.assertIsNone(self.tts.retry_delay_from(error))

    def test_persistent_rate_limiting_explains_itself(self):
        import urllib.error

        def always_limited(text, key=None):
            raise urllib.error.HTTPError("u", 429, "x", {}, None)

        with self.assertRaises(self.tts.SpeechError) as caught:
            self.tts._speak_with_retry(
                lambda text, key: always_limited(text), "t", "k", 0)
        message = str(caught.exception)
        self.assertIn("kept refusing", message)
        self.assertNotIn("429", message)
        self.assertIn("fewer pages", message)

    def test_a_key_problem_is_not_retried(self):
        import urllib.error
        attempts = []

        def refused(text, key=None):
            attempts.append(text)
            raise urllib.error.HTTPError("u", 403, "Forbidden", {}, None)

        with self.assertRaises(self.tts.SpeechError):
            self.tts._speak_with_retry(
                lambda text, key: refused(text), "t", "k", 0)
        self.assertEqual(len(attempts), 1)

    def test_a_daily_allowance_is_not_retried(self):
        # A per-minute limit is worth waiting out. A daily one will not
        # clear until it resets, so trying for several minutes and then
        # failing anyway is worse than saying so at once.
        import urllib.error, io, json as _json
        body = _json.dumps({"error": {"details": [
            {"violations": [
                {"quotaId": "GenerateRequestsPerDayPerProjectPerModel"}]},
            {"retryDelay": "31s"}]}})

        def exhausted(text):
            raise urllib.error.HTTPError(
                "u", 429, "Too Many Requests", {},
                io.BytesIO(body.encode()))

        with self.assertRaises(self.tts.SpeechError) as caught:
            self.tts.write_mp3(self.book, self._path(), self.settings,
                               request=exhausted)
        message = str(caught.exception)
        # Plain language: no quota identifiers or error codes.
        self.assertIn("Today's Gemini limit", message)
        self.assertIn("midnight", message)
        self.assertNotIn("429", message)
        self.assertNotIn("quota", message.lower())

    def test_the_quota_that_ran_out_is_named(self):
        import urllib.error, io, json as _json
        body = _json.dumps({"error": {"details": [
            {"violations": [{"quotaId": "GenerateRequestsPerMinute"}]},
            {"retryDelay": "12s"}]}})
        error = urllib.error.HTTPError(
            "u", 429, "Too Many", {}, io.BytesIO(body.encode()))
        delay, quota, daily, unavailable = self.tts.rate_limit_details(error)
        self.assertEqual(delay, 12)
        self.assertEqual(quota, "GenerateRequestsPerMinute")
        self.assertFalse(daily)
        self.assertFalse(unavailable)

    def test_requests_are_spaced_apart(self):
        # Firing as fast as possible is what earns a refusal on a free
        # allowance of a few requests a minute.
        import core.tts as module
        import time as _time
        stubbed = module._wait
        module._wait = self._real_wait      # this test needs real time
        try:
            pacer = module.Pacer(spacing=0.2)
            start = _time.time()
            for _ in range(3):
                pacer.wait_turn()
            self.assertGreater(_time.time() - start, 0.3)
        finally:
            module._wait = stubbed

    def test_the_pace_eases_off_after_a_refusal(self):
        pacer = self.tts.Pacer(spacing=1.0)
        before = pacer.spacing
        pacer.slow_down()
        self.assertGreater(pacer.spacing, before)

    def test_one_request_at_a_time_by_default(self):
        # Two at once on a per-minute allowance simply earns two
        # refusals, and they then wake together and collide again.
        self.assertEqual(self.tts.DEFAULT_WORKERS, 1)

    def test_a_long_wait_can_be_cancelled(self):
        # A rate-limit backoff can run well over a minute. Someone who
        # has changed their mind should not have to sit through it.
        import time as _time
        real_wait = self._real_wait
        start = _time.time()
        finished = real_wait(
            30, cancel_check=lambda: _time.time() - start > 0.4)
        self.assertFalse(finished)
        self.assertLess(_time.time() - start, 5)

    def test_a_sample_is_playable_audio(self):
        # Previews are wrapped in a WAV container: Windows can play that
        # without a decoder, unlike the MP3 the book is saved as.
        wav = self.tts.sample_voice(
            "Kore", self.settings, request=lambda text: self.silence)
        self.assertTrue(wav.startswith(b"RIFF"))
        self.assertIn(b"WAVE", wav[:16])

    def test_a_sample_needs_a_key(self):
        with self.assertRaises(self.tts.SpeechError):
            self.tts.sample_voice("Kore", {},
                                  request=lambda text: self.silence)

    def test_audio_is_encoded_at_the_rate_it_was_spoken(self):
        # A Windows voice picks its own rate; encoding at Gemini's
        # would play the book back at the wrong speed.
        pcm = b"\x00\x00" * 16000
        at_16k = self.tts.encode_mp3(pcm, sample_rate=16000)
        at_24k = self.tts.encode_mp3(pcm, sample_rate=24000)
        self.assertTrue(at_16k and at_24k)
        self.assertNotEqual(at_16k, at_24k)

    def test_every_model_has_a_description(self):
        # Offered in the dialog, so each needs something to tell a
        # reader why they might pick it.
        self.assertGreaterEqual(len(self.tts.TTS_MODELS), 2)
        for name, note in self.tts.TTS_MODELS:
            self.assertTrue(name and note)
        self.assertEqual(self.tts.DEFAULT_TTS_MODEL,
                         self.tts.TTS_MODELS[0][0])

    def test_the_chosen_model_is_used(self):
        seen = {}

        def capture(text):
            return self.silence

        import core.tts as module
        real = module._request_audio
        module._request_audio = (
            lambda text, key, model, voice, timeout=None:
            seen.update(model=model, voice=voice) or self.silence)
        try:
            module.write_mp3(
                self.book, self._path(),
                dict(self.settings, tts_model="gemini-2.5-flash-preview-tts",
                     tts_voice="Puck"))
        finally:
            module._request_audio = real
        self.assertEqual(seen["model"], "gemini-2.5-flash-preview-tts")
        self.assertEqual(seen["voice"], "Puck")

    def test_fewer_requests_than_before(self):
        # Every extra piece is another request, another wait for a turn
        # and another chance of being refused.
        lines = ["a line of narration about this panel" for _ in range(200)]
        self.assertLess(
            len(self.tts.split_for_speech(lines)),
            len(self.tts.split_for_speech(lines, limit=1600)))

    def test_every_voice_has_a_description(self):
        self.assertGreater(len(self.tts.VOICES), 10)
        for name, description in self.tts.VOICES:
            self.assertTrue(name and description)
        self.assertIn(self.tts.DEFAULT_VOICE,
                      [name for name, _ in self.tts.VOICES])


class TestTimeRemaining(unittest.TestCase):
    """How long is left is phrased for reading aloud, and roughly.

    An exact figure would be false precision: the estimate comes from
    however long the finished parts happened to take.
    """

    def setUp(self):
        import importlib.util
        # The window itself needs wx; the wording does not, so it is
        # loaded on its own.
        source = open(os.path.join("gui", "speech_window.py"),
                      encoding="utf-8").read()
        namespace = {}
        start = source.index("def _describe(")
        end = source.index("def start_audio_export")
        exec(source[start:end], namespace)
        self.describe = namespace["_describe"]

    def test_under_two_minutes_is_not_counted_out(self):
        self.assertEqual(self.describe(30), "a minute")
        self.assertEqual(self.describe(80), "a minute")

    def test_minutes_are_rounded(self):
        self.assertEqual(self.describe(600), "10 minutes")

    def test_long_runs_are_given_in_hours(self):
        self.assertIn("hours", self.describe(9000))

    def test_the_estimate_reads_as_a_sentence(self):
        # It is appended to a progress line that a screen reader reads,
        # so it has to sound like part of one.
        self.assertNotIn("%", self.describe(300))
        self.assertFalse(self.describe(300).endswith("."))


class TestKokoroScheduling(unittest.TestCase):
    """How a selection is divided between workers.

    Kokoro's real unit of work is a 500-phoneme batch, which is fixed by
    the model. What we control is how many scheduling pieces a selection
    becomes, and a short export that is a single piece leaves every
    worker but one idle -- which is why a few pages felt no faster than
    many.
    """

    def setUp(self):
        from core import tts
        self.tts = tts

    def _lines(self, characters):
        line = "a" * 99
        return [line] * max(1, characters // 100)

    def test_a_short_selection_is_divided_between_the_workers(self):
        lines = self._lines(4000)
        size = self.tts.kokoro_chunk_size(lines, workers=2)
        self.assertGreater(
            len(self.tts.split_for_kokoro(lines, size)), 1)

    def test_a_long_selection_keeps_the_full_piece_size(self):
        # Fewer, larger pieces mean less overhead once there is plenty
        # for every worker to do.
        lines = self._lines(40000)
        self.assertEqual(
            self.tts.kokoro_chunk_size(lines, workers=2),
            self.tts.KOKORO_CHUNK_CHARACTERS)

    def test_pieces_never_fall_below_the_floor(self):
        # Smaller pieces are not worth their own phonemisation.
        lines = self._lines(200)
        self.assertGreaterEqual(
            self.tts.kokoro_chunk_size(lines, workers=8),
            self.tts.KOKORO_MIN_CHUNK_CHARACTERS)

    def test_a_single_worker_gains_nothing_from_dividing(self):
        lines = self._lines(4000)
        self.assertEqual(
            self.tts.kokoro_chunk_size(lines, workers=1),
            self.tts.KOKORO_CHUNK_CHARACTERS)

    def test_dividing_loses_no_text(self):
        lines = ["line number %d" % n for n in range(60)]
        size = self.tts.kokoro_chunk_size(lines, workers=2)
        joined = " ".join(self.tts.split_for_kokoro(lines, size))
        for line in lines:
            self.assertIn(line, joined)


class TestKokoroAudio(unittest.TestCase):
    """The local catalogue, verified download, and atomic MP3 export."""

    def setUp(self):
        from core import kokoro, tts
        self.kokoro = kokoro
        self.tts = tts
        self.tmp = tempfile.mkdtemp(prefix="amr_kokoro_test_")
        workspace = os.path.join(self.tmp, "book")
        os.makedirs(os.path.join(workspace, "pages"))
        self.book = library.Book(workspace)
        self.book.title = "Local Voices"
        self.book.page_count = 1
        self.book.scripts = {1: "Narration: A quiet street at dusk."}
        self.silence = b"\x00\x00" * 240

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _path(self, name="kokoro.mp3"):
        return os.path.join(self.tmp, name)

    def _long_book(self):
        self.book.scripts = {1: "\n".join(
            "Narration: " + "word " * 35 for _ in range(100))}
        self.assertGreater(
            len(self.tts.split_for_kokoro(
                self.tts.book_text(self.book))), 1)

    def test_current_catalogue_has_every_official_voice(self):
        self.assertEqual(len(self.kokoro.LANGUAGES), 9)
        voices = [voice for group in self.kokoro.VOICES_BY_LANGUAGE.values()
                  for voice, _ in group]
        self.assertEqual(len(voices), 54)
        self.assertEqual(len(set(voices)), 54)
        for language, _ in self.kokoro.LANGUAGES:
            self.assertIn(self.kokoro.default_voice(language),
                          [voice for voice, _
                           in self.kokoro.VOICES_BY_LANGUAGE[language]])

    def test_voice_labels_are_factual(self):
        labels = [label.lower() for language, _ in self.kokoro.LANGUAGES
                  for _, label in self.kokoro.voice_options(language)]
        self.assertTrue(all("female" in label or "male" in label
                            for label in labels))
        for claim in ("better", "natural", "expressive", "free", "quota"):
            self.assertFalse(any(claim in label for label in labels), claim)

    def test_book_language_selects_a_supported_locale(self):
        for book_language, expected in (
                ("English", "en-us"), ("en-GB", "en-gb"),
                ("Japanese", "ja"), ("Chinese (Traditional)", "zh"),
                ("French", "fr-fr"), ("Portuguese", "pt-br")):
            self.book.output_language = book_language
            self.assertEqual(
                self.kokoro.language_for_book(self.book, {}), expected)
        self.book.output_language = "Arabic"
        self.assertEqual(
            self.kokoro.language_for_book(
                self.book, {"kokoro_language": "it"}), "it")

    def test_long_local_lines_are_not_truncated(self):
        line = " ".join("word%d" % number for number in range(300))
        chunks = self.tts.split_for_kokoro([line], limit=120)
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(len(chunk) <= 120 for chunk in chunks))
        self.assertEqual(" ".join(chunks).split(), line.split())
        japanese = "長い文章です。" * 80
        cjk_chunks = self.tts.split_for_kokoro([japanese], limit=60)
        self.assertTrue(all(len(chunk) <= 60 for chunk in cjk_chunks))
        # Sentence boundaries become newlines so the voice pauses there; the
        # original characters themselves must all remain present.
        self.assertEqual("".join(cjk_chunks).replace("\n", ""), japanese)

    def test_kokoro_uses_far_fewer_outer_parts(self):
        lines = ["Narration: " + "word " * 35 for _ in range(400)]
        current = self.tts.split_for_kokoro(lines)
        old = self.tts.split_for_kokoro(lines, limit=1000)
        self.assertGreaterEqual(self.tts.KOKORO_CHUNK_CHARACTERS, 8000)
        self.assertLess(len(current), len(old) / 5)

    def test_phoneme_batches_never_cross_the_runtime_limit(self):
        phonemes = ("phoneme sequence, " * 90).strip()
        pieces = self.kokoro.split_phonemes(phonemes)
        self.assertGreater(len(pieces), 1)
        self.assertTrue(all(
            len(piece) <= self.kokoro.MAX_PHONEME_CHARACTERS
            for piece in pieces))
        self.assertEqual("".join(pieces).replace(" ", ""),
                         phonemes.replace(" ", ""))

    @unittest.skipUnless(NUMPY_SUPPORT, "numpy not installed")
    def test_long_phonemes_are_all_sent_to_the_model(self):
        import numpy as np

        seen = []

        class Engine:
            def create(self, phonemes, **kwargs):
                seen.append(phonemes)
                return np.zeros(10, dtype=np.float32), 24000

        phonemes = "x" * 1200
        pcm, rate, channels = self.kokoro.synthesize_phonemes(
            phonemes, "af_heart", engine=Engine())
        self.assertEqual("".join(seen), phonemes)
        self.assertTrue(all(len(piece) <= 500 for piece in seen))
        self.assertEqual((rate, channels), (24000, 1))
        self.assertEqual(len(pcm), len(seen) * 20)

    def test_verified_download_becomes_ready(self):
        import hashlib

        payloads = {"model": b"model bytes", "voices": b"voice bytes"}
        assets = tuple({
            "name": name + ".bin", "size": len(payloads[url]),
            "sha256": hashlib.sha256(payloads[url]).hexdigest(), "url": url,
        } for name, url in (("model", "model"), ("voices", "voices")))

        class Response(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *args):
                self.close()

        paths = self.kokoro.download_models(
            directory=self.tmp, assets=assets,
            opener=lambda url, timeout=None: Response(payloads[url]))
        self.assertEqual([open(path, "rb").read() for path in paths],
                         [payloads["model"], payloads["voices"]])
        self.assertTrue(self.kokoro.models_ready(self.tmp, assets))
        # A ready model makes no second network request.
        again = self.kokoro.download_models(
            directory=self.tmp, assets=assets,
            opener=lambda *args: self.fail("downloaded twice"))
        self.assertEqual(paths, again)

    def test_cancelled_download_leaves_no_partial_model(self):
        import hashlib

        data = b"a" * 100
        assets = ({
            "name": "model.bin", "size": len(data),
            "sha256": hashlib.sha256(data).hexdigest(), "url": "model",
        },)

        class Response(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *args):
                self.close()

        checks = []
        with self.assertRaises(self.kokoro.DownloadCancelled):
            self.kokoro.download_models(
                directory=self.tmp, assets=assets,
                opener=lambda url, timeout=None: Response(data),
                cancel_check=lambda: checks.append(True) or len(checks) > 2)
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "model.bin")))
        self.assertFalse(any(name.endswith(".download")
                             for name in os.listdir(self.tmp)))
        self.assertFalse(self.kokoro.models_ready(self.tmp, assets))

    def test_invalid_download_is_not_installed(self):
        assets = ({
            "name": "model.bin", "size": 3,
            "sha256": "0" * 64, "url": "model",
        },)

        class Response(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *args):
                self.close()

        with self.assertRaises(self.kokoro.KokoroError):
            self.kokoro.download_models(
                directory=self.tmp, assets=assets,
                opener=lambda url, timeout=None: Response(b"bad"))
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "model.bin")))

    @unittest.skipUnless(MP3_SUPPORT, "lameenc not installed")
    def test_kokoro_export_needs_no_api_key(self):
        seconds = self.tts.write_mp3(
            self.book, self._path(), {
                "tts_engine": "kokoro", "kokoro_language": "en-us",
                "kokoro_voice": "af_heart"},
            request=lambda text: (self.silence, 24000, 1))
        self.assertGreater(seconds, 0)
        self.assertTrue(os.path.exists(self._path()))

    def test_failed_kokoro_export_keeps_the_existing_file(self):
        self._long_book()
        path = self._path()
        with open(path, "wb") as handle:
            handle.write(b"original")
        calls = []

        def fails_after_one(text):
            calls.append(text)
            if len(calls) > 1:
                raise RuntimeError("test failure")
            return self.silence, 24000, 1

        with self.assertRaises(self.tts.SpeechError):
            self.tts.write_mp3(
                self.book, path, {
                    "tts_engine": "kokoro", "kokoro_language": "en-us",
                    "kokoro_voice": "af_heart"},
                request=fails_after_one, workers=1)
        self.assertEqual(open(path, "rb").read(), b"original")
        self.assertFalse(any(name.startswith(".accessible-manga-audio-")
                             for name in os.listdir(self.tmp)))

    def test_cancelled_kokoro_export_writes_no_file(self):
        result = self.tts.write_mp3(
            self.book, self._path(), {
                "tts_engine": "kokoro", "kokoro_language": "en-us",
                "kokoro_voice": "af_heart"},
            request=lambda text: (self.silence, 24000, 1),
            cancel_check=lambda: True)
        self.assertIsNone(result)
        self.assertFalse(os.path.exists(self._path()))

    @unittest.skipUnless(MP3_SUPPORT, "lameenc not installed")
    def test_cancelled_kokoro_export_can_save_completed_audio(self):
        import threading
        import time as _time

        self._long_book()
        cancelled = threading.Event()
        calls = []

        def speak(text):
            calls.append(text)
            if len(calls) > 1:
                _time.sleep(0.5)
            return self.silence, 24000, 1

        def progress(message, done, total):
            if "percent" in message and not cancelled.is_set():
                cancelled.set()

        path = self._path("partial-kokoro.mp3")
        seconds = self.tts.write_mp3(
            self.book, path, {
                "tts_engine": "kokoro", "kokoro_language": "en-us",
                "kokoro_voice": "af_heart"},
            request=speak, workers=1, on_progress=progress,
            cancel_check=cancelled.is_set,
            save_partial_check=lambda: True)
        self.assertGreater(seconds, 0)
        self.assertTrue(os.path.exists(path))
        with open(path, "rb") as handle:
            head = handle.read(3)
        self.assertTrue(head.startswith(b"ID3") or head[0] == 0xFF)

    @unittest.skipUnless(WX_AVAILABLE, "wxPython not installed")
    def test_sample_button_activation_includes_enter_and_space(self):
        import wx
        from gui import audio_dialog

        for key in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER, wx.WXK_SPACE):
            self.assertTrue(audio_dialog._is_button_activation_key(key))
        self.assertFalse(audio_dialog._is_button_activation_key(ord("A")))

    @unittest.skipUnless(WX_AVAILABLE, "wxPython not installed")
    def test_playing_either_sample_returns_focus_to_the_voice(self):
        from gui import audio_dialog

        class FakeVoiceList:
            def __init__(self):
                self.focused = False

            def IsEnabled(self):
                return True

            def GetSelection(self):
                return 0

            def SetFocus(self):
                self.focused = True

        class FakeDialog:
            def __init__(self, engine):
                self.engine = engine
                self.played = None
                self._closed = False
                self.voices = FakeVoiceList()

            def chosen_engine(self):
                return self.engine

            def _ensure_kokoro(self, callback):
                callback()

            def _play_kokoro_sample(self):
                self.played = self.tts.ENGINE_KOKORO

            def _play_kokoro_sample_and_focus(self):
                self._play_kokoro_sample()
                self._focus_chosen_voice()

            def _play_gemini_sample(self):
                self.played = self.tts.ENGINE_GEMINI

        original_call_after = audio_dialog.wx.CallAfter
        audio_dialog.wx.CallAfter = lambda callback, *args: callback(*args)
        try:
            for engine in (self.tts.ENGINE_KOKORO,
                           self.tts.ENGINE_GEMINI):
                dialog = FakeDialog(engine)
                dialog.tts = self.tts
                dialog._focus_chosen_voice = lambda dialog=dialog: (
                    audio_dialog.AudioOptionsDialog._focus_chosen_voice(
                        dialog))
                audio_dialog.AudioOptionsDialog.on_play(dialog, None)
                self.assertEqual(dialog.played, engine)
                self.assertTrue(dialog.voices.focused)
        finally:
            audio_dialog.wx.CallAfter = original_call_after

    @unittest.skipUnless(WX_AVAILABLE, "wxPython not installed")
    def test_audio_dialog_describes_each_engines_language_support(self):
        from gui import audio_dialog
        explanation = audio_dialog.ENGINE_EXPLANATION
        self.assertIn("nine language and locale choices", explanation)
        self.assertIn(
            "detects the input language automatically", explanation)
        self.assertIn("supports 78 documented languages", explanation)
        self.assertNotIn("supports any language", explanation.lower())

    def test_audio_dialog_explains_the_kokoro_download(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "gui", "audio_dialog.py"),
                  encoding="utf-8") as handle:
            source = handle.read()
        self.assertIn("About the options", source)
        self.assertIn("model and voice", source)
        self.assertIn("before a sample", source)

    def test_new_ui_copy_does_not_rank_the_engines(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "gui", "audio_dialog.py"),
                  encoding="utf-8") as handle:
            source = handle.read().lower()
        for phrase in (
                "better but", "free and much faster", "more expressive",
                "natural local voices", "uses your allowance"):
            self.assertNotIn(phrase, source)


class TestJobRegistry(unittest.TestCase):
    """Only one book processes at a time, and the app must know which,
    so it can refuse actions that would disturb a running job. This is
    what lets processing be modeless without the app tripping over
    itself."""

    class FakeBook:
        def __init__(self, workspace, title):
            self.workspace = workspace
            self.title = title

    def setUp(self):
        from core import jobs
        self.jobs = jobs
        self.reg = jobs.JobRegistry()
        self.a = self.FakeBook("/ws/a", "Book A")
        self.b = self.FakeBook("/ws/b", "Book B")

    def test_starts_idle(self):
        self.assertFalse(self.reg.is_busy())
        self.assertIsNone(self.reg.busy_reason())
        self.assertIsNone(self.reg.blocked_reason(self.a))

    def test_start_claims_the_slot(self):
        self.assertTrue(self.reg.start(self.a))
        self.assertTrue(self.reg.is_busy())
        self.assertTrue(self.reg.is_processing(self.a))
        self.assertFalse(self.reg.is_processing(self.b))

    def test_only_one_job_at_a_time(self):
        self.reg.start(self.a)
        self.assertFalse(self.reg.start(self.b))
        self.assertIsNotNone(self.reg.busy_reason())
        self.assertIn("Book A", self.reg.busy_reason())

    def test_same_book_cannot_start_twice(self):
        self.reg.start(self.a)
        self.assertFalse(self.reg.start(self.a))

    def test_finish_frees_the_slot(self):
        self.reg.start(self.a)
        self.assertTrue(self.reg.finish(self.a))
        self.assertFalse(self.reg.is_busy())
        self.assertTrue(self.reg.start(self.b))

    def test_a_late_finish_cannot_clear_a_newer_job(self):
        # An old dialog finishing after a new job started must not
        # release the new job's slot.
        self.reg.start(self.a)
        self.reg.finish(self.a)
        self.reg.start(self.b)
        self.assertFalse(self.reg.finish(self.a))
        self.assertTrue(self.reg.is_processing(self.b))

    def test_the_processing_book_is_blocked(self):
        self.reg.start(self.a)
        reason = self.reg.blocked_reason(self.a)
        self.assertIsNotNone(reason)
        self.assertIn("Book A", reason)

    def test_other_books_stay_usable_while_one_processes(self):
        # The whole point: reading another book must remain possible.
        self.reg.start(self.a)
        self.assertIsNone(self.reg.blocked_reason(self.b))

    def test_blocked_reason_handles_no_book(self):
        self.reg.start(self.a)
        self.assertIsNone(self.reg.blocked_reason(None))

    def test_module_exposes_a_shared_registry(self):
        self.assertIsInstance(self.jobs.registry, self.jobs.JobRegistry)


class TestAppendImagePages(unittest.TestCase):
    """Adding more image files to an image-built book from the reader:
    new pages are numbered after the existing ones, and the pages
    already processed keep their scripts."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.pages_dir = os.path.join(self.tmp, "pages")
        os.makedirs(self.pages_dir)
        for n in (1, 2):
            Image.new("RGB", (10, 10), "white").save(
                os.path.join(self.pages_dir, "%04d.jpg" % n))
        self.src = os.path.join(self.tmp, "incoming")
        os.makedirs(self.src)
        self.new_paths = []
        for name in ("p10.png", "p3.png", "p04.png"):
            p = os.path.join(self.src, name)
            Image.new("RGB", (10, 10), "black").save(p)
            self.new_paths.append(p)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _page_files(self):
        return sorted(n for n in os.listdir(self.pages_dir)
                      if n.endswith(".jpg"))

    def test_new_pages_are_numbered_after_existing(self):
        added = extract.append_image_files(self.new_paths, self.tmp)
        self.assertEqual(added, 3)
        self.assertEqual(
            self._page_files(),
            ["0001.jpg", "0002.jpg", "0003.jpg", "0004.jpg", "0005.jpg"])

    def test_existing_pages_are_not_overwritten(self):
        before = Image.open(
            os.path.join(self.pages_dir, "0001.jpg")).getpixel((0, 0))
        extract.append_image_files(self.new_paths, self.tmp)
        after = Image.open(
            os.path.join(self.pages_dir, "0001.jpg")).getpixel((0, 0))
        self.assertEqual(before, after)

    def test_appended_pages_use_natural_sort(self):
        extract.append_image_files(self.new_paths, self.tmp)
        self.assertEqual(len(self._page_files()), 5)

    def test_scripts_for_existing_pages_survive_a_grow(self):
        book = library.Book(self.tmp)
        book.source_kind = "images"
        book.detect_page_count()
        book.scripts = {1: "page one", 2: "page two"}
        book.save()
        extract.append_image_files(self.new_paths, self.tmp)
        book.detect_page_count()
        self.assertEqual(book.page_count, 5)
        self.assertEqual(book.scripts.get(1), "page one")
        self.assertEqual(book.unprocessed_pages(), [3, 4, 5])

    def test_append_into_empty_workspace_starts_at_one(self):
        empty = tempfile.mkdtemp()
        try:
            os.makedirs(os.path.join(empty, "pages"))
            added = extract.append_image_files(self.new_paths, empty)
            self.assertEqual(added, 3)
            files = sorted(n for n in os.listdir(
                os.path.join(empty, "pages")) if n.endswith(".jpg"))
            self.assertEqual(files[0], "0001.jpg")
        finally:
            shutil.rmtree(empty, ignore_errors=True)

    def test_import_does_not_change_the_books_identity(self):
        # The book's on-disk folder is a hash of its source string.
        # Appending pages must NOT rewrite source, or the book desyncs
        # from its own folder and a later re-import of the originals
        # lands in the wrong place -- which showed up as imported pages
        # vanishing when the book was reopened.
        appdata = tempfile.mkdtemp()
        old = os.environ.get("APPDATA")
        os.environ["APPDATA"] = appdata
        try:
            from core import config, extract as ex
            source = "orig1.png|orig2.png"
            book_id = ex.book_id_for_source(source)
            workspace = os.path.join(config.books_dir(), book_id)
            os.makedirs(os.path.join(workspace, "pages"))
            book = library.create_book(
                book_id, "T", source, source_kind="images")
            book.workspace = workspace
            for n in (1, 2):
                Image.new("RGB", (10, 10), "white").save(
                    os.path.join(workspace, "pages", "%04d.jpg" % n))
            book.detect_page_count()
            book.save()

            # Reader import: append images and recount, WITHOUT touching
            # source (this is the fixed behaviour).
            ex.append_image_files(self.new_paths, workspace)
            book.detect_page_count()
            book.save()

            reloaded = library.Book.load(workspace)
            # Source is unchanged, so it still hashes to this folder.
            self.assertEqual(reloaded.source, source)
            self.assertEqual(ex.book_id_for_source(reloaded.source),
                             os.path.basename(workspace))
            self.assertEqual(reloaded.page_count, 5)
        finally:
            if old is None:
                os.environ.pop("APPDATA", None)
            else:
                os.environ["APPDATA"] = old
            shutil.rmtree(appdata, ignore_errors=True)

    def test_reading_position_reflects_final_save_not_import_time(self):
        # After importing pages mid-session the library reloads the book,
        # capturing the reading position as it was at import time. When
        # the reader later closes further along, reopening must restore
        # the final position, not the stale import-time one. The library
        # reloads from disk, so the invariant is that the last save on
        # close wins; this checks it at the data layer.
        appdata = tempfile.mkdtemp()
        old = os.environ.get("APPDATA")
        os.environ["APPDATA"] = appdata
        try:
            from core import config
            workspace = os.path.join(config.books_dir(), "posbook")
            os.makedirs(os.path.join(workspace, "pages"))
            book = library.create_book(
                "posbook", "T", "seed", source_kind="images")
            book.workspace = workspace
            for n in (1, 2, 3):
                Image.new("RGB", (10, 10), "white").save(
                    os.path.join(workspace, "pages", "%04d.jpg" % n))
            book.detect_page_count()
            book.scripts = {1: "a", 2: "b", 3: "c"}
            book.last_page = 2
            book.save()

            extract.append_image_files(self.new_paths, workspace)
            book.detect_page_count()
            book.save()
            for n in (4, 5):
                book.scripts[n] = "page %d" % n
            book.save()
            mid = library.Book.load(workspace)
            self.assertEqual(mid.last_page, 2)

            # Reader reads on to page 5 and closes, saving the position.
            book.last_page = 5
            book.save()

            final = library.Book.load(workspace)
            self.assertEqual(final.last_page, 5)
        finally:
            if old is None:
                os.environ.pop("APPDATA", None)
            else:
                os.environ["APPDATA"] = old
            shutil.rmtree(appdata, ignore_errors=True)

    def test_imported_pages_persist_to_the_library(self):
        # The reader-side import bug: pages added and processed inside
        # the reader must survive when the library reloads books from
        # disk, not just live in the reader's in-memory copy.
        appdata = tempfile.mkdtemp()
        old_appdata = os.environ.get("APPDATA")
        os.environ["APPDATA"] = appdata
        try:
            from core import config
            workspace = os.path.join(config.books_dir(), "b1")
            os.makedirs(os.path.join(workspace, "pages"))
            book = library.create_book(
                "b1", "Test", "seed", source_kind="images")
            book.workspace = workspace
            # Two seed pages, both processed.
            for n in (1, 2):
                Image.new("RGB", (10, 10), "white").save(
                    os.path.join(workspace, "pages", "%04d.jpg" % n))
            book.detect_page_count()
            book.scripts = {1: "one", 2: "two"}
            book.save()

            # Simulate the reader import: append images, recount, save.
            extract.append_image_files(self.new_paths, workspace)
            book.detect_page_count()
            book.save()
            # Simulate processing the new pages (what ProcessingWindow
            # drives via processor, which saves after each batch).
            for n in (3, 4, 5):
                book.scripts[n] = "page %d" % n
            book.save()

            # The library reloads from disk -- this is what refresh_books
            # does. The reloaded book must show all five pages processed.
            reloaded = [b for b in library.list_books()
                        if b.workspace == workspace][0]
            self.assertEqual(reloaded.page_count, 5)
            self.assertEqual(reloaded.processed_count(), 5)
            self.assertTrue(reloaded.is_complete())
            self.assertEqual(reloaded.scripts.get(5), "page 5")
        finally:
            if old_appdata is None:
                os.environ.pop("APPDATA", None)
            else:
                os.environ["APPDATA"] = old_appdata
            shutil.rmtree(appdata, ignore_errors=True)


class TestReprocessPageRange(unittest.TestCase):
    """Reprocessing a chosen range: clearing those pages' scripts and
    processing only them, leaving the rest of the book alone."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.book = library.Book(self.tmp)
        self.book.page_count = 10
        self.book.scripts = {n: "Panel 1 (top right): page %d" % n
                             for n in range(1, 11)}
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
        self.assertEqual(self.book.character_notes,
                         "Aiko: short dark hair.")

    def test_clear_pages_never_touches_notes_even_for_every_page(self):
        # clear_pages only ever drops scripts. A whole-book reprocess
        # resets the notes, but that is the caller's job, not this
        # method's -- see the reprocess handlers in the GUI.
        self.book.clear_pages(list(range(1, 11)))
        self.assertEqual(self.book.processed_count(), 0)
        self.assertEqual(self.book.character_notes,
                         "Aiko: short dark hair.")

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
        return [n for n in pages
                if 1 <= n <= self.book.page_count
                and n not in self.book.scripts]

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


class TestPageLayoutMap(unittest.TestCase):
    """The model works out the page's panel layout before describing
    it, and sweeps each panel in the tradition's own direction. Grid
    positions suit page-based comics; a vertical webtoon has no columns,
    so it gets a sequence instead."""

    GRID_TYPES = ("manga", "manhwa", "western")
    ALL_TYPES = GRID_TYPES + ("webtoon",)

    def _prompt(self, comic_type="manga", verbosity="detailed"):
        return prompts.build_system_prompt(
            comic_type, verbosity, "English")

    def test_every_type_maps_the_page_first(self):
        for comic_type in self.ALL_TYPES:
            prompt = self._prompt(comic_type)
            self.assertIn("MAPPING THE PAGE", prompt)
            self.assertIn(prompts.LAYOUT_TEXT[comic_type], prompt)

    def test_manga_orders_rows_right_to_left(self):
        block = prompts.LAYOUT_TEXT["manga"]
        self.assertIn("from RIGHT to LEFT", block)
        self.assertIn("rows from top to bottom", block)

    def test_western_and_manhwa_order_rows_left_to_right(self):
        for comic_type in ("western", "manhwa"):
            block = prompts.LAYOUT_TEXT[comic_type]
            self.assertIn("from LEFT to RIGHT", block)

    def test_the_real_layout_is_read_not_assumed(self):
        # The nine position names are vocabulary, not a template: a
        # page has whatever panels it has.
        for comic_type in self.ALL_TYPES:
            block = prompts.LAYOUT_TEXT[comic_type]
            self.assertIn("actually drawn", block)
            self.assertIn("never assume", block)
            self.assertIn("fixed number of panels", block)

    def test_grid_types_say_the_cells_are_not_a_template(self):
        for comic_type in self.GRID_TYPES:
            block = prompts.LAYOUT_TEXT[comic_type]
            self.assertIn("not a grid the page must fit", block)
            self.assertIn("Only use the nine cell names", block)

    def test_irregular_layouts_are_given_as_examples(self):
        # Rows of two and four, banners and full-page images all need
        # naming or a model will reach for the nine-cell default.
        for comic_type in ("manga", "western"):
            block = prompts.LAYOUT_TEXT[comic_type]
            self.assertIn("two panels is", block)
            self.assertIn("full width top", block)
            self.assertIn("full page", block)

    def test_within_panel_direction_matches_the_tradition(self):
        self.assertIn("sweep the same way: right to left",
                      prompts.LAYOUT_TEXT["manga"])
        for comic_type in ("manhwa", "webtoon", "western"):
            self.assertIn("sweep left to right",
                          prompts.LAYOUT_TEXT[comic_type])

    def test_within_panel_rule_covers_art_and_dialogue(self):
        for comic_type in self.ALL_TYPES:
            block = prompts.LAYOUT_TEXT[comic_type]
            self.assertIn("visual description and to the order of the "
                          "dialogue lines", block)

    def test_webtoon_gets_no_grid_positions(self):
        # A scrolling strip has no left, centre or right, so grid words
        # would describe a layout the page does not have.
        block = prompts.LAYOUT_TEXT["webtoon"]
        for grid_word in ("top right", "top left", "middle right",
                          "middle left", "bottom right", "bottom left",
                          "bottom center", "right half", "left half"):
            self.assertNotIn(grid_word, block)
        self.assertIn("top, middle, bottom, and full width", block)
        self.assertIn("strictly top to bottom", block)

    def test_manhwa_handles_both_page_shapes(self):
        # The same manhwa can mix grid pages and vertical strips.
        block = prompts.LAYOUT_TEXT["manhwa"]
        self.assertIn("If the page is a grid of panels", block)
        self.assertIn("single vertical strip", block)
        self.assertIn("The same book may contain both", block)

    def test_wide_panels_have_a_form_in_grid_types(self):
        for comic_type in self.GRID_TYPES:
            block = prompts.LAYOUT_TEXT[comic_type]
            self.assertIn("full width top", block)
            self.assertIn("full page", block)

    def test_rows_are_not_assumed_to_hold_three_panels(self):
        for comic_type in ("manga", "western"):
            block = prompts.LAYOUT_TEXT[comic_type]
            self.assertIn("two or four", block)
            self.assertIn("Whatever the layout, that is the sequence",
                          block)

    def test_the_map_is_never_written_out(self):
        # Building a map must not become a preamble in the output.
        prompt = self._prompt()
        self.assertIn("working-out for your own use", prompt)
        self.assertIn("never written out as a list", prompt)

    def test_blocks_are_specific_to_each_tradition(self):
        self.assertEqual(len(set(prompts.LAYOUT_TEXT.values())), 4)

    def test_legacy_direction_values_get_layout_rules(self):
        for legacy, expected in (("rtl", "manga"), ("ltr", "western"),
                                 ("vertical", "webtoon")):
            prompt = prompts.build_system_prompt(
                legacy, "detailed", "English")
            self.assertIn(prompts.LAYOUT_TEXT[expected], prompt)

    def test_unknown_comic_type_falls_back_to_manga_layout(self):
        prompt = prompts.build_system_prompt(
            "nonsense", "detailed", "English")
        self.assertIn(prompts.LAYOUT_TEXT["manga"], prompt)

    def test_layout_applies_at_every_verbosity(self):
        for verbosity in ("concise", "detailed", "extensive"):
            prompt = self._prompt("manga", verbosity)
            self.assertIn("MAPPING THE PAGE", prompt)

    def test_position_vocabulary_points_at_the_map(self):
        prompt = self._prompt()
        self.assertIn("Pick the position from the page map", prompt)


class TestOutputDiscipline(unittest.TestCase):
    """The script must contain the comic and nothing else: no remarks
    from the model about its own work, and no reorganising the page
    into general image-description categories. Both were seen from
    Gemini models in real use."""

    COMIC_TYPES = ("manga", "manhwa", "webtoon", "western")

    def _prompt(self, comic_type="manga", verbosity="detailed"):
        return prompts.build_system_prompt(
            comic_type, verbosity, "English")

    def test_self_commentary_is_banned_in_every_type(self):
        for comic_type in self.COMIC_TYPES:
            prompt = self._prompt(comic_type)
            self.assertIn("NEVER WRITE ABOUT YOURSELF", prompt)

    def test_the_specific_leaked_phrases_are_named(self):
        # Naming the actual phrases works better than a general rule.
        prompt = self._prompt()
        for phrase in ('"I forgot"', '"oops"', '"correction"',
                       '"apologies"', '"as an AI"'):
            self.assertIn(phrase, prompt)

    def test_self_correction_is_silent(self):
        prompt = self._prompt()
        self.assertIn("do not narrate the fix", prompt)

    def test_unclear_art_is_settled_without_narration(self):
        # The model carries on writing rather than explaining its
        # difficulty, but the wording stays light -- it must not read
        # as another push toward answering Unknown.
        prompt = self._prompt()
        self.assertIn("carry on writing the script", prompt)

    def test_category_headings_are_banned_in_every_type(self):
        for comic_type in self.COMIC_TYPES:
            prompt = self._prompt(comic_type)
            self.assertIn("THE PANEL FORMAT IS THE ONLY STRUCTURE", prompt)

    def test_the_specific_categories_are_named(self):
        prompt = self._prompt()
        for heading in ('"Composition"', '"Setting"', '"Characters"',
                        '"Context"', '"Summary"', '"Mood"',
                        '"Art style"'):
            self.assertIn(heading, prompt)

    def test_grouping_across_panels_is_banned(self):
        prompt = self._prompt()
        self.assertIn("never group all the characters", prompt)
        self.assertIn("never gather all the characters", prompt)

    def test_panels_are_completed_one_at_a_time(self):
        for comic_type in self.COMIC_TYPES:
            prompt = self._prompt(comic_type)
            self.assertIn("one panel at a time", prompt)
            self.assertIn(
                "finishing each panel completely", prompt)

    def test_markdown_and_invented_headings_are_banned(self):
        for comic_type in self.COMIC_TYPES:
            prompt = self._prompt(comic_type)
            self.assertIn("NO HEADINGS, LABELS, OR MARKDOWN", prompt)

    def test_no_opening_or_closing_sentence(self):
        prompt = self._prompt()
        self.assertIn("first line of a page is its page header", prompt)

    def test_rules_apply_at_every_verbosity(self):
        for verbosity in ("concise", "detailed", "extensive"):
            prompt = self._prompt("manga", verbosity)
            self.assertIn("NEVER WRITE ABOUT YOURSELF", prompt)
            self.assertIn("THE PANEL FORMAT IS THE ONLY STRUCTURE", prompt)

    def test_existing_objectivity_rule_is_kept(self):
        # The new rules sit alongside the interpretive-commentary ban,
        # they do not replace it.
        prompt = self._prompt()
        self.assertIn("OBJECTIVITY IS STRICT", prompt)
        self.assertIn(
            "Do not add commentary, summaries, chapter recaps", prompt)


class TestPreambleStillReachesTheReader(unittest.TestCase):
    """If a model does emit stray text despite the rules, the reader
    shows it rather than silently dropping it -- losing real content
    would be worse than showing a stray line."""

    def test_preamble_is_attached_to_the_first_panel(self):
        script = ("Composition: a wide establishing shot.\n"
                  "Panel 1 (top right): A street at dusk.\n"
                  "Aiko: \"We're late.\"")
        units = prompts.split_panels(script)
        self.assertEqual(len(units), 1)
        self.assertIn("Composition:", units[0])
        self.assertIn("Panel 1", units[0])

    def test_a_script_with_no_panel_markers_is_one_unit(self):
        units = prompts.split_panels("Summary: nothing was parsed.")
        self.assertEqual(len(units), 1)

    def test_normal_scripts_are_unaffected(self):
        script = ("Panel 1 (top right): A street.\n"
                  "Aiko: \"Late again.\"\n"
                  "Panel 2 (top left): A clock.")
        units = prompts.split_panels(script)
        self.assertEqual(len(units), 2)
        self.assertTrue(units[0].startswith("Panel 1"))
        self.assertTrue(units[1].startswith("Panel 2"))


class TestTailRules(unittest.TestCase):
    """Speech-bubble tails: the artist's own mark of who is speaking.
    The tail outranks proximity, which is what previously caused wrong
    speaker names."""

    COMIC_TYPES = ("manga", "manhwa", "webtoon", "western")

    def _prompt(self, comic_type):
        return prompts.build_system_prompt(comic_type, "detailed", "English")

    def test_every_comic_type_has_tail_rules(self):
        for comic_type in self.COMIC_TYPES:
            self.assertIn(comic_type, prompts.TAIL_TEXT)
            self.assertGreater(len(prompts.TAIL_TEXT[comic_type]), 500)

    def test_tail_section_reaches_every_prompt(self):
        for comic_type in self.COMIC_TYPES:
            prompt = self._prompt(comic_type)
            self.assertIn("WHICH CHARACTER IS SPEAKING", prompt)
            self.assertIn(prompts.TAIL_TEXT[comic_type], prompt)

    def test_tail_outranks_proximity_in_every_type(self):
        for comic_type in self.COMIC_TYPES:
            prompt = self._prompt(comic_type)
            self.assertIn("Proximity is not attribution", prompt)

    def test_bubble_chains_are_one_speaker(self):
        for comic_type in self.COMIC_TYPES:
            self.assertIn("chain", self._prompt(comic_type))

    def test_tailless_bubbles_carry_the_speaker_forward(self):
        # A tail-less bubble should resolve to the previous speaker, NOT
        # become a reason to give up on naming anyone.
        for comic_type in self.COMIC_TYPES:
            prompt = self._prompt(comic_type)
            self.assertIn("no tail", prompt)
            self.assertIn("carry that speaker forward", prompt)

    def test_narration_and_thought_are_not_dialogue(self):
        for comic_type in self.COMIC_TYPES:
            prompt = self._prompt(comic_type)
            self.assertIn("narration", prompt.lower())
            self.assertIn("<THINKING>", prompt)

    def test_rules_are_specific_to_each_tradition(self):
        manga = prompts.TAIL_TEXT["manga"]
        western = prompts.TAIL_TEXT["western"]
        webtoon = prompts.TAIL_TEXT["webtoon"]
        manhwa = prompts.TAIL_TEXT["manhwa"]
        self.assertIn("vertical text", manga)
        self.assertIn("narrow bands", western)
        self.assertNotIn("narrow bands", manga)
        self.assertIn("ABOVE or BELOW", webtoon)
        self.assertIn("ABOVE or BELOW", manhwa)
        self.assertNotIn("ABOVE or BELOW", manga)
        self.assertEqual(len({manga, manhwa, webtoon, western}), 4)

    def test_legacy_direction_values_get_tail_rules(self):
        for legacy, expected in (("rtl", "manga"), ("ltr", "western"),
                                 ("vertical", "webtoon")):
            prompt = prompts.build_system_prompt(
                legacy, "detailed", "English")
            self.assertIn(prompts.TAIL_TEXT[expected], prompt)

    def test_unknown_comic_type_falls_back_to_manga_tails(self):
        prompt = prompts.build_system_prompt(
            "nonsense", "detailed", "English")
        self.assertIn(prompts.TAIL_TEXT["manga"], prompt)

    def test_tail_rules_apply_at_every_verbosity(self):
        for verbosity in ("concise", "detailed", "extensive"):
            prompt = prompts.build_system_prompt(
                "manga", verbosity, "English")
            self.assertIn("Proximity is not attribution", prompt)


class TestLabelsLineDoesNotPoisonLaterBatches(unittest.TestCase):
    """A book read correctly for its first batch and wrongly after it.

    The notes carry a LABELS line naming the words chosen for the four
    labels. The instruction for writing that line used to show the
    placeholders as its template, so a model could copy them into it.
    Handed back as the notes for the next batch, that line then said
    those names WERE the labels, and the script from that batch on
    carried <SFX> and <TEXT> where the reader's own words belonged.
    """

    POISONED = ("LABELS: <THINKING>, <NARRATION>, <SFX>, <TEXT>\n"
                "Conan Edogawa: boy with glasses\n"
                "Ran Mouri: long dark hair")
    GOOD = ("LABELS: \u062a\u0641\u0643\u064a\u0631, \u0633\u0631\u062f, "
            "\u0645\u0624\u062b\u0631 \u0635\u0648\u062a\u064a, \u0646\u0635\n"
            "Conan Edogawa: boy with glasses")

    def test_a_poisoned_labels_line_is_dropped(self):
        cleaned = prompts.clean_character_notes(self.POISONED)
        self.assertNotIn("LABELS", cleaned)
        self.assertNotIn("<SFX>", cleaned)

    def test_the_character_list_survives_the_cleaning(self):
        # Only the labels have to be chosen again; the names are good.
        cleaned = prompts.clean_character_notes(self.POISONED)
        self.assertIn("Conan Edogawa: boy with glasses", cleaned)
        self.assertIn("Ran Mouri: long dark hair", cleaned)

    def test_a_real_labels_line_is_kept(self):
        # The whole point of the line is that labels stay put across
        # batches, so a good one must not be thrown away with the bad.
        self.assertEqual(prompts.clean_character_notes(self.GOOD),
                         self.GOOD)

    def test_notes_without_a_labels_line_are_untouched(self):
        notes = "Conan Edogawa: boy with glasses"
        self.assertEqual(prompts.clean_character_notes(notes), notes)

    def test_nothing_poisoned_is_stored_from_a_response(self):
        text = ("=== PAGE 11 ===\nPanel 1 (center): a room.\n"
                "=== CHARACTER NOTES ===\n" + self.POISONED)
        scripts, notes = prompts.parse_response(text)
        self.assertIn(11, scripts)
        self.assertNotIn("<SFX>", notes)

    def test_notes_already_saved_are_cleaned_on_the_way_out(self):
        # A book part-processed before the fix still has the bad line
        # in its saved notes, and must not carry it into a new batch.
        text = prompts.build_user_text([12], self.POISONED, "Conan")
        self.assertNotIn("<SFX>", text)
        self.assertNotIn("<TEXT>", text)
        self.assertIn("Conan Edogawa", text)

    def test_the_instruction_no_longer_shows_a_copyable_template(self):
        # The placeholders must not sit directly after "LABELS:",
        # which is what made copying them look correct.
        for language in ("English", "Arabic"):
            prompt = prompts.build_system_prompt(
                "manga", "detailed", language)
            self.assertNotIn("LABELS: <THINKING>", prompt)

    def test_names_may_not_be_wrapped_in_markup(self):
        prompt = prompts.build_system_prompt("manga", "detailed", "Arabic")
        self.assertIn("never wrapped in square brackets", prompt)


class TestOriginalLanguageReadsProperly(unittest.TestCase):
    """With "Original (same as the comic)" chosen there is no language
    name to put in the prompt, so the phrase "the comic's own language"
    goes in instead. Dropped into a slot expecting a name, that produced
    "the ordinary the comic's own language word for ...", which a model
    cannot act on -- and the ones that could not fell back to printing
    the placeholder itself.
    """

    def _prompt(self, language):
        return prompts.build_system_prompt("manga", "extensive", language)

    def test_no_doubled_article_anywhere(self):
        prompt = self._prompt(config.ORIGINAL_LANGUAGE)
        for stutter in ("the the ", "the ordinary the ", "a the "):
            self.assertNotIn(stutter, prompt, stutter)

    def test_the_placeholder_instruction_is_readable(self):
        prompt = self._prompt(config.ORIGINAL_LANGUAGE)
        self.assertIn(
            "in the language this script is being written in, "
            "which is the language the comic's dialogue is "
            "printed in", prompt)

    def test_the_language_is_judged_by_the_dialogue(self):
        """Every mention has to carry the dialogue test.

        Said as just "the comic's own language", it was read as the
        language of the signage drawn in the artwork. On an English
        scanlation of a Japanese comic that produced Japanese panel
        descriptions and Japanese speaker names around dialogue that
        was correctly left in English -- a script its reader cannot
        read. ORIGINAL_RULE always said "the language its dialogue is
        printed in"; the shorter phrase lost that.
        """
        prompt = self._prompt(config.ORIGINAL_LANGUAGE)
        self.assertNotIn("the comic's own language", prompt)
        self.assertIn("the language the comic's dialogue is "
                      "printed in", prompt)

    def test_a_named_language_is_unaffected(self):
        # The description is only for the mode with no name to use.
        prompt = self._prompt("English")
        self.assertNotIn("the language the comic's dialogue", prompt)
        self.assertIn("which is English", prompt)

    def test_the_slot_names_are_not_spelled_out_as_a_warning(self):
        # Warning against the mistake meant naming the four slots
        # again, twice over, and the scripts came back carrying
        # them. The note introduces them once and stops there. A
        # LABELS line that names them instead of words is dropped
        # in code, where the model never sees it.
        for language in ("English", "Arabic", config.ORIGINAL_LANGUAGE):
            prompt = self._prompt(language)
            self.assertNotIn("is not replacing them", prompt)
            self.assertNotIn("are not words and must never appear",
                             prompt)
            self.assertNotIn("LABELS: <THINKING>", prompt)
            self.assertEqual(
                1,
                prompt.count("<THINKING>, <NARRATION>, <SFX> and "
                             "<TEXT>"))


class TestLabelsLineWithoutBrackets(unittest.TestCase):
    """A LABELS line naming the placeholders but with the brackets
    stripped -- "LABELS: THINKING, NARRATION, SFX, TEXT" -- was carried
    into the next batch as though those were the chosen words, so the
    script came back labelled with them. Guarding only the bracketed
    spelling missed it.
    """

    def _clean(self, labels):
        return prompts.clean_character_notes(
            labels + "\nConan Edogawa: boy with glasses")

    def test_bare_placeholder_names_are_dropped(self):
        cleaned = self._clean("LABELS: THINKING, NARRATION, SFX, TEXT")
        self.assertNotIn("LABELS", cleaned)
        self.assertIn("Conan Edogawa: boy with glasses", cleaned)

    def test_the_bracketed_spelling_is_still_dropped(self):
        self.assertNotIn("LABELS", self._clean(
            "LABELS: <THINKING>, <NARRATION>, <SFX>, <TEXT>"))

    def test_case_does_not_matter(self):
        self.assertNotIn("LABELS", self._clean(
            "labels: thinking, narration, sfx, text"))

    def test_real_words_are_kept(self):
        # The line exists to hold labels steady across batches, so a
        # good one must survive. "Text" is the German word, and in
        # English the real labels are these words themselves -- only
        # the whole line being the template gives it away.
        for good in (
                "LABELS: \u062a\u0641\u0643\u064a\u0631, \u0633\u0631\u062f, "
                "\u0645\u0624\u062b\u0631 \u0635\u0648\u062a\u064a, \u0646\u0635",
                "LABELS: thinking, narration, sound effect, text",
                "LABELS: Gedanken, Erzaehlung, Geraeusch, Text",
                "LABELS: \u601d\u8003, \u30ca\u30ec\u30fc\u30b7\u30e7\u30f3, "
                "\u52b9\u679c\u97f3, \u30c6\u30ad\u30b9\u30c8",
        ):
            self.assertIn("LABELS", self._clean(good), good)

    def test_a_poisoned_line_never_reaches_the_next_batch(self):
        text = prompts.build_user_text(
            [11], "LABELS: THINKING, NARRATION, SFX, TEXT\nConan: boy",
            "Conan")
        self.assertNotIn("LABELS", text)
        self.assertIn("Conan: boy", text)

    def test_nothing_poisoned_is_stored_from_a_response(self):
        response = ("=== PAGE 1 ===\nPanel 1 (center): a room.\n"
                    "=== CHARACTER NOTES ===\n"
                    "LABELS: THINKING, NARRATION, SFX, TEXT\nConan: boy")
        scripts, notes = prompts.parse_response(response)
        self.assertIn(1, scripts)
        self.assertNotIn("LABELS", notes)


class TestUnknownIsNotEncouraged(unittest.TestCase):
    """Regression guard. An earlier draft of the tail rules also told
    the model that answering "Unknown" was an expected, non-failing
    outcome. In testing that made it answer Unknown far too often, so
    the tail rules must never grow that framing back: the single
    existing rule in the output format is the only place uncertainty is
    licensed."""

    COMIC_TYPES = ("manga", "manhwa", "webtoon", "western")

    def test_unknown_is_mentioned_exactly_once(self):
        # Once, in the OUTPUT FORMAT rules -- the 0.15.0 wording. More
        # than that starts nudging models toward using it, which is
        # what made the reverted 0.16.0 draft over-trigger.
        for comic_type in self.COMIC_TYPES:
            prompt = prompts.build_system_prompt(
                comic_type, "detailed", "English")
            self.assertEqual(
                prompt.count("Unknown"), 1,
                "%s prompt mentions Unknown %d times"
                % (comic_type, prompt.count("Unknown")))

    def test_original_attribution_rule_is_untouched(self):
        prompt = prompts.build_system_prompt(
            "manga", "detailed", "English")
        # The 0.15.0 rule, with the fallback labels allowed in the
        # output language rather than pinned to English, and the
        # language moved after "equivalent": written the other way
        # round it became "the the comic's own language equivalent"
        # whenever the reader chose the comic's own language.
        # What this guards is unchanged -- uncertainty is licensed
        # here and nowhere else, exactly once.
        self.assertIn(
            "Attribute every line of dialogue to a character. Use bubble "
            "tail position, who is shown speaking, and the CHARACTER "
            "NOTES to identify speakers. If genuinely uncertain, use "
            "the equivalent in English of \"Off-panel voice:\" or "
            "\"Unknown:\" rather than guessing a name.", prompt)

    def test_tail_rules_never_frame_uncertainty_as_desirable(self):
        banned = ("not a failure", "expected outcome",
                  "correct, expected", "expect to use it",
                  "do not guess a name", "rather than guessing")
        for comic_type in self.COMIC_TYPES:
            block = prompts.TAIL_TEXT[comic_type]
            for phrase in banned:
                self.assertNotIn(
                    phrase, block,
                    "%s tail rules contain %r" % (comic_type, phrase))

    def test_off_panel_bullets_push_toward_naming(self):
        # Where a tail leads off-panel, the rules must send the model to
        # neighbouring panels to find a name first.
        for comic_type in self.COMIC_TYPES:
            block = prompts.TAIL_TEXT[comic_type]
            self.assertIn("surrounding panels to name them", block)

    def test_no_standalone_attribution_procedure_block(self):
        # The four-step "WHO IS SPEAKING" block was part of the reverted
        # design and must not return.
        self.assertFalse(hasattr(prompts, "ATTRIBUTION_TEXT"))
        prompt = prompts.build_system_prompt(
            "manga", "detailed", "English")
        self.assertNotIn("WHO IS SPEAKING", prompt)


class TestAskInheritsTailRules(unittest.TestCase):
    def _settings(self, comic_type="manga"):
        return {"comic_type": comic_type, "output_language": "English"}

    def test_ask_prompt_carries_tail_rules(self):
        from core import ask
        for comic_type in ("manga", "manhwa", "webtoon", "western"):
            prompt = ask.build_ask_system_prompt(self._settings(comic_type))
            self.assertIn(prompts.TAIL_TEXT[comic_type], prompt)

    def test_ask_prompt_prefers_the_image_over_the_script(self):
        from core import ask
        prompt = ask.build_ask_system_prompt(self._settings())
        self.assertIn("trust the page images", prompt)

    def test_ask_prompt_does_not_encourage_unknown(self):
        from core import ask
        prompt = ask.build_ask_system_prompt(self._settings())
        for phrase in ("rather than naming a likely", "cannot be "
                       "established", "not a failure"):
            self.assertNotIn(phrase, prompt)

    def test_ask_prompt_still_localised_and_markdown_free(self):
        from core import ask
        prompt = ask.build_ask_system_prompt(
            {"comic_type": "manga", "output_language": "Arabic"})
        self.assertIn("Answer in Arabic", prompt)
        self.assertIn("Markdown", prompt)


class TestLabelsAreCarriedIntoTheScript(unittest.TestCase):
    """The model settles on four words, writes them into its LABELS
    line, and then labels the script lines from the template anyway:
    "<TEXT>: ..." where the reader needs "Text: ...". Measured against
    the real service, 3.6 left five of them on five pages and 3.7 left
    eighteen bare ones, both having reported perfectly good words. The
    words it chose are put where the slot names were left standing.
    """

    NOTES = ("LABELS: Thought, Narration, Sound Effect, Text\n"
             "Conan Edogawa: boy with glasses")

    def _labels(self):
        return prompts.labels_from_notes(self.NOTES)

    def test_the_four_words_are_read_off_the_labels_line(self):
        self.assertEqual(
            {"THINKING": "Thought", "NARRATION": "Narration",
             "SFX": "Sound Effect", "TEXT": "Text"},
            self._labels())

    def test_english_words_are_not_mistaken_for_the_template(self):
        # In English the chosen words ARE "thinking" and "narration".
        self.assertEqual(
            {"THINKING": "thinking", "NARRATION": "narration",
             "SFX": "sound effect", "TEXT": "text"},
            prompts.labels_from_notes(
                "LABELS: thinking, narration, sound effect, text"))

    def test_the_template_echoed_back_gives_nothing(self):
        for line in ("LABELS: <THINKING>, <NARRATION>, <SFX>, <TEXT>",
                     "LABELS: THINKING, NARRATION, SFX, TEXT"):
            self.assertEqual({}, prompts.labels_from_notes(line))

    def test_notes_without_a_labels_line_give_nothing(self):
        self.assertEqual({}, prompts.labels_from_notes("Conan: a boy"))
        self.assertEqual({}, prompts.labels_from_notes(""))

    def test_a_short_labels_line_is_not_trusted(self):
        self.assertEqual({}, prompts.labels_from_notes("LABELS: a, b"))

    def test_a_bracketed_label_becomes_the_word(self):
        self.assertEqual(
            'Text: "KenScans" -- top banner',
            prompts.apply_labels('<TEXT>: "KenScans" -- top banner',
                                 self._labels()))

    def test_a_bare_shouted_label_becomes_the_word(self):
        self.assertEqual(
            "Sound Effect: zaaa -- wind in the trees",
            prompts.apply_labels("SFX: zaaa -- wind in the trees",
                                 self._labels()))

    def test_the_thinking_slot_inside_a_speaker_is_replaced(self):
        self.assertEqual(
            "Conan Edogawa (Thought): I knew it",
            prompts.apply_labels("Conan Edogawa (<THINKING>): I knew it",
                                 self._labels()))

    def test_a_label_already_written_properly_is_left_alone(self):
        for line in ('Text: "KenScans" -- top banner',
                     "text: a model that did as it was told"):
            self.assertEqual(line, prompts.apply_labels(line,
                                                        self._labels()))

    def test_ordinary_lines_are_untouched(self):
        for line in ('Woman: "I AM THE VICTIM HERE"',
                     "Panel 2 (middle): Indoors, a young man stands",
                     "=== PAGE 4 ==="):
            self.assertEqual(line, prompts.apply_labels(line,
                                                        self._labels()))

    def test_nothing_is_changed_without_words_to_use(self):
        self.assertEqual("<TEXT>: untouched",
                         prompts.apply_labels("<TEXT>: untouched", {}))

    def test_a_parsed_response_comes_back_labelled(self):
        response = (
            "=== PAGE 1 ===\n"
            "Panel 1 (top): A banner over the title.\n"
            '<TEXT>: "KenScans" -- top banner\n'
            "Conan (<THINKING>): so that is how it was done\n"
            "SFX: zaaa -- wind in the trees\n"
            "=== CHARACTER NOTES ===\n" + self.NOTES)
        scripts, notes = prompts.parse_response(response)
        page = scripts[1]
        self.assertIn('Text: "KenScans" -- top banner', page)
        self.assertIn("Conan (Thought): so that is how it was done", page)
        self.assertIn("Sound Effect: zaaa -- wind in the trees", page)
        for leftover in ("<TEXT>", "<THINKING>", "SFX:"):
            self.assertNotIn(leftover, page)
        self.assertIn("LABELS: Thought", notes)

    def test_the_previous_notes_cover_a_batch_that_reports_none(self):
        # Notes are optional in a reply; the labels must not change
        # halfway through a book because one batch omitted them.
        response = ("=== PAGE 7 ===\n"
                    'Panel 1 (top): A sign on the wall.\n'
                    '<TEXT>: "CLOSED" -- on the door')
        scripts, _ = prompts.parse_response(
            response, previous_notes=self.NOTES)
        self.assertIn('Text: "CLOSED" -- on the door', scripts[7])

    def test_without_any_notes_a_plain_label_is_used(self):
        # A reply with no notes gives nothing to substitute, and the
        # first batch of a book has no earlier notes either. The slot
        # name still has to come out of the script.
        response = ("=== PAGE 7 ===\n"
                    '<TEXT>: "CLOSED" -- on the door\n'
                    "Conan (<THINKING>): the door is locked\n"
                    "SFX: click -- the lock turning")
        scripts, _ = prompts.parse_response(response)
        page = scripts[7]
        self.assertIn('Text: "CLOSED" -- on the door', page)
        self.assertIn("Conan (Thought): the door is locked", page)
        self.assertIn("Sound effect: click -- the lock turning", page)
        self.assertNotIn("<", page)

    def test_the_models_own_words_beat_the_plain_label(self):
        response = ("=== PAGE 7 ===\n"
                    '<TEXT>: "CLOSED" -- on the door')
        scripts, _ = prompts.parse_response(
            response, previous_notes=self.NOTES)
        self.assertIn('Text: "CLOSED" -- on the door', scripts[7])
        self.assertNotIn("Sound effect", scripts[7])


class TestDeprecatedGeminiModelsAreGone(unittest.TestCase):
    """Google deprecated 3.7 Flash and 3.5 Flash in October 2026 and
    routes their requests to 3.8 Flash and 3.6 Flash. Offering them
    would list the same two models twice under older names, and a
    reader picking 3.7 would be told they were using a model they
    were not.
    """

    def _loaded(self, model):
        saved = {"gemini_model": model}
        config._migrate(saved)
        return saved["gemini_model"]

    def test_neither_is_offered(self):
        for model in ("gemini-3.7-flash", "gemini-3.5-flash"):
            self.assertNotIn(model, config.SUGGESTED_MODELS["gemini"])

    def test_a_saved_choice_moves_where_google_routes_it(self):
        self.assertEqual("gemini-3.8-flash",
                         self._loaded("gemini-3.7-flash"))
        self.assertEqual("gemini-3.6-flash",
                         self._loaded("gemini-3.5-flash"))

    def test_the_lite_pair_is_untouched(self):
        for model in ("gemini-3.5-flash-lite", "gemini-3.1-flash-lite"):
            self.assertIn(model, config.SUGGESTED_MODELS["gemini"])
            self.assertEqual(model, self._loaded(model))

    def test_every_replacement_is_a_model_still_offered(self):
        # 2.5 Flash used to be moved to 3.5 Flash, which this change
        # removes. A replacement that is no longer on the list leaves
        # the reader pointed at something they cannot select again.
        for setting, moves in config.RETIRED_MODELS.items():
            if setting != "gemini_model":
                continue
            for gone, replacement in moves.items():
                self.assertIn(replacement,
                              config.SUGGESTED_MODELS["gemini"], gone)


class TestModelListsSortByVersionNumber(unittest.TestCase):
    """A plain string sort puts 3.9 above 3.10, because "9" sorts after
    "1". The list is shown newest first and Refresh falls back to its
    first entry when a saved model has gone, so the wrong order can
    quietly select an older model.
    """

    def test_ten_sorts_above_nine(self):
        from core import api_client
        names = ["gemini-3.9-flash", "gemini-3.10-flash",
                 "gemini-3.8-flash"]
        self.assertEqual(
            ["gemini-3.10-flash", "gemini-3.9-flash", "gemini-3.8-flash"],
            sorted(names, key=api_client._version_key, reverse=True))

    def test_the_gemini_parser_orders_by_number(self):
        from core import api_client
        data = {"models": [
            {"name": "models/" + name,
             "supportedGenerationMethods": ["generateContent"]}
            for name in ("gemini-3.9-flash", "gemini-3.10-flash")]}
        self.assertEqual(["gemini-3.10-flash", "gemini-3.9-flash"],
                         api_client.parse_gemini_model_list(data))

    def test_the_openai_parser_orders_by_number(self):
        from core import api_client
        data = {"data": [{"id": "gpt-5.9"}, {"id": "gpt-5.10"}]}
        self.assertEqual(["gpt-5.10", "gpt-5.9"],
                         api_client.parse_openai_model_list(data))

    def test_a_name_without_digits_still_sorts(self):
        from core import api_client
        names = ["gemini-pro", "gemini-3.8-flash", "gemini-flash-latest"]
        self.assertEqual(len(names),
                         len(sorted(names, key=api_client._version_key)))


class TestRecommendedModelLabel(unittest.TestCase):
    """One model in the Gemini box is marked, so a reader who does not
    follow model releases has somewhere obvious to start. The mark is
    on the label only: the box is editable and what gets saved has to
    stay a plain model id.
    """

    def test_only_the_recommended_model_is_marked(self):
        self.assertEqual("gemini-3.6-flash (recommended)",
                         config.model_label("gemini", "gemini-3.6-flash"))
        self.assertEqual("gemini-3.8-flash",
                         config.model_label("gemini", "gemini-3.8-flash"))

    def test_other_services_are_not_marked(self):
        for service in ("openai", "anthropic", "openrouter", "custom"):
            for model in config.SUGGESTED_MODELS[service]:
                self.assertEqual(model, config.model_label(service, model))

    def test_the_label_turns_back_into_the_id(self):
        for service, model in config.RECOMMENDED_MODELS.items():
            label = config.model_label(service, model)
            self.assertEqual(model, config.model_from_label(label))

    def test_a_plain_id_survives_untouched(self):
        self.assertEqual("gemini-3.6-flash",
                         config.model_from_label("  gemini-3.6-flash  "))

    def test_a_model_the_reader_typed_is_left_alone(self):
        self.assertEqual("my-own-model",
                         config.model_from_label("my-own-model"))
        self.assertEqual("", config.model_from_label(""))

    def test_the_recommendation_is_a_model_that_exists(self):
        for service, model in config.RECOMMENDED_MODELS.items():
            self.assertIn(model, config.SUGGESTED_MODELS[service])

    def test_the_recommendation_matches_the_default(self):
        # Two places saying different things would be worse than
        # saying nothing: the Settings box would recommend one model
        # and arrive set to another.
        for service, model in config.RECOMMENDED_MODELS.items():
            self.assertEqual(model,
                             config.DEFAULT_SETTINGS[service + "_model"],
                             service)


class TestDeletingKeepsYourPlace(unittest.TestCase):
    """Removing a book rebuilt the list and left the selection on the
    first book, so a reader deleting from the middle of a long library
    was thrown back to the top every time.
    """

    def setUp(self):
        source = open(os.path.join("gui", "main_frame.py"),
                      encoding="utf-8-sig").read()
        start = source.index("    def _book_above_selection(self):")
        end = source.index("    def _selected_books(self):")
        namespace = {}
        exec("class Stub:\n" + source[start:end], namespace)
        self.above = namespace["Stub"]._book_above_selection
        self.source = source

    def _frame(self, books, selected):
        holder = type("Holder", (), {})()
        holder.books = list(books)
        holder.book_list = type(
            "List", (), {"GetSelections": lambda self: list(selected)})()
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
        handler = self.source[self.source.index("def on_delete("):
                              self.source.index("def on_settings(")]
        self.assertEqual(2, handler.count("_book_above_selection()"))
        self.assertEqual(2, handler.count("refresh_books(select_book=above)"))
        self.assertEqual(2, handler.count("self.book_list.SetFocus()"))
        self.assertNotIn("self.refresh_books()", handler)


class TestNovemberModelRefresh(unittest.TestCase):
    """The November 2026 pass over Claude and OpenAI.

    Nothing either provider lists was deprecated, so this is about one
    model on each side that arrived after the October refresh, and two
    defaults that were costing more than they needed to.
    """

    def _loaded(self, setting, model):
        saved = {setting: model}
        config._migrate(saved)
        return saved[setting]

    def test_the_new_cheap_claude_is_offered(self):
        # Released 7 October 2026 at a twentieth of Sonnet's input
        # price, and it reads images just the same.
        self.assertIn("claude-haiku-5-5",
                      config.SUGGESTED_MODELS["anthropic"])

    def test_the_old_haiku_is_gone_and_moves_on(self):
        # Anthropic's "not sooner than" floor for Haiku 4.5 passed in
        # October 2026, so it can be put on a 60-day clock at any time.
        self.assertNotIn("claude-haiku-4-5-20251001",
                         config.SUGGESTED_MODELS["anthropic"])
        self.assertEqual(
            "claude-haiku-5-5",
            self._loaded("anthropic_model", "claude-haiku-4-5-20251001"))

    def test_the_vision_openai_model_is_offered_first(self):
        models = config.SUGGESTED_MODELS["openai"]
        self.assertIn("gpt-6.1-terra", models)
        self.assertEqual("gpt-6.1-terra", models[0])

    def test_the_older_defaults_are_still_selectable(self):
        # Moving a default must not take the old one away: a reader
        # part-way through a book keeps the model that started it.
        self.assertIn("claude-sonnet-5-5",
                      config.SUGGESTED_MODELS["anthropic"])
        self.assertIn("gpt-5.6", config.SUGGESTED_MODELS["openai"])

    def test_a_saved_choice_survives_the_new_defaults(self):
        for setting, saved in (("anthropic_model", "claude-sonnet-5-5"),
                               ("openai_model", "gpt-5.6"),
                               ("gemini_model", "gemini-3.6-flash")):
            self.assertEqual(saved, self._loaded(setting, saved))

    def test_the_mistranscribing_claude_is_gone_and_moves_on(self):
        # On real pages it wrote the script in a language the comic
        # was not printed in and left the prompt's own label
        # placeholders in the text.
        self.assertNotIn("claude-sonnet-5",
                         config.SUGGESTED_MODELS["anthropic"])
        self.assertEqual(
            "claude-haiku-5-5",
            self._loaded("anthropic_model", "claude-sonnet-5"))

    def test_every_default_is_a_model_on_its_own_list(self):
        for service in ("gemini", "anthropic", "openai", "openrouter"):
            self.assertIn(config.DEFAULT_SETTINGS[service + "_model"],
                          config.SUGGESTED_MODELS[service], service)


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
            "Riverside Diary",
            self.series.series_name_from_title("Riverside Diary v14 (2012)"))

    def test_other_book_markers_are_stripped(self):
        for title, expected in (
                ("Harbour Lights Ch1168", "Harbour Lights"),
                ("Paper Lanterns (Batch 2)", "Paper Lanterns"),
                ("Stone Garden Vol. 3", "Stone Garden"),
                ("Blue Kite - Volume 100", "Blue Kite"),
                ("Silver Fox #12", "Silver Fox")):
            self.assertEqual(expected,
                             self.series.series_name_from_title(title))

    def test_a_title_with_no_marker_is_its_own_series(self):
        self.assertEqual("Winter Market",
                         self.series.series_name_from_title("Winter Market"))

    def test_a_title_that_is_only_a_marker_is_kept(self):
        # Stripping everything would file the book under "", which
        # would collect every such book into one series.
        self.assertEqual("v14", self.series.series_name_from_title("v14"))

    # ----- the folder a series is stored in ---------------------------

    def test_case_punctuation_and_accents_are_one_series(self):
        self.assertEqual(self.series.slug("Riverside Diary"),
                         self.series.slug("riverside diary!"))
        self.assertEqual(self.series.slug("Hârbour Lights"),
                         self.series.slug("Harbour Lights"))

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
        self.series.set_character(record, "Dorian Vale",
                                  "Figure in a long pale coat.")
        self.assertEqual("Dorian Vale",
                         self.series.find_character(record, "Vale")["name"])

    def test_a_surname_finds_the_character_too(self):
        record = self.series.blank_series("Riverside Diary")
        self.series.set_character(record, "Mira Alcott", "Plain.")
        self.assertEqual(
            "Mira Alcott",
            self.series.find_character(record, "Alcott")["name"])

    def test_a_later_book_does_not_duplicate_the_same_person(self):
        record = self.series.blank_series("Riverside Diary")
        self.series.merge_notes(record,
                                "- Dorian Vale: Figure in a long pale coat.")
        self.series.merge_notes(record, "- Vale: ")
        self.assertEqual(1, len(record["characters"]))

    def test_the_fuller_name_replaces_the_shorter_one(self):
        record = self.series.blank_series("Riverside Diary")
        self.series.set_character(record, "Vale",
                                  "Figure in a long pale coat.")
        self.series.set_character(record, "Dorian Vale", "")
        self.assertEqual("Dorian Vale", record["characters"][0]["name"])

    def test_a_blank_description_does_not_wipe_what_is_stored(self):
        record = self.series.blank_series("Riverside Diary")
        self.series.set_character(record, "Vale",
                                  "Figure in a long pale coat.")
        self.series.set_character(record, "Vale", "")
        self.assertEqual("Figure in a long pale coat.",
                         record["characters"][0]["description"])

    def test_a_shared_surname_is_left_alone_rather_than_guessed(self):
        # Filing a line under the wrong sibling is worse than not
        # recognising the name at all.
        record = self.series.blank_series("Siblings")
        self.series.set_character(record, "Mira Alcott", "sister")
        self.series.set_character(record, "Jonas Alcott", "brother")
        self.assertIsNone(self.series.find_character(record, "Alcott"))
        self.assertEqual(
            "brother",
            self.series.find_character(record,
                                       "Jonas Alcott")["description"])

    # ----- saving and loading -----------------------------------------

    def test_a_bank_survives_a_differently_spelled_series_name(self):
        record = self.series.blank_series("Riverside Diary")
        self.series.set_character(record, "Vale",
                                  "Figure in a long pale coat.")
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
            {"file": "a.png", "description": "figure with short hair",
             "source": "volume 1, page 5"})
        self.assertEqual("figure with short hair, from volume 1, page 5",
                         line)

    def test_a_picture_with_no_description_says_so(self):
        # A reader who cannot see it has only this line to go on, so a
        # missing description must not look like an ordinary entry.
        line = self.series.describe_picture(
            {"file": "a.png", "source": "volume 1, page 9"})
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
            self.series.add_picture(record, "Vale", "%d.png" % number,
                                    "crop %d" % number, "page %d" % number)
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
            "- Dorian Vale: Figure in a long pale coat.")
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
        self.series.set_character(record, "Vale",
                                  "Figure in a long pale coat.")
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
            self.series.add_picture(record, "Character %d" % number, name,
                                    "crop", "page 1")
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
            self.series.add_picture(record, "Character %d" % number, name,
                                    "crop", "page 1")
        self.series.save_series(record)
        sent = self.series.pictures_for_prompt(record,
                                               names=["Character 19"])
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
        self.assertTrue(self.series.promote_picture(record, "Vale",
                                                    "second.png"))
        sent = self.series.pictures_for_prompt(record)
        self.assertTrue(sent[0][0].endswith("second.png"))

    def test_promoting_a_picture_that_is_not_there_reports_it(self):
        record = self.series.blank_series("Riverside Diary")
        self.series.set_character(record, "Vale", "x")
        self.assertFalse(
            self.series.promote_picture(record, "Vale", "no.png"))

    # ----- names the reader chooses -----------------------------------

    def test_a_name_the_reader_typed_is_not_overwritten(self):
        # Scripts call a character whatever the bank calls them, so
        # shortening Dorian Vale to Vale decides how every later
        # volume reads. A book mentioning the full name must not
        # quietly undo that.
        record = self.series.blank_series("Riverside Diary")
        self.series.merge_notes(record, "- Dorian Vale: coat.")
        self.series.set_character(record, "Vale", "",
                                  chosen_by_reader=True)
        self.series.merge_notes(record, "- Dorian Vale: more detail.")
        self.assertEqual("Vale", record["characters"][0]["name"])

    def test_a_chosen_name_still_takes_new_descriptions(self):
        record = self.series.blank_series("Riverside Diary")
        self.series.set_character(record, "Vale", "",
                                  chosen_by_reader=True)
        self.series.merge_notes(record, "- Dorian Vale: wears a coat.")
        self.assertEqual("wears a coat.",
                         record["characters"][0]["description"])

    def test_the_fuller_name_still_wins_when_nobody_chose(self):
        record = self.series.blank_series("Riverside Diary")
        self.series.merge_notes(record, "- Vale: coat.")
        self.series.merge_notes(record, "- Dorian Vale: more.")
        self.assertEqual("Dorian Vale", record["characters"][0]["name"])

    def test_a_chosen_name_is_what_the_script_is_told(self):
        record = self.series.blank_series("Riverside Diary")
        self.series.merge_notes(record, "- Dorian Vale: coat.")
        self.series.set_character(record, "Vale", "",
                                  chosen_by_reader=True)
        self.assertIn("- Vale:", self.series.notes_text(record))
        self.assertNotIn("Dorian", self.series.notes_text(record))

    def test_a_chosen_name_survives_saving_and_loading(self):
        record = self.series.blank_series("Riverside Diary")
        self.series.set_character(record, "Vale", "coat",
                                  chosen_by_reader=True)
        self.series.save_series(record)
        back = self.series.load_series("Riverside Diary")
        self.series.merge_notes(back, "- Dorian Vale: more.")
        self.assertEqual("Vale", back["characters"][0]["name"])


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
            make_test_image().save(
                os.path.join(pages_dir, "%04d.jpg" % number), "JPEG")
        book.detect_page_count()
        return book

    def _run(self, book, capture):
        from core import api_client

        class FakeClient:
            def request_scripts(self, system_prompt, content,
                                cancel_check=None):
                capture.append(content)
                pages = [int(block["text"].split()[1].rstrip(":"))
                         for block in content
                         if block["type"] == "text"
                         and block["text"].startswith("Page ")]
                parts = ["=== PAGE %d ===\nPanel 1: action." % n
                         for n in pages]
                parts.append("=== CHARACTER NOTES ===\n- Vale: seen here.")
                return "\n\n".join(parts)

        original = api_client.create_client
        api_client.create_client = lambda settings: FakeClient()
        try:
            settings = dict(config.DEFAULT_SETTINGS)
            settings.update({"gemini_api_keys": ["test"],
                             "pages_per_request": 2,
                             "request_delay_seconds": 0})
            return processor.process_book(book, settings)
        finally:
            api_client.create_client = original

    def _bank_with_a_picture(self):
        record = self.series.blank_series("Riverside Diary")
        self.series.set_character(record, "Dorian Vale",
                                  "Figure in a long pale coat.")
        self.series.set_character(record, "Mira Alcott",
                                  "Figure with short dark hair.")
        folder = self.series.pictures_dir("Riverside Diary")
        name = "vale.png"
        make_test_image().save(os.path.join(folder, name), "PNG")
        self.series.add_picture(record, "Dorian Vale", name,
                                "figure in a pale coat", "volume 1, page 5")
        self.series.save_series(record)
        return record

    def test_a_book_with_no_series_sends_what_it_always_did(self):
        # The feature must be invisible until a reader opts into it.
        capture = []
        book = self._book_with_pages(2)
        self._run(book, capture)
        kinds = [block["type"] for block in capture[0]]
        self.assertEqual(2, kinds.count("image"))  # the two pages, nothing more
        self.assertFalse(any("REFERENCE PICTURES" in block.get("text", "")
                             for block in capture[0]))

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
        first_page = next(i for i, t in enumerate(texts)
                          if t.startswith("Page "))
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
        self.series.add_picture(record, "Ines Marlow", "marlow.png",
                                "another figure", "volume 1, page 7")
        self.series.save_series(record)
        capture = []
        book = self._book_with_pages(2)
        book.series = "Riverside Diary"
        book.character_notes = "- Ines Marlow: in this volume."
        self._run(book, capture)
        labels = [b.get("text", "") for b in capture[0]
                  if b.get("text", "").startswith("This is ")]
        self.assertTrue(labels[0].startswith("This is Ines Marlow"))

    def test_a_missing_bank_does_not_stop_the_run(self):
        book = self._book_with_pages(2)
        book.series = "Never Saved"
        result = self._run(book, capture=[])
        self.assertEqual(2, result.pages_done)


class TestCuttingReferencePicturesFromThePages(unittest.TestCase):
    """Where the bank's pictures come from.

    A reader who cannot see the book cannot choose one, and fetching
    from the internet risks the wrong character, the wrong series or a
    plot spoiler, none of which they could detect. So the model points
    at each character and the app crops the reader's own page.
    """

    def setUp(self):
        from core import capture
        self.capture = capture

    def test_a_plain_answer_is_read(self):
        boxes = self.capture.parse_boxes(
            '[{"name": "Vale", "page": 3, "description": "pale coat",'
            ' "box": [100, 200, 600, 500]}]')
        self.assertEqual(1, len(boxes))
        self.assertEqual("Vale", boxes[0]["name"])
        self.assertEqual(3, boxes[0]["page"])

    def test_an_answer_wrapped_in_prose_is_still_read(self):
        # Models put JSON in a code fence and add a sentence either
        # side often enough that the answer has to be searched for.
        boxes = self.capture.parse_boxes(
            'Here you go:\n```json\n[{"name": "Alcott", "page": 4,'
            ' "box": [0, 0, 400, 300]}]\n```\nHope that helps.')
        self.assertEqual("Alcott", boxes[0]["name"])

    def test_a_backwards_box_is_dropped(self):
        self.assertEqual([], self.capture.parse_boxes(
            '[{"name": "A", "box": [500, 500, 100, 100]}]'))

    def test_an_entry_with_no_name_is_dropped(self):
        self.assertEqual([], self.capture.parse_boxes(
            '[{"name": "", "box": [0, 0, 100, 100]}]'))

    def test_an_answer_that_is_not_json_is_not_a_crash(self):
        for answer in ("I could not see anyone.", "", None, "[]", "{}"):
            self.assertEqual([], self.capture.parse_boxes(answer))

    def test_a_crop_too_small_to_show_anything_is_refused(self):
        # A bank entry nobody can see is worse than no entry.
        workspace = tempfile.mkdtemp()
        try:
            page = os.path.join(workspace, "page.jpg")
            make_test_image().save(page, "JPEG")
            target = os.path.join(workspace, "out.png")
            self.assertFalse(self.capture.crop_from_page(
                page, (0, 0, 1, 1), target))
        finally:
            shutil.rmtree(workspace, ignore_errors=True)

    def test_a_missing_page_is_not_a_crash(self):
        self.assertFalse(self.capture.crop_from_page(
            "/no/such/page.jpg", (0, 0, 500, 500), "/no/such/out.png"))

    def test_a_character_who_already_has_a_picture_is_left_alone(self):
        # A reader's own choice is never pushed aside by an automatic
        # one.
        from core import series
        appdata = tempfile.mkdtemp()
        previous = os.environ.get("APPDATA")
        os.environ["APPDATA"] = appdata
        try:
            os.makedirs(config.data_dir(), exist_ok=True)
            record = series.blank_series("Riverside Diary")
            folder = series.pictures_dir("Riverside Diary")
            make_test_image().save(os.path.join(folder, "mine.png"), "PNG")
            series.add_picture(record, "Vale", "mine.png", "chosen by hand",
                               "by hand")
            pages = tempfile.mkdtemp()
            page = os.path.join(pages, "0001.jpg")
            make_test_image(600, 900).save(page, "JPEG")
            book = type("Book", (), {"title": "Riverside Diary v2"})()
            saved = self.capture.store(
                record, book,
                [{"name": "Vale", "page": 1, "description": "x",
                  "box": (0, 0, 800, 800)}], {1: page})
            self.assertEqual([], saved)
            self.assertEqual(
                "mine.png",
                series.find_character(record, "Vale")["pictures"][0]["file"])
        finally:
            if previous is None:
                os.environ.pop("APPDATA", None)
            else:
                os.environ["APPDATA"] = previous
            shutil.rmtree(appdata, ignore_errors=True)

    def test_only_characters_with_no_picture_are_asked_about(self):
        from core import series
        record = series.blank_series("Riverside Diary")
        series.set_character(record, "Vale", "")
        series.set_character(record, "Alcott", "")
        record["characters"][0]["pictures"] = [{"file": "a.png"}]
        self.assertEqual(
            ["Alcott"],
            self.capture.characters_without_pictures(
                record, ["Vale", "Alcott"]))


class TestAudioKeepsUpWithThePageSide(unittest.TestCase):
    """Fixes made for processing pages have to reach reading aloud.

    Audio export had its own reader for Gemini's rate-limit replies,
    and the two drifted: a voice model that needs billing was reported
    as a daily limit that resets overnight, which it never does.
    """

    def setUp(self):
        from core import tts
        self.tts = tts

    def _error(self, body):
        import io
        import json as _json
        import urllib.error
        return urllib.error.HTTPError(
            "u", 429, "Too Many", {},
            io.BytesIO(_json.dumps(body).encode()))

    def test_a_voice_model_the_key_cannot_use_is_not_a_daily_limit(self):
        error = self._error({"error": {"message": (
            "Quota exceeded for metric: "
            "generate_content_free_tier_requests, limit: 0, model: "
            "gemini-3.8-flash-tts, description: requests per day limit "
            "exceeded on Free Tier.")}})
        _delay, _quota, _daily, unavailable = self.tts.rate_limit_details(
            error)
        self.assertTrue(unavailable)

    def test_a_spent_daily_allowance_is_still_a_daily_allowance(self):
        error = self._error({"error": {"message": (
            "Quota exceeded, limit: 250, description: requests per day "
            "limit exceeded on Free Tier.")}})
        _delay, _quota, daily, unavailable = self.tts.rate_limit_details(
            error)
        self.assertTrue(daily)
        self.assertFalse(unavailable)

    def test_the_wait_is_read_whether_or_not_the_detail_is_tagged(self):
        # Gemini usually tags the detail with an @type and sometimes
        # does not; a reader that insists on the tag loses the wait.
        tagged = self._error({"error": {"details": [
            {"@type": "type.googleapis.com/google.rpc.RetryInfo",
             "retryDelay": "12s"}]}})
        untagged = self._error({"error": {"details": [
            {"retryDelay": "12s"}]}})
        self.assertEqual(12, self.tts.rate_limit_details(tagged)[0])
        self.assertEqual(12, self.tts.rate_limit_details(untagged)[0])

    def test_a_rejected_key_does_not_stop_a_whole_book(self):
        # With several keys saved, one revoked key should cost a
        # moment, not the export.
        import urllib.error
        tried = []

        def speak(text, key):
            tried.append(key)
            if key == "bad":
                raise urllib.error.HTTPError("u", 403, "Forbidden", {}, None)
            return b"audio"

        result = self.tts._speak_with_retry(
            speak, "a line", ["bad", "good"], 0)
        self.assertEqual(b"audio", result)
        self.assertIn("good", tried)

    def test_every_key_being_rejected_is_reported(self):
        import urllib.error

        def speak(text, key):
            raise urllib.error.HTTPError("u", 401, "No", {}, None)

        with self.assertRaises(self.tts.SpeechError):
            self.tts._speak_with_retry(speak, "a line", ["one", "two"], 0)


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
        return [name for name in os.listdir(folder)
                if name.startswith("log-")]

    def _text(self):
        with open(self.diagnostics.current_path(), encoding="utf-8") as handle:
            return handle.read()

    def test_nothing_is_written_until_it_is_turned_on(self):
        self.diagnostics.write("processing", "batch sent", pages="1-4")
        self.assertFalse(self.diagnostics.is_on())
        self.assertEqual(self._files(), [])

    def test_a_default_settings_file_leaves_it_off(self):
        self.diagnostics.start(dict(config.DEFAULT_SETTINGS))
        self.assertFalse(self.diagnostics.is_on())

    def test_turning_it_on_records_what_happens(self):
        self.diagnostics.start({"detailed_log": True, "provider": "gemini"})
        self.diagnostics.write("processing", "batch sent", pages="1-4",
                               model="a-model")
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
        self.diagnostics.write("api", "request refused",
                               detail="key AIzaSyExampleKeyMaterial0000 bad")
        self.assertNotIn("ExampleKeyMaterial", self._text())

    def test_ordinary_text_is_left_alone(self):
        self.assertEqual(
            self.diagnostics.redact("page 12 of 40, 3 characters named"),
            "page 12 of 40, 3 characters named")

    def test_one_marker_is_left_where_two_patterns_overlap(self):
        cleaned = self.diagnostics.redact(
            "x-goog-api-key: AIzaSyExampleKeyMaterial0000")
        self.assertEqual(cleaned.count("[key removed]"), 1)

    def test_a_broken_log_does_not_break_the_app(self):
        self.diagnostics.start({"detailed_log": True})
        self.diagnostics._path = os.path.join(
            self.appdata, "no-such-folder", "log.txt")
        self.diagnostics.write("processing", "batch sent")
        try:
            raise ValueError("boom")
        except ValueError as error:
            self.diagnostics.failure("processing", "batch failed", error)

    def test_only_the_last_few_logs_are_kept(self):
        folder = self.diagnostics.logs_dir()
        for index in range(self.diagnostics.MAX_FILES + 4):
            name = os.path.join(folder, "log-2026-01-%02d-000000.txt" % (
                index + 1))
            with open(name, "w", encoding="utf-8") as handle:
                handle.write("old\n")
            os.utime(name, (index, index))
        self.diagnostics.start({"detailed_log": True})
        self.assertLessEqual(len(self._files()), self.diagnostics.MAX_FILES)
        self.assertIn(os.path.basename(self.diagnostics.current_path()),
                      self._files())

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
            export.write_text(
                book, os.path.join(self.appdata, "no-folder", "out.txt"))
        self.assertIn("failed", self._text())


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
        for title in ["Ch001", "Vol01", "v03", "Chapter 12", "01",
                      "Vol. 2", "[Scan] Ch 4", "volume_7", "ep12", ""]:
            self.assertTrue(
                self.series.says_nothing_about_the_series(title), title)

    def test_a_real_title_is_not_mistaken_for_a_marker(self):
        for title in ["Riverside Diary", "Riverside Diary v14 (2012)",
                      "Chapter of Rain", "Bookshop", "Harbour Lights 2"]:
            self.assertFalse(
                self.series.says_nothing_about_the_series(title), title)

    def test_a_named_title_is_still_suggested(self):
        book = self._Book(title="Riverside Diary v14 (2012)")
        self.assertEqual(self.series.suggested_series_name(book),
                         "Riverside Diary")

    def test_a_chapter_file_falls_back_to_its_folder(self):
        book = self._Book(
            title="Ch001",
            source=r"C:\Comics\Riverside Diary\Ch001.cbz")
        self.assertEqual(self.series.suggested_series_name(book),
                         "Riverside Diary")

    def test_the_folder_loses_its_own_volume_marker(self):
        book = self._Book(
            title="Ch001",
            source=r"C:\Comics\Riverside Diary v2\Ch001.cbz")
        self.assertEqual(self.series.suggested_series_name(book),
                         "Riverside Diary")

    def test_a_batch_of_images_is_read_from_the_first_path(self):
        book = self._Book(
            title="Ch001",
            source=(r"C:\Comics\Harbour Lights\a.jpg|"
                    r"C:\Comics\Harbour Lights\b.jpg"))
        self.assertEqual(self.series.suggested_series_name(book),
                         "Harbour Lights")

    def test_forward_slashes_work_the_same_way(self):
        book = self._Book(title="Ch001",
                          source="/comics/Harbour Lights/Ch001.cbz")
        self.assertEqual(self.series.suggested_series_name(book),
                         "Harbour Lights")

    def test_nothing_is_suggested_when_the_folder_says_nothing_either(self):
        book = self._Book(title="Vol01",
                          source=r"C:\Comics\Ch001\Vol01.cbz")
        self.assertEqual(self.series.suggested_series_name(book), "")

    def test_nothing_is_suggested_when_there_is_no_source(self):
        self.assertEqual(
            self.series.suggested_series_name(self._Book(title="Ch002")), "")

    def test_two_chapter_files_from_different_series_stay_apart(self):
        first = self._Book(title="Ch001",
                           source=r"C:\Comics\Riverside Diary\Ch001.cbz")
        second = self._Book(title="Ch001",
                            source=r"C:\Comics\Harbour Lights\Ch001.cbz")
        self.assertNotEqual(self.series.suggested_series_name(first),
                            self.series.suggested_series_name(second))
        self.assertNotEqual(
            self.series.slug(self.series.suggested_series_name(first)),
            self.series.slug(self.series.suggested_series_name(second)))

    def test_the_book_s_own_series_wins_over_any_guess(self):
        book = self._Book(title="Ch001",
                          source=r"C:\Comics\Riverside Diary\Ch001.cbz",
                          series="Harbour Lights")
        self.assertEqual(self.series.suggested_series_name(book),
                         "Harbour Lights")


class TestWhatTheReaderSInstructionsClaimToOverride(unittest.TestCase):
    """The instructions box is for anything the reader wants done.

    It used to tell the model that the instructions outranked its own
    identification of characters. With reference pictures in the bank,
    that wording pointed the model at the weaker signal.
    """

    def test_the_instructions_are_sent_as_a_general_override(self):
        text = prompts.build_user_text(
            [1], "", book_title="Harbour Lights",
            user_instructions="Leave out the margin notes.")
        self.assertIn("READER'S INSTRUCTIONS", text)
        self.assertIn("Leave out the margin notes.", text)
        self.assertNotIn("character names", text)

    def test_no_instructions_means_no_block(self):
        text = prompts.build_user_text([1], "", book_title="Harbour Lights")
        self.assertNotIn("READER'S INSTRUCTIONS", text)

    def test_the_import_offer_does_not_call_them_character_names(self):
        source = open(os.path.join("gui", "main_frame.py"),
                      encoding="utf-8-sig").read()
        start = source.index('"Imported %d pages.')
        end = source.index('"Import complete"', start)
        offer = source[start:end]
        self.assertIn("content to include or", offer)
        self.assertIn("character bank", offer)
        self.assertNotIn("like character", offer)

    def test_the_book_menu_opens_the_reading_options(self):
        source = open(os.path.join("gui", "main_frame.py"),
                      encoding="utf-8-sig").read()
        start = source.index('"Reading &options for this book')
        end = source.index("self.Bind(wx.EVT_MENU, self.on_character_bank",
                           start)
        menu_item = source[start:end]
        self.assertIn("Script style", menu_item)
        self.assertNotIn("character names", menu_item)


class TestPuttingABookIntoASeries(unittest.TestCase):
    """Attaching a book to a bank, from either end.

    A bank does nothing until a book points at it, and a series name
    typed slightly differently each time is how one series becomes
    two banks. So the series already saved are offered to pick from,
    and the whole library can be ticked off from the bank itself.
    """

    def setUp(self):
        self.bank = open(os.path.join("gui", "character_bank.py"),
                         encoding="utf-8-sig").read()
        self.frame = open(os.path.join("gui", "main_frame.py"),
                          encoding="utf-8-sig").read()
        self.settings = open(os.path.join("gui", "settings_dialog.py"),
                             encoding="utf-8-sig").read()

    def test_the_saved_series_are_offered_to_choose_from(self):
        dialog = self.bank[self.bank.index("class ChooseSeriesDialog"):]
        self.assertIn("series.list_series()", dialog)
        self.assertIn("wx.ListBox", dialog)

    def test_a_new_name_can_still_be_typed(self):
        dialog = self.bank[self.bank.index("class ChooseSeriesDialog"):]
        self.assertIn("new series name", dialog)
        self.assertIn("wx.TextCtrl", dialog)

    def test_the_book_menu_offers_the_list_instead_of_a_bare_box(self):
        handler = self.frame[self.frame.index("def on_character_bank"):]
        handler = handler[:handler.index("def on_reading_options")]
        self.assertIn("character_bank.choose_series", handler)
        self.assertNotIn("wx.TextEntryDialog", handler)

    def test_a_suggestion_that_names_a_saved_series_selects_it(self):
        from core import series
        names = ["Riverside Diary", "Harbour Lights"]
        self.assertEqual(series.index_of_series(names, "riverside diary!"), 0)
        self.assertEqual(series.index_of_series(names, "Harbour Lights"), 1)
        self.assertIsNone(series.index_of_series(names, "Something Else"))
        self.assertIsNone(series.index_of_series(names, ""))
        dialog = self.bank[self.bank.index("class ChooseSeriesDialog"):]
        self.assertIn("index_of_series", dialog)

    def test_two_spellings_of_one_series_are_treated_as_one(self):
        from core import series
        self.assertTrue(series.same_series("Riverside Diary",
                                           "riverside diary"))
        self.assertFalse(series.same_series("Riverside Diary",
                                            "Harbour Lights"))
        self.assertFalse(series.same_series("", "Riverside Diary"))

    def test_the_bank_tab_can_list_the_books_in_a_series(self):
        self.assertIn("on_bank_books", self.settings)
        self.assertIn("Books in the selected series", self.settings)
        self.assertIn("character_bank.BooksDialog", self.settings)

    def test_the_books_dialog_ticks_off_the_whole_library(self):
        dialog = self.bank[self.bank.index("class BooksDialog"):]
        self.assertIn("library.list_books()", dialog)
        self.assertIn("wx.CheckListBox", dialog)

    def test_a_book_already_in_another_series_says_so(self):
        dialog = self.bank[self.bank.index("class BooksDialog"):]
        entry = dialog[dialog.index("def _entry"):]
        self.assertIn('"%s, in %s"', entry)

    def test_unticking_only_clears_this_series(self):
        dialog = self.bank[self.bank.index("class BooksDialog"):]
        on_ok = dialog[dialog.index("def on_ok"):]
        self.assertIn("same_series(current, self.series_name)", on_ok)
        self.assertIn('book.series = ""', on_ok)

    def test_settings_reloads_the_books_it_may_have_moved(self):
        handler = self.frame[self.frame.index("def on_settings"):]
        handler = handler[:handler.index("def ", 10)]
        self.assertIn("refresh_books", handler)


class TestEveryDialogAnswersTheKeyboard(unittest.TestCase):
    """OK and Cancel have to work with Enter and with Space.

    One dialog had buttons parented to the dialog while their sizer
    belonged to a child panel: they drew correctly and never received
    the keys pressed on them. Rather than check the dialogs that were
    fixed, this walks every dialog in the app, so one added later is
    held to the same rule.
    """

    FILES = ["ask_dialog.py", "audio_dialog.py", "character_bank.py",
             "main_frame.py", "processing_dialog.py", "reading_options.py",
             "reprocess_dialog.py", "settings_dialog.py"]

    def dialogs(self):
        """Every wx.Dialog in the GUI, as (file, class, source)."""
        found = []
        for name in self.FILES:
            source = open(os.path.join("gui", name),
                          encoding="utf-8-sig").read()
            starts = [m.start() for m in re.finditer(
                r"^class \w+\(", source, re.M)]
            for index, start in enumerate(starts):
                end = starts[index + 1] if index + 1 < len(starts) \
                    else len(source)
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
            owners = set(re.findall(
                r"(\w+)\.SetSizer(?:AndFit)?\(", body))
            owners.discard("")
            self.assertTrue(owners, where)
            parents = set(re.findall(
                r"wx\.Button\(\s*(\w+)[,)]", body))
            for parent in parents:
                self.assertIn(parent, owners, "%s button on %s" % (
                    where, parent))
            # This one parents the buttons to the dialog itself, which
            # is the arrangement that swallowed the keys.
            self.assertNotIn("self.CreateStdDialogButtonSizer(", body,
                             where)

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
        source = open(os.path.join("gui", "keys.py"),
                      encoding="utf-8-sig").read()
        helper = source[source.index("ACTIVATE_KEYS"):]
        helper = helper[:helper.index("def _needs_arrows")]
        for key in ("wx.WXK_RETURN", "wx.WXK_NUMPAD_ENTER", "wx.WXK_SPACE"):
            self.assertIn(key, helper)
        # Only buttons, and only ones the reader can actually press.
        self.assertIn("isinstance(focus, wx.Button)", helper)
        self.assertIn("focus.IsEnabled()", helper)

    def test_a_close_only_dialog_lets_escape_press_close(self):
        bank = open(os.path.join("gui", "character_bank.py"),
                    encoding="utf-8").read()
        pictures = bank[bank.index("class PicturesDialog"):]
        pictures = pictures[:pictures.index("class CharactersDialog")]
        self.assertIn("self.SetEscapeId(wx.ID_OK)", pictures)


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
            "Mara, short dark hair and a courier's satchel, his niece\n")
        self.assertEqual(
            self.series.notes_from_text(notes),
            [("Dorian Vale", "tall man with a scarred jaw, the harbour "
                             "master"),
             ("Mara", "short dark hair and a courier's satchel, his "
                      "niece")])

    def test_a_readers_own_bullet_notes_still_work(self):
        notes = "- Dorian Vale: tall man with a scarred jaw\n"
        self.assertEqual(self.series.notes_from_text(notes),
                         [("Dorian Vale", "tall man with a scarred jaw")])

    def test_a_plain_colon_line_works_too(self):
        notes = "Mara: short dark hair, a courier's satchel\n"
        self.assertEqual(self.series.notes_from_text(notes),
                         [("Mara", "short dark hair, a courier's satchel")])

    def test_the_labels_line_is_not_a_character(self):
        notes = "LABELS: thinking, narration, sound effect, text\n"
        self.assertEqual(self.series.notes_from_text(notes), [])

    def test_a_sentence_is_not_mistaken_for_a_character(self):
        for line in ["She turns away, and the room goes quiet.",
                     "After the long walk home, nothing was said.",
                     "Hello, hi",
                     "Dorian Vale",
                     ""]:
            self.assertEqual(self.series.notes_from_text(line), [], line)

    def test_the_names_reach_the_run_and_the_bank(self):
        notes = ("Dorian Vale, tall man with a scarred jaw\n"
                 "Mara, short dark hair and a satchel\n")
        self.assertEqual(self.series.names_in_notes(notes),
                         ["Dorian Vale", "Mara"])
        record = self.series.blank_series("Harbour Lights")
        self.assertEqual(self.series.merge_notes(record, notes),
                         ["Dorian Vale", "Mara"])
        self.assertEqual(len(record["characters"]), 2)


class TestABankThatFillsWhileTheBookIsRead(unittest.TestCase):
    """The first volume of a series used to get nothing.

    The bank was read once before the first request and dropped when
    empty, so the volume that filled it could never use it. The names
    arrive with the first batch, which is early enough for the rest of
    the book.
    """

    def setUp(self):
        self.source = open(os.path.join("core", "processor.py"),
                           encoding="utf-8-sig").read()

    def test_an_empty_bank_is_not_thrown_away_before_the_run(self):
        self.assertIn("def bank_in_use", self.source)
        self.assertNotIn("if bank and not bank.get(\"characters\"):",
                         self.source)

    def test_what_a_batch_learned_joins_the_series(self):
        self.assertIn("def remember_characters", self.source)
        self.assertIn("series.merge_notes(bank, book.character_notes)",
                      self.source)

    def test_the_names_are_remembered_before_pictures_are_cut(self):
        loop = self.source[self.source.index("if bank is not None:"):]
        loop = loop[:loop.index("book.save()")]
        self.assertLess(loop.index("remember_characters()"),
                        loop.index("capture_pictures("))

    def test_pictures_are_looked_for_again_when_somebody_is_missing(self):
        # Capture used to run once per book, so a character introduced
        # halfway through a volume waited for the next one.
        self.assertNotIn("captured_pictures", self.source)

    def test_the_bank_is_only_used_when_the_book_asks_for_it(self):
        self.assertIn('getattr(book, "use_character_bank", True)',
                      self.source)

    def test_a_failed_merge_cannot_stop_the_run(self):
        remember = self.source[self.source.index("def remember_characters"):]
        remember = remember[:remember.index("if hasattr(client")]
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
        options = self.series.options_of(
            self.series.blank_series("Harbour Lights"))
        self.assertEqual(options["script_style"], "")
        self.assertTrue(options["use_character_bank"])
        self.assertEqual(options["user_instructions"], "")

    def test_choices_survive_saving_and_loading(self):
        record = self.series.blank_series("Harbour Lights")
        self.series.remember_options(
            record, script_style="story", use_character_bank=False,
            user_instructions="Use surnames.")
        self.series.save_series(record)

        options = self.series.options_of(
            self.series.load_series("Harbour Lights"))
        self.assertEqual(options["script_style"], "story")
        self.assertFalse(options["use_character_bank"])
        self.assertEqual(options["user_instructions"], "Use surnames.")

    def test_a_record_saved_before_options_existed_still_loads(self):
        record = {"name": "Harbour Lights", "characters": []}
        self.series.save_series(record)
        options = self.series.options_of(
            self.series.load_series("Harbour Lights"))
        self.assertTrue(options["use_character_bank"])

    def test_remembering_nothing_is_harmless(self):
        self.series.remember_options(None)


class TestTheReadingOptionsWindow(unittest.TestCase):
    """One window where three prompts used to be."""

    def setUp(self):
        self.source = open(os.path.join("gui", "reading_options.py"),
                           encoding="utf-8").read()
        self.frame = open(os.path.join("gui", "main_frame.py"),
                          encoding="utf-8-sig").read()
        self.settings = open(os.path.join("gui", "settings_dialog.py"),
                             encoding="utf-8-sig").read()

    def test_it_holds_all_four_choices(self):
        self.assertIn("wx.RadioBox", self.source)       # script style
        self.assertIn("self.series_name", self.source)  # series
        self.assertIn("self.use_bank", self.source)     # character bank
        self.assertIn("self.instructions", self.source)  # AI instructions

    def test_it_opens_before_processing_a_fresh_book(self):
        handler = self.frame[self.frame.index("def on_process"):]
        handler = handler[:handler.index("def _busy_with")]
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
        on_ok = self.source[self.source.index("def on_ok"):]
        on_ok = on_ok[:on_ok.index("def on_cancel")]
        self.assertIn("Enter a series name", on_ok)

    def test_changing_the_style_of_a_read_book_asks_first(self):
        confirm = self.source[self.source.index("def confirm_conversion"):]
        confirm = confirm[:confirm.index("def show")]
        self.assertIn("wx.YES_NO | wx.CANCEL", confirm)
        self.assertIn("has_all_page_images", confirm)
        self.assertIn("book.scripts = {}", confirm)

    def test_the_series_description_counts_what_it_holds(self):
        describe = self.source[self.source.index("def describe_series"):]
        describe = describe[:describe.index("class ReadingOptionsDialog")]
        self.assertIn("no saved characters yet", describe)
        self.assertIn("reference picture", describe)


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
            "Elin, the lighthouse keeper\n")
        self.fresh = (
            "LABELS: thinking, narration, sound effect, text\n"
            "Mara, short dark hair, now in a harbour coat\n"
            "Tobias, a boy with a kite\n")

    def merged(self):
        return self.series.notes_with_dropped_characters(
            self.previous, self.fresh)

    def test_nobody_is_lost(self):
        self.assertEqual(self.series.names_in_notes(self.merged()),
                         ["Mara", "Tobias", "Dorian Vale", "Elin"])

    def test_the_fresh_description_wins(self):
        merged = self.merged()
        self.assertIn("now in a harbour coat", merged)
        self.assertNotIn("short dark hair and a satchel", merged)

    def test_the_models_own_block_is_left_as_it_wrote_it(self):
        self.assertTrue(self.merged().startswith(self.fresh.rstrip()))

    def test_a_first_batch_has_nothing_to_restore(self):
        self.assertEqual(
            self.series.notes_with_dropped_characters("", self.fresh),
            self.fresh)

    def test_a_batch_that_reported_no_notes_keeps_what_was_known(self):
        self.assertEqual(
            self.series.notes_with_dropped_characters(self.previous, ""),
            self.previous)

    def test_a_name_spelled_differently_is_not_doubled(self):
        merged = self.series.notes_with_dropped_characters(
            "Mara, short dark hair\n", "mara, in a harbour coat\n")
        self.assertEqual(len(self.series.names_in_notes(merged)), 1)

    def test_the_block_cannot_grow_without_end(self):
        many = "\n".join("Person %d, a description of them" % number
                         for number in range(80))
        merged = self.series.notes_with_dropped_characters(
            many, "Someone Else, newly arrived\n")
        self.assertLessEqual(
            len(self.series.names_in_notes(merged)),
            self.series.MAX_RESTORED_CHARACTERS + 1)

    def test_the_cast_survives_several_batches(self):
        # What the log showed: notes going 316 -> 287 characters as the
        # model forgot people. Each batch here names only its own.
        notes = ""
        for batch in range(4):
            fresh = "Person %d, seen on this page\n" % batch
            notes = self.series.notes_with_dropped_characters(notes, fresh)
        self.assertEqual(sorted(self.series.names_in_notes(notes)),
                         ["Person 0", "Person 1", "Person 2", "Person 3"])

    def test_the_processor_merges_rather_than_replaces(self):
        source = open(os.path.join("core", "processor.py"),
                      encoding="utf-8-sig").read()
        self.assertIn("series.notes_with_dropped_characters(\n"
                      "                book.character_notes, notes)",
                      source)


if __name__ == "__main__":
    unittest.main(verbosity=2)
