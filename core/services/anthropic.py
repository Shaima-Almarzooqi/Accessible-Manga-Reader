"""Anthropic's messages protocol, which Claude speaks."""

from collections.abc import Sequence
from typing import Any

from .client import ServiceClient
from .content import Block, encode_image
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
            "max_tokens": self.max_tokens,
            "system": system_prompt,
            "messages": [{"role": "user", "content": [_part(block) for block in content]}],
        }

    def read_answer(self, data: dict[str, Any]) -> tuple[str, bool]:
        stop = data.get("stop_reason")
        if stop == "refusal":
            raise ApiError(f"{self.name} declined to process this batch of pages.")
        blocks = data.get("content", [])
        text = "".join(block.get("text", "") for block in blocks if block.get("type") == "text")
        return text, stop == "max_tokens"

    def read_models(self, data: Any) -> list[str]:
        return [entry["id"] for entry in data.get("data", []) if entry.get("id")]


def _part(block: Block) -> dict[str, Any]:
    if block["type"] == "text":
        return {"type": "text", "text": block["text"]}
    data = encode_image(block["path"])
    source = {"type": "base64", "media_type": "image/jpeg", "data": data}
    return {"type": "image", "source": source}
