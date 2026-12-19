"""OpenAI's chat completions protocol, which most other services and local servers speak too."""

import re
from collections.abc import Sequence
from typing import TYPE_CHECKING, Any

from core.texts import tr

from .client import ServiceClient
from .content import Block, read_image
from .errors import UNEXPLAINED_LIMIT, ApiError, RateLimitError, retry_after, service_error

if TYPE_CHECKING:
    from requests import Response

# Thinking is paid from the same allowance as the script. DeepSeek V4.1 Flash spent up to
# 16,500 tokens on four pages with little thinking (19 December 2026). Only for models that
# were tried: another can refuse a request that asks for more than it can give.
_THINKING_ROOM = 24_000

# Readers with a subscription expect it to cover this.
_NOT_CHATGPT_PLUS = " " + tr("service-note-chatgpt-plus-subscription")


class OpenAIClient(ServiceClient):
    @property
    def url(self) -> str:
        return f"{self.address}/chat/completions"

    @property
    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.key}"}

    def payload(self, system_prompt: str, content: Sequence[Block]) -> dict[str, Any]:
        request = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": [_part(block) for block in content]},
            ],
            "max_completion_tokens": self.max_tokens,
        }
        if self.thinking:
            request["reasoning_effort"] = self.thinking
            request["max_completion_tokens"] = self.max_tokens + _THINKING_ROOM
        return request

    def read_answer(self, data: dict[str, Any]) -> tuple[str, bool]:
        choices = data.get("choices") or [{}]
        finish = choices[0].get("finish_reason")
        if finish == "content_filter":
            raise ApiError(tr("service-content-filter", name=self.name))
        return (choices[0].get("message") or {}).get("content") or "", finish == "length"

    def rate_limit(self, response: "Response") -> ApiError:
        error = service_error(response)
        explanation = str(error.get("message") or UNEXPLAINED_LIMIT)
        theirs = tr("service-explanation", name=self.name, explanation=explanation)
        if "insufficient_quota" in str(error.get("code") or error.get("type")):
            advice = _NOT_CHATGPT_PLUS if self.name == "OpenAI" else ""
            return ApiError(
                tr("service-your-account-has-no", name=self.name, advice=advice, theirs=theirs),
                key_exhausted=True,
            )
        if _asks_too_much_at_once(explanation):
            return ApiError(
                tr(
                    "service-single-batch-pages-needs",
                    name=self.name,
                    model=self.model,
                    theirs=theirs,
                )
            )
        if re.search(r"per day|\(rpd\)|tpd", explanation, re.IGNORECASE):
            return ApiError(
                tr("service-daily-limit", name=self.name, model=self.model, theirs=theirs),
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
    kind, data = read_image(block)
    return {"type": "image_url", "image_url": {"url": f"data:{kind};base64,{data}"}}
