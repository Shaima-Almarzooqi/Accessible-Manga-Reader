"""Let a model read a test book and score what it wrote.

    python -m quality.run crime claude-haiku-5-5 --effort low --rounds 3
    python -m quality.run marriage zai-org/GLM-5.3-Flash --grey
    python -m quality.run crime claude-haiku-5-5 --size 2576 --cut

Costs money: a few cents per round at most for the models tried so far. Claude
needs ANTHROPIC_API_KEY, any other model goes to an OpenAI-compatible service
(Together unless --url says otherwise) with the key named by --key.
"""

import argparse
import base64
import io
import os
from pathlib import Path
from typing import Any

import requests
from PIL import Image

from core.cutting import pictures
from quality.score import Book, Score, load_book, score

HERE = Path(__file__).parent
MAX_TOKENS = 32_000
TIMEOUT = 900


def page_images(book: Book, grey: bool, size: int, cut: bool) -> list[tuple[str, str]]:
    """What is said of each image, and the image as base64 JPEG: the pages, and after each
    its pictures when they are asked for."""
    images = []
    for number, url in enumerate(book.pages, start=1):
        answer = requests.get(url, timeout=TIMEOUT)
        answer.raise_for_status()
        page = Image.open(io.BytesIO(answer.content)).convert("L" if grey else "RGB")
        page.thumbnail((size, size), Image.Resampling.LANCZOS)
        images.append((f"Page {number}:", packed(page)))
        if cut:
            pieces = [packed(page.crop(box)) for box in pictures(page)]
            label = f"Page {number} once more, cut into its pictures:"
            images += [(label, piece) for piece in pieces]
    return images


def packed(image: Image.Image) -> str:
    file = io.BytesIO()
    image.save(file, "JPEG", quality=90)
    return base64.standard_b64encode(file.getvalue()).decode()


def ask_claude(
    model: str, effort: str, system: str, images: list[tuple[str, str]], note: str
) -> str:
    content: list[dict[str, Any]] = []
    for label, data in images:
        source = {"type": "base64", "media_type": "image/jpeg", "data": data}
        content += [
            {"type": "text", "text": label},
            {"type": "image", "source": source},
        ]
    body: dict[str, Any] = {
        "model": model,
        "max_tokens": MAX_TOKENS,
        "system": system,
        "messages": [{"role": "user", "content": [*content, {"type": "text", "text": note}]}],
    }
    if effort:
        body["output_config"] = {"effort": effort}
    headers = {"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01"}
    answer = post("https://api.anthropic.com/v1/messages", headers, body)
    return "".join(block["text"] for block in answer["content"] if block["type"] == "text")


def ask_compatible(
    url: str,
    key: str,
    model: str,
    effort: str,
    system: str,
    images: list[tuple[str, str]],
    note: str,
) -> str:
    content: list[dict[str, Any]] = []
    for label, data in images:
        image = {"url": f"data:image/jpeg;base64,{data}"}
        content += [
            {"type": "text", "text": label},
            {"type": "image_url", "image_url": image},
        ]
    body: dict[str, Any] = {
        "model": model,
        "max_tokens": MAX_TOKENS,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": [*content, {"type": "text", "text": note}]},
        ],
    }
    if effort == "off":
        body["reasoning"] = {"enabled": False}
    elif effort:
        body["reasoning_effort"] = effort
    headers = {"Authorization": f"Bearer {os.environ[key]}"}
    answer = post(f"{url}/chat/completions", headers, body)
    return answer["choices"][0]["message"].get("content") or ""


def post(url: str, headers: dict[str, str], body: dict[str, Any]) -> Any:
    answer = requests.post(url, headers=headers, json=body, timeout=TIMEOUT)
    if not answer.ok:
        raise SystemExit(f"{answer.status_code}: {answer.text[:500]}")
    return answer.json()


def describe(result: Score, book: Book) -> str:
    total = len(book.lines)
    return (
        f"of {total} lines: {result.words} word for word, speaker right {result.right}, "
        f"misnamed {result.misnamed}, vague {result.vague}, wrong {result.wrong}, "
        f"missing {result.missing}"
    )


def main() -> None:
    books = sorted(path.stem for path in (HERE / "books").glob("*.toml"))
    parser = argparse.ArgumentParser(description="Score how a model reads a test book.")
    parser.add_argument("book", choices=books)
    parser.add_argument("model")
    parser.add_argument(
        "--effort", default="", help="off, low, medium or high; default: the model's own"
    )
    parser.add_argument("--grey", action="store_true", help="send the pages without colour")
    parser.add_argument("--size", type=int, default=1568, help="longest side of a page, pixels")
    parser.add_argument("--cut", action="store_true", help="send the pictures of a page as well")
    parser.add_argument("--cast", action="store_true", help="tell the model who is in the story")
    parser.add_argument("--rounds", type=int, default=1)
    parser.add_argument("--url", default="https://api.together.xyz/v1")
    parser.add_argument("--key", default="TOGETHER_API_KEY")
    chosen = parser.parse_args()

    book = load_book(HERE / "books" / f"{chosen.book}.toml")
    system = (HERE / "prompt.txt").read_text(encoding="utf-8")
    if chosen.cast:
        system += f"\n{book.cast}"
    images = page_images(book, chosen.grey, chosen.size, chosen.cut)
    out = HERE / "out"
    out.mkdir(exist_ok=True)
    for number in range(1, chosen.rounds + 1):
        if chosen.model.startswith("claude"):
            script = ask_claude(chosen.model, chosen.effort, system, images, book.note)
        else:
            script = ask_compatible(
                chosen.url, chosen.key, chosen.model, chosen.effort, system, images, book.note
            )
        name = chosen.model.rsplit("/", maxsplit=1)[-1]
        kind = "-".join(
            [chosen.effort or "default", str(chosen.size)]
            + ["grey"] * chosen.grey
            + ["cut"] * chosen.cut
            + ["cast"] * chosen.cast
        )
        (out / f"{chosen.book}_{name}_{kind}_{number}.txt").write_text(script, encoding="utf-8")
        result = score(script, book)
        print(f"{chosen.book} {name} {kind} {number}: {describe(result, book)}")
        for mistake in result.mistakes:
            print(f"    {mistake}")


if __name__ == "__main__":
    main()
