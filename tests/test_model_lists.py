from typing import Any

from core import api_client


def entries(*models: dict[str, Any]) -> list[dict[str, Any]]:
    return list(models)


def test_a_list_without_its_usual_wrapper_is_read_too() -> None:
    """Together answers with the bare list."""
    bare = entries({"id": "some/reader", "type": "chat"})
    assert api_client.parse_openai_compatible_model_list(bare) == ["some/reader"]


def test_models_that_say_they_do_something_else_are_left_out() -> None:
    """Of the 216 models Together lists, many draw, speak or sort instead of answering."""
    bare = entries(
        {"id": "some/reader", "type": "chat"},
        {"id": "some/painter", "type": "image"},
        {"id": "some/voice", "type": "audio"},
        {"id": "some/silent-about-it"},
    )
    found = api_client.parse_openai_compatible_model_list(bare)
    assert found == ["some/reader", "some/silent-about-it"]
