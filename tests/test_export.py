import os
import shutil
import tempfile
import unittest
import zipfile

from core import library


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
            1: 'Panel 1 (top right): A street.\nAiko: "Late."\nPanel 2 (top left): A clock.',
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
        self.assertEqual(kinds.count("h2"), 2)  # one per page
        self.assertEqual(kinds.count("h3"), 3)  # panels across both pages
        self.assertIn("p", kinds)

    def test_outline_without_panel_labels_has_no_panel_headings(self):
        items = self.export.book_outline(self.book, show_panel_labels=False)
        self.assertEqual([k for k, _ in items].count("h3"), 0)
        self.assertEqual([k for k, _ in items].count("h2"), 2)

    def test_story_narration_hides_its_internal_panel_markers(self):
        self.book.script_style = "story"
        items = self.export.book_outline(self.book, show_panel_labels=True)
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
        self.assertEqual(archive.infolist()[0].compress_type, zipfile.ZIP_STORED)
        self.assertEqual(archive.read("mimetype"), b"application/epub+zip")

    def test_epub_parts_are_well_formed_xml(self):
        import xml.dom.minidom as dom

        archive = self._epub()
        for name in (
            "META-INF/container.xml",
            "OEBPS/package.opf",
            "OEBPS/nav.xhtml",
            "OEBPS/content.xhtml",
        ):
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
        for language, expected in (
            ("Arabic", "rtl"),
            ("English", "ltr"),
            ("fa", "rtl"),
            ("ja", "ltr"),
        ):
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
        for required in (
            "[Content_Types].xml",
            "_rels/.rels",
            "word/document.xml",
            "word/styles.xml",
        ):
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
            self.assertFalse(
                self.export._write_tagged_pdf(self.book, self._path("none.pdf"), True, "English")
            )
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
                item.split("=", 1)[1] for item in command if item.startswith("--print-to-pdf=")
            )
            with open(target, "wb") as handle:
                handle.write(b"%PDF test")
            return type("Result", (), {"returncode": 0, "stdout": "", "stderr": ""})()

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
            self.assertTrue(
                self.export._write_tagged_pdf(self.book, path, True, "Arabic", diagnostics)
            )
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
            next(item for item in command if item.startswith("--user-data-dir="))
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
                item.split("=", 1)[1] for item in command if item.startswith("--print-to-pdf=")
            )
            with open(target, "wb") as handle:
                handle.write(b"%PDF test")
            return type("Result", (), {"returncode": 0, "stdout": "", "stderr": ""})()

        def fake_check(path, diagnostics=None):
            return commands[-1][0] == "chrome"

        self.export._find_browsers = lambda: ["edge", "chrome"]
        self.export.subprocess.run = fake_run
        self.export.has_structure_tree = fake_check
        diagnostics = {}
        try:
            self.assertTrue(
                self.export._write_tagged_pdf(
                    self.book, self._path("fallback.pdf"), True, "English", diagnostics
                )
            )
        finally:
            self.export._find_browsers = original_browsers
            self.export.subprocess.run = original_run
            self.export.has_structure_tree = original_check
        self.assertEqual([command[0] for command in commands], ["edge", "edge", "edge", "chrome"])
        self.assertEqual(diagnostics["selected_browser"], "chrome")

    def test_pdf_failure_reports_a_packaged_validator_error(self):
        message = self.export._pdf_failure_message(
            {
                "attempts": [
                    {
                        "output_exists": True,
                        "validation": {
                            "validator_error": "ImportError: missing pdfium",
                        },
                    }
                ],
            }
        )
        self.assertIn("could not verify", message)
        self.assertIn("missing pdfium", message)
        self.assertIn("EPUB", message)

    def test_pdf_failure_explains_success_code_without_an_output(self):
        message = self.export._pdf_failure_message(
            {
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
            }
        )
        self.assertIn("Microsoft Edge and Google Chrome", message)
        self.assertIn("Google Chrome reported success but produced no PDF", message)
        self.assertNotIn("exit code 0", message)

    @unittest.skip("PDFium returns Chromium Arabic text in visual rather than logical order")
    def test_real_browser_pdf_keeps_arabic_text_and_tags(self):
        if not self.export._find_browser():
            self.skipTest("Edge or Chrome not installed")
        self.book.title = (
            "\u0643\u062a\u0627\u0628 \u0627\u0644\u0627\u062e\u062a\u0628\u0627\u0631"
        )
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
            extracted = "".join(page.get_textpage().get_text_range() for page in document)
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
