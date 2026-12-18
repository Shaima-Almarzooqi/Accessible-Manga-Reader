"""The four words a script uses for thinking, narration, sound effects and other text.

The prompt names them <THINKING>, <NARRATION>, <SFX> and <TEXT>, and asks the
model to choose its own words in the language of the script, use those, and
report them on a LABELS line in its notes. Models sometimes copy the names
instead. Sent back with the next batch, such a line would tell the model that
the names were the words, and every later page would carry them. So a line like
that is dropped, and a name left in a script is replaced by the chosen word.
"""

import re

SLOTS = ("THINKING", "NARRATION", "SFX", "TEXT")

# For a model that reported no words. English, also in a book that is not: a
# readable word is better than "<SFX>", which is read out as punctuation.
FALLBACK = {
    "THINKING": "Thought",
    "NARRATION": "Narration",
    "SFX": "Sound effect",
    "TEXT": "Text",
}

_NAMES = "|".join(SLOTS)
_LABELS_LINE = re.compile(r"^[ \t]*LABELS[ \t]*:(.*)$", re.MULTILINE | re.IGNORECASE)
_PLACEHOLDER = re.compile(r"<\s*[A-Z_]+\s*>")
# At the head of a line: "<TEXT>: ..." in any case, or bare in capitals only,
# since "Text:" is an ordinary English label.
_BRACKETED = re.compile(rf"^([ \t]*)<[ \t]*({_NAMES})[ \t]*>[ \t]*:", re.MULTILINE | re.IGNORECASE)
_BARE = re.compile(rf"^([ \t]*)({_NAMES})[ \t]*:", re.MULTILINE)
# After a speaker: "Conan (<THINKING>):".
_AFTER_SPEAKER = re.compile(rf"\([ \t]*<?[ \t]*({_NAMES})[ \t]*>?[ \t]*\)([ \t]*:)", re.IGNORECASE)


def clean_character_notes(notes: str) -> str:
    """The notes without a LABELS line that holds the names instead of words."""
    if "LABELS" not in notes:
        return notes
    return "\n".join(line for line in notes.splitlines() if not _echoes_the_names(line)).strip()


def _echoes_the_names(line: str) -> bool:
    """Whether a LABELS line repeats the prompt.

    Every entry has to be a name. One proves nothing: "Text" is also a German word.
    """
    match = _LABELS_LINE.fullmatch(line)
    if not match:
        return False
    if _PLACEHOLDER.search(line):
        return True
    entries = [entry.strip("<>").upper() for entry in _entries(match[1])]
    return len(entries) >= 2 and all(entry in (*SLOTS, "OFF_PANEL") for entry in entries)


def _entries(line: str) -> list[str]:
    """Arabic and Japanese have a comma of their own, and models use it."""
    return [entry.strip() for entry in re.split("[,،、，]", line) if entry.strip()]


def labels_from_notes(notes: str) -> dict[str, str]:
    """The words the model chose, by name. Empty unless it reported all four."""
    match = _LABELS_LINE.search(notes)
    if not match or _echoes_the_names(match[0]):
        return {}
    words = [word for entry in _entries(match[1]) if (word := entry.strip("<>").strip())]
    return dict(zip(SLOTS, words, strict=True)) if len(words) == len(SLOTS) else {}


def apply_labels(script: str, labels: dict[str, str]) -> str:
    """Put the chosen words where the model left the names standing."""
    if not labels:
        return script
    script = _BRACKETED.sub(lambda found: f"{found[1]}{labels[found[2].upper()]}:", script)
    script = _BARE.sub(lambda found: f"{found[1]}{labels[found[2]]}:", script)
    return _AFTER_SPEAKER.sub(lambda found: f"({labels[found[1].upper()]}){found[2]}", script)
