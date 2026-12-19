"""Lay stories beside what is on the pages: who says what, what happens, and how it reads.

    python -m quality.judge crime quality/out/*.txt

The judge gets the story without the name of who wrote it, and quality/stories/<book>.toml.
It never sees the pages, so it can only be as right as what was written down there. What it
finds wrong it has to prove with words that are in the story.
Use two judges of different makers, since a judge can favour its own family:

    python -m quality.judge crime quality/out/*.txt --model claude-sonnet-5-5
    python -m quality.judge crime quality/out/*.txt --model zai-org/GLM-5.4
        --url https://api.tokenfactory.nebius.com/v1 --key NEBIUS_API_KEY
"""

import argparse
import json
import os
import re
import tomllib
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import requests

HERE = Path(__file__).parent
TASK = (HERE / "judge.txt").read_text(encoding="utf-8")


@dataclass
class Verdict:
    """What is not right, each with the words of the story that show it."""

    lines: list[dict[str, Any]]
    events: list[dict[str, Any]]
    made_up: list[dict[str, Any]]
    flow: int
    voice: int
    craft: int
    asked: int = 0  # lines and events in the list
    unproven: int = 0

    def count(self, kind: str) -> int:
        return sum(each["verdict"] == kind for each in [*self.lines, *self.events])

    @property
    def true(self) -> float:
        """How much of the comic is told right, of 100. Something false costs twice as much as
        something left out: somebody who is blind cannot see that it is false."""
        false = self.count("wrong") + len(self.made_up)
        lost = 2 * false + self.count("missing") + self.count("unclear")
        return max(0.0, 100 - 100 * lost / self.asked)

    @property
    def prose(self) -> float:
        return 10 * (self.flow + self.voice + self.craft) / 3


def _letters(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower())


def ask(book: dict[str, Any], story: str, judge: argparse.Namespace) -> Verdict:
    lines = [f'LINE {n}. {who}: "{words}"' for n, (who, words) in enumerate(book["said"], 1)]
    events = [f"EVENT {n}. {what}" for n, what in enumerate(book["happens"], 1)]
    printed = ["", "PRINTED WORDS OF THE TELLER", book["printed"].strip(), ""]
    content = "\n".join([*lines, *printed, *events, "", "THE STORY", "", story.strip()])
    system = TASK.replace("{teller}", book["teller"])
    for _ in range(3):
        answer = send(judge, system, content)
        try:
            found = json.loads(re.search(r"\{.*\}", answer, re.DOTALL)[0])  # type: ignore[index]
            verdict = Verdict(**found, asked=len(lines) + len(events))
            return _proven(verdict, _letters(story))
        except (TypeError, ValueError, KeyError):
            continue
    raise SystemExit("The judge gives no verdict that can be read.")


def _proven(verdict: Verdict, story: str) -> Verdict:
    """Without what the judge cannot show: the words have to be in the story."""
    for found in (verdict.lines, verdict.events, verdict.made_up):
        for each in list(found):
            quote = _letters(each.get("quote") or "").strip()
            if each.get("verdict") != "missing" and (not quote or quote not in story):
                found.remove(each)
                verdict.unproven += 1
    return verdict


def send(judge: argparse.Namespace, system: str, content: str) -> str:
    claude = judge.model.startswith("claude")
    if claude:
        url = "https://api.anthropic.com/v1/messages"
        key = os.environ["ANTHROPIC_API_KEY"]
        headers = {"x-api-key": key, "anthropic-version": "2023-06-01"}
        messages = [{"role": "user", "content": content}]
        body: dict[str, Any] = {"system": system, "output_config": {"effort": judge.effort}}
    else:
        url = f"{judge.url}/chat/completions"
        headers = {"Authorization": f"Bearer {os.environ[judge.key]}"}
        messages = [{"role": "system", "content": system}, {"role": "user", "content": content}]
        body = {"reasoning_effort": judge.effort}
    body |= {"model": judge.model, "max_tokens": 32_000, "messages": messages}
    answer = requests.post(url, headers=headers, json=body, timeout=900)
    if not answer.ok:
        raise SystemExit(f"{answer.status_code}: {answer.text[:500]}")
    found = answer.json()
    if claude:
        return "".join(part.get("text", "") for part in found["content"])
    return found["choices"][0]["message"].get("content") or ""


def only_the_story(text: str) -> str:
    """Without the notes about people, which no reader gets to see."""
    text = re.split(r"^=== (?:CHARACTER )?NOTES", text, flags=re.MULTILINE)[0]
    return re.sub(r"^=== PAGE \d+ ===\n", "", text, flags=re.MULTILINE)


def main() -> None:
    parser = argparse.ArgumentParser(description="Judge stories against what is on the pages.")
    parser.add_argument("book", choices=sorted(p.stem for p in (HERE / "stories").glob("*.toml")))
    parser.add_argument("stories", nargs="+", type=Path)
    parser.add_argument("--model", default="claude-sonnet-5-5")
    parser.add_argument("--effort", default="high")
    parser.add_argument("--url", default="https://api.together.xyz/v1")
    parser.add_argument("--key", default="TOGETHER_API_KEY")
    chosen = parser.parse_args()
    book = tomllib.loads((HERE / "stories" / f"{chosen.book}.toml").read_text(encoding="utf-8"))

    def judge(path: Path) -> tuple[Path, Verdict]:
        story = only_the_story(path.read_text(encoding="utf-8"))
        verdict = ask(book, story, chosen)
        path.with_suffix(f".{chosen.model.rsplit('/', maxsplit=1)[-1]}.json").write_text(
            json.dumps(vars(verdict), indent=1, ensure_ascii=False), encoding="utf-8"
        )
        return path, verdict

    with ThreadPoolExecutor(8) as pool:
        judged = list(pool.map(judge, chosen.stories))
    for path, verdict in sorted(judged, key=lambda each: -each[1].true):
        counts = {kind: verdict.count(kind) for kind in ("wrong", "unclear", "missing")}
        print(
            f"{path.stem:32} true {verdict.true:3.0f} prose {verdict.prose:3.0f} | {counts}"
            f" | made up {len(verdict.made_up)} | not proven {verdict.unproven}"
        )


if __name__ == "__main__":
    main()
