"""The questions about a page and their answers, as a web page. Each is a heading, so a screen
reader goes through them with H, or with 2 for the next question and 3 for the next answer."""

import re
from collections.abc import Sequence
from html import escape
from itertools import groupby

from . import languages, texts
from .ask import Exchange
from .texts import tr

_STYLE = """
body { font-family: sans-serif; max-width: 46em; margin: 0.5em auto;
       padding: 0 1em; line-height: 1.6; }
h2 { font-size: 1.15em; margin-top: 1.2em; }
h3 { font-size: 1.05em; margin: 0.7em 0 0.2em; }
h4 { font-size: 1em; margin: 0.8em 0 0.2em; }
p { margin: 0.4em 0; }
"""

# The Markdown that models write now and then, although they are asked for plain text.
_BULLET = re.compile(r"[*+-]\s+(.+)")
_HEADING = re.compile(r"#{1,6}\s*(.+?)\s*#*")
_RULE = re.compile(r"[-_*]{3,}")


def page(
    title: str, history: Sequence[Exchange], language: str, pending: Exchange | None = None
) -> str:
    """language: what the model answers in, so that a screen reader takes that voice for it.
    pending: a question that has no answer yet, and why not."""
    tag = languages.code(language)
    named = f'lang="{escape(tag)}" ' if tag else ""  # unknown for a comic in its own language
    parts = []
    for number, (question, answer) in enumerate(history, 1):
        said = f'<div {named}dir="auto">\n{answer_to_html(answer)}\n</div>'
        parts += [*_headings(number, question), said]
    if pending:
        question, status = pending
        parts += [*_headings(len(history) + 1, question), f"<p>{escape(status)}</p>"]
    return "\n".join(
        [
            "<!DOCTYPE html>",
            f'<html lang="{texts.spoken()}">',
            "<head>",
            '<meta charset="utf-8">',
            f"<title>{escape(tr('ask-document-title', title=title))}</title>",
            f"<style>{_STYLE}</style>",
            "</head>",
            "<body>",
            *(parts or [f"<p>{escape(tr('ask-no-questions-yet-type'))}</p>"]),
            "</body>",
            "</html>",
        ]
    )


def _headings(number: int, question: str) -> list[str]:
    asked = tr("ask-question-number", number=number, question=_inline(question))
    return [f"<h2>{asked}</h2>", f"<h3>{tr('ask-answer')}</h3>"]


def answer_to_html(text: str) -> str:
    """Headings, lists and paragraphs, and never a sign of Markdown for a reader to hear."""
    lines = [line.strip() for line in text.splitlines()]
    blocks = []
    for is_list, group in groupby(lines, lambda line: bool(_BULLET.fullmatch(line))):
        if is_list:
            items = (f"<li>{_inline(_BULLET.sub(r'\1', line))}</li>" for line in group)
            blocks.append(f"<ul>{''.join(items)}</ul>")
        else:
            blocks += [_block(line) for line in group if line and not _RULE.fullmatch(line)]
    return "\n".join(blocks)


def _block(line: str) -> str:
    if heading := _HEADING.fullmatch(line):
        return f"<h4>{_inline(heading[1])}</h4>"
    return f"<p>{_inline(line)}</p>"


def _inline(text: str) -> str:
    bold = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", escape(text))
    return re.sub(r"(?<!\w)\*(?!\s)(.+?)(?<!\s)\*(?!\w)", r"<em>\1</em>", bold)
