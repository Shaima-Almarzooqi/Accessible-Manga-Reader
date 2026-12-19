"""Let the app itself read a test comic, and count to whom it gave each line.

    python -m quality.tell crime moonshotai/Kimi-K3.1-Pro --per 1 --rounds 3
    python -m quality.tell pepper gemini-4-hydrogen --service gemini --style story

The text lands in quality/out/, a story ready for quality.judge. A key is read from the
environment, as the app does. Costs a few cents a round.
"""

import argparse
import io
import re
import tempfile
import tomllib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import requests
from PIL import Image

from core import app_settings, reading
from core.library import Book
from core.services import catalog
from quality.score import plain, spoken_lines

HERE = Path(__file__).parent


def load_story(name: str) -> dict[str, Any]:
    return tomllib.loads((HERE / "stories" / f"{name}.toml").read_text(encoding="utf-8"))


def fetch(pages: list[str], folder: Path) -> None:
    for number, url in enumerate(pages, 1):
        kept = folder / f"{number:04d}.jpg"
        if not kept.exists():
            answer = requests.get(url, timeout=120)
            answer.raise_for_status()
            Image.open(io.BytesIO(answer.content)).convert("RGB").save(kept, quality=95)


def read_book(story: dict[str, Any], pages: Path, settings: dict[str, Any]) -> Book:
    """Through the app: the same prompts, notes, pictures and checks as a reader gets."""
    with tempfile.TemporaryDirectory() as folder:
        book = Book(Path(folder), title=story["title"], page_count=len(story["pages"]))
        (Path(folder) / "pages").mkdir()
        for page in pages.iterdir():
            (Path(folder) / "pages" / page.name).write_bytes(page.read_bytes())
        result = reading.process_book(book, settings)
        if result.error or book.unprocessed_pages():
            raise SystemExit(f"not read: {result.error or book.unprocessed_pages()}")
    return book


def speakers(script: str, story: dict[str, Any]) -> tuple[int, list[str]]:
    """How many lines went to the right person, and the ones that did not. A line is found by
    its first words; people are known by the patterns in the story file."""
    right, mistakes, left = 0, [], spoken_lines(script)
    for who, words in story["said"]:
        wanted = plain(words)
        found = next((line for line in left if _begins_with(line.text, wanted)), None)
        if not found:
            mistakes.append(f"missing: {words[:40]}")
            continue
        left.remove(found)
        person = next(name for name in story["people"] if name.lower() in who.lower())
        if re.search(story["people"][person], found.who.lower()):
            right += 1
        else:
            mistakes.append(f"wrong: {words[:40]} <- {found.who}, is {who}")
    return right, mistakes


def _begins_with(text: str, wanted: list[str]) -> bool:
    said = plain(text)[: len(wanted)]
    same = sum(one == other for one, other in zip(said, wanted, strict=False))
    return same >= max(1, round(0.7 * min(len(wanted), 8))) and said[:1] == wanted[:1]


def main() -> None:
    parser = argparse.ArgumentParser(description="Score who speaks, as the app reads a comic.")
    parser.add_argument("story", choices=sorted(p.stem for p in (HERE / "stories").glob("*.toml")))
    parser.add_argument("model")
    parser.add_argument("--service", default="custom", help="as in data/services.toml")
    parser.add_argument("--url", default="https://api.together.xyz/v1")
    parser.add_argument("--style", default="panel", choices=["panel", "story"])
    parser.add_argument("--per", type=int, default=4, help="pages in a request")
    parser.add_argument("--rounds", type=int, default=1)
    parser.add_argument("--effort", default="", help="low, medium, high; default: the app's own")
    parser.add_argument("--cut", action="store_true", help="with the pictures, for a new model")
    parser.add_argument("--check", action="store_true", help="let it check its story, if it may")
    parser.add_argument("--note", default="", help="for the name of the file")
    chosen = parser.parse_args()

    # As if data/models.toml said so. It does once this was measured.
    models = catalog.SERVICES[chosen.service].models
    if chosen.effort:
        models.thinking[chosen.model] = chosen.effort
    if chosen.cut:
        models.pictures.append(chosen.model)
    story = load_story(chosen.story)
    out = HERE / "out"
    pages = out / "pages" / chosen.story
    pages.mkdir(parents=True, exist_ok=True)
    fetch(story["pages"], pages)
    settings = {
        **app_settings.DEFAULTS,
        "provider": chosen.service,
        f"{chosen.service}_model": chosen.model,
        "custom_base_url": chosen.url,
        "comic_type": story["comic_type"],
        "script_style": chosen.style,
        "pages_per_request": chosen.per,
        "request_delay_seconds": 0.0,
        "check_stories": chosen.check,
    }
    with ThreadPoolExecutor(chosen.rounds) as pool:
        books = pool.map(lambda _round: read_book(story, pages, settings), range(chosen.rounds))
        for number, book in enumerate(books, 1):
            text = "\n\n".join(book.text_of(page) for page in book.pages)
            parts = [chosen.story, chosen.model.rsplit("/", maxsplit=1)[-1], chosen.style]
            kind = "-".join(filter(None, [str(chosen.per), chosen.effort, chosen.note]))
            name = "_".join([*parts, kind, str(number)])
            (out / f"{name}.txt").write_text(text, encoding="utf-8")
            if chosen.style == "panel":
                right, mistakes = speakers(text, story)
                print(f"{name}: {right} of {len(story['said'])} lines with the right speaker")
                print(*(f"    {mistake}" for mistake in mistakes), sep="\n", flush=True)
            else:
                print(name, flush=True)


if __name__ == "__main__":
    main()
