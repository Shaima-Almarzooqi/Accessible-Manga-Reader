"""What the app sends to a model, held word for word.

The refactor moves this code around; these files prove that nothing a model
receives has changed. When a change is meant, write them again and read the
difference before committing it:

    python -m tests.test_golden
"""

import base64
import hashlib
import itertools
import json
from pathlib import Path
from typing import Any

import pytest

from core import ask, library, prompts
from core.services.content import build_content
from tests.internet import client

GOLDEN = Path(__file__).parent / "golden"
COMIC_TYPES = ("manga", "manhwa", "webtoon", "western")
STYLES = ("panel", "story")
VERBOSITIES = ("concise", "detailed", "extensive")
LANGUAGES = ("English", "Arabic", "Original (same as the comic)")
# One white point.
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAAAAAA6fptVAAAACklEQVR4nGP4DwABAQEAsTjZdgAAAABJRU5ErkJggg=="
)


def system_prompt(comic_type: str, style: str, verbosity: str, language: str) -> str:
    return prompts.build_system_prompt(comic_type, verbosity, language, script_style=style)


def prompt_files() -> dict[str, str]:
    """One readable prompt per comic type and style, and those for other questions."""
    asked = {
        f"ask-{comic_type}.txt": prompts.build_ask_system_prompt(comic_type, "Dutch")
        for comic_type in COMIC_TYPES
    }
    return {
        **asked,
        "pictures.txt": "\n\n".join(prompts.build_picture_request("Ann, red hair")),
        "check-panel.txt": "\n\n".join(prompts.build_check_request('Ann: "Run!"', "panel")),
        "check-story.txt": "\n\n".join(prompts.build_check_request("Ann ran.", "story")),
        **{
            f"prompt-{comic_type}-{style}.txt": system_prompt(
                comic_type, style, "detailed", "English"
            )
            for comic_type, style in itertools.product(COMIC_TYPES, STYLES)
        },
    }


def prompt_hashes() -> str:
    """Every combination a reader can choose, too many to keep in full."""
    hashes = {
        " / ".join(choice): hashlib.sha256(system_prompt(*choice).encode()).hexdigest()
        for choice in itertools.product(COMIC_TYPES, STYLES, VERBOSITIES, LANGUAGES)
    }
    return json.dumps(hashes, indent=1)


def user_texts(folder: Path) -> str:
    """The text beside the pages, at the start of a book and halfway."""
    notes = "Ann, red hair, waitress\nBob, bald, driver"
    texts: dict[str, Any] = {
        "first pages": prompts.build_user_text([1, 2], "", "A Book"),
        "halfway": prompts.build_user_text(
            [5], notes, "A Book", user_instructions="Call the dog Rex."
        ),
        "panels halfway": prompts.build_user_text(
            [5], notes, "A Book", previous_ending='Ann: "Out."'
        ),
        "story halfway": prompts.build_user_text(
            [5], notes, "A Book", script_style="story", previous_ending="Ann shut the door."
        ),
    }
    (folder / "pages").mkdir()
    for page in (3, 4, 7):
        (folder / "pages" / f"{page:04d}.jpg").write_bytes(PNG)
    book = library.Book(folder)
    book.character_notes = notes
    book.scripts = {3: "Panel 1 (top): A door.", 4: "  "}
    history = [("Who is at the door?", "Ann.")]
    texts["a question"] = ask.build_ask_content(book, [3, 4], "What is she wearing?", history)
    texts["a first question"] = ask.build_ask_content(library.Book(folder), [7], "Who is this?")
    for block in [*texts["a question"], *texts["a first question"]]:
        if "path" in block:
            block["path"] = Path(block["path"]).name
    return json.dumps(texts, indent=1)


def requests_per_service(folder: Path) -> str:
    """The body each service gets for one page and one reference picture."""
    page, picture = folder / "0001.jpg", folder / "ann.png"
    page.write_bytes(PNG)
    picture.write_bytes(PNG)
    content = build_content(
        [1], [str(page)], "Read this.", references=[(str(picture), "Ann", "red hair")]
    )
    bodies = {
        service: client(service).clients[0].payload("Be exact.", content)
        for service in ("gemini", "anthropic", "openai", "openrouter", "custom")
    }
    return json.dumps(bodies, indent=1)


def golden_files(folder: Path) -> dict[str, str]:
    return prompt_files() | {
        "prompt-hashes.json": prompt_hashes(),
        "user-texts.json": user_texts(folder),
        "requests.json": requests_per_service(folder),
    }


@pytest.mark.parametrize("name", [*prompt_files(), "prompt-hashes.json", "user-texts.json"])
def test_the_model_is_asked_the_same(name: str, tmp_path: Path) -> None:
    expected = (GOLDEN / name).read_text(encoding="utf-8")
    assert golden_files(tmp_path)[name] == expected


def test_each_service_gets_the_same_request(tmp_path: Path) -> None:
    expected = (GOLDEN / "requests.json").read_text(encoding="utf-8")
    assert requests_per_service(tmp_path) == expected


if __name__ == "__main__":
    import tempfile

    with tempfile.TemporaryDirectory() as scratch:
        for file, text in golden_files(Path(scratch)).items():
            (GOLDEN / file).write_text(text, encoding="utf-8", newline="\n")
