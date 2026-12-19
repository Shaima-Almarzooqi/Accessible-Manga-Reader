"""A Word document: a zip of XML, made by hand as the EPUB is. Headings have Word's own styles,
since text that only looks large is not found by a screen reader."""

import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

from core import languages
from core.library import Book

from .outline import Item, outline

_XML = '<?xml version="1.0" encoding="UTF-8"?>\n'
_MAIN = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_PACKAGE = "http://schemas.openxmlformats.org/package/2006"
_RELATIONS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_PARTS = "application/vnd.openxmlformats-officedocument.wordprocessingml"

_CONTENT_TYPES = f"""{_XML}<Types xmlns="{_PACKAGE}/content-types">
  <Default Extension="rels"
      ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/word/document.xml" ContentType="{_PARTS}.document.main+xml"/>
  <Override PartName="/word/styles.xml" ContentType="{_PARTS}.styles+xml"/>
</Types>
"""

# In half points. The outline level puts a heading in Word's navigation pane.
_SIZES = {1: 36, 2: 30, 3: 26}


def _relations(target: str, kind: str) -> str:
    return f"""{_XML}<Relationships
    xmlns="{_PACKAGE}/relationships">
  <Relationship Id="rId1" Target="{target}"
      Type="{_RELATIONS}/{kind}"/>
</Relationships>
"""


def _styles() -> str:
    headings = "\n".join(
        f'<w:style w:type="paragraph" w:styleId="Heading{level}">'
        f'<w:name w:val="heading {level}"/>'
        '<w:basedOn w:val="Normal"/>'
        f'<w:pPr><w:outlineLvl w:val="{level - 1}"/></w:pPr>'
        f'<w:rPr><w:b/><w:sz w:val="{size}"/></w:rPr>'
        "</w:style>"
        for level, size in _SIZES.items()
    )
    return f"""{_XML}<w:styles xmlns:w="{_MAIN}">
<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>
{headings}
</w:styles>"""


def _paragraph(item: Item, language: str) -> str:
    rtl = languages.is_rtl(language)
    style = "" if item.tag == "p" else f'<w:pStyle w:val="Heading{item.tag[1]}"/>'
    layout = style + ("<w:bidi/>" if rtl else "")
    tag = escape(language)
    both = f' w:bidi="{tag}"' if rtl else ""
    spoken = (f'<w:lang w:val="{tag}"{both}/>' if tag else "") + ("<w:rtl/>" if rtl else "")
    return (
        f"<w:p>{f'<w:pPr>{layout}</w:pPr>' if layout else ''}"
        f"<w:r>{f'<w:rPr>{spoken}</w:rPr>' if spoken else ''}"
        f'<w:t xml:space="preserve">{escape(item.text)}</w:t></w:r></w:p>'
    )


def write(book: Book, path: Path, labels: bool, language: str) -> None:
    tag = languages.code(language)
    body = "\n".join(_paragraph(item, tag) for item in outline(book, labels))
    document = f'{_XML}<w:document xmlns:w="{_MAIN}"><w:body>\n{body}\n</w:body></w:document>\n'
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", _CONTENT_TYPES)
        archive.writestr("_rels/.rels", _relations("word/document.xml", "officeDocument"))
        archive.writestr("word/_rels/document.xml.rels", _relations("styles.xml", "styles"))
        archive.writestr("word/styles.xml", _styles())
        archive.writestr("word/document.xml", document)
