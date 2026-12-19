"""What we ask a model, and what we make of its answer.

The model gets a batch of page images and answers with one script per page:

    === PAGE 12 ===
    Panel 1 (top right): Two students stand at the school gate.
    Aiko: "You're late again!"
    Kenta (thinking): She waited for me...
    Sound effect: zaaa -- wind rushing through the trees

    === CHARACTER NOTES ===
    LABELS: thinking, narration, sound effect, text
    Aiko: short dark hair, school uniform, class representative.

The notes go along with the next batch, so names stay the same through a book.
The texts are in data/prompts/.
"""

from .answer import (
    NoScriptError,
    panel_position,
    parse_response,
    read_list,
    split_panels,
    strip_panel_labels,
)
from .build import (
    build_ask_system_prompt,
    build_check_request,
    build_picture_request,
    build_question,
    build_system_prompt,
    build_user_text,
)

__all__ = [
    "NoScriptError",
    "build_ask_system_prompt",
    "build_check_request",
    "build_picture_request",
    "build_question",
    "build_system_prompt",
    "build_user_text",
    "panel_position",
    "parse_response",
    "read_list",
    "split_panels",
    "strip_panel_labels",
]
