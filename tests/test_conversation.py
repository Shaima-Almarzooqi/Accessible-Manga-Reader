"""The questions about a page and their answers, as a web page."""

import re

import pytest

from core import conversation


def headings(page: str) -> list[str]:
    return re.findall(r"<(h\d>.*?)</h\d>", page)


def test_every_question_and_answer_is_a_heading() -> None:
    page = conversation.page("A & B", [("Who?", "Ann."), ("Why?", "Nobody knows.")])
    assert headings(page) == [
        "h2>Question 1: Who?",
        "h3>Answer",
        "h2>Question 2: Why?",
        "h3>Answer",
    ]
    assert "<title>Ask - A &amp; B</title>" in page


def test_before_the_first_question_the_reader_hears_what_to_do() -> None:
    assert "<p>No questions yet. Type a question" in conversation.page("A Book", [])


@pytest.mark.parametrize(
    ("said", "html"),
    [
        ("One.\n\nTwo.", "<p>One.</p>\n<p>Two.</p>"),
        ("### **Row 1 (top)** ##", "<h4><strong>Row 1 (top)</strong></h4>"),
        (
            "Look:\n*   **Panel 1:** A door.\n- A key.\n---\n+ A cat.",
            "<p>Look:</p>\n<ul><li><strong>Panel 1:</strong> A door.</li><li>A key.</li></ul>\n"
            "<ul><li>A cat.</li></ul>",
        ),
        ('He says: *"It was..."*', "<p>He says: <em>&quot;It was...&quot;</em></p>"),
        ("2*3*4 * 5 <b>&", "<p>2*3*4 * 5 &lt;b&gt;&amp;</p>"),
    ],
)
def test_no_sign_of_markdown_reaches_the_reader(said: str, html: str) -> None:
    assert conversation.answer_to_html(said) == html
