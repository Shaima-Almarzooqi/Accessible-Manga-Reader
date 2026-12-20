"""Puts a request together from the texts in data/prompts/ and what the reader chose."""

from collections.abc import Iterable, Mapping, Sequence

from core import data, languages

from .labels import clean_character_notes

COMIC_TYPES: dict[str, dict[str, str]] = data.load("prompts/comic_types")
_CHOICES = data.load("prompts/choices")
_MESSAGE = data.load("prompts/message")
_SCRIPT = {"panel": data.text("prompts/panel"), "story": data.text("prompts/story")}
_ASK = data.text("prompts/ask")
_CHECK = {"panel": data.text("prompts/check-panel"), "story": data.text("prompts/check-story")}

_PICTURES = data.text("prompts/pictures")


def _about(comic_type: str, forms: str) -> dict[str, str]:
    """What this kind of comic needs explained. A script has forms for a thought and a caption,
    and where it has none they are not named."""
    about = COMIC_TYPES[comic_type]
    return {**about, "speakers": about["speakers"].format(**_CHOICES["forms"][forms])}


def build_system_prompt(
    comic_type: str,
    verbosity: str,
    output_language: str,
    custom_prompt: str = "",
    script_style: str = "panel",
) -> str:
    """How to turn pages into a script, for one kind of comic and one reader's choices."""
    if output_language == languages.ORIGINAL:
        language, rules = _CHOICES["original"]["name"], _CHOICES["original"]
    else:
        language, rules = output_language, _CHOICES["translated"]
    extra = custom_prompt.strip()
    return _SCRIPT[script_style].format(
        **_about(comic_type, "script" if script_style == "panel" else "prose"),
        verbosity=_CHOICES["verbosity"][script_style][verbosity],
        language=language,
        language_rule=rules[script_style].format(language=language),
        extra=_CHOICES["extra"]["text"].format(extra=extra) if extra else "",
    )


def build_ask_system_prompt(comic_type: str, output_language: str) -> str:
    """How to answer a reader's question about a page."""
    return _ASK.format(**_about(comic_type, "prose"), language=output_language)


def build_user_text(
    page_numbers: Sequence[int],
    character_notes: str,
    book_title: str = "",
    user_instructions: str = "",
    script_style: str = "panel",
    previous_ending: str = "",
) -> str:
    """The text that goes beside the page images."""
    parts, result = _MESSAGE["parts"], _MESSAGE["result"][script_style]
    notes = clean_character_notes(character_notes).strip()
    ending = previous_ending.strip()
    chosen = [
        parts["title"] if book_title else "",
        parts["instructions"] if user_instructions.strip() else "",
        parts["pages"],
        parts["notes"] if notes else parts["no_notes"],
        _MESSAGE["previous"][script_style] if ending else "",
        parts["now"],
    ]
    return "\n\n".join(
        part.format(
            title=book_title,
            instructions=user_instructions.strip(),
            count=len(page_numbers),
            numbers=", ".join(map(str, page_numbers)),
            notes=notes,
            ending=ending,
            result=result,
        )
        for part in chosen
        if part
    )


def build_question(
    page_numbers: Sequence[int],
    question: str,
    character_notes: str = "",
    scripts: Mapping[int, str] | None = None,
    history: Iterable[tuple[str, str]] = (),
) -> str:
    """A reader's question, with what is known about the pages it is about."""
    words = _MESSAGE["question"]
    known = [
        words["script"].format(number=number, script=script)
        for number in page_numbers
        if (script := (scripts or {}).get(number, "").strip())
    ]
    parts = (
        [words["notes"].format(notes=character_notes.strip())] if character_notes.strip() else []
    )
    if known:
        parts.append(words["scripts"].format(scripts="\n\n".join(known)))
    parts += [words["earlier"].format(question=asked, answer=said) for asked, said in history]
    about = words["one_page" if len(page_numbers) == 1 else "pages"]
    numbers = ", ".join(map(str, page_numbers))
    return "\n\n".join([*parts, about.format(numbers=numbers, question=question)])


def build_check_request(text: str, script_style: str) -> tuple[str, str]:
    """Asks what is wrong in a text, beside all its pages: the role and the request."""
    return _CHECK[script_style], _MESSAGE["checking"]["text"].format(text=text)


def build_picture_request(character_notes: str) -> tuple[str, str]:
    """Asks where the characters are, to cut reference pictures from the page: the role and
    the request."""
    words = _MESSAGE["looking"]
    return words["role"], f"{_PICTURES}\n\n{words['notes'].format(notes=character_notes)}"
