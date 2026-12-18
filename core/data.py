"""Reads the files in data/: what the app knows but does not decide in code."""

import tomllib
from pathlib import Path
from typing import Any

# Beside the core package, both from source and in the packaged app.
FOLDER = Path(__file__).parent.parent / "data"


def load(name: str) -> dict[str, Any]:
    return tomllib.loads((FOLDER / f"{name}.toml").read_text(encoding="utf-8"))
