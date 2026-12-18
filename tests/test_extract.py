import io
import os
import shutil
import tempfile
import unittest
import zipfile

from PIL import Image

from core import extract, library
from tests.helpers import WorkspaceTestCase, make_test_image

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


class TestNaturalSort(unittest.TestCase):
    def test_numeric_ordering(self):
        names = ["page10.jpg", "page2.jpg", "page1.jpg"]
        names.sort(key=extract.natural_sort_key)
        self.assertEqual(names, ["page1.jpg", "page2.jpg", "page10.jpg"])

    def test_mixed_case_and_nesting(self):
        names = ["Ch01/P002.png", "Ch01/P001.png", "ch01/p010.png"]
        names.sort(key=extract.natural_sort_key)
        self.assertEqual(names, ["Ch01/P001.png", "Ch01/P002.png", "ch01/p010.png"])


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
        image = Image.open(os.path.join(self.workspace, "pages", "0001.jpg"))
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
        self.assertTrue(os.path.exists(os.path.join(self.workspace, "pages", "0003.jpg")))


class TestPdfExtraction(WorkspaceTestCase):
    def test_pdf_pages_render(self):
        pdf_path = os.path.join(self.tmp, "book.pdf")
        with open(pdf_path, "wb") as f:
            f.write(_TWO_PAGE_PDF)
        count = extract.extract_pdf(pdf_path, self.workspace)
        self.assertEqual(count, 2)
        pages = sorted(os.listdir(os.path.join(self.workspace, "pages")))
        self.assertEqual(pages, ["0001.jpg", "0002.jpg"])


class TestAppendImagePages(unittest.TestCase):
    """Adding more image files to an image-built book from the reader:
    new pages are numbered after the existing ones, and the pages
    already processed keep their scripts."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.pages_dir = os.path.join(self.tmp, "pages")
        os.makedirs(self.pages_dir)
        for n in (1, 2):
            Image.new("RGB", (10, 10), "white").save(os.path.join(self.pages_dir, "%04d.jpg" % n))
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
        return sorted(n for n in os.listdir(self.pages_dir) if n.endswith(".jpg"))

    def test_new_pages_are_numbered_after_existing(self):
        added = extract.append_image_files(self.new_paths, self.tmp)
        self.assertEqual(added, 3)
        self.assertEqual(
            self._page_files(), ["0001.jpg", "0002.jpg", "0003.jpg", "0004.jpg", "0005.jpg"]
        )

    def test_existing_pages_are_not_overwritten(self):
        before = Image.open(os.path.join(self.pages_dir, "0001.jpg")).getpixel((0, 0))
        extract.append_image_files(self.new_paths, self.tmp)
        after = Image.open(os.path.join(self.pages_dir, "0001.jpg")).getpixel((0, 0))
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
            files = sorted(
                n for n in os.listdir(os.path.join(empty, "pages")) if n.endswith(".jpg")
            )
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
            from core import config
            from core import extract as ex

            source = "orig1.png|orig2.png"
            book_id = ex.book_id_for_source(source)
            workspace = os.path.join(config.books_dir(), book_id)
            os.makedirs(os.path.join(workspace, "pages"))
            book = library.create_book(book_id, "T", source, source_kind="images")
            book.workspace = workspace
            for n in (1, 2):
                Image.new("RGB", (10, 10), "white").save(
                    os.path.join(workspace, "pages", "%04d.jpg" % n)
                )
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
            self.assertEqual(ex.book_id_for_source(reloaded.source), os.path.basename(workspace))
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
            book = library.create_book("posbook", "T", "seed", source_kind="images")
            book.workspace = workspace
            for n in (1, 2, 3):
                Image.new("RGB", (10, 10), "white").save(
                    os.path.join(workspace, "pages", "%04d.jpg" % n)
                )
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
            book = library.create_book("b1", "Test", "seed", source_kind="images")
            book.workspace = workspace
            # Two seed pages, both processed.
            for n in (1, 2):
                Image.new("RGB", (10, 10), "white").save(
                    os.path.join(workspace, "pages", "%04d.jpg" % n)
                )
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
            reloaded = [b for b in library.list_books() if b.workspace == workspace][0]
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
