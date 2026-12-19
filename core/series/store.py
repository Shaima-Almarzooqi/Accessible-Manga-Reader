"""The bank of a series on disk: who is in it, their pictures, and how it is read."""

import contextlib
import json
import shutil
from pathlib import Path
from typing import Any, NotRequired, TypedDict

from core import config, diagnostics

from .titles import slug


class Picture(TypedDict):
    file: str
    description: str
    source: str  # where it was cut from, for the reader to hear


class Character(TypedDict):
    name: str
    description: str
    pictures: list[Picture]  # the first is the one that is sent
    chosen_by_reader: NotRequired[bool]  # a name that was typed is never changed


class Options(TypedDict):
    """What the reader last chose for a book, to begin the next volume with."""

    script_style: str
    use_character_bank: bool
    user_instructions: str


class Series(TypedDict):
    name: str
    characters: list[Character]
    options: Options


class Summary(TypedDict):
    name: str
    characters: int
    pictures: int


def blank_series(name: str) -> Series:
    return {"name": name.strip(), "characters": [], "options": _options({})}


def _options(saved: Any) -> Options:
    saved = saved if isinstance(saved, dict) else {}
    return {
        "script_style": saved.get("script_style", ""),
        "use_character_bank": saved.get("use_character_bank", True),
        "user_instructions": saved.get("user_instructions", ""),
    }


def remember_options(
    record: Series, script_style: str, use_character_bank: bool, user_instructions: str
) -> None:
    record["options"] = {
        "script_style": script_style,
        "use_character_bank": use_character_bank,
        "user_instructions": user_instructions,
    }


def series_dir() -> Path:
    path = config.data_dir() / "series"
    path.mkdir(exist_ok=True)
    return path


def _file(name: str) -> Path:
    return series_dir() / slug(name) / "series.json"


def pictures_dir(name: str) -> Path:
    path = series_dir() / slug(name) / "pictures"
    path.mkdir(parents=True, exist_ok=True)
    return path


def load_series(name: str) -> Series:
    """The bank of a series, an empty one when there is none that can be read."""
    return _read(_file(name)) or blank_series(name)


def _read(path: Path) -> Series | None:
    """A bank with everything in it that the rest of the app counts on, or None."""
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(saved, dict) or not saved.get("name"):
        return None
    characters: list[Character] = []
    for entry in _dicts(saved.get("characters")):
        if not entry.get("name"):
            continue
        pictures: list[Picture] = [
            {
                "file": picture["file"],
                "description": picture.get("description") or "",
                "source": picture.get("source") or "",
            }
            for picture in _dicts(entry.get("pictures"))
            if picture.get("file")
        ]
        character: Character = {
            "name": entry["name"],
            "description": entry.get("description") or "",
            "pictures": pictures,
        }
        if entry.get("chosen_by_reader"):
            character["chosen_by_reader"] = True
        characters.append(character)
    options = _options(saved.get("options"))
    return {"name": saved["name"], "characters": characters, "options": options}


def _dicts(entries: Any) -> list[dict[str, Any]]:
    entries = entries if isinstance(entries, list) else []
    return [entry for entry in entries if isinstance(entry, dict)]


def save_series(record: Series) -> None:
    """Write beside the file and swap, so a crash never leaves half a file. Pictures that are no
    longer in the bank go: here, because until the reader saves it nothing is final."""
    name = record["name"].strip()
    if not name:
        raise ValueError("A series bank needs a name.")
    path = _file(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    before = _read(path)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8")
    temporary.replace(path)
    for file in _pictures(before) - _pictures(record) if before else ():
        with contextlib.suppress(OSError):  # gone already, or in use: the bank itself is saved
            (pictures_dir(name) / file).unlink()
    summary = _summary(record)
    diagnostics.write(
        "bank",
        "series saved",
        series=name,
        characters=summary["characters"],
        pictures=summary["pictures"],
    )


def _pictures(record: Series) -> set[str]:
    """The names of the files. Only names: a file that was sent by somebody leads nowhere else."""
    files = (picture["file"] for person in record["characters"] for picture in person["pictures"])
    return {Path(file).name for file in files}


def _summary(record: Series) -> Summary:
    return {
        "name": record["name"],
        "characters": len(record["characters"]),
        "pictures": sum(len(character["pictures"]) for character in record["characters"]),
    }


def list_series() -> list[Summary]:
    """Every bank by name, with how much it holds."""
    records = [_read(path) for path in sorted(series_dir().glob("*/series.json"))]
    summaries = [_summary(record) for record in records if record]
    return sorted(summaries, key=lambda summary: summary["name"].lower())


def rename_series(name: str, new_name: str) -> None:
    """Give a bank another name, with everything in it. Raises FileExistsError if there is one."""
    record = load_series(name)
    old, new = _file(name).parent, _file(new_name).parent
    if old != new:
        old.rename(new)  # Windows refuses when there is one
    record["name"] = new_name
    save_series(record)


def delete_series(name: str) -> None:
    """Remove a bank with its pictures."""
    diagnostics.write("bank", "series deleted", series=name)
    shutil.rmtree(_file(name).parent, ignore_errors=True)
