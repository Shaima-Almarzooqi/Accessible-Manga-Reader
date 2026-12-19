"""A web page, where a screen reader has its keys: H for the next heading, 2 for the next page,
3 for the next panel. Also what the PDF is printed from."""

import html
from pathlib import Path

from core import languages
from core.library import Book

from .outline import outline, title_of

_STYLE = """
body { font-family: sans-serif; max-width: 46em; margin: 1em auto;
       padding: 0 1em; line-height: 1.6; }
h1 { font-size: 1.5em; }
h2 { font-size: 1.25em; margin-top: 1.5em; }
h3 { font-size: 1.05em; margin-top: 1em; }
p { margin: 0.4em 0; }
"""


def direction(tag: str) -> str:
    return "rtl" if languages.is_rtl(tag) else "ltr"


def build(book: Book, labels: bool, language: str) -> str:
    """Every line takes its direction from its own first letters: an English title in an Arabic
    book would otherwise have its full stop at the wrong end."""
    tag = languages.code(language)
    # An unknown language is not named: a screen reader would choose the wrong voice.
    named = f'lang="{html.escape(tag)}" ' if tag else ""
    parts = [
        "<!DOCTYPE html>",
        f'<html {named}dir="{direction(tag)}">',
        "<head>",
        '<meta charset="utf-8">',
        f"<title>{html.escape(title_of(book))}</title>",
        f"<style>{_STYLE}</style>",
        "</head>",
        "<body>",
        *(
            f'<{item.tag} dir="auto">{html.escape(item.text)}</{item.tag}>'
            for item in outline(book, labels)
        ),
        "</body>",
        "</html>",
    ]
    return "\n".join(parts)


def write(book: Book, path: Path, labels: bool, language: str) -> None:
    path.write_text(build(book, labels, language), encoding="utf-8")
