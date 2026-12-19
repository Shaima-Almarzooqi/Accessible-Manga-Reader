"""The questions about a page and their answers, as a web page. Each is a heading, so a screen
reader goes through them with H, or with 2 for the next question and 3 for the next answer."""

import re
from collections.abc import Iterable
from html import escape
from itertools import groupby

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


def page(title: str, exchanges: Iterable[tuple[str, str]]) -> str:
    """A question with what there is to say to it: the answer, or that it is not there yet."""
    parts = []
    for number, (question, answer) in enumerate(exchanges, 1):
        heading = tr("ask-question-number", number=number, question=_inline(question))
        parts += [f"<h2>{heading}</h2>", f"<h3>{tr('ask-answer')}</h3>", answer_to_html(answer)]
    return "\n".join(
        [
            "<!DOCTYPE html>",
            '<html lang="en">',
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
