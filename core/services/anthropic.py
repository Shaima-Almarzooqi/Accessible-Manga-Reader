"""Anthropic's messages protocol, which Claude speaks."""

from collections.abc import Sequence
from typing import Any

from core.texts import tr

from .client import THINKING_ROOM, ServiceClient, Usage
from .content import Block, read_image
from .errors import ApiError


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
            "max_tokens": self.max_tokens + THINKING_ROOM,
            # The same for every request, also of the next comic. Kept for five minutes, it is
            # paid once.
            "system": [
                {"type": "text", "text": system_prompt, "cache_control": {"type": "ephemeral"}}
            ],
            "messages": [{"role": "user", "content": [_part(block) for block in content]}],
        }

    def read_answer(self, data: dict[str, Any]) -> tuple[str, bool]:
        stop = data.get("stop_reason")
        if stop == "refusal":
            raise ApiError(tr("service-declined-process-batch-pages", name=self.name))
        blocks = data.get("content", [])
        text = "".join(block.get("text", "") for block in blocks if block.get("type") == "text")
        return text, stop == "max_tokens"

    def read_usage(self, data: dict[str, Any]) -> Usage:
        told = data.get("usage") or {}
        # Three parts: new, kept to use again, and used again.
        parts = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
        return Usage(
            read=sum(told.get(part) or 0 for part in parts), written=told.get("output_tokens") or 0
        )

    def read_models(self, data: Any) -> list[str]:
        return [entry["id"] for entry in data.get("data", []) if entry.get("id")]


def _part(block: Block) -> dict[str, Any]:
    if block["type"] == "text":
        return {"type": "text", "text": block["text"]}
    kind, data = read_image(block)
    source = {"type": "base64", "media_type": kind, "data": data}
    return {"type": "image", "source": source}
