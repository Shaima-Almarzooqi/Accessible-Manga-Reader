"""What each format holds. All of them are made from one outline, which has the first tests."""

import zipfile
from pathlib import Path
from xml.dom import minidom

import pytest

from core import diagnostics, exporting, languages
from core.exporting.outline import outline
from core.library import Book


@pytest.fixture
def book(tmp_path: Path) -> Book:
    scripts = {
        1: 'Panel 1 (top right): A <b>street</b>.\nAiko: "Late & wet."\n'
        "Panel 2 (top left): A clock.",
        2: "Panel 1 (top right): Kenta runs.",
    }
    return Book(tmp_path, title="Harbour <Lights>", page_count=3, scripts=scripts)


def saved(book: Book, ending: str, labels: bool = True, language: str = "English") -> Path:
    path = book.workspace / f"saved{ending}"
    exporting.save(book, path, labels, language)
    return path


def inside(path: Path, name: str) -> str:
    with zipfile.ZipFile(path) as archive:
        return archive.read(name).decode()


# The outline.


def test_a_book_has_a_heading_per_page_and_per_panel(book: Book) -> None:
    assert outline(book, labels=True) == [
        ("h1", "Harbour <Lights>"),
        ("h2", "Page 1 of 3"),
        ("h3", "Panel 1 of 2 (top right)"),
        ("p", "A <b>street</b>."),
        ("p", 'Aiko: "Late & wet."'),
        ("h3", "Panel 2 of 2 (top left)"),
        ("p", "A clock."),
        ("h2", "Page 2 of 3"),
        ("h3", "Panel 1 of 1 (top right)"),
        ("p", "Kenta runs."),
        ("h2", "Page 3 of 3"),
        ("p", "(This page has not been processed yet.)"),
    ]


def test_without_labels_and_in_a_story_there_are_no_panels(book: Book) -> None:
    plain = outline(book, labels=False)
    assert [item.tag for item in plain].count("h3") == 0
    assert ("p", "A clock.") in plain
    book.script_style = "story"
    assert outline(book, labels=True) == plain


def test_a_few_pages_keep_their_number_in_the_book(book: Book) -> None:
    headings = [item.text for item in outline(book, labels=False, pages=[2]) if item.tag == "h2"]
    assert headings == ["Page 2 of 3"]


# Plain text and the web page.


def test_text_is_what_the_reader_shows(book: Book) -> None:
    assert saved(book, ".txt").read_text(encoding="utf-8") == book.full_text()
    assert "Panel 1" not in saved(book, ".txt", labels=False).read_text(encoding="utf-8")


def test_a_web_page_has_the_headings_and_nothing_of_the_script_is_markup(book: Book) -> None:
    page = saved(book, ".html").read_text(encoding="utf-8")
    assert '<html lang="en" dir="ltr">' in page
    assert "<title>Harbour &lt;Lights&gt;</title>" in page
    assert '<h1 dir="auto">Harbour &lt;Lights&gt;</h1>' in page
    assert '<h2 dir="auto">Page 1 of 3</h2>' in page
    assert '<h3 dir="auto">Panel 1 of 2 (top right)</h3>' in page
    assert '<p dir="auto">A &lt;b&gt;street&lt;/b&gt;.</p>' in page


@pytest.mark.parametrize(
    ("language", "opening"),
    [
        ("Arabic", '<html lang="ar" dir="rtl">'),
        ("pt-BR", '<html lang="pt-BR" dir="ltr">'),
        # What it is we do not know, and English would be read in the wrong voice.
        (languages.ORIGINAL, '<html dir="ltr">'),
    ],
)
def test_a_web_page_says_its_language(book: Book, language: str, opening: str) -> None:
    assert opening in saved(book, ".html", language=language).read_text(encoding="utf-8")


# EPUB.


def test_an_epub_begins_with_its_type_uncompressed(book: Book) -> None:
    with zipfile.ZipFile(saved(book, ".epub")) as archive:
        first = archive.infolist()[0]
        assert (first.filename, first.compress_type) == ("mimetype", zipfile.ZIP_STORED)
        assert archive.read(first) == b"application/epub+zip"


def test_the_contents_of_an_epub_lead_to_every_page(book: Book) -> None:
    path = saved(book, ".epub")
    contents, content = (inside(path, f"OEBPS/{name}.xhtml") for name in ("nav", "content"))
    links = [
        node.getAttribute("href")
        for node in minidom.parseString(contents).getElementsByTagName("a")
    ]
    pages = [
        node.getAttribute("id") for node in minidom.parseString(content).getElementsByTagName("h2")
    ]
    assert links == [f"content.xhtml#{page}" for page in pages]
    assert len(pages) == 3
    assert 'epub:type="toc"' in contents


def test_an_epub_has_the_headings_the_language_and_the_direction(book: Book) -> None:
    path = saved(book, ".epub", language="Arabic")
    content = inside(path, "OEBPS/content.xhtml")
    assert content.count("<h3 ") == 3
    assert '<p dir="auto">A &lt;b&gt;street&lt;/b&gt;.</p>' in content
    for name in ("nav", "content"):
        assert 'lang="ar" xml:lang="ar" dir="rtl"' in inside(path, f"OEBPS/{name}.xhtml")
    assert "<dc:language>ar</dc:language>" in inside(path, "OEBPS/package.opf")


def test_an_epub_in_a_language_we_do_not_know_says_so(book: Book) -> None:
    """The standard wants one, and "und" is the word for one that is not known."""
    path = saved(book, ".epub", language=languages.ORIGINAL)
    assert "<dc:language>und</dc:language>" in inside(path, "OEBPS/package.opf")
    for name in ("nav", "content"):
        page = inside(path, f"OEBPS/{name}.xhtml")
        assert "lang=" not in page
        assert 'dir="ltr"' in page


# Word.


def test_word_is_not_told_a_language_we_do_not_know(book: Book) -> None:
    path = saved(book, ".docx", language=languages.ORIGINAL)
    assert "<w:lang" not in inside(path, "word/document.xml")


def test_word_gets_its_own_heading_styles(book: Book) -> None:
    path = saved(book, ".docx")
    document = inside(path, "word/document.xml")
    assert [document.count(f'w:val="Heading{level}"') for level in (1, 2, 3)] == [1, 3, 3]
    assert inside(path, "word/styles.xml").count("outlineLvl") == 3
    assert "bidi" not in document


def test_word_gets_arabic_from_right_to_left(book: Book) -> None:
    document = inside(saved(book, ".docx", language="Arabic"), "word/document.xml")
    assert '<w:lang w:val="ar" w:bidi="ar"/><w:rtl/>' in document
    assert document.count("<w:bidi/>") == document.count("<w:p>")


@pytest.mark.parametrize("ending", [".epub", ".docx"])
def test_every_part_is_xml(book: Book, ending: str) -> None:
    with zipfile.ZipFile(saved(book, ending)) as archive:
        for name in archive.namelist():
            if name != "mimetype":
                minidom.parseString(archive.read(name))


# The log.


def test_the_log_says_how_an_export_went(book: Book, monkeypatch: pytest.MonkeyPatch) -> None:
    events: list[str] = []
    monkeypatch.setattr(diagnostics, "write", lambda _area, event, **_rest: events.append(event))
    monkeypatch.setattr(
        diagnostics, "failure", lambda _area, event, *_error, **_r: events.append(event)
    )
    saved(book, ".txt")
    with pytest.raises(OSError):
        exporting.save(book, book.workspace / "nowhere" / "book.txt", True, "English")
    assert events == ["started", "finished", "started", "failed"]
