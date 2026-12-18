from core import library
from tests.helpers import WorkspaceTestCase


class TestHtmlExport(WorkspaceTestCase):
    def _book(self):
        book = library.Book(self.workspace)
        book.title = "HTML <Test> & Co"
        book.page_count = 2
        book.scripts[1] = (
            "Panel 1 (top right): A <b>boy</b> runs.\n"
            'Aiko: "Wait & see!"\n'
            "Panel 2 (bottom left): Silent."
        )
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
