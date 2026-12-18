"""The character bank of a series: what one book learned, for the next.

A book's character notes end with the book, so a second volume would start as a
stranger. The bank keeps them for the series, with reference pictures cut from the
reader's own pages. Upstream measured on one volume that a model names the right
speaker 28% of the time without notes, 50% with notes and 70% with pictures.

A record is a plain dictionary, as it is in the file: change it, then save it.
"""

from .notes import (
    merge_notes,
    names_in_notes,
    notes_for_book,
    notes_from_text,
    notes_text,
    notes_with_dropped_characters,
)
from .people import (
    add_picture,
    describe_picture,
    find_character,
    pictures_for_prompt,
    promote_picture,
    remove_character,
    remove_picture,
    set_character,
)
from .store import (
    Character,
    Picture,
    Series,
    blank_series,
    delete_series,
    list_series,
    load_series,
    pictures_dir,
    remember_options,
    rename_series,
    save_series,
)
from .titles import index_of_series, same_series, slug, suggested_series_name

__all__ = [
    "Character",
    "Picture",
    "Series",
    "add_picture",
    "blank_series",
    "delete_series",
    "describe_picture",
    "find_character",
    "index_of_series",
    "list_series",
    "load_series",
    "merge_notes",
    "names_in_notes",
    "notes_for_book",
    "notes_from_text",
    "notes_text",
    "notes_with_dropped_characters",
    "pictures_dir",
    "pictures_for_prompt",
    "promote_picture",
    "remember_options",
    "remove_character",
    "remove_picture",
    "rename_series",
    "same_series",
    "save_series",
    "set_character",
    "slug",
    "suggested_series_name",
]
