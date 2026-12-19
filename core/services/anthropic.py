"""Anthropic's messages protocol, which Claude speaks."""

from collections.abc import Sequence
from typing import Any

from core.texts import tr

from .client import ServiceClient
from .content import Block, read_image
from .errors import ApiError

# Reasoning is paid from the same allowance as the script, and the models the app offers
# reason by themselves. Opus 5.5 spent about 4,000 tokens on it on four pages of an old
# crime comic, and once ran out of 8,000 (19 December 2026). What is not used costs nothing.
_REASONING_ROOM = 8000


class AnthropicClient(ServiceClient):
    @property
    def url(self) -> str:
        return f"{self.address}/messages"

    @property
    def models_url(self) -> str:
        return f"{self.address}/models?limit=100"

    @property
    def headers(self) -> dict[str, str]:
        return {"x-api-key": self.key, "anthropic-version": "2023-06-01"}

    def payload(self, system_prompt: str, content: Sequence[Block]) -> dict[str, Any]:
        return {
            "model": self.model,
            "max_tokens": self.max_tokens + _REASONING_ROOM,
            "system": system_prompt,
            "messages": [{"role": "user", "content": [_part(block) for block in content]}],
        }

    def read_answer(self, data: dict[str, Any]) -> tuple[str, bool]:
        stop = data.get("stop_reason")
        if stop == "refusal":
            raise ApiError(tr("service-declined-process-batch-pages", name=self.name))
        blocks = data.get("content", [])
        text = "".join(block.get("text", "") for block in blocks if block.get("type") == "text")
        return text, stop == "max_tokens"

    def read_models(self, data: Any) -> list[str]:
        return [entry["id"] for entry in data.get("data", []) if entry.get("id")]


def _part(block: Block) -> dict[str, Any]:
    if block["type"] == "text":
        return {"type": "text", "text": block["text"]}
    kind, data = read_image(block["path"])
    source = {"type": "base64", "media_type": kind, "data": data}
    return {"type": "image", "source": source}
