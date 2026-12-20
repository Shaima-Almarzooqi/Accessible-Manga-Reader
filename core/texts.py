"""Every sentence the app shows or says, by key: locale/<language>/*.ftl.

The format is Project Fluent, which knows the plurals of every language. A folder
with the code of a language is all a translation needs: it is used when Windows
speaks that language, and what is not translated yet is said in English.
"""

import ctypes
import locale
from pathlib import Path

from rustfluent import Bundle

FOLDER = Path(__file__).parent.parent / "locale"
ENGLISH = "en"


def languages() -> list[str]:
    return sorted(folder.name for folder in FOLDER.iterdir())


def _language_of_windows() -> str:
    number = ctypes.windll.kernel32.GetUserDefaultUILanguage()
    return locale.windows_locale.get(number, ENGLISH).partition("_")[0]


def load(language: str) -> list[Bundle]:
    """The sentences of a language, if we have it, with the English ones behind them."""
    chosen = [name for name in (language, ENGLISH) if name in languages()]
    return [
        Bundle(name, [str(file) for file in sorted((FOLDER / name).glob("*.ftl"))], strict=True)
        for name in dict.fromkeys(chosen)
    ]


LANGUAGE = _language_of_windows()
_sentences = load(LANGUAGE)


def tr(key: str, **values: object) -> str:
    """The sentence under a key, with the values put in. A number chooses the plural."""
    given = {name: v if isinstance(v, int) else str(v) for name, v in values.items()}
    for bundle in _sentences:
        try:
            return str(bundle.get_translation(key, variables=given, use_isolating=False))
        except ValueError:  # not in this language
            continue
    raise KeyError(key)


def spoken() -> str:
    """The language that the sentences are in."""
    return LANGUAGE if LANGUAGE in languages() else ENGLISH


def document(name: str) -> str:
    """A whole text of its own, such as the manual."""
    ours = FOLDER / LANGUAGE / name
    return (ours if ours.exists() else FOLDER / ENGLISH / name).read_text(encoding="utf-8")
