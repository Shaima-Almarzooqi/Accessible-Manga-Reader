"""OpenAI's chat completions protocol, which most other services and local servers speak too."""

import re
from collections.abc import Sequence
from typing import TYPE_CHECKING, Any

from .client import ServiceClient
from .content import Block, encode_image
from .errors import UNEXPLAINED_LIMIT, ApiError, RateLimitError, retry_after, service_error

if TYPE_CHECKING:
    from requests import Response

# Readers with a subscription expect it to cover this.
_NOT_CHATGPT_PLUS = (
    " Note that a ChatGPT Plus subscription does NOT include API usage -- API credit is bought "
    "separately at platform.openai.com."
)


class OpenAIClient(ServiceClient):
    @property
    def url(self) -> str:
        return f"{self.address}/chat/completions"

    @property
    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.key}"}

    def payload(self, system_prompt: str, content: Sequence[Block]) -> dict[str, Any]:
        return {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": [_part(block) for block in content]},
            ],
            "max_completion_tokens": self.max_tokens,
        }

    def read_answer(self, data: dict[str, Any]) -> tuple[str, bool]:
        choices = data.get("choices") or [{}]
        finish = choices[0].get("finish_reason")
        if finish == "content_filter":
            raise ApiError(
                f"{self.name}'s content filter stopped this batch of pages. Try again, or switch "
                "model or service in Settings."
            )
        return (choices[0].get("message") or {}).get("content") or "", finish == "length"

    def rate_limit(self, response: "Response") -> ApiError:
        error = service_error(response)
        explanation = str(error.get("message") or UNEXPLAINED_LIMIT)
        theirs = f"{self.name}'s explanation: {explanation}"
        if "insufficient_quota" in str(error.get("code") or error.get("type")):
            advice = _NOT_CHATGPT_PLUS if self.name == "OpenAI" else ""
            return ApiError(
                f"Your {self.name} account has no API credit, so requests can never succeed until "
                f"it is funded.{advice} {theirs}",
                key_exhausted=True,
            )
        if _asks_too_much_at_once(explanation):
            return ApiError(
                f"A single batch of pages needs more tokens than your {self.name} account's "
                f"per-minute limit allows for model {self.model}, so retrying cannot help. Lower "
                "Pages per request in Settings (try 1 or 2 -- each page image costs thousands of "
                f"tokens), or use a model with higher limits. {theirs}"
            )
        if re.search(r"per day|\(rpd\)|tpd", explanation, re.IGNORECASE):
            return ApiError(
                f"{self.name}'s daily limit for model {self.model} on your account is used up; it "
                "resets over the next 24 hours. Your progress is saved -- use Process again later, "
                f"or switch model or service in Settings. {theirs}",
                key_exhausted=True,
            )
        return RateLimitError(explanation, retry_after(response))

    def read_models(self, data: Any) -> list[str]:
        """Free models first. Together sends the list itself, others wrap it."""
        entries = data if isinstance(data, list) else data.get("data", [])
        names = {entry["id"] for entry in entries if entry.get("id") and _may_see(entry)}
        return sorted(names, key=lambda name: (not name.endswith(":free"), name))


def _may_see(entry: dict[str, Any]) -> bool:
    """Some services say what a model is for, some what it takes. Silence proves nothing."""
    takes = (entry.get("architecture") or {}).get("input_modalities") or ["image"]
    return entry.get("type", "chat") in ("chat", "model") and "image" in takes


def _asks_too_much_at_once(explanation: str) -> bool:
    """Whether one request is over the limit for a whole minute, as in
    "Limit 30,000, Requested 45,000"."""
    number = r"(\d[\d,]*)"
    found = re.search(rf"limit[:\s]+{number}.*?requested[:\s]+{number}", explanation, re.I | re.S)
    if not found:
        return False
    limit, requested = (int(group.replace(",", "")) for group in found.groups())
    return requested > limit


def _part(block: Block) -> dict[str, Any]:
    if block["type"] == "text":
        return {"type": "text", "text": block["text"]}
    data = encode_image(block["path"])
    return {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{data}"}}
