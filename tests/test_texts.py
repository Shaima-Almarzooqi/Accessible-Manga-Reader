"""The sentences in locale/: complete, used, and the same in every language."""

import ast
import re
from collections.abc import Iterator
from pathlib import Path

import pytest
from fluent.syntax import FluentParser
from fluent.syntax import ast as ftl
from fluent.syntax.visitor import Visitor

from core import texts

ROOT = Path(texts.__file__).parent.parent


class _Values(Visitor):
    """The names of the values a sentence puts in."""

    def __init__(self) -> None:
        self.names: set[str] = set()

    def visit_VariableReference(self, node: ftl.VariableReference) -> None:
        self.names.add(node.id.name)


def sentences(language: Path) -> dict[str, set[str]]:
    """Every key of a language with the values its sentence needs."""
    found: dict[str, set[str]] = {}
    for file in sorted(language.glob("*.ftl")):
        for entry in FluentParser().parse(file.read_text(encoding="utf-8")).body:
            assert not isinstance(entry, ftl.Junk), f"{file.name}: {entry.content!r}"
            if isinstance(entry, ftl.Message):
                assert entry.id.name not in found, f"{entry.id.name} is there twice"
                values = _Values()
                values.visit(entry)
                found[entry.id.name] = values.names
    return found


ENGLISH = sentences(texts.FOLDER / texts.ENGLISH)


def mistakes(language: Path) -> list[str]:
    """What is wrong with a translation. That a sentence is not there yet is not."""
    return [
        f"{key}: {'no such sentence' if key not in ENGLISH else 'other values than in English'}"
        for key, values in sentences(language).items()
        if key not in ENGLISH or values != ENGLISH[key]
    ]


def code() -> Iterator[ast.AST]:
    folders = [(ROOT / folder).rglob("*.py") for folder in ("core", "gui")]
    for file in [*folders[0], *folders[1], ROOT / "command_line.py"]:
        yield from ast.walk(ast.parse(file.read_text(encoding="utf-8")))


def test_every_sentence_the_code_asks_for_is_there_with_its_values() -> None:
    wrong = []
    for node in code():
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "tr":
            key = node.args[0]
            if isinstance(key, ast.Constant):
                given = {keyword.arg for keyword in node.keywords}
                if ENGLISH.get(str(key.value)) != given:
                    wrong.append(f"{key.value!r} with {given}")
    assert wrong == []


def test_no_sentence_is_left_that_nobody_says() -> None:
    said = {node.value for node in code() if isinstance(node, ast.Constant)}
    for file in (ROOT / "data").glob("*.toml"):  # a label of a voice or a service is named there
        said |= set(re.findall(r'"([\w-]+)"', file.read_text(encoding="utf-8")))
    assert set(ENGLISH) - said == set()


@pytest.mark.parametrize("language", texts.languages())
def test_a_translation_has_the_same_sentences_and_values(language: str) -> None:
    assert mistakes(texts.FOLDER / language) == []


def test_mistakes_in_a_translation_are_noticed(tmp_path: Path) -> None:
    (tmp_path / "some.ftl").write_text(
        "common-close-button = &Sluiten\n"
        "common-page-of = Pagina { $number } van { $total }\n"
        "common-nonsense = Onzin\n",
        encoding="utf-8",
    )
    assert mistakes(tmp_path) == [
        "common-page-of: other values than in English",
        "common-nonsense: no such sentence",
    ]


@pytest.fixture
def dutch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A Dutch Windows, and a translation of one sentence."""
    for language, close in (("en", "&Close"), ("nl", "&Sluiten")):
        (tmp_path / language).mkdir()
        (tmp_path / language / "common.ftl").write_text(f"close = {close}\n", encoding="utf-8")
    with (tmp_path / "en" / "common.ftl").open("a", encoding="utf-8") as english:
        english.write("pages = { $n ->\n    [one] { $n } page\n   *[other] { $n } pages\n }\n")
    (tmp_path / "en" / "manual.html").write_text("Read this.", encoding="utf-8")
    monkeypatch.setattr(texts, "FOLDER", tmp_path)
    monkeypatch.setattr(texts, "LANGUAGE", "nl")
    monkeypatch.setattr(texts, "_sentences", texts.load("nl"))


@pytest.mark.usefixtures("dutch")
def test_what_is_not_translated_yet_is_said_in_english() -> None:
    assert texts.tr("close") == "&Sluiten"
    assert (texts.tr("pages", n=1), texts.tr("pages", n=1200)) == ("1 page", "1200 pages")
    assert texts.document("manual.html") == "Read this."
    (texts.FOLDER / "nl" / "manual.html").write_text("Lees dit.", encoding="utf-8")
    assert texts.document("manual.html") == "Lees dit."


@pytest.mark.usefixtures("dutch")
def test_a_language_we_do_not_have_is_english(monkeypatch: pytest.MonkeyPatch) -> None:
    assert [bundle.get_translation("close") for bundle in texts.load("fy")] == ["&Close"]
    assert texts.spoken() == "nl"
    monkeypatch.setattr(texts, "LANGUAGE", "fy")
    assert texts.spoken() == "en"


def test_a_sentence_that_does_not_exist_is_a_mistake_of_ours() -> None:
    with pytest.raises(KeyError, match="no-such-key"):
        texts.tr("no-such-key")


def test_anything_can_be_put_in_a_sentence() -> None:
    said = texts.tr("common-unexpected-error", error=OSError('{disk} is "full"\nreally'))
    assert said == 'Unexpected error: {disk} is "full"\nreally'
