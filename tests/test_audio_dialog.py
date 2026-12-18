from core import app_settings
from gui import audio_dialog

from .conftest import Keep, MakeBook
from .test_windows import inside


def test_the_window_explains_both_engines_without_ranking_them(
    keep: Keep, make_book: MakeBook
) -> None:
    book = make_book("A Book", read=2)
    dialog = keep(audio_dialog.AudioOptionsDialog(None, book, app_settings.load()))
    shown = " ".join(control.GetLabel() for control in inside(dialog)).replace("\n", " ").lower()
    assert "about the options" in shown
    assert "one-time model and voice download" in shown
    assert "nine language and locale choices" in shown
    assert "supports 78 documented languages" in shown
    for judgement in ("better but", "free and much faster", "more expressive", "any language"):
        assert judgement not in shown
