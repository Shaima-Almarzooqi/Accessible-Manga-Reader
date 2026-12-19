"""An EPUB: a zip of web pages and a little about them. Of these formats it reads best with a
screen reader. Made by hand, so there is no library to ship and the headings are as they should."""

import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

from core import languages
from core.library import Book
from core.texts import tr

from .outline import Item, outline, title_of
from .web import direction

_CONTAINER = """<?xml version="1.0" encoding="UTF-8"?>
<container version="1.0"
    xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
  <rootfiles>
    <rootfile full-path="OEBPS/package.opf"
        media-type="application/oebps-package+xml"/>
  </rootfiles>
</container>
"""


def _language(tag: str) -> str:
    named = f'lang="{tag}" xml:lang="{tag}" ' if tag else ""
    return f'{named}dir="{direction(tag)}"'


def _content(title: str, items: list[Item], language: str) -> str:
    """The book. A page has an id, for the contents to lead to."""
    body = "\n".join(
        f'<{item.tag}{_id(number, item)} dir="auto">{escape(item.text)}</{item.tag}>'
        for number, item in enumerate(items)
    )
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<html xmlns="http://www.w3.org/1999/xhtml" {_language(language)}>
<head><title>{escape(title)}</title></head>
<body>
{body}
</body>
</html>
"""


def _id(number: int, item: Item) -> str:
    return f' id="p{number}"' if item.tag == "h2" else ""


def _contents(items: list[Item], language: str) -> str:
    links = "\n".join(
        f'<li><a href="content.xhtml#p{number}">{escape(item.text)}</a></li>'
        for number, item in enumerate(items)
        if item.tag == "h2"
    )
    title = escape(tr("export-contents"))
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<html xmlns="http://www.w3.org/1999/xhtml"
      xmlns:epub="http://www.idpf.org/2007/ops" {_language(language)}>
<head><title>{title}</title></head>
<body>
<nav epub:type="toc" id="toc"><h1>{title}</h1>
<ol>
{links}
</ol>
</nav>
</body>
</html>
"""


def _package(book: Book, language: str) -> str:
    """A language is obligatory here. "und" is the word for one that is not known."""
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0"
         unique-identifier="bookid">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:identifier id="bookid">{escape(f"amr-{book.workspace.name}")}</dc:identifier>
    <dc:title>{escape(title_of(book))}</dc:title>
    <dc:language>{language or "und"}</dc:language>
    <meta property="dcterms:modified">2000-01-01T00:00:00Z</meta>
  </metadata>
  <manifest>
    <item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>
    <item id="content" href="content.xhtml" media-type="application/xhtml+xml"/>
  </manifest>
  <spine>
    <itemref idref="content"/>
  </spine>
</package>
"""


def write(book: Book, path: Path, labels: bool, language: str) -> None:
    tag = languages.code(language)
    items = outline(book, labels)
    with zipfile.ZipFile(path, "w") as archive:
        # First, and not compressed, or an e-reader does not know what it is.
        archive.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip")
        archive.writestr("META-INF/container.xml", _CONTAINER)
        archive.writestr("OEBPS/package.opf", _package(book, tag))
        archive.writestr("OEBPS/nav.xhtml", _contents(items, tag))
        archive.writestr("OEBPS/content.xhtml", _content(title_of(book), items, tag))
