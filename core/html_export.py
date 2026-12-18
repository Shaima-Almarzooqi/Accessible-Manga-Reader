"""Build an HTML document of a processed book for reading in a web
browser, where screen reader browse mode gives heading navigation for
free: H jumps to the next heading, 2 to the next page, 3 to the next
panel.

Heading structure:
  h1  book title
  h2  Page N of M
  h3  Panel i of k (position)   -- only when panel labels are shown

With panel labels hidden the page reads as a continuous narrative under
its h2, with the panel prefixes stripped and every line a paragraph.
"""

import html

from . import languages, library, prompts
from .texts import tr

PAGE_STYLE = """
body { font-family: sans-serif; max-width: 46em; margin: 1em auto;
       padding: 0 1em; line-height: 1.6; }
h1 { font-size: 1.5em; }
h2 { font-size: 1.25em; margin-top: 1.5em; }
h3 { font-size: 1.05em; margin-top: 1em; }
p { margin: 0.4em 0; }
"""


def _paragraphs(text):
    lines = [html.escape(line.strip()) for line in text.splitlines() if line.strip()]
    # dir="auto" lets each line take its direction from its own first
    # strong character. A book's text and the app's current output
    # language can disagree -- an English book exported while the
    # setting says Arabic, or an Arabic book quoting an English title --
    # and forcing one direction on everything moves punctuation to the
    # wrong end of the line and runs words together.
    return "\n".join('<p dir="auto">%s</p>' % line for line in lines)


def build_html(book, show_panel_labels=True, language="en"):
    """Return a complete HTML document for the whole book."""
    show_panel_labels = library.show_panel_labels_for(book, show_panel_labels)
    language = languages.code(language)
    direction = "rtl" if languages.is_rtl(language) else "ltr"
    title = html.escape(book.title or tr("common-book"))
    # An unknown language is left unstated rather than guessed: each
    # block already carries dir="auto", so the text still reads the
    # right way round.
    opening = '<html dir="%s">' % direction
    if language:
        opening = '<html lang="%s" dir="%s">' % (html.escape(language), direction)
    parts = [
        "<!DOCTYPE html>",
        opening,
        "<head>",
        '<meta charset="utf-8">',
        "<title>%s</title>" % title,
        "<style>%s</style>" % PAGE_STYLE,
        "</head>",
        "<body>",
        '<h1 dir="auto">%s</h1>' % title,
    ]
    for number in range(1, book.page_count + 1):
        parts.append(
            '<h2 dir="auto">%s</h2>'
            % tr("common-page-of", number=number, page_count=book.page_count)
        )
        script = book.scripts.get(number)
        if not script:
            parts.append('<p dir="auto">%s</p>' % tr("common-page-not-processed"))
            continue
        if show_panel_labels:
            panels = prompts.split_panels(script)
            for index, panel in enumerate(panels, start=1):
                position = prompts.panel_position(panel)
                heading = tr("common-panel-of", index=index, panels=len(panels))
                if position:
                    heading += " (%s)" % position
                parts.append('<h3 dir="auto">%s</h3>' % html.escape(heading))
                parts.append(_paragraphs(prompts.strip_panel_labels(panel)))
        else:
            parts.append(_paragraphs(prompts.strip_panel_labels(script)))
    parts.append("</body>")
    parts.append("</html>")
    return "\n".join(parts)
