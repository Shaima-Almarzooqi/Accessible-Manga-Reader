import os
import unittest

import pytest

from core import app_settings, ask, library
from core.services.errors import ApiError
from tests.conftest import MakeBook
from tests.helpers import WorkspaceTestCase, make_test_image
from tests.internet import Internet, refusal


class TestAskFeature(WorkspaceTestCase):
    def _book(self, pages=3):
        book = library.Book(self.workspace)
        book.title = "Ask Book"
        pages_dir = os.path.join(self.workspace, "pages")
        os.makedirs(pages_dir, exist_ok=True)
        for i in range(1, pages + 1):
            make_test_image().save(os.path.join(pages_dir, "%04d.jpg" % i), "JPEG")
        book.detect_page_count()
        book.scripts = {1: "Panel 1 (top right): A door.", 2: "Panel 1 (top right): A key."}
        book.character_notes = "Aiko: short dark hair."
        return book

    def test_ask_content_includes_context_and_images(self):
        book = self._book()
        content = ask.build_ask_content(
            book, [1, 2], "Whose door is that?", history=[("Earlier q?", "Earlier a.")]
        )
        images = [c for c in content if c.get("type") == "image"]
        self.assertEqual(len(images), 2)
        text = " ".join(c["text"] for c in content if c.get("type") == "text")
        self.assertIn("Aiko: short dark hair.", text)
        self.assertIn("A door.", text)
        self.assertIn("Earlier q?", text)
        self.assertIn("Whose door is that?", text)

    def test_ask_question_caps_pages_and_returns_answer(self):
        from core.services import connect

        class FakeClient:
            def __init__(self):
                self.seen_pages = None

            def request_scripts(self, system_prompt, content, cancel_check=None):
                self.seen_pages = [c for c in content if c.get("type") == "image"]
                return "  The door belongs to Aiko.  "

        fake = FakeClient()
        original = connect.create_client
        connect.create_client = lambda settings, patience: fake
        try:
            book = self._book(pages=29)
            settings = dict(app_settings.DEFAULTS)
            settings["gemini_api_keys"] = ["k"]
            answer = ask.ask_question(book, settings, "Whose door?", list(range(1, 30)))
        finally:
            connect.create_client = original
        self.assertEqual(answer, "The door belongs to Aiko.")
        self.assertLessEqual(len(fake.seen_pages), ask.MAX_ASK_PAGES)


class TestAskAnswerFormatting(unittest.TestCase):
    SAMPLE = (
        "Based on **Page 2**, a detective explains.\n"
        "### **Row 1 (Top of the page)**\n"
        "*   **Panel 1:** The mansion.\n"
        "*   **Panel 2:** The room.\n"
        "---\n"
        'He begins: *"IT WAS..."*'
    )

    def test_markdown_symbols_never_reach_the_reader(self):
        html_out = ask.answer_to_html(self.SAMPLE)
        for symbol in ("**", "###", "---", "* "):
            self.assertNotIn(symbol, html_out)
        self.assertIn("<h4>", html_out)
        self.assertIn("<ul>", html_out)
        self.assertIn("<strong>Page 2</strong>", html_out)

    def test_plain_prose_becomes_paragraphs(self):
        html_out = ask.answer_to_html("First line.\n\nSecond line.")
        self.assertEqual(html_out.count("<p>"), 2)

    def test_content_is_escaped(self):
        html_out = ask.answer_to_html("A <script> tag & more")
        self.assertNotIn("<script>", html_out)
        self.assertIn("&lt;script&gt;", html_out)
        self.assertIn("&amp;", html_out)

    def test_conversation_headings_per_question(self):
        doc = ask.conversation_html("Book", [("Q one?", "Answer one."), ("Q two?", "Answer two.")])
        self.assertIn("<h2>Question 1: Q one?</h2>", doc)
        # The newest heading also carries the jump anchor.
        self.assertIn("Question 2: Q two?</h2>", doc)


class TestAskConversationDocument(unittest.TestCase):
    """The document the Ask window shows: questions and answers are both
    headings, and it is never blank."""

    def test_question_and_answer_are_both_headings(self):
        doc = ask.conversation_html("Book", [("Q?", "A.")])
        self.assertIn("Question 1: Q?</h2>", doc)
        self.assertIn("<h3>Answer</h3>", doc)

    def test_empty_conversation_still_has_a_document(self):
        doc = ask.conversation_html("Book", [])
        self.assertIn("<title>", doc)
        self.assertIn("No questions yet", doc)

    def test_pending_question_is_shown_with_progress_note(self):
        doc = ask.conversation_html("Book", [], pending=("Why is she running?", ask.WAITING_TEXT))
        self.assertIn("Question 1: Why is she running?</h2>", doc)
        self.assertIn("<h3>Answer</h3>", doc)
        self.assertIn("Waiting for the answer", doc)
        self.assertNotIn("No questions yet", doc)

    def test_pending_question_follows_completed_ones(self):
        doc = ask.conversation_html(
            "Book", [("First?", "Done.")], pending=("Second?", ask.STOPPED_TEXT)
        )
        self.assertIn("Question 1: First?</h2>", doc)
        self.assertIn("Question 2: Second?</h2>", doc)
        self.assertLess(doc.index("First?"), doc.index("Second?"))
        self.assertIn("Stopped before the AI answered", doc)

    def test_waiting_note_stays_free_of_mechanics(self):
        self.assertNotIn("page images", ask.WAITING_TEXT)

    def test_document_carries_no_script(self):
        doc = ask.conversation_html("Book", [("First?", "Done."), ("Second?", "Also done.")])
        self.assertIn("<body>", doc)
        self.assertNotIn("onload", doc)
        self.assertNotIn("tabindex", doc)


def test_somebody_waiting_for_an_answer_hears_sooner_that_it_failed(
    internet: Internet, make_book: MakeBook
) -> None:
    internet.answers = [refusal(503)]
    settings = {**app_settings.DEFAULTS, "gemini_api_keys": ["key"]}
    with pytest.raises(ApiError, match="after 2 attempts"):
        ask.ask_question(make_book("A book"), settings, "Who is this?", [1])
    assert internet.waits == [0, 4]
